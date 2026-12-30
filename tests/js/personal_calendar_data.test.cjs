const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_calendar_data.js', 'utf8');

function harness(prepareNote, overrides = {}, options = {}) {
  const values = new Map();
  class FormDataStub {
    constructor(form) {this.form = form;}
    get(name) {return values.get(name) || null;}
    getAll(name) {return values.get(name) ? [].concat(values.get(name)) : [];}
    has(name) {return values.has(name);}
  }
  const document = {
    readyState: 'complete',
    querySelector(selector) {
      if (selector === 'meta[name="calendar-user"]') return {content: 'user-1'};
      if (selector === 'meta[name="calendar-csrf"]') return {content: 'csrf'};
      return options.querySelector?.(selector) ?? null;
    },
    querySelectorAll: () => [],
    addEventListener: (name, callback, capture) => {document.listeners[capture ? 'capture:'+name : name] = callback;},
    listeners: {},
    createElement: options.createElement || (() => ({dataset: {}, style: {}, setAttribute() {}, append() {}, replaceChildren() {}, remove() {}})),
    body: {append(node) {document.appended.push(node);}},
    appended: [],
    dispatchEvent() {},
  };
  const context = {
    document, FormData: FormDataStub, Date, URL, AbortController, console, structuredClone,
    crypto: {randomUUID: () => 'uuid-1'},
    history: {state: null, replaceState() {}},
    CustomEvent: class {constructor(type, init) {this.type = type; this.detail = init?.detail;}},
    location: {pathname: '/my-schedule/events/abc', href: 'https://test.local/my-schedule/events/abc'},
    navigator: {onLine: true},
    fetch: async () => ({ok: false, status: 503, url: 'https://test.local/my-schedule/calendar-data'}),
    window: {awesomeInterviewPrepareEventNote: prepareNote, awesomeInterviewCalendarModel: options.model || {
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

test('a queued expired action leaves the overdue list immediately', () => {
  const app = harness();
  const expired = rowHarness({counter: '1'});
  expired.form.action = '/my-schedule/events/abc/overdue';
  submit(app, expired.form, {action: 'expired'});
  assert.equal(expired.row.removed, true);
  assert.equal(expired.counterNode.textContent, '0');
  assert.equal(expired.list.cleared, true);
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

test('overdue forms with an action field still take the local-first path', () => {
  const app = harness();
  // A form control named "action" shadows form.action; the handler must read the attribute.
  const shadowed = {
    method: 'post',
    action: {name: 'action', value: 'expired'},
    getAttribute: name => name === 'action' ? '/my-schedule/events/abc/overdue' : null,
  };
  assert.equal(app.api.handlesMutation(shadowed), true);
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

test('form values include both reminder channel switches with a legacy default', () => {
  const {api, values} = harness();
  const base = {
    title: '渠道任务', event_type: 'personal', timezone: 'Asia/Shanghai',
    start_at: '2026-12-14T09:00', end_at: '2026-12-14T10:00',
    repeat_enabled: 'false', source: 'manual', raw_text: '',
  };
  const fill = extra => {
    values.clear();
    for (const [key, value] of Object.entries({...base, ...extra})) values.set(key, value);
  };
  // Old cached forms omit the switches: keep reminders on.
  fill({});
  let event = api.formValues({});
  assert.equal(event.reminder_phone_enabled, true);
  assert.equal(event.reminder_windows_enabled, true);
  // Hidden false + checkbox true means enabled.
  fill({reminder_phone_enabled: ['false', 'true'], reminder_windows_enabled: ['false', 'true']});
  event = api.formValues({});
  assert.equal(event.reminder_phone_enabled, true);
  assert.equal(event.reminder_windows_enabled, true);
  // Only the hidden false means disabled.
  fill({reminder_phone_enabled: 'false', reminder_windows_enabled: 'false'});
  event = api.formValues({});
  assert.equal(event.reminder_phone_enabled, false);
  assert.equal(event.reminder_windows_enabled, false);
});

test('completion dialog waits for image upload before queuing', async () => {
  const error = Error('正在上传');
  const app = harness(async () => { throw error; });
  await assert.rejects(app.api.queueForm({
    action:'/my-schedule/events/abc/completion', dataset:{completionForm:''}
  }), reason=>reason===error);
});

test('create and edit auto-confirm overlaps without a secondary dialog', async () => {
  const policy = source.slice(source.indexOf('  async function acceptOverlap'), source.indexOf('  function formValues'));
  const accept = vm.runInNewContext(policy + 'acceptOverlap', {});
  for (const [action, confirmed, titles, expected] of [
    ['edit', false, ['会议'], true],
    ['create', true, ['会议'], true],
    ['create', false, ['会议'], true],
    ['create', false, [], false],
  ]) {
    const command = {action};
    assert.equal(await accept(command, titles, confirmed), true);
    assert.equal(command.confirm_overlap, expected);
  }
  assert.doesNotMatch(source, /confirmOverlap|personal-overlap-dialog/);
});

test('overlap notices distinguish create and edit and cap the title list', () => {
  const appended = [];
  const document = {
    querySelector: () => null,
    createElement: () => ({setAttribute() {}, remove() {}}),
    body: {append(node) {appended.push(node);}},
  };
  const run = vm.runInNewContext(
    source.slice(source.indexOf('  function notifyOverlap'), source.indexOf('  // The server-rendered fallback'))
      + 'notifyOverlap',
    {document, setTimeout: fn => fn()},
  );
  run(['课程'], 'create');
  assert.equal(appended.at(-1).textContent, '新建的日程与「课程」有所重叠。');
  run(['课程', '会议'], 'edit');
  assert.equal(appended.at(-1).textContent, '修改后的日程与「课程」、「会议」有所重叠。');
  run(['一', '二', '三', '四'], 'create');
  assert.equal(appended.at(-1).textContent, '新建的日程与「一」、「二」、「三」等安排有所重叠。');
});

test('the server-rendered fallback shows the overlap notice once and cleans the URL', () => {
  const appended = [], replaced = [];
  const document = {
    querySelector: () => null,
    createElement: () => ({setAttribute() {}, remove() {}}),
    body: {append(node) {appended.push(node);}},
  };
  const location = {
    href: 'https://test.local/my-schedule?view=day&date_value=2026-10-02&overlap_action=edit&overlap=%E8%AF%BE%E7%A8%8B',
    search: '?view=day&date_value=2026-10-02&overlap_action=edit&overlap=%E8%AF%BE%E7%A8%8B',
  };
  const history = {state: null, replaceState(state, title, url) {
    replaced.push(url);
    location.href = 'https://test.local' + url;
    location.search = new URL(location.href).search;
  }};
  const run = vm.runInNewContext(
    source.slice(source.indexOf('  function notifyOverlap'), source.indexOf('  async function acceptOverlap'))
      + 'showServerOverlapNotice',
    {document, location, history, URL, setTimeout: fn => fn()},
  );
  run();
  assert.equal(appended.at(-1).textContent, '修改后的日程与「课程」有所重叠。');
  assert.equal(replaced[0], '/my-schedule?view=day&date_value=2026-10-02');
  run();
  assert.equal(appended.length, 1);
});

test('a local-first create with a detected overlap saves directly and shows the notice', async () => {
  const existing = {
    id: 'existing', title: '课程', type: 'personal', timezone: 'Asia/Shanghai',
    start_at: '2026-10-02T09:00:00+08:00', end_at: '2026-10-02T10:00:00+08:00',
    repeat_weekdays: [], reminder_offsets_minutes: [], reference_links: [],
  };
  const created = [];
  const app = harness(null, {
    indexedDB: memoryIndexedDB(), setTimeout, clearTimeout,
  }, {
    model: calendarModel,
    createElement: tag => {
      created.push(tag);
      return {dataset: {}, style: {}, setAttribute() {}, append() {}, replaceChildren() {}, remove() {}};
    },
    querySelector(selector) {
      if (selector === '[data-calendar-initial]') {
        return {textContent: JSON.stringify({user_id: 'user-1', events: [existing]})};
      }
      return null;
    },
  });
  app.context.window.awesomeInterviewCalendarOutbox.eventId = async () => 'generated-id';
  app.values.clear();
  for (const [key, value] of Object.entries({
    title: '新任务', event_type: 'personal', timezone: 'Asia/Shanghai',
    start_at: '2026-10-02T09:30', end_at: '2026-10-02T10:30',
    repeat_enabled: 'false', source: 'manual', raw_text: '',
  })) app.values.set(key, value);
  await app.api.queueForm({action: '/my-schedule/events', dataset: {}});
  const [op] = app.api.snapshot().outbox;
  assert.equal(op.command.confirm_overlap, true);
  assert.equal(op.state, 'pending');
  assert.equal(app.context.document.appended.at(-1).textContent, '新建的日程与「课程」有所重叠。');
  assert.deepEqual(created, ['div']);
});

test('preview uses the submit button action and never queues a new event', async () => {
  const {api, context} = harness();
  const form = {method: 'post', action: '/my-schedule/events', closest: () => null};
  const submitter = {getAttribute: name => name === 'formaction' ? '/my-schedule/parse' : null};
  assert.equal(api.handlesMutation(form), true);
  assert.equal(api.handlesMutation(form, submitter), false);
  await context.document.listeners.submit({target: form, submitter, preventDefault: () => assert.fail('preview intercepted')});
});

const calendarModel = require('../../app/static/js/personal_calendar_model.js');

function priorityControl() {
  const input = {value: '', setAttribute() {}};
  const value = {textContent: ''};
  const control = {
    outerHTML: '<div class="personal-priority-control" data-priority-control></div>',
    querySelector(selector) {
      if (selector === '[name=priority]') return input;
      if (selector === '[data-priority-value]') return value;
      return null;
    },
    cloneNode() { return control; },
  };
  return control;
}

function detailHarness(event, {control} = {}) {
  const template = control ? {content: {querySelector: selector => selector === '[data-priority-control]' ? control : null}} : null;
  return harness(null, {}, {
    model: calendarModel,
    querySelector(selector) {
      if (selector === '[data-calendar-initial]') {
        return {textContent: JSON.stringify({user_id: 'user-1', events: [event]})};
      }
      if (selector === '#local-event-form-template') return template;
      return null;
    },
  });
}

test('the local detail hides the priority slider for deadline events and adds a delete action', async () => {
  const now = Date.now();
  const event = {
    id: 'abc', title: '临期任务', type: 'personal', priority: 5, priority_scale: 20,
    start_at: new Date(now - 3600000).toISOString(),
    end_at: new Date(now + 5 * 3600000).toISOString(),
    timezone: 'Asia/Shanghai', reference_links: [], reminder_offsets_minutes: [],
  };
  const {api} = detailHarness(event);
  const html = await api.eventPage('/my-schedule/events/abc');
  assert.match(html, /日程逼近结束日期，暂不允许调整优先级。/);
  assert.match(html, /优先级 27/);
  assert.doesNotMatch(html, /保存优先级/);
  assert.doesNotMatch(html, /name="priority"/);
  assert.match(html, /class="personal-event-title-row"/);
  assert.match(html, /data-delete-confirm/);
  assert.match(html, /action="\/my-schedule\/events\/abc\/delete"/);
  assert.match(html, /personal-delete-button/);
});

test('the local detail keeps the priority slider for events further out', async () => {
  const now = Date.now();
  const event = {
    id: 'abc', title: '远期任务', type: 'personal', priority: 12, priority_scale: 20,
    start_at: new Date(now - 3600000).toISOString(),
    end_at: new Date(now + 4 * 86400000).toISOString(),
    timezone: 'Asia/Shanghai', reference_links: [], reminder_offsets_minutes: [],
  };
  const {api} = detailHarness(event, {control: priorityControl()});
  const html = await api.eventPage('/my-schedule/events/abc');
  assert.match(html, /保存优先级/);
  assert.match(html, /action="\/my-schedule\/events\/abc\/priority"/);
  assert.doesNotMatch(html, /日程逼近结束日期，暂不允许调整优先级。/);
  assert.match(html, /data-delete-confirm/);
});

test('client navigation rewrites the pager date line and the count line separately', () => {
  assert.match(source, /querySelector\('\[data-calendar-period-date\]'\)/);
  // Day view: <strong> holds the date, the period-date span holds the weekday.
  assert.match(source, /querySelector\('\.calendar-date-navigation strong'\)\.textContent=view==='day'\?day:/);
  assert.match(source, /periodDate\.textContent=view==='day'\?model\.weekdayName\(day\):model\.periodDate\(ctx\)/);
  assert.match(source, /periodMeta\.textContent=model\.periodMeta\(ctx\)/);
});

function memoryIndexedDB() {
  const records = new Map();
  return {open() {
    const request = {};
    queueMicrotask(() => {
      request.result = {close() {}, transaction() {
        const tx = {objectStore: () => ({
          get(key) {
            const read = {};
            queueMicrotask(() => {read.result = records.get(key); read.onsuccess?.(); tx.oncomplete?.();});
            return read;
          },
          put(value) {records.set(value.user_id, value);},
          delete(key) {records.delete(key);},
        })};
        return tx;
      }};
      request.onsuccess?.();
    });
    return request;
  }};
}

test('a repeat delete patch keeps the series and its completed occurrences', async () => {
  const now = Date.now();
  const day = new Date(now).toISOString().slice(0, 10);
  const event = {
    id: 'abc', title: '每日任务', type: 'personal', priority: 10, priority_scale: 20,
    start_at: new Date(now - 3600000).toISOString(), end_at: new Date(now).toISOString(),
    timezone: 'Asia/Shanghai', repeat_weekdays: [0, 1, 2, 3, 4, 5, 6],
    repeat_completions: {[day]: new Date(now).toISOString()},
    reference_links: [], reminder_offsets_minutes: [],
  };
  const {api} = harness(null, {indexedDB: memoryIndexedDB(), setTimeout, clearTimeout}, {
    model: calendarModel,
    querySelector(selector) {
      if (selector === '[data-calendar-initial]') {
        return {textContent: JSON.stringify({user_id: 'user-1', events: [event]})};
      }
      return null;
    },
  });
  const result = {schema_version: 1, user_id: 'user-1', server_time: '2026-11-13T05:00:00+08:00',
    event: null, deleted_id: 'abc'};
  assert.equal(await api.applyMutation(result, false), true);
  const stored = api.snapshot().events.find(item => item.id === 'abc');
  assert.ok(stored.deleted_at);
  assert.ok(stored.repeat_completions[day]);
});
