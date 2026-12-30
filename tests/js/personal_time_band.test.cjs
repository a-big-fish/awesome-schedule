const {test} = require('node:test');
const assert = require('node:assert/strict');
const band = require('../../app/static/js/personal_time_band.js');

const RANGE = {startMin: 8 * 60, endMin: 18 * 60};

test('snapping keeps one-minute precision and stays inside the day', () => {
  assert.equal(band.snapMinutes(8 * 60 + 2), 8 * 60 + 2);
  assert.equal(band.snapMinutes(8 * 60 + 3), 8 * 60 + 3);
  assert.equal(band.snapMinutes(8 * 60 + 21), 8 * 60 + 21);
  assert.equal(band.snapMinutes(-10), 0);
  assert.equal(band.snapMinutes(24 * 60), band.MAX_MINUTE);
});

test('values parse and format as wall-clock minutes', () => {
  assert.deepEqual(band.parseValue('2026-11-18T09:30'), {day: '2026-11-18', minutes: 9 * 60 + 30});
  assert.equal(band.parseValue('2026-11-18T24:00'), null);
  assert.equal(band.formatValue('2026-11-18', 9 * 60 + 30), '2026-11-18T09:30');
  assert.equal(band.parseTime('18:00'), 18 * 60);
  assert.equal(band.parseTime('24:00'), null);
});

test('timeline range covers the workday and events, rounded to hours', () => {
  assert.deepEqual(band.timelineRange([], 8 * 60, 18 * 60), {startMin: 8 * 60, endMin: 18 * 60});
  const events = [{startMin: 6 * 60 + 20, endMin: 7 * 60 + 10}, {startMin: 20 * 60 + 10, endMin: 21 * 60 + 40}];
  assert.deepEqual(band.timelineRange(events, 8 * 60, 18 * 60), {startMin: 6 * 60, endMin: 22 * 60});
  // An empty day still spans at least six hours.
  assert.deepEqual(band.timelineRange([], 8 * 60, 10 * 60), {startMin: 8 * 60, endMin: 14 * 60});
  // A selected band outside the workday keeps the band visible.
  assert.deepEqual(band.timelineRange([], 8 * 60, 18 * 60, {start: 20 * 60, end: 21 * 60}), {startMin: 8 * 60, endMin: 21 * 60});
});

test('pointer offsets map to snapped clock times', () => {
  assert.equal(band.timeFromPointer(0, 480, RANGE), 8 * 60);
  assert.equal(band.timeFromPointer(480, 480, RANGE), 18 * 60);
  const y = (9 * 60 + 30 - RANGE.startMin) / (RANGE.endMin - RANGE.startMin) * 480;
  assert.equal(band.timeFromPointer(y, 480, RANGE), 9 * 60 + 30);
  assert.equal(band.timeFromPointer(-50, 480, RANGE), 8 * 60);
});

test('dragging the top edge changes only the start and keeps a fifteen-minute band', () => {
  const start = 9 * 60, end = 10 * 60;
  const moved = band.dragBand({start, end, edge: 'top', pointer: 9 * 60 + 30, range: RANGE});
  assert.deepEqual(moved, {start: 9 * 60 + 30, end});
  const clamped = band.dragBand({start, end, edge: 'top', pointer: 12 * 60, range: RANGE});
  assert.deepEqual(clamped, {start: end - 15, end});
  const floor = band.dragBand({start, end, edge: 'top', pointer: 0, range: RANGE});
  assert.deepEqual(floor, {start: RANGE.startMin, end});
});

test('dragging the bottom edge changes only the end and clamps to the range', () => {
  const start = 9 * 60, end = 10 * 60;
  const moved = band.dragBand({start, end, edge: 'bottom', pointer: 11 * 60 + 10, range: RANGE});
  assert.deepEqual(moved, {start, end: 11 * 60 + 10});
  const clamped = band.dragBand({start, end, edge: 'bottom', pointer: 7 * 60, range: RANGE});
  assert.deepEqual(clamped, {start, end: start + 15});
  const ceiling = band.dragBand({start, end, edge: 'bottom', pointer: 23 * 60, range: RANGE});
  assert.deepEqual(ceiling, {start, end: RANGE.endMin});
});

test('moving the whole band keeps its duration and snaps the start to one minute', () => {
  const start = 9 * 60, end = 10 * 60;
  assert.deepEqual(band.moveBand({start, end, delta: 60, range: RANGE}), {start: 10 * 60, end: 11 * 60});
  assert.deepEqual(band.moveBand({start, end, delta: 61, range: RANGE}), {start: 10 * 60 + 1, end: 11 * 60 + 1});
  assert.deepEqual(band.moveBand({start, end, delta: -30, range: RANGE}), {start: 8 * 60 + 30, end: 9 * 60 + 30});
  assert.deepEqual(band.moveBand({start, end, delta: 3, range: RANGE}), {start: 9 * 60 + 3, end: 10 * 60 + 3});
  assert.deepEqual(band.moveBand({start, end, delta: -3, range: RANGE}), {start: 8 * 60 + 57, end: 9 * 60 + 57});
  assert.deepEqual(band.moveBand({start, end, delta: Number.NaN, range: RANGE}), {start, end});
});

test('moving the band stops at the range edges without changing its length', () => {
  const start = 9 * 60, end = 10 * 60;
  assert.deepEqual(band.moveBand({start, end, delta: -1000, range: RANGE}), {start: RANGE.startMin, end: RANGE.startMin + 60});
  assert.deepEqual(band.moveBand({start, end, delta: 1000, range: RANGE}), {start: RANGE.endMin - 60, end: RANGE.endMin});
  // A band taller than the timeline keeps its duration and starts at the range start.
  const tall = band.moveBand({start: 0, end: 24 * 60, delta: 0, range: RANGE});
  assert.equal(tall.start, RANGE.startMin);
  assert.equal(tall.end - tall.start, 24 * 60);
  // A band outside the timeline is pulled back into it, and an invalid band is left alone.
  assert.deepEqual(band.moveBand({start: 20 * 60, end: 21 * 60, delta: 30, range: RANGE}), {start: RANGE.endMin - 60, end: RANGE.endMin});
  assert.deepEqual(band.moveBand({start: 10 * 60, end: 9 * 60, delta: 30, range: RANGE}), {start: 10 * 60, end: 9 * 60});
});

test('an invalid band is left alone by the drag math', () => {
  assert.deepEqual(band.dragBand({start: 10 * 60, end: 9 * 60, edge: 'top', pointer: 9 * 60, range: RANGE}), {start: 10 * 60, end: 9 * 60});
  assert.deepEqual(band.dragBand({start: 20 * 60, end: 21 * 60, edge: 'top', pointer: 9 * 60, range: RANGE}), {start: 20 * 60, end: 21 * 60});
});

test('a background pick creates a one-hour window around the pointer', () => {
  assert.deepEqual(band.pickWindow(10 * 60, 'top', RANGE), {start: 10 * 60, end: 11 * 60});
  assert.deepEqual(band.pickWindow(10 * 60, 'bottom', RANGE), {start: 9 * 60, end: 10 * 60});
  assert.deepEqual(band.pickWindow(17 * 60 + 30, 'top', RANGE), {start: 17 * 60, end: 18 * 60});
  assert.deepEqual(band.pickWindow(8 * 60 + 10, 'bottom', RANGE), {start: 8 * 60, end: 9 * 60});
});

test('clamping keeps a band inside the timeline and at least fifteen minutes long', () => {
  assert.deepEqual(band.clampBand({start: 7 * 60, end: 8 * 60}, RANGE), {start: 8 * 60, end: 8 * 60 + 15});
  assert.deepEqual(band.clampBand({start: 9 * 60, end: 9 * 60}, RANGE), {start: 9 * 60, end: 9 * 60 + 15});
  assert.deepEqual(band.clampBand({start: 17 * 60 + 50, end: 18 * 60}, RANGE), {start: 17 * 60 + 45, end: 18 * 60});
  assert.deepEqual(band.clampBand({start: 18 * 60, end: 19 * 60}, RANGE), {start: 17 * 60 + 45, end: 18 * 60});
});

test('the initial band follows current values and falls back to one hour', () => {
  assert.deepEqual(band.initialBand({startValue: '2026-11-18T09:00', endValue: '2026-11-18T10:30'}), {start: 9 * 60, end: 10 * 60 + 30});
  assert.deepEqual(band.initialBand({startValue: '2026-11-18T09:00', endValue: ''}), {start: 9 * 60, end: 10 * 60});
  assert.deepEqual(band.initialBand({startValue: '', endValue: '2026-11-18T10:00'}), {start: 9 * 60, end: 10 * 60});
  assert.deepEqual(band.initialBand({startValue: '', endValue: '', openedEdge: 'top', workStart: 8 * 60, workEnd: 18 * 60}), {start: 8 * 60, end: 9 * 60});
  assert.deepEqual(band.initialBand({startValue: '', endValue: '', openedEdge: 'bottom', workStart: 8 * 60, workEnd: 18 * 60}), {start: 17 * 60, end: 18 * 60});
  // An end time earlier than the start is not a valid band; derive one hour from the start.
  assert.deepEqual(band.initialBand({startValue: '2026-11-18T10:00', endValue: '2026-11-18T09:00'}), {start: 10 * 60, end: 11 * 60});
});

test('day events project into minutes and expand repeat occurrences', () => {
  const events = [
    {id: 'a', title: '上午面试', type: 'interview', start_at: '2026-11-18T09:00:00+08:00', end_at: '2026-11-18T10:30:00+08:00'},
    {id: 'b', title: '跨天', type: 'personal', start_at: '2026-11-17T22:00:00+08:00', end_at: '2026-11-18T01:00:00+08:00'},
    {id: 'c', title: '已删除', start_at: '2026-11-18T12:00:00+08:00', end_at: '2026-11-18T13:00:00+08:00', deleted_at: '2026-11-18T08:00:00+08:00'},
    {id: 'd', title: '重复', type: 'personal', start_at: '2026-11-16T07:00:00+08:00', end_at: '2026-11-16T07:30:00+08:00', repeat_weekdays: [0, 2]},
    {id: 'e', title: '仅工作日', type: 'meeting', start_at: '2026-11-18T17:00:00+08:00', end_at: '2026-11-18T19:00:00+08:00', workday_only: true},
    {id: 'f', title: '已取消', type: 'meeting', start_at: '2026-11-18T14:00:00+08:00', end_at: '2026-11-18T15:00:00+08:00', cancelled_at: '2026-11-18T08:00:00+08:00'},
  ];
  const blocks = band.projectDay(events, '2026-11-18', {zone: 'Asia/Shanghai', workStart: 8 * 60, workEnd: 18 * 60});
  const byId = Object.fromEntries(blocks.map(block => [block.id, block]));
  assert.deepEqual(Object.keys(byId).sort(), ['a', 'b', 'd~2026-11-18', 'e', 'f']);
  assert.equal(byId.a.startMin, 9 * 60);
  assert.equal(byId.a.endMin, 10 * 60 + 30);
  assert.equal(byId.b.startMin, 0);
  assert.equal(byId.b.endMin, 60);
  assert.equal(byId['d~2026-11-18'].startMin, 7 * 60);
  assert.equal(byId.e.endMin, 18 * 60);
  assert.equal(byId.f.cancelled, true);
  // Wednesday is not a Monday/Friday occurrence of the repeat series.
  assert.deepEqual(band.projectDay(events, '2026-11-19', {zone: 'Asia/Shanghai'}).map(block => block.id), []);
});

test('overlapping events get separate lanes and conflicts are counted', () => {
  const blocks = [
    {id: 'a', startMin: 9 * 60, endMin: 10 * 60},
    {id: 'b', startMin: 9 * 60 + 30, endMin: 10 * 60 + 30},
    {id: 'c', startMin: 11 * 60, endMin: 12 * 60},
  ];
  const placed = band.assignLanes(blocks);
  assert.equal(placed.laneCount, 2);
  const byId = Object.fromEntries(placed.blocks.map(block => [block.id, block.lane]));
  assert.equal(byId.a, 0);
  assert.equal(byId.b, 1);
  assert.equal(byId.c, 0);
  assert.equal(band.conflictCount(blocks, 9 * 60 + 45, 10 * 60 + 15), 2);
  assert.equal(band.conflictCount(blocks, 12 * 60, 13 * 60), 0);
  assert.equal(band.conflictCount([{id: 'x', startMin: 0, endMin: 1440, cancelled: true}], 60, 120), 0);
});

test('display helpers format labels and durations', () => {
  assert.equal(band.dayLabel('2026-11-18'), '2026年11月18日 星期三');
  assert.equal(band.formatDuration(15), '15 分钟');
  assert.equal(band.formatDuration(60), '1 小时');
  assert.equal(band.formatDuration(90), '1 小时 30 分钟');
});
