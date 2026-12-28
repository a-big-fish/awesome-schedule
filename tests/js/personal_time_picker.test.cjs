const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_time_picker.js', 'utf8');

function stubElement(label = '') {
  const node = {
    dataset: {}, style: {}, hidden: false, textContent: label, children: [], listeners: {},
    setAttribute(name, value) {(this.attributes ||= {})[name] = value;},
    removeAttribute() {}, remove() {}, focus() {this.focused = true;}, after() {}, before() {},
    append(...items) {node.children.push(...items);}, replaceChildren(...items) {node.children = items;},
    cloneNode() {return node;}, closest() {return null;}, scrollIntoView() {},
    addEventListener(name, callback) {node.listeners[name] = callback;},
    click() {node.listeners.click?.({});},
    classList: {add() {}, remove() {}, toggle() {}},
    querySelector: () => null, querySelectorAll: () => [],
  };
  return node;
}

function dialogHarness() {
  const parts = {};
  for (const selector of ['[data-time-heading]', '[data-time-progress]', '[data-time-options]',
    '[data-time-back]', '[data-time-now]', '[data-time-close]', '[data-time-cancel]']) {
    parts[selector] = stubElement();
  }
  const dialog = {
    dataset: {}, classList: {add() {}, remove() {}, toggle() {}}, listeners: {},
    querySelector: selector => parts[selector] || parts['[data-time-options]'],
    querySelectorAll: () => [], showModal() {}, close() {dialog.closed = true;},
    addEventListener(name, callback) {dialog.listeners[name] = callback;},
    dispatchEvent(event) {dialog.opened = event; dialog.listeners[event.type]?.(event);},
  };
  return {dialog, parts};
}

function fieldHarness({name, value}) {
  const input = {name, value, dataset: {}, min: '', max: '',
    addEventListener(name, callback) {input.listeners = {...input.listeners, [name]: callback};},
    dispatchEvent(event) {input.lastEvent = event; input.listeners?.[event.type]?.(event);}};
  const trigger = stubElement();
  const span = stubElement(`${name === 'start_at' ? '开始' : '结束'}`);
  const field = {dataset: {}, querySelector: selector => selector === '[data-time-value]' ? input
    : selector === '[data-time-trigger]' ? trigger : span, closest: () => null};
  input.closest = () => field;
  trigger.closest = () => field;
  return {field, input, trigger, span};
}

function boot({fields, dialog, documentOverrides = {}}) {
  const listeners = {};
  const document = {
    querySelector: selector => selector === '[data-time-dialog]' ? dialog : null,
    querySelectorAll: selector => selector === '.personal-time-field' ? fields : [],
    addEventListener(name, callback) {listeners[name] = callback;},
    createElement: () => stubElement(),
    documentElement: {},
    ...documentOverrides,
  };
  vm.runInNewContext(source, {document, Event: class {constructor(type) {this.type = type;}},
    CustomEvent: class {
    constructor(type, init) {this.type = type; this.detail = init?.detail;}
  }, requestAnimationFrame: callback => callback()});
  return listeners;
}

function openCalendar(field, dialog, listeners) {
  const init = listeners['personal:navigated'];
  (Array.isArray(init) ? init[0] : init)();
  dialog.dispatchEvent(new CustomEvent('time:open', {detail: field}));
}

function calendarCells(options) {
  const calendar = options.children.find(node => node.className === 'personal-calendar-picker');
  const grid = calendar.children.find(node => node.className === 'personal-calendar-day-grid');
  return grid.children.filter(node => (node.className || '').startsWith('personal-calendar-day'));
}

test('the date grid fills leading and trailing cells with adjacent-month days', () => {
  const {dialog, parts} = dialogHarness();
  const {field} = fieldHarness({name: 'start_at', value: '2026-12-01T09:00'});
  const listeners = boot({fields: [field], dialog});
  openCalendar(field, dialog, listeners);
  const cells = calendarCells(parts['[data-time-options]']);
  const labels = cells.map(node => node.attributes['aria-label']);
  assert.equal(cells.length, 35); // 2026-12-01 is a Tuesday: 1 leading + 31 + 3 trailing
  assert.ok(labels.includes('2026年11月30日'));
  assert.ok(labels.includes('2027年1月1日'));
  assert.ok(labels.includes('2027年1月2日'));
  assert.ok(labels.includes('2027年1月3日'));
  assert.equal(cells.filter(node => node.className.includes('is-outside')).length, 4);
});

test('choosing a next-month day selects it and moves the view to that month', () => {
  const {dialog, parts} = dialogHarness();
  const {field, input} = fieldHarness({name: 'start_at', value: '2026-12-01T09:00'});
  field.__timeMode = 'date';
  field.closest = () => null;
  const listeners = boot({fields: [field], dialog});
  openCalendar(field, dialog, listeners);
  const cells = calendarCells(parts['[data-time-options]']);
  const january = cells.find(node => node.attributes['aria-label'] === '2027年1月1日');
  january.click();
  assert.ok(input.value.startsWith('2027-01-01T'));
  assert.equal(dialog.closed, true);
});

test('reinitialization binds one delegated click and resolves the replacement dialog', () => {
  const handlers = {};
  let current = dialogHarness().dialog;
  const {field, trigger} = fieldHarness({name: 'start_at', value: '2026-11-20T09:00'});
  boot({fields: [field], dialog: current, documentOverrides: {
    querySelector: selector => selector === '[data-time-dialog]' ? current : null,
    addEventListener(name, callback) {(handlers[name] ||= []).push(callback);},
  }});
  for (let index = 0; index < 5; index++) {
    handlers['personal:navigated'][0]();
    handlers['personal:event-dialog-rendered'][0]();
  }
  const previous = current;
  current = dialogHarness().dialog;
  handlers['personal:navigated'][0]();
  let opens = 0;
  const dispatch = current.dispatchEvent;
  current.dispatchEvent = event => {opens++; dispatch(event);};
  handlers.click.forEach(callback => callback({target: {closest: () => trigger}}));
  assert.equal(handlers.click.length, 1);
  assert.equal(opens, 1);
  assert.equal(current.opened.detail, field);
  assert.equal(previous.opened, undefined);
});

test('cached add schedule page initializes its type switch once after navigation', () => {
  const listeners = {};
  const input = {disabled: false};
  const position = {hidden: false, querySelector: () => input};
  const invitation = {hidden: false};
  const eventType = {dataset: {}, value: 'personal', changes: [],
    addEventListener(name, callback) {this.changes.push(callback);}};
  const nodes = {'[data-position-field]': position, '[data-invitation-form]': invitation};
  eventType.form = {querySelector: selector => nodes[selector] || null};
  const document = {
    querySelector: () => null,
    querySelectorAll: selector => selector === '[data-event-type]' ? [eventType] : [],
    addEventListener(name, callback) {listeners[name] = callback;},
    createElement: () => stubElement(),
  };
  vm.runInNewContext(source, {document, CustomEvent: class {constructor(type, init) {this.type = type; this.detail = init?.detail;}}});
  listeners['personal:navigated']();
  assert.equal(position.hidden, true);
  assert.equal(input.disabled, true);
  assert.equal(invitation.hidden, true);
  eventType.value = 'meeting';
  eventType.changes[0]();
  assert.equal(invitation.hidden, false);
  assert.equal(position.hidden, true);
  eventType.value = 'interview';
  eventType.changes[0]();
  assert.equal(position.hidden, false);
  assert.equal(input.disabled, false);
  listeners['personal:navigated']();
  assert.equal(eventType.changes.length, 1);
});

test('a picker injected after load gets its label and opens through delegated clicks', () => {
  const {dialog} = dialogHarness();
  const {field, input, trigger} = fieldHarness({name: 'start_at', value: '2026-11-20T09:00'});
  const listeners = boot({fields: [field], dialog});
  listeners['personal:navigated']();
  assert.equal(trigger.textContent, '2026/11/20 09:00');
  input.value = '2026-11-21T10:30';
  input.listeners.change();
  assert.equal(trigger.textContent, '2026/11/21 10:30');
  listeners.click({target: {closest: () => trigger}});
  assert.equal(dialog.opened.type, 'time:open');
  assert.equal(dialog.opened.detail, field);
  listeners['personal:navigated']();
  assert.equal(trigger.textContent, '2026/11/21 10:30');
});

test('a date-only start commit pulls the end onto the same day instead of throwing', () => {
  const {dialog, parts} = dialogHarness();
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T19:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-15T21:00'});
  const form = {querySelector: () => ({closest: () => end.field})};
  start.field.closest = selector => selector === 'form' ? form : null;
  start.field.__timeMode = 'date';
  const listeners = boot({fields: [start.field, end.field], dialog});
  listeners['personal:navigated']();
  // Open the picker for the start field and confirm the pre-selected date.
  dialog.listeners['time:open']({detail: start.field});
  const confirmDate = parts['[data-time-options]'].children.find(node => node.textContent === '确认日期');
  assert.ok(confirmDate, 'the date-only flow must offer a date confirmation');
  confirmDate.click();
  assert.equal(start.input.value, '2026-11-18T08:00');
  assert.equal(end.input.value, '2026-11-18T09:00');
  assert.equal(end.trigger.textContent, '2026/11/18 09:00');
  assert.equal(dialog.closed, true);
});

test('weekend start disables and clears skip checkbox, weekday return defaults checked', () => {
  const listeners = {};
  const startField = {value: '2026-11-06T08:00', addEventListener(name, fn) {listeners.change = fn;}};
  const hint = {textContent: ''};
  const checkbox = {dataset: {}, checked: true, disabled: false,
    closest() {return {querySelector: selector => selector.includes('start_at') ? startField : hint};}};
  const document = {querySelector: () => null, addEventListener(name, fn) {listeners[name] = fn;},
    createElement: () => stubElement(),
    querySelectorAll: selector => selector === '[data-skip-weekends]' ? [checkbox] : []};
  vm.runInNewContext(source, {document, CustomEvent: class {constructor(type, init) {this.type = type; this.detail = init?.detail;}}});
  listeners['personal:navigated']();
  assert.equal(checkbox.disabled, false);
  assert.equal(checkbox.checked, true);
  startField.value = '2026-11-07T08:00'; listeners.change();
  assert.equal(checkbox.disabled, true);
  assert.equal(checkbox.checked, false);
  assert.ok(hint.textContent);
  startField.value = '2026-11-09T08:00'; listeners.change();
  assert.equal(checkbox.disabled, false);
  assert.equal(checkbox.checked, true);
});

function repeatForm({repeat = true, start, end}) {
  const checkbox = {checked: repeat};
  const fields = [];
  const form = {
    querySelector(selector) {
      if (selector === '[data-repeat-enabled]') return checkbox;
      if (selector.includes('start_at')) return start.input;
      if (selector.includes('end_at')) return end.input;
      return null;
    },
    querySelectorAll(selector) {return selector === '.personal-time-field' ? fields : [];},
  };
  return {form, checkbox, fields};
}

test('repeat tasks open the picker at the time step and keep the series date', () => {
  const {dialog, parts} = dialogHarness();
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T09:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-20T10:00'});
  const {form, fields} = repeatForm({start, end});
  fields.push(start.field, end.field);
  start.field.closest = selector => selector === 'form' ? form : null;
  end.field.closest = selector => selector === 'form' ? form : null;
  const listeners = boot({fields: [start.field, end.field], dialog});
  listeners['personal:navigated']();
  dialog.dispatchEvent(new CustomEvent('time:open', {detail: start.field}));
  const options = parts['[data-time-options]'];
  assert.ok(options.children.some(node => node.className === 'personal-clock-columns'));
  assert.ok(!options.children.some(node => node.className === 'personal-calendar-picker'));
  assert.match(parts['[data-time-heading]'].textContent, /选择时间/);
  assert.doesNotMatch(parts['[data-time-heading]'].textContent, /选择日期/);
  assert.equal(parts['[data-time-back]'].hidden, true);
  const columns = options.children.find(node => node.className === 'personal-clock-columns');
  const hourGrid = columns.children[0].children.find(node => node.className === 'personal-time-grid');
  const minuteGrid = columns.children[1].children.find(node => node.className === 'personal-time-grid');
  hourGrid.children.find(node => node.textContent === '10').click();
  minuteGrid.children.find(node => node.textContent === '30').click();
  options.children.find(node => node.textContent === '确认时间').click();
  assert.equal(start.input.value, '2026-11-18T10:30');
  assert.equal(end.input.value, '2026-11-18T11:30');
  assert.equal(dialog.closed, true);
});

test('toggling repeat fixes the end date to the start day and switches the picker mode', () => {
  const {dialog} = dialogHarness();
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T09:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-20T10:00'});
  const {form, checkbox, fields} = repeatForm({repeat: false, start, end});
  fields.push(start.field, end.field);
  start.field.closest = selector => selector === 'form' ? form : null;
  end.field.closest = selector => selector === 'form' ? form : null;
  const listeners = boot({fields: [start.field, end.field], dialog});
  listeners['personal:navigated']();
  checkbox.checked = true;
  listeners.change({target: {matches: selector => selector === '[data-repeat-enabled]', closest: () => form}});
  assert.equal(end.input.value, '2026-11-18T10:00');
  assert.equal(end.trigger.textContent, '2026/11/18 10:00');
  assert.equal(start.field.__timeMode, 'time');
  assert.equal(end.field.__timeMode, 'time');
});

test('current time in repeat mode only changes the time', () => {
  const {dialog, parts} = dialogHarness();
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T09:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-18T10:00'});
  const {form, fields} = repeatForm({start, end});
  fields.push(start.field, end.field);
  start.field.closest = selector => selector === 'form' ? form : null;
  end.field.closest = selector => selector === 'form' ? form : null;
  const listeners = boot({fields: [start.field, end.field], dialog});
  listeners['personal:navigated']();
  dialog.dispatchEvent(new CustomEvent('time:open', {detail: start.field}));
  parts['[data-time-now]'].click();
  assert.ok(start.input.value.startsWith('2026-11-18T'));
  assert.equal(dialog.closed, true);
});

function pickStartTime({start, end, repeat = false, hour, minute}) {
  const {dialog, parts} = dialogHarness();
  const {form, fields} = repeatForm({repeat, start, end});
  fields.push(start.field, end.field);
  start.field.closest = selector => selector === 'form' ? form : null;
  end.field.closest = selector => selector === 'form' ? form : null;
  const listeners = boot({fields: [start.field, end.field], dialog});
  listeners['personal:navigated']();
  dialog.dispatchEvent(new CustomEvent('time:open', {detail: start.field}));
  const options = parts['[data-time-options]'];
  if (!repeat) {
    const next = options.children.find(node => node.textContent === '下一步：选择时间');
    assert.ok(next, 'the calendar step must offer the time step');
    next.click();
  }
  const columns = options.children.find(node => node.className === 'personal-clock-columns');
  const hourGrid = columns.children[0].children.find(node => node.className === 'personal-time-grid');
  const minuteGrid = columns.children[1].children.find(node => node.className === 'personal-time-grid');
  hourGrid.children.find(node => node.textContent === hour).click();
  minuteGrid.children.find(node => node.textContent === minute).click();
  options.children.find(node => node.textContent === '确认时间').click();
  return {start, end, dialog};
}

test('changing the start time keeps an end that still follows it', () => {
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T08:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-18T18:00'});
  const {dialog} = pickStartTime({start, end, hour: '09', minute: '00'});
  assert.equal(start.input.value, '2026-11-18T09:00');
  assert.equal(end.input.value, '2026-11-18T18:00');
  assert.equal(end.trigger.textContent, '2026/11/18 18:00');
  assert.equal(dialog.closed, true);
});

test('changing the start time repairs an end that no longer follows it', () => {
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T08:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-18T09:30'});
  pickStartTime({start, end, hour: '10', minute: '00'});
  assert.equal(start.input.value, '2026-11-18T10:00');
  assert.equal(end.input.value, '2026-11-18T11:00');
  assert.equal(end.trigger.textContent, '2026/11/18 11:00');
});

test('repeat tasks keep a same-day end that still follows the new start', () => {
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T09:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-18T10:00'});
  pickStartTime({start, end, repeat: true, hour: '09', minute: '30'});
  assert.equal(start.input.value, '2026-11-18T09:30');
  assert.equal(end.input.value, '2026-11-18T10:00');
});

test('repeat tasks repair an end that no longer follows the new start on the series day', () => {
  const start = fieldHarness({name: 'start_at', value: '2026-11-18T09:00'});
  const end = fieldHarness({name: 'end_at', value: '2026-11-18T10:00'});
  pickStartTime({start, end, repeat: true, hour: '10', minute: '00'});
  assert.equal(start.input.value, '2026-11-18T10:00');
  assert.equal(end.input.value, '2026-11-18T11:00');
});
