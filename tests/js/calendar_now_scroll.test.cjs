const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/app.js', 'utf8');
const code = source.slice(source.indexOf('  let nowScrollGeneration'), source.indexOf('  const dateScope'));

test('calendar paints the top before smooth centering, replays on navigation and same-page focus', () => {
  const frames = [], calls = [], listeners = {};
  const line = {hidden: false, getBoundingClientRect: () => ({top: 1100, height: 2})};
  const wrap = {isConnected: true, scrollTop: 0, clientHeight: 400,
    querySelector: () => line, getBoundingClientRect: () => ({top: 100}),
    scrollTo(options) {calls.push(options); this.scrollTop = options.top;}};
  vm.runInNewContext(code, {
    document: {querySelector: selector => selector === '.time-grid-wrap' ? wrap : null,
      addEventListener: (name, callback) => listeners[name] = callback},
    window: {matchMedia: () => ({matches: false})}, requestAnimationFrame: callback => frames.push(callback),
    updateNowLines() {}, scheduleNowLineUpdate() {}, clearTimeout() {},
  });
  assert.equal(calls[0].top, 0);
  assert.equal(calls.length, 1);
  frames.shift()();
  assert.equal(calls.length, 1);
  frames.shift()();
  assert.equal(calls[1].behavior, 'smooth');
  assert.equal(calls[1].top, 801);
  listeners['personal:focus-now']();
  assert.equal(calls.at(-1).top, 0);
  listeners['personal:navigated']({detail: {resetScroll: false}});
  assert.equal(calls.length, 3); // Background refresh must not restart scrolling.
  listeners['personal:navigated']({detail: {resetScroll: true}});
  assert.equal(calls.length, 4);
});

test('month view centers the selected week and retains manual scroll on refresh', () => {
  const frames = [], calls = [], listeners = {};
  const selected = {getBoundingClientRect: () => ({top: 680, height: 120})};
  const month = {
    isConnected: true, scrollTop: 80, clientHeight: 400, scrollHeight: 1040, clientTop: 1,
    querySelector: selector => selector.endsWith('.is-selected') ? selected : null,
    getBoundingClientRect: () => ({top: 100}),
    scrollTo: options => calls.push(options),
  };
  vm.runInNewContext(code, {
    document: {querySelector: selector => selector === '.personal-period-month' ? month : null,
      addEventListener: (name, callback) => listeners[name] = callback},
    window: {}, requestAnimationFrame: callback => frames.push(callback),
    updateNowLines() {}, scheduleNowLineUpdate() {}, clearTimeout() {},
  });
  frames.shift()();
  assert.equal(calls[0].top, 519);
  assert.equal(calls[0].behavior, 'instant');
  listeners['personal:navigated']({detail: {resetScroll: false}});
  assert.equal(frames.length, 0);
  listeners['personal:navigated']({detail: {resetScroll: true}});
  month.scrollTop = 999;
  frames.shift()();
  assert.equal(calls[1].top, 640);
});

test('a replacement grid receives initial focus, manual scrolling waits for idle and dialogs', () => {
  let now = 0, blocked = false, timer;
  const delays = [];
  const frames = [], listeners = {}, calls = [];
  const grid = () => ({
    clientHeight: 400, scrollTop: 0, getBoundingClientRect: () => ({top: 0}),
    querySelector: () => ({getBoundingClientRect: () => ({top: 900, height: 2})}),
    scrollTo(options) {calls.push([this, options.top]);},
  });
  let current = grid();
  vm.runInNewContext(code, {
    Date: {now: () => now},
    document: {
      querySelector: selector => selector.endsWith('.time-grid-wrap') ? current
        : selector.startsWith('dialog') && blocked ? {} : null,
      addEventListener: (name, callback) => listeners[name] = callback,
    },
    window: {matchMedia: () => ({matches: true})},
    requestAnimationFrame: callback => frames.push(callback),
    setTimeout: (fn, delay) => {timer = fn; delays.push(delay);}, clearTimeout() {},
    updateNowLines() {}, scheduleNowLineUpdate() {},
  });
  const paint = () => {while (frames.length) frames.shift()();};
  current = grid();
  listeners['personal:navigated']({detail: {resetScroll: false}});
  paint();
  assert.deepEqual(calls.at(-1), [current, 701]);
  listeners.wheel();
  // The current-time scroll returns 20s after the last interaction, not a full minute.
  assert.equal(delays.at(-1), 20000);
  now = 19000;
  timer(); paint();
  assert.equal(calls.length, 2);
  blocked = true;
  now = 21000;
  timer(); paint();
  assert.equal(calls.length, 2);
  blocked = false;
  timer(); paint();
  assert.equal(calls.length, 3);
  assert.equal(calls.at(-1)[1], 701);
});
