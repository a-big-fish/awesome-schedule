const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {between, makeSlots, nearestSlot} = require('../../app/static/js/personal_calendar_priority_drag.js');

test('overlapping day cards favor priority, keep ties stable and reuse space for non-overlapping cards', () => {
  const source = fs.readFileSync('app/static/js/personal_calendar_filter.js', 'utf8');
  const code = source.slice(source.indexOf('  const dayStart'), source.indexOf('  function packOverlaps'));
  const card = (id, start, duration, priority) => ({
    id, dataset: {priority},
    style: {getPropertyValue: key => key === '--start-min' ? start : duration}
  });
  const cards = [card('normal', 480, 120, '13'), card('high1', 510, 60, '14'),
    card('high2', 510, 60, '14'), card('low', 530, 30, '2'), card('later', 600, 30)];
  const positions = vm.runInNewContext(code + '; Object.fromEntries(packDayCards(cards, () => 100).map(x => [x.card.id, x.left]));', {cards});
  assert.deepEqual({...positions}, {high1: 10, high2: 130, normal: 250, later: 10, low: 370});
});

test('drag previews reachable slots, preserving the original value and allowing ties at the bounds', () => {
  const source = {priority: 7, left: 230, order: 'p'};
  const peers = [{priority: 20, order: 'm3'}, {priority: 13, order: 'm4'}];
  const slots = makeSlots(source, peers, priority => priority === 20 ? 10 : priority >= 13 ? 120 : 230);
  assert.deepEqual(slots, [{left: 10, priority: 20, order: 'p'}, {left: 120, priority: 16, order: 'p'}, source]);
  assert.equal(nearestSlot(slots, 175, 230).priority, 7);
  assert.equal(nearestSlot(slots, 119, 230).priority, 16);
  assert.equal(nearestSlot(slots, 20, 230).priority, 20);
});

test('same-score slots carry a persistent key on both sides of a peer', () => {
  const peer = {priority: 20, order: 'm2'};
  for (const [order, left] of [['m1', 10], ['m3', 130]]) {
    const source = {priority: 20, order, left};
    const slots = makeSlots(source, [peer], (priority, key) => priority === 20 && key < peer.order ? 10 : 130);
    const next = slots.find(slot => slot.left !== left);
    assert.equal(next.priority, 20);
    assert.equal(next.order < peer.order, left === 130);
  }
  assert.ok(between('m1', 'm100001') > 'm1');
  assert.ok(between('m1', 'm100001') < 'm100001');
});

test('dragging beyond the last tied slot lowers the priority even at the same rendered position', () => {
  const peers = [{priority: 20, order: 'm1'}, {priority: 20, order: 'm2'}];
  const place = (priority, key) => priority < 20 ? 250 : key < 'm1' ? 10 : key < 'm2' ? 130 : 250;
  for (const [left, order] of [[10, 'h'], [250, 's']]) {
    const slots = makeSlots({priority: 20, order, left, width: 100}, peers, place);
    assert.equal(nearestSlot(slots, 250, left).priority, 20);
    const lower = nearestSlot(slots, 310, left);
    assert.equal(lower.priority, 19);
    assert.equal(lower.left, 250);
  }
  const lowest = makeSlots({priority: 1, order: 's', left: 130}, [{priority: 1, order: 'm'}],
    (_, key) => key < 'm' ? 10 : 130);
  assert.equal(nearestSlot(lowest, 260, 130).priority, 1);
});

test('calendar defaults hidden and binds a freshly restored calendar', () => {
  const handlers = {};
  function calendar() {
    const state = new Set();
    const button = {setAttribute() {}, addEventListener(_, fn) {this.click = fn;}};
    return {button, dataset: {}, classList: {toggle(key,on) {on ? state.add(key) : state.delete(key);}, contains: key => state.has(key)},
      querySelector: (selector) => selector === '[data-calendar-toggle]' ? button : null, querySelectorAll: () => []};
  }
  let current = calendar();
  const document = {readyState: 'complete', querySelector: () => current, addEventListener(name, fn) {handlers[name] = fn;}};
  vm.runInNewContext(fs.readFileSync('app/static/js/personal_calendar_filter.js', 'utf8'), {document});
  assert.ok(current.classList.contains('hide-completed'));
  current.button.click(); assert.equal(current.classList.contains('hide-completed'), false);
  current = calendar(); handlers['personal:navigated']();
  assert.equal(current.classList.contains('hide-completed'), false);
  current.button.click(); assert.ok(current.classList.contains('hide-completed'));
});

test('date completion and submission validate order and same day repeating range', () => {
  const listeners = {};
  const start = {value: '2026-11-04T10:00', closest: () => null};
  const end = {value: '2026-11-04T09:00', closest: () => null};
  const repeat = {checked: false};
  let error;
  const form = {querySelector(selector) {
    return selector.includes('start_at') ? start : selector.includes('end_at') ? end : selector === '[data-repeat-enabled]' ? repeat : error;
  }, append(node) {error = node;}};
  const document = {createElement: () => ({dataset: {}, setAttribute() {}}), addEventListener(name,fn) {listeners[name] = fn;}};
  vm.runInNewContext(fs.readFileSync('app/static/js/personal_time_validation.js','utf8'), {document});
  const change = () => listeners.change({target: {name:'end_at', closest: () => form}});
  change(); assert.equal(error.hidden,false); assert.ok(error.textContent.includes('晚于'));
  end.value = '2026-11-05T11:00'; repeat.checked=true;
  change(); assert.ok(error.textContent.includes('同一天'));
  let prevented=false;
  listeners.submit({target:form, preventDefault(){prevented=true;},stopImmediatePropagation(){}});
  assert.ok(prevented);
  end.value='2026-11-04T11:00';change();assert.ok(error.hidden);
});


test('checking skip weekends and submitting each require their own confirmation', () => {
  const listeners = {};
  const start = {value:'2026-11-04T08:00',closest:()=>null};
  const end = {value:'2026-11-07T18:00',closest:()=>null};
  const skip = {name:'skip_weekends',checked:true,disabled:false,closest:()=>form};
  const form = {querySelector(selector) {return selector.includes('start_at') ? start : selector.includes('end_at') ? end : selector==='[data-skip-weekends]' ? skip : null;}};
  let accept=false, confirmations=0;
  const document={addEventListener(name, fn){listeners[name]=fn;}};
  vm.runInNewContext(fs.readFileSync('app/static/js/personal_time_validation.js','utf8'),{document,window:{confirm(){confirmations++;return accept;}}});
  listeners.change({target:skip}); assert.equal(skip.checked,false);
  accept=true;skip.checked=true;listeners.change({target:skip});assert.equal(confirmations,2);
  let blocked=false;
  const submit={target:form,preventDefault(){blocked=true;},stopImmediatePropagation(){}};
  listeners.submit(submit);assert.equal(confirmations,3);assert.equal(blocked,false);
  accept=false;listeners.submit(submit);assert.equal(blocked,true);assert.equal(confirmations,4);
  skip.checked=false;listeners.submit(submit);assert.equal(confirmations,4);
});


test('long day cards keep text visible and clamp it inside the event', () => {
  const source = fs.readFileSync('app/static/js/personal_calendar_filter.js', 'utf8');
  const code = source.slice(source.indexOf('  function completeLineHeight'), source.indexOf('  function init()'));
  let top = -700, offset;
  const frames = [], listeners = {};
  const content = {scrollHeight: 60, querySelectorAll: () => [],
    style: {setProperty(_, value) {offset = value;}, removeProperty() {}}};
  const card = {clientHeight: 1000, querySelector: () => content, classList: {toggle() {}},
    removeAttribute() {}, getClientRects: () => [1], getBoundingClientRect: () => ({top})};
  const wrap = {isConnected: true, addEventListener(name, fn) {listeners[name] = fn;}, getBoundingClientRect: () => ({top: 100}), querySelectorAll: () => [card]};
  const calendar = {querySelector: () => wrap, addEventListener() {}};
  vm.runInNewContext(code + '; keepDayTitlesVisible(calendar);', {
    calendar, getComputedStyle: () => ({paddingTop: '10px', paddingBottom: '10px'}),
    requestAnimationFrame(fn) {frames.push(fn);},
  });
  frames.shift()(); assert.equal(offset, '810px');
  top = -1200; listeners.scroll(); listeners.scroll(); assert.equal(frames.length, 1);
  frames.shift()(); assert.equal(offset, '920px');
  top = 200; listeners.scroll(); frames.shift()(); assert.equal(offset, '0px');
});


test('short day cards cut above any text line that would be partially hidden', () => {
  const source = fs.readFileSync('app/static/js/personal_calendar_filter.js', 'utf8');
  const start = source.indexOf('function completeLineHeight(');
  const end = source.indexOf('function measureDayCard(', start);
  const cutoff = vm.runInNewContext(source.slice(start, end) + '; completeLineHeight');
  const lines = () => [{top: 2.5, bottom: 16}, {top: 21, bottom: 36}, {top: 39.5, bottom: 55}];
  assert.equal(cutoff(50, lines()), 39);
  assert.equal(cutoff(37, lines()), 37);
  assert.equal(cutoff(8, lines()), 2);
  assert.equal(cutoff(-1, lines()), 0);
});

test('auto priority cards stay left and keep their manual priority for drag limits', () => {
  const {packDayCards} = require('../../app/static/js/personal_calendar_filter.js');
  const card = (id, priority, manual, start, auto) => ({
    id, dataset: {priority, manualPriority: manual, priorityOrder: id, autoPriority: auto ? '1' : undefined},
    classList: {contains: () => false},
    style: {getPropertyValue: key => key === '--start-min' ? start : 120}
  });
  const normal = card('normal', 20, 20, 480, false);
  const auto = card('auto', 27, 5, 480, true);
  const placed = packDayCards([normal, auto], () => 100, undefined, undefined, 600);
  const byId = Object.fromEntries(placed.map(item => [item.card.id, item]));
  assert.equal(byId.auto.left, 10);
  assert.equal(byId.auto.auto, true);
  assert.equal(byId.auto.manualPriority, 5);
  assert.equal(byId.normal.left, 130);
  assert.equal(byId.normal.auto, false);
  assert.equal(byId.normal.manualPriority, 20);
});

test('equal effective priority orders by manual priority before the existing order key', () => {
  const {packDayCards} = require('../../app/static/js/personal_calendar_filter.js');
  const card = (id, priority, manual, start) => ({
    id, dataset: {priority, manualPriority: manual, priorityOrder: id},
    classList: {contains: () => false},
    style: {getPropertyValue: key => key === '--start-min' ? start : 120}
  });
  const low = card('low', 27, 5, 480);
  const high = card('high', 27, 12, 480);
  const placed = packDayCards([low, high], () => 100, undefined, undefined, 600);
  const byId = Object.fromEntries(placed.map(item => [item.card.id, item]));
  assert.equal(byId.high.left, 10);
  assert.equal(byId.low.left, 130);
});

test('drag slots use manual priority levels and never offer auto priorities', () => {
  const source = {priority: 10, manualPriority: 10, left: 230, order: 'p'};
  const peers = [{priority: 27, manualPriority: 5, order: 'm3'}, {priority: 14, manualPriority: 14, order: 'm4'}];
  const slots = makeSlots(source, peers, (priority, order) => priority > 20 ? 10 : priority >= 14 ? 120 : 230);
  assert.ok(slots.every(slot => slot.priority >= 1 && slot.priority <= 20));
  assert.ok(slots.some(slot => slot.priority === 15));
  assert.ok(!slots.some(slot => slot.priority === 27));
});

function autoHoldHarness() {
  const handlers = {};
  const timers = [];
  const appended = [];
  const document = {
    addEventListener(name, fn) { (handlers[name] ||= []).push(fn); },
    createElement() {
      return {
        className: '', textContent: '', isConnected: false, attributes: {},
        setAttribute(name, value) { this.attributes[name] = value; },
        getAttribute(name) { return this.attributes[name] ?? null; },
        remove() { this.isConnected = false; },
      };
    },
    body: {append(node) { node.isConnected = true; appended.push(node); }},
  };
  vm.runInNewContext(fs.readFileSync('app/static/js/personal_calendar_priority_drag.js', 'utf8'), {
    document, window: {},
    setTimeout(fn, ms) { timers.push({fn, ms, cleared: false}); return timers.length; },
    clearTimeout(id) { if (timers[id - 1]) timers[id - 1].cleared = true; },
  });
  return {handlers, timers, appended};
}

function autoCardStub(overrides = {}) {
  const calendar = {};
  const card = {
    dataset: {autoPriority: '1', priority: '27'},
    matches: () => false,
    contains: node => node === card,
    closest(selector) { return selector === '.personal-calendar' ? calendar : card; },
    ...overrides,
  };
  return card;
}

test('long pressing a deadline card shows a non-blocking status notice', () => {
  const {handlers, timers, appended} = autoHoldHarness();
  const card = autoCardStub();
  handlers.pointerdown[0]({isPrimary: true, button: 0, pointerId: 7, clientX: 100, clientY: 100, target: card});
  assert.equal(timers.length, 1);
  assert.equal(timers[0].ms, 800);
  timers[0].fn();
  assert.equal(appended.length, 1);
  const notice = appended[0];
  assert.equal(notice.className, 'calendar-priority-notice');
  assert.equal(notice.getAttribute('role'), 'status');
  assert.equal(notice.getAttribute('aria-live'), 'polite');
  assert.equal(notice.textContent, '日程逼近结束日期，暂不允许调整优先级。');
  assert.equal(notice.isConnected, true);
  assert.equal(timers.length, 2);
  assert.equal(timers[1].ms, 3600);
  timers[1].fn();
  assert.equal(notice.isConnected, false);
});

test('a long press suppresses the follow-up click while a normal click still opens the card', () => {
  const {handlers, timers} = autoHoldHarness();
  const card = autoCardStub();
  let prevented = false, stopped = false;
  handlers.click[0]({detail: 1, target: card, preventDefault() {prevented = true;}, stopPropagation() {stopped = true;}});
  assert.equal(prevented, false);
  assert.equal(stopped, false);
  handlers.pointerdown[0]({isPrimary: true, button: 0, pointerId: 7, clientX: 100, clientY: 100, target: card});
  timers[0].fn();
  handlers.click[0]({detail: 1, target: card, preventDefault() {prevented = true;}, stopPropagation() {stopped = true;}});
  assert.equal(prevented, true);
  assert.equal(stopped, true);
});

test('moving, releasing, cancelling or leaving a deadline card cancels the hold timer', () => {
  const cancels = [
    (handlers, card) => handlers.pointermove[0]({pointerId: 7, clientX: 120, clientY: 100, target: card}),
    handlers => handlers.pointerup[0]({pointerId: 7}),
    handlers => handlers.pointercancel[0]({pointerId: 7}),
    (handlers, card) => handlers.pointerout[0]({target: card, relatedTarget: null}),
  ];
  for (const cancel of cancels) {
    const {handlers, timers} = autoHoldHarness();
    const card = autoCardStub();
    handlers.pointerdown[0]({isPrimary: true, button: 0, pointerId: 7, clientX: 100, clientY: 100, target: card});
    cancel(handlers, card);
    assert.equal(timers[0].cleared, true);
  }
});

test('manual and finished cards keep their existing behavior and context menus stay suppressed', () => {
  const {handlers, timers} = autoHoldHarness();
  const manual = autoCardStub({dataset: {priority: '12'}});
  const finished = autoCardStub({matches: selector => selector === '.is-completed, .is-cancelled'});
  handlers.pointerdown[0]({isPrimary: true, button: 0, pointerId: 7, clientX: 100, clientY: 100, target: manual});
  handlers.pointerdown[0]({isPrimary: true, button: 0, pointerId: 7, clientX: 100, clientY: 100, target: finished});
  assert.equal(timers.length, 0);
  const auto = autoCardStub();
  let prevented = false;
  handlers.contextmenu[0]({target: auto, preventDefault() {prevented = true;}});
  assert.equal(prevented, true);
});

test('the long press notice text and card detection are exported for the drag module', () => {
  const drag = require('../../app/static/js/personal_calendar_priority_drag.js');
  assert.equal(drag.AUTO_HOLD_MESSAGE, '日程逼近结束日期，暂不允许调整优先级。');
  const calendar = {};
  const card = {dataset: {autoPriority: '1'}, closest: selector => selector === '.personal-calendar' ? calendar : card, matches: () => false};
  assert.equal(drag.autoCard(card), card);
  assert.equal(drag.autoCard(autoCardStub({dataset: {priority: '12'}})), null);
});
