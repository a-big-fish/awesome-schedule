const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_calendar_data.js', 'utf8');

function harness(prepareNote, overrides = {}) {
  const values = new Map();
  class FormDataStub {
    constructor(form) {this.form = form;}
    get(name) {return values.get(name) || null;}
    getAll(name) {return values.get(name) ? [].concat(values.get(name)) : [];}
  }
  const document = {
    readyState: 'complete',
    querySelector(selector) {
      if (selector === 'meta[name="calendar-user"]') return {content: 'user-1'};
      if (selector === 'meta[name="calendar-csrf"]') return {content: 'csrf'};
      return null;
    },
    querySelectorAll: () => [],
    addEventListener: (name, callback, capture) => {document.listeners[capture ? 'capture:'+name : name] = callback;},
    listeners: {},
    createElement: () => ({dataset: {}, style: {}, setAttribute() {}, append() {}, replaceChildren() {}}),
  };
  const context = {
    document, FormData: FormDataStub, Date, URL, AbortController, console,
    location: {pathname: '/my-schedule/events/abc', href: 'https://test.local/my-schedule/events/abc'},
    navigator: {onLine: true},
    fetch: async () => ({ok: false, status: 503, url: 'https://test.local/my-schedule/calendar-data'}),
    window: {awesomeInterviewPrepareEventNote: prepareNote, awesomeInterviewCalendarModel: {
        wallMs: (day, minutes) => Date.parse(
          `${day}T${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}:00+08:00`),
      },
      addEventListener() {}, removeEventListener() {}, dispatchEvent() {},
      awesomeInterviewCalendarOutbox: {
        SyncEngine: class {constructor() {this.wake = () => {}; this.stop = () => {}; this.flush = async () => {};}},
        rebase: state => state, active: () => true,
      }},
    setTimeout: (fn) => {fn(); return 1;}, clearTimeout() {},
  };
  Object.assign(context, overrides);
  vm.runInNewContext(source, context);
  return {api: context.window.awesomeInterviewCalendarData, values, context};
}

function rowHarness({counter = '3'} = {}) {
  const list = {cleared: false, replaceChildren() {this.cleared = true;}};
  const counterNode = {textContent: counter};
  const section = {
    querySelector(selector) {
      if (selector === '.personal-side-heading .muted-text') return counterNode;
      if (selector === '.personal-side-list') return list;
      return null;
    },
  };
  const row = {removed: false, remove() {this.removed = true;}, closest: () => section};
  const form = {action: '', closest: () => row};
  return {form, row, section, list, counterNode};
}

function submit(app, form, payload) {
  app.values.clear();
  for (const [key, value] of Object.entries(payload)) app.values.set(key, value);
  app.api.reflectLocalRow(form);
}

test('a queued completion or defer leaves the sidebar immediately', () => {
  const app = harness();
  const completion = rowHarness();
  completion.form.action = '/my-schedule/events/abc/completion';
  submit(app, completion.form, {completed: 'true'});
  assert.equal(completion.row.removed, true);
  assert.equal(completion.counterNode.textContent, '2');

  const defer = rowHarness({counter: '1'});
  defer.form.action = '/my-schedule/events/abc/overdue';
  submit(app, defer.form, {action: 'defer'});
  assert.equal(defer.row.removed, true);
  assert.equal(defer.counterNode.textContent, '0');
  assert.equal(defer.list.cleared, true);
});

test('restores, edits and grid forms leave the sidebar lists alone', () => {
  const app = harness();
  const restore = rowHarness();
  restore.form.action = '/my-schedule/events/abc/completion';
  submit(app, restore.form, {completed: 'false'});
  assert.equal(restore.row.removed, false);
  assert.equal(restore.counterNode.textContent, '3');

  const edit = rowHarness();
  edit.form.action = '/my-schedule/events/abc/edit';
  submit(app, edit.form, {completed: 'true'});
  assert.equal(edit.row.removed, false);

  const cancel = rowHarness();
  cancel.form.action = '/my-schedule/events/abc/overdue';
  submit(app, cancel.form, {action: 'cancel'});
  assert.equal(cancel.row.removed, true);
});

test('the submitted command uses the picked times, not the cached shell values', () => {
  const app = harness();
  const form = {};
  const payload = {
    title: '去重庆耍', event_type: 'personal', timezone: 'Asia/Shanghai',
    start_at: '2026-11-16T08:00', end_at: '2026-11-16T15:18',
    repeat_enabled: 'false', source: 'manual', raw_text: '',
  };
  app.values.clear();
  for (const [key, value] of Object.entries(payload)) app.values.set(key, value);
  const event = app.api.formValues(form);
  assert.equal(event.start_at, '2026-11-16T00:00:00.000Z');
  assert.equal(event.end_at, '2026-11-16T07:18:00.000Z');
  assert.equal(event.title, '去重庆耍');
  assert.equal(event.repeat_weekdays.length, 0);
});

test('handlesMutation still owns every local-first calendar write', () => {
  const app = harness();
  const form = action => ({method: 'post', action});
  assert.equal(app.api.handlesMutation(form('/my-schedule/events')), true);
  assert.equal(app.api.handlesMutation(form('/my-schedule/events/abc/edit')), true);
  assert.equal(app.api.handlesMutation(form('/my-schedule/events/abc/priority')), true);
  assert.equal(app.api.handlesMutation(form('/my-schedule/events/abc/completion')), true);
  assert.equal(app.api.handlesMutation(form('/my-schedule/events/abc/overdue')), true);
  assert.equal(app.api.handlesMutation(form('/my-schedule/events/abc/close-repeat')), true);
  assert.equal(app.api.handlesMutation({method: 'get', action: '/my-schedule/events/abc/edit'}), false);
  assert.equal(app.api.handlesMutation(form('/my-schedule/ideas')), false);
});


test('create and edit await note preparation before entering the calendar queue', async () => {
  const preparationError = new Error('图片正在上传');
  const prepared = [];
  const app = harness(async form => {
    await Promise.resolve();
    prepared.push(form.action);
    throw preparationError;
  });

  const create = '/my-schedule/events';
  const edit = '/my-schedule/events/abc/edit';
  await assert.rejects(app.api.queueForm({action: create}), error => error === preparationError);
  await assert.rejects(app.api.queueForm({action: edit}), error => error === preparationError);
  await assert.rejects(app.api.queueForm({action: '/my-schedule/events/abc/completion'}),
    {message: '尚未加载日程，联网加载一次后即可本地保存'});
  assert.deepEqual(prepared, [create, edit]);
});

test('cold expiry and foreign logout preserve the disk queue, explicit logout checks it', async () => {
  const calls = [];
  let receive;
  class BroadcastChannel {
    addEventListener(name, fn) {receive=fn;}
    postMessage(message) {calls.push(message);}
  }
  const indexedDB = {open() {
    const request = {};
    queueMicrotask(() => {
      request.result={close(){},transaction(){
        const tx={objectStore:()=>({
          delete(){calls.push('delete');},
          get(owner){
            calls.push(owner);
            const read={result:{user_id:owner,outbox:[{},{}]}};
            queueMicrotask(()=>{read.onsuccess();tx.oncomplete();});
            return read;
          }
        })};
        return tx;
      }};
      request.onsuccess();
    });
    return request;
  }};
  const {context:{document,window}}=harness(null,{indexedDB,BroadcastChannel,setTimeout,clearTimeout,Event});
  document.dispatchEvent=()=>{};
  document.listeners['awesome-interview:session-expired']();
  await receive({data:{type:'logout',user_id:'someone-else'}});
  assert.deepEqual(calls,[]);
  window.confirm=message=>{assert.match(message,/仍有未同步/);calls.push('cancel');return false;};
  await document.listeners['capture:submit']({target:{matches:()=>true},preventDefault(){},stopImmediatePropagation(){}});
  assert.deepEqual(calls,['user-1','cancel']);
});

test('the editor round-trips all reminder options and allows clearing them',()=>{
  const {api,values}=harness();
  const html=fs.readFileSync('app/templates/_personal_event_workspace.html','utf8');
  const options=[...html.matchAll(/name="reminder_offsets_minutes" value="(\d+)"/g)].map(m=>m[1]);
  values.set('title','新标题');
  values.set('start_at','2026-12-14T09:00');
  values.set('end_at','2026-12-14T10:00');
  values.set('reminder_offsets_minutes',options);
  assert.deepEqual(api.formValues({}).reminder_offsets_minutes,[0,10,30,60,180,1440]);
  values.delete('reminder_offsets_minutes');
  assert.equal(api.formValues({}).reminder_offsets_minutes.length,0);
});

test('completion dialog waits for image upload before queuing', async () => {
  const error = Error('正在上传');
  const app = harness(async () => { throw error; });
  await assert.rejects(app.api.queueForm({
    action:'/my-schedule/events/abc/completion', dataset:{completionForm:''}
  }), reason=>reason===error);
});

test('only an unconfirmed new event asks before accepting an overlap', async () => {
  let prompts = 0;
  const policy = source.slice(source.indexOf('  async function acceptOverlap'), source.indexOf('  async function confirmOverlap'));
  const accept = vm.runInNewContext(policy + 'acceptOverlap', {
    confirmOverlap: async () => {prompts++; return true;},
  });
  for (const [action, confirmed, count] of [['edit', false, 0], ['create', true, 0], ['create', false, 1]]) {
    const command = {action};
    assert.equal(await accept(command, ['会议'], confirmed), true);
    assert.equal(command.confirm_overlap, true);
    assert.equal(prompts, count);
  }
});

test('preview uses the submit button action and never queues a new event', async () => {
  const {api, context} = harness();
  const form = {method: 'post', action: '/my-schedule/events', closest: () => null};
  const submitter = {getAttribute: name => name === 'formaction' ? '/my-schedule/parse' : null};
  assert.equal(api.handlesMutation(form), true);
  assert.equal(api.handlesMutation(form, submitter), false);
  await context.document.listeners.submit({target: form, submitter, preventDefault: () => assert.fail('preview intercepted')});
});
