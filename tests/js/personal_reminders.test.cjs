const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const model = require('../../app/static/js/personal_calendar_model.js');
const reminders = require('../../app/static/js/personal_reminders.js');

const at = text => Date.parse(text);
const event = (extra = {}) => ({
  id: 'event-1',
  type: 'personal',
  title: '面试',
  start_at: '2026-12-23T10:00:00+08:00',
  end_at: '2026-12-23T11:00:00+08:00',
  timezone: 'Asia/Shanghai',
  repeat_weekdays: [],
  reminder_offsets_minutes: [0, 10, 30, 60, 180, 1440],
  ...extra,
});
const snapshot = events => ({events, workday_start: '09:00', workday_end: '18:00'});
const now = at('2026-12-22T08:00:00+08:00');

test('plans every supported offset in due order with its own event detail URL', () => {
  const planned = reminders.planReminders(snapshot([event()]), now, {model});
  assert.deepEqual(planned.map(item => item.offset), [1440, 180, 60, 30, 10, 0]);
  assert.deepEqual(planned.map(item => item.dueAt), [
    at('2026-12-22T10:00:00+08:00'),
    at('2026-12-23T07:00:00+08:00'),
    at('2026-12-23T09:00:00+08:00'),
    at('2026-12-23T09:30:00+08:00'),
    at('2026-12-23T09:50:00+08:00'),
    at('2026-12-23T10:00:00+08:00'),
  ]);
  assert.ok(planned.every(item => item.url === '/my-schedule/events/event-1'));
  assert.equal(new Set(planned.map(item => item.key)).size, planned.length);
});

test('skips completed, cancelled, deleted and expired events', () => {
  const planned = reminders.planReminders(snapshot([
    event({id: 'completed', completed_at: '2026-12-22T07:00:00+08:00'}),
    event({id: 'cancelled', cancelled_at: '2026-12-22T07:00:00+08:00'}),
    event({id: 'deleted', deleted_at: '2026-12-22T07:00:00+08:00'}),
    event({id: 'expired', expired_unfinished_at: '2026-12-22T07:00:00+08:00'}),
    event({id: 'active'}),
  ]), now, {model});
  assert.deepEqual([...new Set(planned.map(item => item.eventId))], ['active']);
});

test('only schedules supported offsets and removes duplicates', () => {
  const planned = reminders.planReminders(snapshot([
    event({reminder_offsets_minutes: [0, 5, 10, 10, 1440, 2880, '30', null, '', false]}),
  ]), now, {model});
  assert.deepEqual(planned.map(item => item.offset), [1440, 30, 10, 0]);
});

test('honors the scheduling horizon', () => {
  const planned = reminders.planReminders(snapshot([event()]), now, {
    model, horizonMs: 24 * 60 * 60 * 1000,
  });
  assert.deepEqual(planned.map(item => item.offset), [1440, 180]);
});

test('does not fire stale reminders after the grace window', () => {
  const planned = reminders.planReminders(snapshot([event()]), at('2026-12-23T10:05:00+08:00'), {model});
  assert.deepEqual(planned, []);
});

test('includes reminders inside the grace window', () => {
  const planned = reminders.planReminders(snapshot([event()]), at('2026-12-23T10:02:00+08:00'), {model});
  assert.deepEqual(planned.map(item => item.offset), [0]);
});

test('a start reminder stays useful while the event runs but earlier offsets stop at the start', () => {
  const planned = reminders.planReminders(snapshot([event()]), at('2026-12-23T10:30:00+08:00'), {
    model, graceMs: 60 * 60 * 1000,
  });
  assert.deepEqual(planned.map(item => item.offset), [0]);
});

test('expands repeat occurrences and links each occurrence to its own detail page', () => {
  const repeating = event({
    id: 'repeat-1',
    start_at: '2026-12-21T10:00:00+08:00',
    end_at: '2026-12-21T11:00:00+08:00',
    repeat_weekdays: [1, 2, 3, 4, 5],
    reminder_offsets_minutes: [10],
  });
  const planned = reminders.planReminders(snapshot([repeating]), now, {model});
  const ids = planned.map(item => item.eventId);
  assert.ok(ids.includes('repeat-1~2026-12-22'));
  assert.ok(ids.includes('repeat-1~2026-12-23'));
  assert.equal(
    planned.find(item => item.eventId === 'repeat-1~2026-12-22').url,
    '/my-schedule/events/repeat-1~2026-12-22',
  );
});

test('suppresses a completed repeat occurrence without hiding the series', () => {
  const repeating = event({
    id: 'repeat-1',
    start_at: '2026-12-21T10:00:00+08:00',
    end_at: '2026-12-21T11:00:00+08:00',
    repeat_weekdays: [1, 2, 3, 4, 5],
    reminder_offsets_minutes: [10],
    repeat_completions: {'2026-12-22': '2026-12-22T07:00:00+08:00'},
  });
  const planned = reminders.planReminders(snapshot([repeating]), now, {model});
  assert.ok(!planned.some(item => item.eventId === 'repeat-1~2026-12-22'));
  assert.ok(planned.some(item => item.eventId === 'repeat-1~2026-12-23'));
});

test('a one-day reminder for an occurrence two days out is still planned', () => {
  const repeating = event({
    id: 'repeat-1',
    start_at: '2026-12-21T10:00:00+08:00',
    end_at: '2026-12-21T11:00:00+08:00',
    repeat_weekdays: [1, 2, 3, 4, 5],
    reminder_offsets_minutes: [1440],
  });
  const planned = reminders.planReminders(snapshot([repeating]), now, {model});
  assert.ok(planned.some(item => item.eventId === 'repeat-1~2026-12-24'));
});

test('delivered keys prevent duplicate notifications', () => {
  const first = reminders.planReminders(snapshot([event()]), now, {model});
  const delivered = new Set([first[0].key]);
  const second = reminders.planReminders(snapshot([event()]), now, {model, delivered});
  assert.equal(second.length, first.length - 1);
  assert.ok(!second.some(item => item.key === first[0].key));
});

test('notification content names the event and its local start time', () => {
  const planned = reminders.planReminders(snapshot([event()]), now, {model});
  const content = reminders.notificationContent(planned.find(item => item.offset === 10));
  assert.equal(content.title, '日程提醒：面试');
  assert.equal(content.body, '10:00 · 面试');
});

test('notification content keeps the event timezone', () => {
  const planned = reminders.planReminders(snapshot([
    event({timezone: 'UTC', start_at: '2026-12-23T02:00:00+00:00', end_at: '2026-12-23T03:00:00+00:00'}),
  ]), now, {model});
  const content = reminders.notificationContent(planned.find(item => item.offset === 10));
  assert.equal(content.body, '02:00 · 面试');
});

test('status labels cover unsupported, denied, enabled and disabled', () => {
  assert.deepEqual(reminders.statusFor({supported: false, permission: 'granted', enabled: true}),
    {state: 'unsupported', label: '不支持', pressed: false});
  assert.deepEqual(reminders.statusFor({supported: true, permission: 'denied', enabled: true}),
    {state: 'denied', label: '权限已拒绝', pressed: false});
  assert.deepEqual(reminders.statusFor({supported: true, permission: 'granted', enabled: true}),
    {state: 'enabled', label: '已开启', pressed: true});
  assert.deepEqual(reminders.statusFor({supported: true, permission: 'default', enabled: true}),
    {state: 'disabled', label: '未开启', pressed: false});
  assert.deepEqual(reminders.statusFor({supported: true, permission: 'granted', enabled: false}),
    {state: 'disabled', label: '未开启', pressed: false});
});

test('missing snapshot, model or invalid event times plan nothing', () => {
  assert.deepEqual(reminders.planReminders(null, now, {model}), []);
  assert.deepEqual(reminders.planReminders({events: []}, now, {}), []);
  assert.deepEqual(reminders.planReminders({events: []}, now, {model}), []);
  const planned = reminders.planReminders(snapshot([
    event({id: 'bad', start_at: 'not-a-date', end_at: 'not-a-date'}),
    event({id: 'good'}),
  ]), now, {model});
  assert.deepEqual([...new Set(planned.map(item => item.eventId))], ['good']);
});

function workerHarness({windows = [], openWindow = async () => {}} = {}) {
  const listeners = {};
  const self = {
    location: {origin: 'https://test.local'},
    addEventListener: (name, callback) => { listeners[name] = callback; },
    skipWaiting: () => {},
    clients: {
      matchAll: async () => windows,
      claim: async () => {},
      openWindow: async url => openWindow(url),
    },
  };
  const source = fs.readFileSync('app/static/js/personal_reminder_sw.js', 'utf8');
  vm.runInNewContext(source, {self, URL, console});
  return {self, listeners};
}

function click(listeners, data) {
  let waited;
  const calls = [];
  listeners.notificationclick({
    notification: {data, close: () => calls.push('close')},
    waitUntil: promise => { waited = promise; },
  });
  return {calls, waited};
}

test('notification click focuses an existing window and navigates to the event page', async () => {
  const calls = [];
  const client = {
    url: 'https://test.local/my-schedule',
    focus: async () => { calls.push('focus'); },
    navigate: async url => { calls.push(['navigate', url]); client.url = url; },
  };
  const {listeners} = workerHarness({windows: [client]});
  const {calls: notificationCalls, waited} = click(listeners, {url: '/my-schedule/events/event-1'});
  await waited;
  assert.deepEqual(notificationCalls, ['close']);
  assert.deepEqual(calls, ['focus', ['navigate', 'https://test.local/my-schedule/events/event-1']]);
});

test('notification click prefers a window already showing the event page', async () => {
  const calls = [];
  const other = {
    url: 'https://test.local/my-schedule',
    focus: async () => { calls.push('other-focus'); },
    navigate: async () => { calls.push('other-navigate'); },
  };
  const target = {
    url: 'https://test.local/my-schedule/events/event-4',
    focus: async () => { calls.push('target-focus'); },
    navigate: async () => { calls.push('target-navigate'); },
  };
  const {listeners} = workerHarness({windows: [other, target]});
  const {waited} = click(listeners, {url: '/my-schedule/events/event-4'});
  await waited;
  assert.deepEqual(calls, ['target-focus']);
});

test('notification click opens a new window when no existing window is available', async () => {
  const opened = [];
  const {listeners} = workerHarness({windows: [], openWindow: async url => { opened.push(url); }});
  const {waited} = click(listeners, {url: '/my-schedule/events/event-2'});
  await waited;
  assert.deepEqual(opened, ['https://test.local/my-schedule/events/event-2']);
});

test('notification click falls back to a new window when focusing fails', async () => {
  const opened = [];
  const client = {
    url: 'https://test.local/my-schedule',
    focus: async () => { throw new Error('blocked'); },
    navigate: async () => {},
  };
  const {listeners} = workerHarness({windows: [client], openWindow: async url => { opened.push(url); }});
  const {waited} = click(listeners, {url: '/my-schedule/events/event-3'});
  await waited;
  assert.deepEqual(opened, ['https://test.local/my-schedule/events/event-3']);
});

test('notification click falls back to a new window when navigation fails', async () => {
  const opened = [];
  const client = {
    url: 'https://test.local/my-schedule',
    focus: async () => {},
    navigate: async () => { throw new Error('blocked'); },
  };
  const {listeners} = workerHarness({windows: [client], openWindow: async url => { opened.push(url); }});
  const {waited} = click(listeners, {url: '/my-schedule/events/event-5'});
  await waited;
  assert.deepEqual(opened, ['https://test.local/my-schedule/events/event-5']);
});

test('notification click ignores cross-origin URLs', async () => {
  const opened = [];
  const {listeners} = workerHarness({windows: [], openWindow: async url => { opened.push(url); }});
  const {waited} = click(listeners, {url: 'https://evil.example/steal'});
  await waited;
  assert.deepEqual(opened, []);
});

test('notification click falls back to the calendar when the notification has no URL', async () => {
  const opened = [];
  const {listeners} = workerHarness({windows: [], openWindow: async url => { opened.push(url); }});
  const {waited} = click(listeners, {});
  await waited;
  assert.deepEqual(opened, ['https://test.local/my-schedule']);
});
