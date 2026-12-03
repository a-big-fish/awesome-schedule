const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_event_quick_dates.js', 'utf8');

class FixedDate extends Date {
  constructor(...args) {
    super(...(args.length ? args : [2026, 10, 30, 15, 0, 0]));
  }
  static now() {
    return new Date(2026, 10, 30, 15, 0, 0).getTime();
  }
}

function load() {
  const document = {addEventListener() {}};
  const window = {};
  vm.runInNewContext(source, {document, window, console, Date: FixedDate,
    Event: class {constructor(type) {this.type = type;}}});
  return window.awesomeInterviewQuickDates;
}

const api = load();
const local = (year, month, day, hour = 12) => new FixedDate(year, month - 1, day, hour, 0, 0, 0);

test('today sets the whole default workday', () => {
  const range = api.quickRange('today', local(2026, 11, 30), '08:00', '18:00');
  assert.equal(range.start, '2026-11-30T08:00');
  assert.equal(range.end, '2026-11-30T18:00');
});

test('three-day and week ranges end on the last included day', () => {
  const three = api.quickRange('three_days', local(2026, 11, 30), '09:00', '17:30');
  assert.equal(three.start, '2026-11-30T09:00');
  assert.equal(three.end, '2026-12-02T17:30');
  const week = api.quickRange('week', local(2026, 11, 30), '08:00', '18:00');
  assert.equal(week.start, '2026-11-30T08:00');
  assert.equal(week.end, '2026-12-06T18:00');
});

test('this-week range ends on the coming Sunday', () => {
  const monday = api.quickRange('this_week', local(2026, 11, 30), '08:00', '18:00');
  assert.equal(monday.start, '2026-11-30T08:00');
  assert.equal(monday.end, '2026-12-06T18:00');
  const wednesday = api.quickRange('this_week', local(2026, 12, 2), '08:00', '18:00');
  assert.equal(wednesday.end, '2026-12-06T18:00');
  const sunday = api.quickRange('this_week', local(2026, 12, 6), '08:00', '18:00');
  assert.equal(sunday.end, '2026-12-06T18:00');
});

test('month range ends on the last day of the current month', () => {
  const december = api.quickRange('month', local(2026, 12, 15), '08:00', '18:00');
  assert.equal(december.start, '2026-12-15T08:00');
  assert.equal(december.end, '2026-12-31T18:00');
  const february = api.quickRange('month', local(2026, 2, 3), '08:00', '18:00');
  assert.equal(february.start, '2026-02-03T08:00');
  assert.equal(february.end, '2026-02-28T18:00');
});

test('a manually chosen start date and time are the base for ranges', () => {
  const range = api.quickRange('three_days', new FixedDate(2026, 11, 10, 15, 30, 0, 0), '09:00', '18:00', true);
  assert.equal(range.start, '2026-12-10T15:30');
  assert.equal(range.end, '2026-12-12T18:00');
  const late = api.quickRange('today', local(2026, 12, 10, 19, 0), '09:00', '18:00', true);
  assert.equal(late.start, '2026-12-10T19:00');
  assert.equal(late.end, '2026-12-10T20:00');
});

test('applying a range keeps the manually set start time', () => {
  const inputs = {
    start_at: {value: '2026-12-10T15:30', dispatchEvent() {}},
    end_at: {value: '', dispatchEvent() {}},
  };
  const form = {querySelector(selector) {const found = selector.match(/"(\w+)"/); return found ? inputs[found[1]] : null;}};
  const group = {dataset: {workdayStart: '08:30', workdayEnd: '18:30'}};
  const button = {dataset: {quickDate: 'today'}, closest: selector => selector === 'form' ? form : group};
  api.apply(button);
  assert.equal(inputs.start_at.value, '2026-12-10T15:30');
  assert.equal(inputs.end_at.value, '2026-12-10T18:30');
});

test('applying a range writes both inputs and notifies the picker', () => {
  const events = [];
  const inputs = {
    start_at: {value: '', dispatchEvent: event => events.push(`start:${event.type}`)},
    end_at: {value: '', dispatchEvent: event => events.push(`end:${event.type}`)},
  };
  const form = {querySelector(selector) {const found = selector.match(/"(\w+)"/); return found ? inputs[found[1]] : null;}};
  const group = {dataset: {workdayStart: '08:30', workdayEnd: '18:30'}};
  const button = {dataset: {quickDate: 'today'}, closest: selector => selector === 'form' ? form : group};
  api.apply(button);
  assert.equal(inputs.start_at.value, '2026-11-30T08:30');
  assert.equal(inputs.end_at.value, '2026-11-30T18:30');
  assert.deepEqual(events, ['start:input', 'start:change', 'end:input', 'end:change']);
});
