const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const chart = require('../../app/static/js/personal_stats_chart.js');

test('nearestCurve picks the closest sampled curve inside the hover threshold', () => {
  const curves = [
    {key: 'completed', samples: [{x: 10, y: 10}, {x: 20, y: 10}]},
    {key: 'unfinished', samples: [{x: 10, y: 40}, {x: 20, y: 40}]},
  ];
  const hit = chart.nearestCurve(curves, 14, 11, 24);
  assert.equal(hit.key, 'completed');
  assert.equal(hit.x, 10);
  assert.equal(hit.y, 10);
  assert.ok(Math.abs(hit.distance - Math.hypot(4, 1)) < 1e-9);
  assert.equal(chart.nearestCurve(curves, 14, 80, 24), null);
  assert.equal(chart.nearestCurve([], 0, 0, 24), null);
  assert.equal(chart.nearestCurve(null, 0, 0, 24), null);
});

test('nearestCurve prefers the closer of two nearby curves', () => {
  const curves = [
    {key: 'completed', samples: [{x: 100, y: 100}]},
    {key: 'created', samples: [{x: 100, y: 108}]},
  ];
  assert.equal(chart.nearestCurve(curves, 100, 106, 24).key, 'created');
  assert.equal(chart.nearestCurve(curves, 100, 101, 24).key, 'completed');
});

test('nearestPointIndex maps the pointer x to the nearest data point', () => {
  const points = [{x: 44}, {x: 154}, {x: 264}];
  assert.equal(chart.nearestPointIndex(points, 44), 0);
  assert.equal(chart.nearestPointIndex(points, 160), 1);
  assert.equal(chart.nearestPointIndex(points, 300), 2);
  assert.equal(chart.nearestPointIndex(points, 99), 0);
  assert.equal(chart.nearestPointIndex([], 10), -1);
  assert.equal(chart.nearestPointIndex(null, 10), -1);
});

test('tooltipModel lists every series value for the hovered date and marks the active row', () => {
  const series = [
    {key: 'completed', label: '完成', points: [
      {x: 44, y: 100, value: 2, date: '2026-12-27'},
      {x: 154, y: 80, value: 4, date: '2026-12-28'},
    ]},
    {key: 'unfinished', label: '未完成', points: [
      {x: 44, y: 120, value: 1, date: '2026-12-27'},
      {x: 154, y: 110, value: 3, date: '2026-12-28'},
    ]},
  ];
  const model = chart.tooltipModel(series, 1, 'unfinished');
  assert.equal(model.date, '2026-12-28');
  assert.deepEqual(model.rows, [
    {key: 'completed', label: '完成', value: 4, active: false},
    {key: 'unfinished', label: '未完成', value: 3, active: true},
  ]);
  assert.equal(chart.tooltipModel(series, 5, 'completed'), null);
  assert.equal(chart.tooltipModel([], 0, 'completed'), null);
});

test('clampTooltipPosition follows the pointer and stays inside the chart', () => {
  const base = {width: 150, height: 90, chartWidth: 750, chartHeight: 271};
  assert.deepEqual(chart.clampTooltipPosition({...base, x: 100, y: 100}), {left: 114, top: 114});
  // Near the right edge the tooltip flips to the left of the pointer.
  assert.deepEqual(chart.clampTooltipPosition({...base, x: 700, y: 100}), {left: 536, top: 114});
  // Near the bottom edge it flips above the pointer.
  assert.deepEqual(chart.clampTooltipPosition({...base, x: 100, y: 250}), {left: 114, top: 146});
  // A chart smaller than the tooltip still clamps to the top-left corner.
  assert.deepEqual(chart.clampTooltipPosition({...base, x: 10, y: 10, chartWidth: 100, chartHeight: 60}), {left: 0, top: 0});
});

test('seriesSamples samples the path and falls back to data points for a single-point path', () => {
  const path = {
    getTotalLength: () => 8,
    getPointAtLength: (length) => ({x: length, y: length * 2}),
  };
  const samples = chart.seriesSamples(path, {points: [{x: 1, y: 2}]});
  assert.ok(samples.length >= 2);
  assert.deepEqual(samples[0], {x: 0, y: 0});
  assert.deepEqual(samples[samples.length - 1], {x: 8, y: 16});
  const single = chart.seriesSamples({getTotalLength: () => 0}, {points: [{x: 374, y: 121}]});
  assert.deepEqual(single, [{x: 374, y: 121}]);
  assert.deepEqual(chart.seriesSamples({getTotalLength: () => 0}, {}), []);
});

test('the browser script samples paths and re-initializes after client navigation', () => {
  const source = fs.readFileSync('app/static/js/personal_stats_chart.js', 'utf8');
  assert.match(source, /getPointAtLength/);
  assert.match(source, /getTotalLength/);
  assert.match(source, /pointermove/);
  assert.match(source, /pointerleave/);
  assert.match(source, /personal:navigated/);
  assert.match(source, /is-hovering/);
  assert.match(source, /is-active/);
  assert.match(source, /stats-guide/);
  assert.match(source, /stats-marker/);
  assert.match(source, /stats-tooltip/);
  assert.match(source, /data-stats-chart-data/);
});
