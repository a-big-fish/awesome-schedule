const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const source = readFileSync('app/static/js/personal_live_sync.js', 'utf8');

function browser({hidden = false, supported = true, pathname = '/my-schedule',
  refreshCalendar = async () => true, refreshIdeas = async () => true} = {}) {
  const window = new EventTarget();
  const document = new EventTarget();
  document.hidden = hidden;
  const navigator = {onLine: true};
  const location = {pathname};
  const connections = [];
  const calls = {calendar: 0, ideas: 0};
  window.awesomeInterviewCalendarData = {
    refreshFromNotification() {calls.calendar++; return refreshCalendar();},
  };
  window.awesomeInterviewIdeaData = {
    refreshFromNotification() {calls.ideas++; return refreshIdeas();},
  };
  class EventSourceStub extends EventTarget {
    static CLOSED = 2;
    constructor(url) {super(); this.url = url; this.readyState = 0; connections.push(this);}
    close() {this.closed = true; this.readyState = EventSourceStub.CLOSED;}
    send(data) {this.dispatchEvent(new MessageEvent('calendar', {data}));}
  }

  const timers = new Map();
  let nextTimer = 0;
  runInNewContext(source, {
    document, window, navigator, location, EventSource: supported ? EventSourceStub : undefined,
    setTimeout(fn, delay) {timers.set(++nextTimer, {fn, delay}); return nextTimer;},
    clearTimeout(id) {timers.delete(id);},
  });

  return {
    connections, calls, timers, document, window, location, navigator,
    latestConnection() {return connections.at(-1);},
    change(revision) {connections.at(-1).send(JSON.stringify({revision}));},
    emit(target, type) {target.dispatchEvent(new Event(type));},
    async drain() {
      const [id, timer] = timers.entries().next().value;
      timers.delete(id);
      timer.fn();
      await new Promise(resolve => setImmediate(resolve));
    },
  };
}

test('the visible workspace coalesces revisions, ignores duplicates and accepts the initial revision', async () => {
  const app = browser();
  assert.equal(app.latestConnection().url, '/api/mobile/v1/sync/events');
  app.latestConnection().send('{');
  app.change(2);
  assert.equal(app.timers.size, 0);
  app.change('0');
  app.change('1');
  app.change('2');
  assert.equal(app.timers.size, 1);
  await app.drain();
  assert.deepEqual(app.calls, {calendar: 1, ideas: 1});

  app.change('2');
  assert.equal(app.timers.size, 0);
  app.change('3');
  await app.drain();
  assert.deepEqual(app.calls, {calendar: 2, ideas: 2});
});

test('a later revision triggers a new read after an earlier in-flight read', async () => {
  let complete;
  const first = new Promise(resolve => {complete = resolve;});
  const app = browser({refreshCalendar: () => first});
  app.change('8');
  await app.drain();
  app.change('9');
  app.change('10');
  assert.equal(app.timers.size, 0);
  complete(true);
  await new Promise(resolve => setImmediate(resolve));
  await app.drain();
  assert.deepEqual(app.calls, {calendar: 2, ideas: 2});
});

test('a failed data read is retried independently for the same revision', async () => {
  let attempts = 0;
  const app = browser({refreshCalendar: async () => ++attempts > 1});
  app.change('8');
  await app.drain();
  assert.equal([...app.timers.values()][0].delay, 1000);
  await app.drain();
  assert.deepEqual(app.calls, {calendar: 2, ideas: 1});
  app.change('8');
  assert.equal(app.timers.size, 0);
});

test('connections follow visibility, navigation, network and session lifetime', async () => {
  const app = browser({hidden: true});
  assert.equal(app.connections.length, 0);
  app.document.hidden = false;
  app.emit(app.document, 'visibilitychange');
  app.change('1');
  await app.drain();
  const original = app.latestConnection();

  app.document.hidden = true;
  app.emit(app.document, 'visibilitychange');
  assert.equal(original.closed, true);
  app.document.hidden = false;
  app.emit(app.document, 'visibilitychange');
  assert.equal(app.connections.length, 2);
  app.change('1');
  original.send('{"revision":"999"}');
  assert.equal(app.timers.size, 0);
  app.change('2');
  await app.drain();
  assert.deepEqual(app.calls, {calendar: 2, ideas: 2});

  app.location.pathname = '/my-schedule/interviews';
  app.emit(app.document, 'personal:navigated');
  assert.equal(app.latestConnection().closed, true);
  app.location.pathname = '/my-schedule/ideas';
  app.emit(app.document, 'personal:navigated');
  assert.equal(app.connections.length, 3);
  app.navigator.onLine = false;
  app.emit(app.window, 'offline');
  assert.equal(app.latestConnection().closed, true);
  app.navigator.onLine = true;
  app.emit(app.window, 'online');
  assert.equal(app.connections.length, 4);
  app.emit(app.window, 'pagehide');
  assert.equal(app.latestConnection().closed, true);
  app.emit(app.window, 'pageshow');
  assert.equal(app.connections.length, 5);
  app.change('3');
  app.emit(app.document, 'awesome-interview:session-expired');
  assert.equal(app.latestConnection().closed, true);
  assert.equal(app.timers.size, 0);
  app.emit(app.window, 'online');
  assert.equal(app.connections.length, 5);
});

test('browsers without EventSource stay on the existing refresh paths', () => {
  const app = browser({supported: false});
  app.emit(app.window, 'online');
  assert.equal(app.connections.length, 0);
  assert.deepEqual(app.calls, {calendar: 0, ideas: 0});
});

test('a terminal stream failure stays quiet until database access is restored', () => {
  const app = browser();
  app.latestConnection().close();
  app.emit(app.document, 'personal:navigated');
  assert.equal(app.connections.length, 1);
  assert.equal(app.timers.size, 0);
  app.emit(app.document, 'personal:database-restored');
  assert.equal(app.connections.length, 2);
  app.emit(app.document, 'personal:database-restored');
  assert.equal(app.connections.length, 2);
});
