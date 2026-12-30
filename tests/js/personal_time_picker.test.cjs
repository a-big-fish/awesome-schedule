const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const band = require('../../app/static/js/personal_time_band.js');
const source = fs.readFileSync('app/static/js/personal_time_picker.js', 'utf8');

function matchesSimple(node, selector) {
  const tokens = selector.match(/(\[[^\]]+\]|\.[^.#\[]+|[a-zA-Z][\w-]*)/g) || [];
  if (!tokens.length) return false;
  for (const token of tokens) {
    if (token.startsWith('.')) {
      if (!node.classList.contains(token.slice(1))) return false;
    } else if (token.startsWith('[')) {
      const match = /^\[([\w-]+)(?:="([^"]*)")?\]$/.exec(token);
      if (!match) return false;
      const [, name, value] = match;
      if (name.startsWith('data-')) {
        const key = name.slice(5).replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
        if (value === undefined ? !(key in node.dataset) : String(node.dataset[key]) !== value) return false;
      } else if (name === 'name') {
        if (String(node.name) !== value) return false;
      } else if (name === 'type') {
        if (String(node.type) !== value) return false;
      } else if (value === undefined ? !(name in node.attributes) : String(node.attributes[name]) !== value) {
        return false;
      }
    } else if (String(node.tagName).toLowerCase() !== token.toLowerCase()) {
      return false;
    }
  }
  return true;
}

function matches(node, selector) {
  return selector.split(',').some(part => matchesSimple(node, part.trim()));
}

function queryAll(root, selector) {
  const results = [];
  const visit = node => {
    for (const child of node.children || []) {
      if (!child || child.nodeType !== 1) continue;
      if (matches(child, selector)) results.push(child);
      visit(child);
    }
  };
  visit(root);
  return results;
}

function stubElement(label = '', tag = 'div') {
  const classes = new Set();
  const node = {
    tagName: tag.toUpperCase(), nodeType: 1, dataset: {}, style: {}, hidden: false,
    textContent: label, children: [], listeners: {}, attributes: {}, parentNode: null,
    disabled: false, focused: false, value: '', name: '', min: '', max: '', type: '',
    setAttribute(name, value) {
      this.attributes[name] = String(value);
      if (name === 'class') this.className = value;
    },
    getAttribute(name) { return this.attributes[name] ?? null; },
    removeAttribute(name) {
      delete this.attributes[name];
      if (name === 'class') this.className = '';
    },
    remove() {
      if (!this.parentNode) return;
      this.parentNode.children = this.parentNode.children.filter(child => child !== this);
      this.parentNode = null;
    },
    focus() { this.focused = true; },
    before(...items) {
      if (!this.parentNode) return;
      const index = this.parentNode.children.indexOf(this);
      this.parentNode.children.splice(index, 0, ...items);
      items.forEach(item => { if (item) item.parentNode = this.parentNode; });
    },
    after(...items) {
      if (!this.parentNode) return;
      const index = this.parentNode.children.indexOf(this);
      this.parentNode.children.splice(index + 1, 0, ...items);
      items.forEach(item => { if (item) item.parentNode = this.parentNode; });
    },
    append(...items) {
      for (const item of items) {
        this.children.push(item);
        if (item) item.parentNode = this;
      }
    },
    replaceChildren(...items) {
      this.children = items;
      for (const item of items) if (item) item.parentNode = this;
    },
    cloneNode() { return this; },
    closest(selector) {
      let current = this;
      while (current) {
        if (current.nodeType === 1 && matches(current, selector)) return current;
        current = current.parentNode;
      }
      return null;
    },
    scrollIntoView() {},
    addEventListener(name, callback) { this.listeners[name] = callback; },
    removeEventListener(name) { delete this.listeners[name]; },
    click() {
      const event = {type: 'click', target: this, currentTarget: this, preventDefault() {}, stopPropagation() {}};
      this.listeners.click?.(event);
    },
    dispatchEvent(event) {
      this.listeners[event.type]?.(event);
      return true;
    },
    querySelector(selector) { return queryAll(this, selector)[0] || null; },
    querySelectorAll(selector) { return queryAll(this, selector); },
    getBoundingClientRect() {
      const height = parseFloat(this.style.height) || this.clientHeight || 480;
      return {top: 0, left: 0, width: 400, height, right: 400, bottom: height};
    },
    get clientHeight() { return parseFloat(this.style.height) || 480; },
    setPointerCapture() {},
    releasePointerCapture() {},
    matches(selector) { return matches(this, selector); },
  };
  node.classList = {
    add(...names) { names.forEach(name => classes.add(name)); },
    remove(...names) { names.forEach(name => classes.delete(name)); },
    toggle(name, force) {
      const on = force === undefined ? !classes.has(name) : Boolean(force);
      if (on) classes.add(name); else classes.delete(name);
      return on;
    },
    contains(name) { return classes.has(name); },
  };
  Object.defineProperty(node, 'className', {
    get() { return [...classes].join(' '); },
    set(value) { classes.clear(); String(value).split(/\s+/).filter(Boolean).forEach(name => classes.add(name)); },
  });
  return node;
}

function dialogHarness() {
  const parts = {};
  for (const selector of ['[data-time-heading]', '[data-time-progress]', '[data-time-options]',
    '[data-time-back]', '[data-time-now]', '[data-time-close]', '[data-time-cancel]']) {
    parts[selector] = stubElement();
  }
  const dialog = stubElement('', 'dialog');
  dialog.querySelector = selector => parts[selector] || parts['[data-time-options]'];
  dialog.querySelectorAll = () => [];
  dialog.showModal = () => { dialog.open = true; };
  dialog.close = () => { dialog.closed = true; dialog.open = false; };
  dialog.dispatchEvent = event => { dialog.opened = event; dialog.listeners[event.type]?.(event); };
  return {dialog, parts};
}

function fieldHarness({name, value}) {
  const input = stubElement('', 'input');
  input.name = name;
  input.value = value;
  const trigger = stubElement();
  const span = stubElement(`${name === 'start_at' ? '开始' : '结束'}`);
  const field = stubElement('', 'div');
  field.querySelector = selector => selector === '[data-time-value]' ? input
    : selector === '[data-time-trigger]' ? trigger : span;
  input.closest = () => field;
  trigger.closest = () => field;
  return {field, input, trigger, span};
}

function boot({fields, dialog, documentOverrides = {}, snapshot = null}) {
  const listeners = {};
  const window = {
    awesomeInterviewTimeBand: band,
    awesomeInterviewCalendarData: {snapshot: () => snapshot},
    addEventListener() {},
    removeEventListener() {},
  };
  const document = {
    querySelector: selector => selector === '[data-time-dialog]' ? dialog : null,
    querySelectorAll: selector => selector === '.personal-time-field' ? fields : [],
    addEventListener(name, callback) { listeners[name] = callback; },
    createElement: tag => stubElement('', tag),
    documentElement: {},
    ...documentOverrides,
  };
  vm.runInNewContext(source, {
    document, window,
    Event: class { constructor(type) { this.type = type; } },
    CustomEvent: class {
      constructor(type, init) { this.type = type; this.detail = init?.detail; }
    },
    requestAnimationFrame: callback => callback(),
  });
  return listeners;
}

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
    querySelectorAll(selector) { return selector === '.personal-time-field' ? fields : []; },
  };
  return {form, checkbox, fields};
}

function setup({startValue = '', endValue = '', repeat = false, active = 'start_at', snapshot = null,
  dateOnly = false, startMin = '', endMin = ''}) {
  const {dialog, parts} = dialogHarness();
  const start = fieldHarness({name: 'start_at', value: startValue});
  const end = fieldHarness({name: 'end_at', value: endValue});
  if (startMin) start.input.min = startMin;
  if (endMin) end.input.min = endMin;
  if (dateOnly) {
    start.field.__timeMode = 'date';
    end.field.__timeMode = 'date';
  }
  const {form, checkbox, fields} = repeatForm({repeat, start, end});
  fields.push(start.field, end.field);
  start.field.closest = selector => selector === 'form' ? form : null;
  end.field.closest = selector => selector === 'form' ? form : null;
  const listeners = boot({fields: [start.field, end.field], dialog, snapshot});
  listeners['personal:navigated']();
  const activeField = active === 'start_at' ? start.field : end.field;
  dialog.dispatchEvent(new CustomEvent('time:open', {detail: activeField}));
  return {dialog, parts, start, end, form, checkbox, fields, listeners, activeField};
}

function singleFieldForm({name, input}) {
  const fields = [];
  const form = {
    querySelector(selector) {
      if (selector === '[data-repeat-enabled]') return null;
      if (selector.includes('start_at')) return name === 'start_at' ? input : null;
      if (selector.includes('end_at')) return name === 'end_at' ? input : null;
      return null;
    },
    querySelectorAll(selector) { return selector === '.personal-time-field' ? fields : []; },
  };
  return {form, fields};
}

function setupSingle({name, value}) {
  const {dialog, parts} = dialogHarness();
  const field = fieldHarness({name, value});
  field.span.textContent = name === 'interviewed_at' ? '面试时间' : field.span.textContent;
  const {form, fields} = singleFieldForm({name, input: field.input});
  fields.push(field.field);
  field.field.closest = selector => selector === 'form' ? form : null;
  const listeners = boot({fields: [field.field], dialog});
  listeners['personal:navigated']();
  dialog.dispatchEvent(new CustomEvent('time:open', {detail: field.field}));
  return {dialog, parts, field, form, fields, listeners};
}

function optionsOf(context) {
  return context.parts['[data-time-options]'];
}

function openTimeStep(options) {
  const context = setup(options);
  if (!options.repeat) {
    const next = optionsOf(context).querySelector('.personal-time-next');
    assert.ok(next, 'the calendar step must offer the time step');
    next.click();
  }
  return context;
}

function confirmTime(context) {
  const confirm = optionsOf(context).querySelector('.personal-time-next');
  assert.ok(confirm, 'the time step must offer a confirmation button');
  confirm.click();
}

function bandElement(context) {
  return optionsOf(context).querySelector('[data-time-band]');
}

function trackElement(context) {
  return optionsOf(context).querySelector('[data-time-track]');
}

function handle(context, edge) {
  return optionsOf(context).querySelector(`[data-band-handle="${edge}"]`);
}

function eventBlocks(context) {
  return optionsOf(context).querySelectorAll('.personal-timeline-event');
}

function yFor(context, minutes) {
  const track = trackElement(context);
  const start = Number(track.dataset.rangeStart);
  const end = Number(track.dataset.rangeEnd);
  return (minutes - start) / (end - start) * track.clientHeight;
}

function pointerEvent(type, target, clientY, pointerId = 1) {
  return {
    type, target, clientY, pointerId, button: 0,
    preventDefault() {}, stopPropagation() {},
  };
}

function dragHandle(context, edge, toMinutes) {
  const target = handle(context, edge);
  target.listeners.pointerdown(pointerEvent('pointerdown', target, yFor(context, toMinutes)));
  context.dialog.listeners.pointermove(pointerEvent('pointermove', target, yFor(context, toMinutes)));
  context.dialog.listeners.pointerup(pointerEvent('pointerup', target, yFor(context, toMinutes)));
}

// Grabs the middle of the band body and drags the pointer to a clock time.
function dragBandBody(context, toMinutes) {
  const bandEl = bandElement(context);
  const grab = (Number(bandEl.dataset.start) + Number(bandEl.dataset.end)) / 2;
  bandEl.listeners.pointerdown(pointerEvent('pointerdown', bandEl, yFor(context, grab)));
  context.dialog.listeners.pointermove(pointerEvent('pointermove', bandEl, yFor(context, toMinutes)));
  context.dialog.listeners.pointerup(pointerEvent('pointerup', bandEl, yFor(context, toMinutes)));
}

function keyHandle(context, edge, key, shiftKey = false) {
  const target = handle(context, edge);
  target.listeners.keydown({key, shiftKey, preventDefault() {}});
}

function calendarCells(options) {
  const calendar = options.children.find(node => node.className === 'personal-calendar-picker');
  const grid = calendar.children.find(node => node.className === 'personal-calendar-day-grid');
  return grid.children.filter(node => (node.className || '').startsWith('personal-calendar-day'));
}

test('the date grid fills leading and trailing cells with adjacent-month days', () => {
  const context = setup({startValue: '2026-12-01T09:00'});
  const cells = calendarCells(optionsOf(context));
  const labels = cells.map(node => node.attributes['aria-label']);
  assert.equal(cells.length, 35); // 2026-12-01 is a Tuesday: 1 leading + 31 + 3 trailing
  assert.ok(labels.includes('2026年11月30日'));
  assert.ok(labels.includes('2027年1月1日'));
  assert.ok(labels.includes('2027年1月2日'));
  assert.ok(labels.includes('2027年1月3日'));
  assert.equal(cells.filter(node => node.className.includes('is-outside')).length, 4);
});

test('choosing a next-month day selects it and moves the view to that month', () => {
  const context = setup({startValue: '2026-12-01T09:00', dateOnly: true});
  const cells = calendarCells(optionsOf(context));
  const january = cells.find(node => node.attributes['aria-label'] === '2027年1月1日');
  january.click();
  assert.ok(context.start.input.value.startsWith('2027-01-01T'));
  assert.equal(context.dialog.closed, true);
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
    createElement: tag => stubElement('', tag),
  };
  vm.runInNewContext(source, {
    document,
    window: {awesomeInterviewTimeBand: band, awesomeInterviewCalendarData: {snapshot: () => null}},
    CustomEvent: class {constructor(type, init) {this.type = type; this.detail = init?.detail;}},
    Event: class {constructor(type) {this.type = type;}},
  });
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
  const context = setup({startValue: '2026-11-18T19:00', endValue: '2026-11-15T21:00', dateOnly: true});
  const confirmDate = optionsOf(context).children.find(node => node.textContent === '确认日期');
  assert.ok(confirmDate, 'the date-only flow must offer a date confirmation');
  confirmDate.click();
  assert.equal(context.start.input.value, '2026-11-18T08:00');
  assert.equal(context.end.input.value, '2026-11-18T09:00');
  assert.equal(context.end.trigger.textContent, '2026/11/18 09:00');
  assert.equal(context.dialog.closed, true);
});

test('weekend start disables and clears skip checkbox, weekday return defaults checked', () => {
  const listeners = {};
  const startField = {value: '2026-11-06T08:00', addEventListener(name, fn) {listeners.change = fn;}};
  const hint = {textContent: ''};
  const checkbox = {dataset: {}, checked: true, disabled: false,
    closest() {return {querySelector: selector => selector.includes('start_at') ? startField : hint};}};
  const document = {querySelector: () => null, addEventListener(name, fn) {listeners[name] = fn;},
    createElement: tag => stubElement('', tag),
    querySelectorAll: selector => selector === '[data-skip-weekends]' ? [checkbox] : []};
  vm.runInNewContext(source, {
    document,
    window: {awesomeInterviewTimeBand: band, awesomeInterviewCalendarData: {snapshot: () => null}},
    CustomEvent: class {constructor(type, init) {this.type = type; this.detail = init?.detail;}},
    Event: class {constructor(type) {this.type = type;}},
  });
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

test('the time step renders the selected day events and puts the band above them', () => {
  const snapshot = {events: [
    {id: 'e1', title: '上午面试', type: 'interview', start_at: '2026-11-18T09:00:00+08:00', end_at: '2026-11-18T10:00:00+08:00'},
    {id: 'e2', title: '下午复盘', type: 'personal', start_at: '2026-11-18T14:00:00+08:00', end_at: '2026-11-18T15:00:00+08:00'},
  ]};
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00', snapshot});
  const options = optionsOf(context);
  const blocks = eventBlocks(context);
  assert.equal(blocks.length, 2);
  assert.ok(blocks.some(block => block.querySelector('strong')?.textContent === '上午面试'));
  const track = trackElement(context);
  assert.deepEqual(track.children.map(node => node.className), [
    'personal-timeline-grid', 'personal-timeline-events', 'personal-timeline-band',
  ]);
  const bandEl = bandElement(context);
  assert.deepEqual(bandEl.children.map(node => node.className), [
    'personal-timeline-band-time is-start', 'personal-timeline-band-time is-end',
    'personal-band-handle is-top', 'personal-band-handle is-bottom',
  ]);
  assert.equal(bandEl.dataset.start, String(9 * 60));
  assert.equal(bandEl.dataset.end, String(10 * 60));
  // Clicking an event applies its range to the band.
  blocks.find(block => block.querySelector('strong')?.textContent === '下午复盘').click();
  assert.equal(bandEl.dataset.start, String(14 * 60));
  assert.equal(bandEl.dataset.end, String(15 * 60));
});

test('dragging the band edges updates live and confirm writes both fields', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  const bandEl = bandElement(context);
  const summary = optionsOf(context).querySelector('[data-time-range]');
  assert.equal(summary.textContent, '09:00 – 10:00');
  dragHandle(context, 'top', 9 * 60 + 30);
  assert.equal(bandEl.dataset.start, String(9 * 60 + 30));
  assert.equal(bandEl.dataset.end, String(10 * 60));
  assert.equal(summary.textContent, '09:30 – 10:00');
  assert.equal(context.start.input.value, '2026-11-18T09:00', 'the form is only written on confirm');
  dragHandle(context, 'bottom', 11 * 60);
  assert.equal(bandEl.dataset.start, String(9 * 60 + 30));
  assert.equal(bandEl.dataset.end, String(11 * 60));
  assert.equal(summary.textContent, '09:30 – 11:00');
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T09:30');
  assert.equal(context.end.input.value, '2026-11-18T11:00');
  assert.equal(context.start.trigger.textContent, '2026/11/18 09:30');
  assert.equal(context.end.trigger.textContent, '2026/11/18 11:00');
  assert.equal(context.dialog.closed, true);
});

test('confirming from the end field also writes the start from the band', () => {
  const context = openTimeStep({
    startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00', active: 'end_at',
  });
  assert.equal(bandElement(context).dataset.start, String(9 * 60));
  dragHandle(context, 'bottom', 11 * 60);
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T09:00');
  assert.equal(context.end.input.value, '2026-11-18T11:00');
});

test('the top edge keeps the end fixed and never shrinks the band below fifteen minutes', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  dragHandle(context, 'top', 12 * 60);
  assert.equal(bandElement(context).dataset.start, String(9 * 60 + 45));
  assert.equal(bandElement(context).dataset.end, String(10 * 60));
  dragHandle(context, 'bottom', 7 * 60);
  assert.equal(bandElement(context).dataset.start, String(9 * 60 + 45));
  assert.equal(bandElement(context).dataset.end, String(10 * 60));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T09:45');
  assert.equal(context.end.input.value, '2026-11-18T10:00');
});

test('dragging clamps to the visible timeline range', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  dragHandle(context, 'bottom', 23 * 60);
  assert.equal(bandElement(context).dataset.end, String(18 * 60));
  dragHandle(context, 'top', 0);
  assert.equal(bandElement(context).dataset.start, String(8 * 60));
});

test('the band shows live start and end labels at its top-right and bottom-right', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  const bandEl = bandElement(context);
  const startLabel = bandEl.querySelector('[data-band-start-time]');
  const endLabel = bandEl.querySelector('[data-band-end-time]');
  assert.equal(startLabel.textContent, '09:00');
  assert.equal(endLabel.textContent, '10:00');
  dragHandle(context, 'top', 9 * 60 + 30);
  assert.equal(startLabel.textContent, '09:30');
  assert.equal(endLabel.textContent, '10:00');
  dragHandle(context, 'bottom', 11 * 60);
  assert.equal(endLabel.textContent, '11:00');
  dragBandBody(context, 10 * 60 + 45);
  assert.equal(startLabel.textContent, '10:00');
  assert.equal(endLabel.textContent, '11:30');
});

test('dragging the band body moves the whole band and keeps its duration', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  const bandEl = bandElement(context);
  const summary = optionsOf(context).querySelector('[data-time-range]');
  dragBandBody(context, 10 * 60 + 30);
  assert.equal(bandEl.dataset.start, String(10 * 60));
  assert.equal(bandEl.dataset.end, String(11 * 60));
  assert.equal(summary.textContent, '10:00 – 11:00');
  assert.equal(optionsOf(context).querySelector('[data-time-duration]').textContent, '1 小时');
  // The band stops at the bottom of the timeline instead of shrinking.
  dragBandBody(context, 23 * 60);
  assert.equal(bandEl.dataset.start, String(17 * 60));
  assert.equal(bandEl.dataset.end, String(18 * 60));
  assert.equal(optionsOf(context).querySelector('[data-time-duration]').textContent, '1 小时');
  // ...and at the top of the timeline too.
  dragBandBody(context, 0);
  assert.equal(bandEl.dataset.start, String(8 * 60));
  assert.equal(bandEl.dataset.end, String(9 * 60));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T08:00');
  assert.equal(context.end.input.value, '2026-11-18T09:00');
});

test('pressing the band body without moving leaves the band alone', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  const bandEl = bandElement(context);
  const y = yFor(context, 9 * 60 + 30);
  bandEl.listeners.pointerdown(pointerEvent('pointerdown', bandEl, y));
  context.dialog.listeners.pointerup(pointerEvent('pointerup', bandEl, y));
  assert.equal(bandEl.dataset.start, String(9 * 60));
  assert.equal(bandEl.dataset.end, String(10 * 60));
});

test('the edge handles keep precedence over the band body drag', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  const bandEl = bandElement(context);
  const topHandle = handle(context, 'top');
  // A pointerdown that reaches the band with a handle as its target is not a body drag.
  bandEl.listeners.pointerdown(pointerEvent('pointerdown', topHandle, yFor(context, 9 * 60)));
  context.dialog.listeners.pointermove(pointerEvent('pointermove', topHandle, yFor(context, 12 * 60)));
  context.dialog.listeners.pointerup(pointerEvent('pointerup', topHandle, yFor(context, 12 * 60)));
  assert.equal(bandEl.dataset.start, String(9 * 60));
  assert.equal(bandEl.dataset.end, String(10 * 60));
  // The handle itself still moves only its own edge.
  dragHandle(context, 'top', 9 * 60 + 30);
  assert.equal(bandEl.dataset.start, String(9 * 60 + 30));
  assert.equal(bandEl.dataset.end, String(10 * 60));
});

test('keyboard arrows move an edge by one minute and Shift by five', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  keyHandle(context, 'top', 'ArrowDown');
  assert.equal(bandElement(context).dataset.start, String(9 * 60 + 1));
  keyHandle(context, 'top', 'ArrowDown', true);
  assert.equal(bandElement(context).dataset.start, String(9 * 60 + 6));
  keyHandle(context, 'top', 'ArrowUp');
  assert.equal(bandElement(context).dataset.start, String(9 * 60 + 5));
  keyHandle(context, 'bottom', 'ArrowDown');
  assert.equal(bandElement(context).dataset.end, String(10 * 60 + 1));
  keyHandle(context, 'bottom', 'End');
  assert.equal(bandElement(context).dataset.end, String(18 * 60));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T09:05');
  assert.equal(context.end.input.value, '2026-11-18T18:00');
});

test('background click and drag pick a new one-hour window', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  const track = trackElement(context);
  const start = pointerEvent('pointerdown', track, yFor(context, 14 * 60));
  track.listeners.pointerdown(start);
  assert.equal(bandElement(context).dataset.start, String(14 * 60));
  assert.equal(bandElement(context).dataset.end, String(15 * 60));
  context.dialog.listeners.pointermove(pointerEvent('pointermove', track, yFor(context, 14 * 60 + 30)));
  assert.equal(bandElement(context).dataset.start, String(14 * 60 + 30));
  assert.equal(bandElement(context).dataset.end, String(15 * 60 + 30));
  context.dialog.listeners.pointerup(pointerEvent('pointerup', track, 0));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T14:30');
  assert.equal(context.end.input.value, '2026-11-18T15:30');
});

test('the timeline range expands to include events outside the workday', () => {
  const snapshot = {events: [
    {id: 'late', title: '晚间复盘', type: 'personal', start_at: '2026-11-18T20:00:00+08:00', end_at: '2026-11-18T21:00:00+08:00'},
  ]};
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00', snapshot});
  const track = trackElement(context);
  assert.equal(track.dataset.rangeStart, String(8 * 60));
  assert.equal(track.dataset.rangeEnd, String(21 * 60));
  assert.equal(eventBlocks(context).length, 1);
  assert.equal(eventBlocks(context)[0].querySelector('strong').textContent, '晚间复盘');
});

test('the precise hour/minute mode stays available as a secondary input', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T11:00'});
  const options = optionsOf(context);
  options.querySelector('[data-time-mode-button="clock"]').click();
  const clockColumns = options.querySelector('.personal-clock-columns');
  assert.ok(clockColumns, 'the clock grids remain available');
  const hourGrid = options.querySelector('[data-kind="hour"]');
  const minuteGrid = options.querySelector('[data-kind="minute"]');
  assert.equal(hourGrid.children.length, 24);
  assert.equal(minuteGrid.children.length, 60);
  hourGrid.children.find(node => node.textContent === '10').click();
  minuteGrid.children.find(node => node.textContent === '30').click();
  assert.equal(bandElement(context).dataset.start, String(10 * 60 + 30));
  assert.equal(bandElement(context).dataset.end, String(11 * 60));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T10:30');
  assert.equal(context.end.input.value, '2026-11-18T11:00');
});

test('the precise minute grid accepts non-five-minute values such as 21', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T11:00'});
  const options = optionsOf(context);
  options.querySelector('[data-time-mode-button="clock"]').click();
  const hourGrid = options.querySelector('[data-kind="hour"]');
  const minuteGrid = options.querySelector('[data-kind="minute"]');
  hourGrid.children.find(node => node.textContent === '10').click();
  minuteGrid.children.find(node => node.textContent === '21').click();
  assert.equal(bandElement(context).dataset.start, String(10 * 60 + 21));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T10:21');
});

test('the precise mode can target the end edge', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T11:00'});
  const options = optionsOf(context);
  options.querySelector('[data-time-mode-button="clock"]').click();
  options.querySelector('[data-clock-edge="bottom"]').click();
  const hourGrid = options.querySelector('[data-kind="hour"]');
  const minuteGrid = options.querySelector('[data-kind="minute"]');
  hourGrid.children.find(node => node.textContent === '12').click();
  minuteGrid.children.find(node => node.textContent === '15').click();
  assert.equal(bandElement(context).dataset.start, String(9 * 60));
  assert.equal(bandElement(context).dataset.end, String(12 * 60 + 15));
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T09:00');
  assert.equal(context.end.input.value, '2026-11-18T12:15');
});

test('single datetime fields keep the clock grids as the primary picker', () => {
  const context = setupSingle({name: 'interviewed_at', value: '2026-11-18T14:00'});
  optionsOf(context).querySelector('.personal-time-next').click();
  const options = optionsOf(context);
  assert.equal(options.querySelector('.personal-timeline-card').hidden, true);
  assert.equal(options.querySelector('.personal-clock-card').hidden, false);
  assert.equal(options.querySelector('.personal-time-mode-switch').hidden, true);
  assert.equal(options.querySelector('.personal-clock-target').hidden, true);
  assert.equal(options.querySelector('[data-time-range]').textContent, '14:00');
  options.querySelector('[data-kind="hour"]').children.find(node => node.textContent === '15').click();
  options.querySelector('[data-kind="minute"]').children.find(node => node.textContent === '30').click();
  assert.equal(options.querySelector('[data-time-range]').textContent, '15:30');
  confirmTime(context);
  assert.equal(context.field.input.value, '2026-11-18T15:30');
  assert.equal(context.field.trigger.textContent, '2026/11/18 15:30');
  assert.equal(context.dialog.closed, true);
});

test('a single end field picks the end time and writes only that field', () => {
  const context = setupSingle({name: 'end_at', value: '2026-11-18T18:00'});
  optionsOf(context).querySelector('.personal-time-next').click();
  const options = optionsOf(context);
  assert.equal(options.querySelector('.personal-clock-card').hidden, false);
  assert.equal(options.querySelector('.personal-clock-target').hidden, true);
  assert.equal(options.querySelector('[data-time-range]').textContent, '18:00');
  options.querySelector('[data-kind="hour"]').children.find(node => node.textContent === '19').click();
  options.querySelector('[data-kind="minute"]').children.find(node => node.textContent === '15').click();
  assert.equal(options.querySelector('[data-time-range]').textContent, '19:15');
  confirmTime(context);
  assert.equal(context.field.input.value, '2026-11-18T19:15');
  assert.equal(context.dialog.closed, true);
});

test('minimum and maximum bounds reject a band and keep the dialog open', () => {
  const context = openTimeStep({
    startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00',
    startMin: '2026-11-18T09:30',
  });
  confirmTime(context);
  assert.notEqual(context.dialog.closed, true);
  const error = optionsOf(context).querySelector('[data-time-error]');
  assert.match(error.textContent, /最早 2026-11-18 09:30/);
  assert.equal(context.start.input.value, '2026-11-18T09:00');
});

test('repeat tasks open the timeline at the time step and keep the series date', () => {
  const context = setup({
    startValue: '2026-11-18T09:00', endValue: '2026-11-20T10:00', repeat: true,
  });
  const options = optionsOf(context);
  assert.ok(options.querySelector('.personal-time-step'));
  assert.ok(options.querySelector('.personal-timeline-band'));
  assert.match(context.parts['[data-time-heading]'].textContent, /选择时间/);
  assert.doesNotMatch(context.parts['[data-time-heading]'].textContent, /选择日期/);
  assert.equal(context.parts['[data-time-back]'].hidden, true);
  assert.equal(bandElement(context).dataset.start, String(9 * 60));
  assert.equal(bandElement(context).dataset.end, String(10 * 60));
  dragHandle(context, 'bottom', 11 * 60);
  confirmTime(context);
  assert.equal(context.start.input.value, '2026-11-18T09:00');
  assert.equal(context.end.input.value, '2026-11-18T11:00');
  assert.equal(context.dialog.closed, true);
});

test('toggling repeat fixes the end date to the start day and switches the picker mode', () => {
  const context = setup({startValue: '2026-11-18T09:00', endValue: '2026-11-20T10:00'});
  context.checkbox.checked = true;
  context.listeners.change({target: {matches: selector => selector === '[data-repeat-enabled]', closest: () => context.form}});
  assert.equal(context.end.input.value, '2026-11-18T10:00');
  assert.equal(context.end.trigger.textContent, '2026/11/18 10:00');
  assert.equal(context.start.field.__timeMode, 'time');
  assert.equal(context.end.field.__timeMode, 'time');
});

test('current time in repeat mode only changes the time', () => {
  const context = setup({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00', repeat: true});
  context.parts['[data-time-now]'].click();
  assert.ok(context.start.input.value.startsWith('2026-11-18T'));
  assert.ok(context.end.input.value.startsWith('2026-11-18T'));
  assert.equal(context.dialog.closed, true);
});

test('current time in a normal event moves the date to today and writes both fields', () => {
  const context = setup({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  context.parts['[data-time-now]'].click();
  const today = new Date();
  const day = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
  assert.ok(context.start.input.value.startsWith(`${day}T`));
  assert.ok(context.end.input.value.startsWith(`${day}T`));
  assert.equal(context.dialog.closed, true);
});

test('the time step keeps the date step available through the back button', () => {
  const context = openTimeStep({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00'});
  context.parts['[data-time-back]'].click();
  const options = optionsOf(context);
  assert.ok(options.children.some(node => node.className === 'personal-calendar-picker'));
  assert.equal(context.dialog.classList.contains('is-calendar'), true);
  assert.equal(context.dialog.classList.contains('is-timeline'), false);
});

test('focus moves to the dragged edge handle and back to the trigger after confirm', () => {
  const context = openTimeStep({
    startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:00', active: 'end_at',
  });
  assert.equal(handle(context, 'bottom').focused, true);
  confirmTime(context);
  assert.equal(context.end.trigger.focused, true);
});
