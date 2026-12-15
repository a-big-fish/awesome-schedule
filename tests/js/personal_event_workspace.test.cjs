const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_event_workspace.js', 'utf8');

const tick = () => new Promise(resolve => setTimeout(resolve, 0));

function field(name, value = '') {
  return {
    name, value, hidden: false, disabled: false, checked: false, form: null, tagName: 'INPUT', events: [], _listeners: null,
    matches(selector) {
      if (selector === '[data-event-type]') return this.name === 'event_type';
      if (selector === '[name="start_at"], [name="end_at"]') return this.name === 'start_at' || this.name === 'end_at';
      return false;
    },
    dispatchEvent(event) {
      this.events.push(event.type);
      for (const callback of this._listeners?.[event.type] || []) callback({type: event.type, target: this});
      return true;
    },
  };
}

function harness(response, {workStart = '08:00', workEnd = '18:00'} = {}) {
  const listeners = {};
  const fields = {
    raw_text: field('raw_text', '会议主题：示例\n会议时间：2026/12/16 09:00-10:00'),
    title: field('title', '先填的标题'),
    event_type: Object.assign(field('event_type', 'personal'), {tagName: 'SELECT'}),
    start_at: field('start_at', '2026-12-16T08:00'),
    end_at: field('end_at', '2026-12-16T18:00'),
    timezone: field('timezone', 'Asia/Shanghai'),
    platform: field('platform', ''),
    meeting_url: field('meeting_url', ''),
    position: field('position', ''),
    source: field('source', 'manual'),
    note: field('note', '先填的备注'),
    source_idea_id: field('source_idea_id', 'idea-1'),
    workday_only: field('workday_only'),
  };
  fields.workday_only.checked = true;
  const body = {hidden: false};
  const applied = {hidden: true};
  const error = {hidden: true, textContent: '', tabIndex: 0, focus() {}, scrollIntoView() {}};
  const toggles = [{textContent: '收起', setAttribute() {}}];
  const result = {hidden: true};
  const ideaNote = {removed: false, remove() {this.removed = true;}};
  const panel = {
    querySelector(selector) {
      if (selector === '[data-invite-body]') return body;
      if (selector === '[data-invite-applied]') return applied;
      if (selector === '[data-invite-error]') return error;
      return null;
    },
    querySelectorAll(selector) {
      return selector === '[data-invite-toggle]' ? toggles : [];
    },
  };
  const form = {
    matches: () => true,
    querySelector(selector) {
      const named = /^\[name="([^"]+)"\]$/.exec(selector);
      if (named) return fields[named[1]] || null;
      if (selector === '[data-invitation-form]') return panel;
      if (selector === '[data-invite-result-fields]') return result;
      if (selector === '[data-source-idea-note]') return ideaNote;
      return null;
    },
  };
  const document = {
    querySelector(selector) {
      const meta = /^meta\[name="([^"]+)"\]$/.exec(selector);
      if (meta) return {content: meta[1] === 'workday-start' ? workStart : workEnd};
      return null;
    },
    querySelectorAll: () => [],
    createElement: () => ({className: '', dataset: {}, setAttribute() {}, append() {}}),
    addEventListener(type, callback, capture) {
      (listeners[(capture ? 'capture:' : '') + type] ||= []).push(callback);
    },
  };
  for (const value of Object.values(fields)) {
    value.form = form;
    value._listeners = listeners;
  }
  const fetchCalls = [];
  const context = {
    document,
    window: {},
    location: {href: 'https://test.local/my-schedule/new'},
    URL,
    FormData: class FormData { constructor(value) { this.value = value; } },
    Event: class Event { constructor(type, init) { this.type = type; this.bubbles = !!init?.bubbles; } },
    fetch: async (url, options) => {
      fetchCalls.push({url, options});
      if (response instanceof Error) throw response;
      return response;
    },
    setTimeout: callback => { callback(); return 1; },
    clearTimeout() {},
  };
  vm.runInNewContext(source, context);
  return {fields, body, applied, error, toggles, result, ideaNote, form, listeners, fetchCalls};
}

function change(app, name, value) {
  app.fields[name].value = value;
  app.fields[name].dispatchEvent({type: 'change'});
}

function submit(app, action = '/my-schedule/parse') {
  const event = {
    target: app.form,
    submitter: {textContent: '解析并预览', disabled: false, getAttribute: name => name === 'formaction' ? action : null},
    defaultPrevented: false,
    preventDefault() { this.defaultPrevented = true; },
    stopImmediatePropagation() { this.stopped = true; },
  };
  app.listeners['capture:submit'][0](event);
  return event;
}

function response(ok, status, payload) {
  return {
    ok, status, redirected: false, url: 'https://test.local/my-schedule/parse',
    async json() { return payload; },
  };
}

test('failed invitation parse stays on the page and keeps every entered field', async () => {
  const app = harness(response(false, 422, {detail: '未识别到会议时间，请包含类似：2026/09/03 10:00-10:30'}));
  const event = submit(app);
  await tick();

  assert.equal(event.defaultPrevented, true);
  assert.equal(event.stopped, true);
  assert.equal(app.fetchCalls.length, 1);
  assert.equal(app.fetchCalls[0].url, '/my-schedule/parse');
  assert.equal(app.fetchCalls[0].options.method, 'POST');
  assert.equal(app.fetchCalls[0].options.headers.Accept, 'application/json');
  assert.equal(app.error.hidden, false);
  assert.match(app.error.textContent, /未识别到会议时间/);
  assert.equal(app.body.hidden, false);
  assert.equal(app.applied.hidden, true);
  assert.equal(app.fields.title.value, '先填的标题');
  assert.equal(app.fields.note.value, '先填的备注');
  assert.equal(app.fields.start_at.value, '2026-12-16T08:00');
  assert.equal(app.fields.source.value, 'manual');
  assert.equal(app.fields.source_idea_id.disabled, false);
  assert.equal(app.fields.workday_only.checked, true);
});

test('successful invitation parse fills the existing form without navigation', async () => {
  const app = harness(response(true, 200, {event: {
    title: '解析标题', event_type: 'interview',
    start_at: '2026-12-16T09:00', end_at: '2026-12-16T10:00', timezone: 'Asia/Shanghai',
    platform: '企业微信会议', meeting_url: 'https://work.weixin.qq.com/webapp/tm/example', position: '后端',
  }}));
  const event = submit(app);
  await tick();

  assert.equal(event.defaultPrevented, true);
  assert.equal(app.fields.title.value, '解析标题');
  assert.equal(app.fields.event_type.value, 'interview');
  assert.equal(app.fields.start_at.value, '2026-12-16T09:00');
  assert.equal(app.fields.end_at.value, '2026-12-16T10:00');
  assert.equal(app.fields.platform.value, '企业微信会议');
  assert.equal(app.fields.meeting_url.value, 'https://work.weixin.qq.com/webapp/tm/example');
  assert.equal(app.fields.position.value, '后端');
  assert.equal(app.fields.source.value, 'invitation');
  assert.equal(app.fields.note.value, '先填的备注');
  assert.ok(app.fields.event_type.events.includes('change'));
  assert.ok(app.fields.start_at.events.includes('change'));
  assert.ok(app.fields.end_at.events.includes('change'));
  assert.equal(app.result.hidden, false);
  assert.equal(app.body.hidden, true);
  assert.equal(app.applied.hidden, false);
  assert.equal(app.fields.source_idea_id.disabled, true);
  assert.equal(app.ideaNote.removed, true);
  assert.equal(app.fields.workday_only.checked, true);
});

test('choosing an end after work hours unchecks workday-only display', async () => {
  const app = harness(response(true, 200, {event: {}}));
  change(app, 'start_at', '2026-12-15T17:58');
  change(app, 'end_at', '2026-12-15T20:58');
  assert.equal(app.fields.workday_only.checked, false);
});

test('choosing a start before work hours also unchecks workday-only display', async () => {
  const app = harness(response(true, 200, {event: {}}));
  change(app, 'start_at', '2026-12-15T07:00');
  change(app, 'end_at', '2026-12-15T09:00');
  assert.equal(app.fields.workday_only.checked, false);
});

test('work-hour boundaries keep workday-only checked and a later end clears it', async () => {
  const app = harness(response(true, 200, {event: {}}));
  change(app, 'start_at', '2026-12-15T17:58');
  change(app, 'end_at', '2026-12-15T18:00');
  assert.equal(app.fields.workday_only.checked, true);
  change(app, 'end_at', '2026-12-15T18:01');
  assert.equal(app.fields.workday_only.checked, false);
});

test('workday-only uses account work hours from page metadata', () => {
  const app = harness(response(true, 200, {event: {}}), {workStart: '09:30', workEnd: '17:30'});
  change(app, 'start_at', '2026-12-15T09:00');
  change(app, 'end_at', '2026-12-15T10:00');
  assert.equal(app.fields.workday_only.checked, false);
});

test('cross-midnight ranges outside work hours uncheck workday-only', () => {
  const app = harness(response(true, 200, {event: {}}));
  change(app, 'start_at', '2026-12-15T23:00');
  change(app, 'end_at', '2026-12-16T00:30');
  assert.equal(app.fields.workday_only.checked, false);
});

test('multi-day ranges whose clock times stay inside keep workday-only checked', () => {
  const app = harness(response(true, 200, {event: {}}));
  change(app, 'start_at', '2026-12-15T10:00');
  change(app, 'end_at', '2026-12-16T10:00');
  assert.equal(app.fields.workday_only.checked, true);
});

test('an out-of-hours parsed invitation unchecks workday-only', async () => {
  const app = harness(response(true, 200, {event: {
    title: '晚间面试', event_type: 'interview',
    start_at: '2026-12-15T17:58', end_at: '2026-12-15T20:58', timezone: 'Asia/Shanghai',
    platform: '腾讯会议', meeting_url: 'https://meeting.tencent.com/x', position: '后端',
  }}));
  submit(app);
  await tick();
  assert.equal(app.fields.workday_only.checked, false);
});

test('empty invitation text reports inline without posting', async () => {
  const app = harness(response(true, 200, {event: {}}));
  app.fields.raw_text.value = '   ';
  const event = submit(app);
  await tick();
  assert.equal(event.defaultPrevented, true);
  assert.equal(app.fetchCalls.length, 0);
  assert.equal(app.error.hidden, false);
  assert.equal(app.error.textContent, '请先粘贴邀请文本');
});

test('network failure keeps the entered form and reports inline', async () => {
  const app = harness(new TypeError('Failed to fetch'));
  const event = submit(app);
  await tick();
  assert.equal(event.defaultPrevented, true);
  assert.equal(app.fetchCalls.length, 1);
  assert.equal(app.error.hidden, false);
  assert.equal(app.error.textContent, '网络异常，请稍后重试。');
  assert.equal(app.fields.title.value, '先填的标题');
  assert.equal(app.fields.note.value, '先填的备注');
  assert.equal(app.fields.source.value, 'manual');
});

test('ordinary event save submits are not intercepted by the invitation handler', async () => {
  const app = harness(response(true, 200, {event: {}}));
  const event = submit(app, null);
  await tick();
  assert.equal(event.defaultPrevented, false);
  assert.equal(app.fetchCalls.length, 0);
});
