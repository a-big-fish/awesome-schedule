const {test}=require('node:test');
const assert=require('node:assert/strict');
const model=require('../../app/static/js/personal_calendar_model.js');
const event=(extra={})=>({id:'event',type:'personal',title:'任务',start_at:'2026-11-09T08:00:00+08:00',end_at:'2026-11-16T18:00:00+08:00',timezone:'Asia/Shanghai',repeat_weekdays:[],...extra});
const snapshot=events=>({events,workday_start:'09:30',workday_end:'17:30'});
const now=Date.parse('2026-11-13T12:00:00+08:00');

test('overlapping events always get separate columns, even at equal priority', () => {
  const laid = model.assignDayColumns([
    {id: 'a', startMin: 0, endMin: 600, priority: 14, priority_order: 'b'},
    {id: 'b', startMin: 420, endMin: 480, priority: 14, priority_order: 'a'},
    {id: 'c', startMin: 430, endMin: 500, priority: 10, priority_order: 'a'},
  ]);
  const byId = Object.fromEntries(laid.map(item => [item.id, item]));
  assert.deepEqual([byId.a.column, byId.b.column, byId.c.column], [2, 1, 3]);
  assert.deepEqual([byId.a.columns, byId.b.columns, byId.c.columns], [3, 3, 3]);
});

test('non-overlapping events share one full-width column', () => {
  const laid = model.assignDayColumns([
    {id: 'x', startMin: 0, endMin: 60, priority: 5},
    {id: 'y', startMin: 120, endMin: 180, priority: 5},
  ]);
  assert.deepEqual(laid.map(item => [item.column, item.columns]), [[1, 1], [1, 1]]);
});

test('higher priority wins the left lane when times overlap', () => {
  const byId = Object.fromEntries(model.assignDayColumns([
    {id: 'low', startMin: 0, endMin: 60, priority: 3},
    {id: 'high', startMin: 0, endMin: 60, priority: 18},
  ]).map(item => [item.id, item]));
  assert.equal(byId.high.column, 1);
  assert.equal(byId.low.column, 2);
});

test('day markup renders the computed lane for overlapping cards', () => {
  const html = model.dayHTML(model.project(snapshot([
    event({id: 'long', start_at: '2026-11-13T08:00:00+08:00', end_at: '2026-11-13T18:00:00+08:00', priority: 14}),
    event({id: 'short', start_at: '2026-11-13T15:00:00+08:00', end_at: '2026-11-13T16:00:00+08:00', priority: 14}),
  ]), '2026-11-13', 'day', now));
  assert.match(html, /--column:1;--columns:2/);
  assert.match(html, /--column:2;--columns:2/);
});

test('short events render a compact card that cannot spill into the next one', () => {
  const html = model.dayHTML(model.project(snapshot([
    event({id: 'short', start_at: '2026-11-13T14:40:00+08:00', end_at: '2026-11-13T15:00:00+08:00', priority: 19}),
    event({id: 'hour', start_at: '2026-11-13T15:00:00+08:00', end_at: '2026-11-13T16:00:00+08:00', priority: 20}),
  ]), '2026-11-13', 'day', now));
  assert.equal((html.match(/is-short/g) || []).length, 1);
  assert.match(html, /class="event-card type-personal is-short"[^>]*--start-min:880/);
  assert.match(html, /class="event-card type-personal is-brief"[^>]*--start-min:900/);
});

test('short events pick a density class and title budget for 15/30/45/60 minutes', () => {
  const plans = [15, 30, 45, 60].map(minutes => model.shortEventPlan(minutes));
  assert.deepEqual(plans.map(plan => plan.className), ['is-short', 'is-compact', 'is-medium', 'is-brief']);
  assert.deepEqual(plans.map(plan => plan.titleSize), [10, 12, 12.5, 13]);
  assert.deepEqual(plans.map(plan => plan.titleLines), [1, 2, 2, 2]);
  assert.deepEqual(plans.map(plan => [plan.showTime, plan.showMeta, plan.showPriority]), [
    [false, false, false], [true, false, false], [true, false, true], [true, true, true]]);
  assert.equal(model.shortEventPlan(90), null);
  assert.equal(model.shortEventPlan(0), null);
  assert.equal(model.densityClass(15), 'is-short');
  assert.equal(model.densityClass(30), 'is-compact');
  assert.equal(model.densityClass(45), 'is-medium');
  assert.equal(model.densityClass(60), 'is-brief');
  assert.equal(model.densityClass(90), '');
  assert.equal(model.densityClass(undefined), '');
});

test('day markup marks 15/30/45/60 minute cards with their density class', () => {
  const day = '2026-11-13';
  const events = [
    event({id: 'm15', start_at: day + 'T09:00:00+08:00', end_at: day + 'T09:15:00+08:00'}),
    event({id: 'm30', start_at: day + 'T10:00:00+08:00', end_at: day + 'T10:30:00+08:00'}),
    event({id: 'm45', start_at: day + 'T11:00:00+08:00', end_at: day + 'T11:45:00+08:00'}),
    event({id: 'm60', start_at: day + 'T12:00:00+08:00', end_at: day + 'T13:00:00+08:00'}),
  ];
  const html = model.dayHTML(model.project(snapshot(events), day, 'day', now));
  assert.match(html, /class="event-card type-personal is-short"[^>]*--start-min:540/);
  assert.match(html, /class="event-card type-personal is-compact"[^>]*--start-min:600/);
  assert.match(html, /class="event-card type-personal is-medium"[^>]*--start-min:660/);
  assert.match(html, /class="event-card type-personal is-brief"[^>]*--start-min:720/);
  assert.equal((html.match(/is-short/g) || []).length, 1);
});

test('short card CSS keeps the title inside the slot and drops secondary lines', () => {
  const css = require('node:fs').readFileSync('app/static/css/personal_calendar_workspace.css', 'utf8');
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-short { --event-title-size: 10px; --event-title-lines: 1; padding: 1px 6px; }'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-compact { --event-title-size: 12px; --event-title-lines: 2; padding: 3px 7px; }'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-medium { --event-title-size: 12.5px; --event-title-lines: 2; padding: 4px 8px; }'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-brief { --event-title-size: 13px; --event-title-lines: 2; padding: 5px 9px; }'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card:is(.is-short, .is-compact, .is-medium, .is-brief) .event-title {'));
  assert.ok(css.includes('font-size: var(--event-title-size, 12px);'));
  assert.ok(css.includes('-webkit-line-clamp: var(--event-title-lines, 2);'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-short .event-time,'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-compact .event-meta,'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-medium .event-meta { display: none; }'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-compact.is-title-tall .event-time,'));
  assert.ok(css.includes('.personal-dashboard-page .personal-time-table .event-card.is-medium.is-title-tall .event-priority-line { display: none; }'));
  assert.ok(css.includes('min-height: 0;'));
});

test('short titles shrink to their line budget and stay above the readable floor', () => {
  const {fitTitleSize} = require('../../app/static/js/personal_calendar_filter.js');
  // 15 min: one line at 10px; a long title shrinks to fit.
  assert.equal(fitTitleSize({baseSize: 10, textWidth: 200, contentWidth: 226, maxLines: 1}), 10);
  assert.equal(fitTitleSize({baseSize: 10, textWidth: 260, contentWidth: 226, maxLines: 1}), 8.5);
  // 30 min: two lines at 12px; only a three-line title shrinks.
  assert.equal(fitTitleSize({baseSize: 12, textWidth: 300, contentWidth: 226, maxLines: 2}), 12);
  assert.equal(fitTitleSize({baseSize: 12, textWidth: 500, contentWidth: 226, maxLines: 2}), 10.5);
  // 45/60 min: same two-line budget, larger base size.
  assert.equal(fitTitleSize({baseSize: 12.5, textWidth: 500, contentWidth: 226, maxLines: 2}), 11);
  assert.equal(fitTitleSize({baseSize: 13, textWidth: 500, contentWidth: 226, maxLines: 2}), 11.5);
  // Never below the 7px floor, and invalid measurements keep the base size.
  assert.equal(fitTitleSize({baseSize: 10, textWidth: 1000, contentWidth: 226, maxLines: 1}), 7);
  assert.equal(fitTitleSize({baseSize: 12, textWidth: 0, contentWidth: 226, maxLines: 2}), 12);
});

test('local day markup keeps the agenda list used by narrow layouts', () => {
  const html = model.dayHTML(model.project(snapshot([
    event({id: 'cross', start_at: '2026-11-12T20:00:00+08:00', end_at: '2026-11-13T12:00:00+08:00', priority: 5}),
  ]), '2026-11-13', 'day', now));
  assert.match(html, /class="personal-event-list has-timeline-events"/);
  assert.match(html, /class="personal-event-card type-personal"[^>]*href="\/my-schedule\/events\/cross"/);
  assert.match(html, /<span class="personal-event-time">20:00–12:00<\/span>/);
  const empty = model.dayHTML(model.project(snapshot([]), '2026-11-13', 'day', now));
  assert.match(empty, /class="personal-event-list"><div class="empty-state"><div class="empty-title">这一天还没有安排<\/div>/);
});

test('month markup identifies the selected day separately from today', () => {
  const html = model.monthHTML(model.project(snapshot([]), '2026-11-26', 'month', now));
  assert.match(html, /is-selected"><a class="personal-period-date"[^>]*date_value=2026-11-26/);
  assert.match(html, /is-today"><a class="personal-period-date"[^>]*date_value=2026-11-13/);
});

test('browser projection matches the shared synthetic calendar contract', () => {
  const fixture = require('../fixtures/calendar_projection_v1.json');
  for (const [day, expected] of Object.entries(fixture.days)) {
    const ctx = model.project(fixture, day, 'day', Date.parse(fixture.now));
    const visible = ctx.expanded.map(event => ctx.segment(event, day)).filter(Boolean);
    assert.deepEqual(visible.map(item => [item.id, item.startMin, item.endMin, !!item.completed_at]), expected);
    const overdueHtml = model.sideHTML(ctx, '', false).split('personal-overdue-section')[1].split('</section>')[0];
    const ids = [...overdueHtml.matchAll(/class="personal-overdue-row"><a href="\/my-schedule\/events\/([^"]+)"/g)]
      .map(match => decodeURIComponent(match[1]));
    assert.deepEqual(ids, fixture.overdue);
  }
});

test('an optimistic arranged event has a pending label in every view until confirmed', () => {
  const day = '2026-11-13';
  const item = event({start_at: day + 'T13:00:00+08:00', end_at: day + 'T14:00:00+08:00'});
  const op = {state: 'pending', command: {action: 'create', event_id: item.id, event: {source_idea_id: 'idea'}}};
  for (const view of ['day', 'week', 'month']) {
    const data = {...snapshot([item]), outbox: [op]};
    assert.match(model[view + 'HTML'](model.project(data, day, view, now)), /任务 · 待同步/);
    assert.doesNotMatch(model[view + 'HTML'](model.project({...data, outbox: []}, day, view, now)), /待同步/);
  }
});

test('local projection clips work hours, skips weekends and keeps midnight end exclusive',()=>{
  const ctx=model.project(snapshot([event({workday_only:true,skip_weekends:true})]),'2026-11-13','week',now);
  const e=ctx.expanded[0],friday=ctx.segment(e,'2026-11-13');
  assert.equal(friday.startMin,570);assert.equal(friday.endMin,1050);
  assert.equal(ctx.segment(e,'2026-11-14'),null);
  const midnight=model.project(snapshot([event({end_at:'2026-11-14T00:00:00+08:00'})]),'2026-11-14','day',now);
  assert.equal(midnight.segment(midnight.expanded[0],'2026-11-14'),null);
  assert.equal(ctx.expanded[0].start_at,'2026-11-09T08:00:00+08:00');
});

test('repeat rule expands only requested dates, records daily completion, respects closure',()=>{
  const repeat=event({end_at:'2026-11-09T10:00:00+08:00',repeat_weekdays:[0,1,2,3,4],repeat_closed_on:'2026-11-14',repeat_completions:{'2026-11-12':'2026-11-12T10:00:00+08:00','2026-11-13':'2026-11-13T10:00:00+08:00'}});
  const ctx=model.project(snapshot([repeat]),'2035-01-01','week',now);
  assert.ok(ctx.expanded.length<15);
  assert.ok(ctx.expanded.every(e=>e.id.split('~')[1]<'2026-11-14'));
  const today=ctx.expanded.find(e=>e.id==='event~2026-11-13');
  assert.ok(today.completed_at);assert.equal(today.repeat_streak,2);assert.equal(today.repeat_missed,3);
  assert.equal(repeat.id,'event');
});

test('repeat wall-clock times follow timezone DST fold and gap, matching ZoneInfo fold=0',()=>{
  assert.equal(new Date(model.wallMs('2026-11-01',90,'America/New_York')).toISOString(),'2026-11-01T05:30:00.000Z');
  assert.equal(new Date(model.wallMs('2026-03-08',150,'America/New_York')).toISOString(),'2026-03-08T07:30:00.000Z');
  const ctx=model.project(snapshot([event({start_at:'2026-11-09T08:00:00-05:00',end_at:'2026-11-09T09:00:00-05:00',timezone:'America/New_York',repeat_weekdays:[0,1,2,3,4]})]),'2026-11-13','day',now);
  const occurrence=ctx.expanded.find(e=>e.id==='event~2026-11-13');
  assert.equal(ctx.segment(occurrence,'2026-11-13').startMin,1260);
});

test('week and month remain Monday-first across year boundaries; titles are escaped',()=>{
  assert.equal(model.datesFor('2027-01-01','week')[0],'2026-12-28');
  assert.equal(model.datesFor('2027-01-01','month').length,42);
  const ctx=model.project(snapshot([event({title:'<img src=x onerror=alert(1)>"'})]),'2026-11-13','day',now);
  assert.ok(!model.dayHTML(ctx).includes('<img'));
  assert.ok(model.dayHTML(ctx).includes('&lt;img'));
  assert.equal(model.scheduledCount('2026-11-09','2026-11-15',[0,1,2,3,4]),5);
});


test('conflict preview ignores completed or cancelled events and checks the actual repeat day', () => {
  const completion = '2026-11-16T09:00:00+08:00';
  const series = event({id:'series', end_at:'2026-11-09T10:00:00+08:00', repeat_weekdays:[0],
    repeat_completions:{'2026-11-16':completion}, repeat_closed_on:'2026-11-30'});
  const events = [
    series,
    event({id:'done', completed_at:completion}),
    event({id:'cancelled', cancelled_at:completion}),
    event({id:'pending', start_at:'2026-11-23T08:00:00+08:00', end_at:'2026-11-23T09:00:00+08:00'}),
    event({id:'weekends-only', start_at:'2026-11-14T08:00:00+08:00', end_at:'2026-11-14T10:00:00+08:00',
      repeat_weekdays:[5]}),
  ];
  const conflicts = (start, end, skip_weekends = false, ownId) => model.conflictingEvents(events,
    {start_at:start + ':00+08:00', end_at:end + ':00+08:00', skip_weekends}, ownId).map(item => item.id);

  assert.deepEqual(conflicts('2026-11-16T08:00', '2026-11-16T09:00'), []);
  assert.deepEqual(conflicts('2026-11-23T08:00', '2026-11-23T09:00'), ['series', 'pending']);
  assert.deepEqual(conflicts('2026-11-23T08:00', '2026-11-23T09:00', false, 'series'), ['pending']);
  assert.deepEqual(conflicts('2026-11-23T10:00', '2026-11-23T11:00'), []);
  assert.deepEqual(conflicts('2026-11-30T08:00', '2026-11-30T09:00'), []);
  assert.deepEqual(conflicts('2026-11-13T08:00', '2026-11-16T08:00', true), []);
});

test('a weekly series conflicts with a future single event in either entry order', () => {
  const series = event({id:'series', start_at:'2026-12-14T09:00:00+08:00', end_at:'2026-12-14T10:00:00+08:00', repeat_weekdays:[0]});
  const meeting = event({start_at:'2026-12-21T09:00:00+08:00', end_at:'2026-12-21T10:00:00+08:00'});
  for (const [a,b,want] of [[series,meeting,1],[series,{...meeting,completed_at:'done'},0],
    [{...series,repeat_closed_on:'2026-12-21'},meeting,0],
    [{...series,repeat_completions:{'2026-12-21':'done'}},meeting,0],
    [series,{...meeting,start_at:meeting.end_at,end_at:'2026-12-21T11:00:00+08:00'},0]]) {
    if (!b.completed_at) assert.equal(model.conflictingEvents([a], b, b.id).length, want);
    assert.equal(model.conflictingEvents([b], a, a.id).length, want);
  }
});

test('month skips hidden completed history but keeps sidebar and visible events', () => {
  const old = event({start_at:'2022-01-01T08:00:00Z', end_at:'2022-01-01T09:00:00Z'});
  const ctx = model.project(snapshot([
    {...old, id:'hidden', completed_at:old.end_at}, {...old, id:'overdue'},
    {...old, id:'today', completed_at:new Date(now).toISOString()},
    event({id:'visible', completed_at:old.end_at})
  ]), '2026-11-13', 'month', now);
  assert.deepEqual(ctx.expanded.map(e=>e.id), ['overdue','today','visible']);
});

test('deadline colors cover exact cutoffs, exclude repeats/completion/cancellation and use the full end', () => {
  const hour = 3600000;
  assert.deepEqual([72*hour+1,72*hour,24*hour,6*hour,hour,-hour].map(model.deadlineTone),
    ['', 'soon', 'today', 'urgent', 'imminent', 'imminent']);
  const day = '2026-11-13';
  const ending = event({id: 'ending', end_at: new Date(now + 6*hour).toISOString(), priority_scale:20, priority:5});
  const repeat = event({id: 'repeat', start_at: day+'T08:00:00+08:00', end_at:day+'T18:00:00+08:00',repeat_weekdays:[4]});
  const completed = {...ending, id:'completed', completed_at:new Date(now).toISOString()};
  const cancelled = {...ending, id:'cancelled', cancelled_at:new Date(now).toISOString()};
  for (const view of ['day', 'week', 'month']) {
    const ctx = model.project(snapshot([ending, repeat, completed, cancelled]), day, view, now);
    const html = model[view + 'HTML'](ctx) + model.sideHTML(ctx, '', true);
    const links = id => [...html.matchAll(/<a[^>]+>/g)].map(m => m[0]).filter(tag => tag.includes('/events/'+id));
    assert(links('ending').length);
    assert(links('ending').every(tag => tag.includes('data-deadline-tone="urgent"')));
    for (const id of ['repeat','completed','cancelled'])
      assert(links(id).every(tag => !tag.includes('data-deadline-at')));
    const postponed = {...ending,end_at:new Date(now+96*hour).toISOString()};
    const restored = model.project(snapshot([postponed]),day,view,now);
    assert.match(model[view+'HTML'](restored), /data-deadline-tone=""/);
  }
  const card = {dataset:{deadlineAt:String(now+7*hour),deadlineTone:'today'}};
  const root = {querySelectorAll:() => [card]};
  model.refreshDeadlineTones(root, now+hour);
  assert.equal(card.dataset.deadlineTone, 'urgent');
});

test('recurring lanes reserve the right side even when their times do not overlap ordinary tasks', () => {
  const {packDayCards} = require('../../app/static/js/personal_calendar_filter.js');
  const card = (id, priority, start, repeated) => ({
    id, dataset: {priority, priorityOrder: id},
    classList: {contains: name => repeated && name === 'is-repeating'},
    style: {getPropertyValue: key => key === '--start-min' ? start : 120}
  });
  const normal = card('normal', 10, 480, false);
  const high = card('repeat-high', 20, 800, true);
  const low = card('repeat-low', 5, 800, true);
  const cards = [normal, low, high];
  const wide = Object.fromEntries(packDayCards(cards, () => 100, undefined, undefined, 600)
    .map(item => [item.card.id, item]));
  assert.equal(wide.normal.left, 10);
  assert.equal(wide['repeat-high'].left + 100, 590);
  assert(wide['repeat-low'].left < wide['repeat-high'].left);
  const narrow = Object.fromEntries(packDayCards(cards, () => 100, undefined, undefined, 200)
    .map(item => [item.card.id, item]));
  assert(narrow.normal.left + narrow.normal.width < narrow['repeat-low'].left);
  assert(narrow['repeat-low'].left + 100 < narrow['repeat-high'].left);
  const projected = model.assignDayColumns([
    {id: 'ordinary', startMin: 480, endMin: 600, priority: 10},
    {id: 'series~2026-12-21', startMin: 700, endMin: 800, priority: 20, repeat_weekdays: [0]}
  ]);
  assert.deepEqual(projected.map(e => [e.column, e.columns]), [[1, 2], [2, 2]]);
});

test('auto priority maps remaining time to 21-30 and keeps manual values for inactive tasks', () => {
  const hour = 3600000;
  const at = hours => ({id: 'task', end: now + hours * hour});
  assert.deepEqual([72, 48, 36, 24, 18, 12, 6, 3, 2, 1].map(hours => model.autoPriority(at(hours), now)),
    [21, 22, 23, 24, 25, 26, 27, 28, 29, 30]);
  assert.equal(model.autoPriority(at(0), now), 30);
  assert.equal(model.autoPriority(at(-1), now), 30);
  assert.equal(model.autoPriority(at(72.01), now), null);
  assert.equal(model.autoPriority({id: 'repeat', end: now + hour, repeat_weekdays: [1]}, now), null);
  assert.equal(model.autoPriority({id: 'done', end: now + hour, completed_at: new Date(now).toISOString()}, now), null);
  assert.equal(model.autoPriority({id: 'cancelled', end: now + hour, cancelled_at: new Date(now).toISOString()}, now), null);
  assert.equal(model.autoPriority({id: 'series~2026-11-13', end: now + hour}, now), null);
});

test('effective priority prefers the auto value and falls back to the manual priority', () => {
  const hour = 3600000;
  assert.equal(model.effectivePriority({id: 'task', end: now + 5 * hour, priority: 5}, now), 27);
  assert.equal(model.effectivePriority({id: 'task', end: now + 100 * hour, priority: 5}, now), 5);
  assert.equal(model.effectivePriority({id: 'repeat', end: now + 5 * hour, priority: 5, repeat_weekdays: [1]}, now), 5);
  assert.equal(model.effectivePriority({id: 'done', end: now + 5 * hour, priority: 5, completed_at: new Date(now).toISOString()}, now), 5);
});

test('projection computes auto and effective priority from the full end', () => {
  const day = '2026-11-13';
  const ending = event({id: 'ending', start_at: day + 'T08:00:00+08:00', end_at: new Date(now + 5 * 3600000).toISOString(), priority: 5, priority_scale: 20});
  const repeat = event({id: 'repeat', start_at: day + 'T08:00:00+08:00', end_at: day + 'T18:00:00+08:00', repeat_weekdays: [4], priority: 5, priority_scale: 20});
  const ctx = model.project(snapshot([ending, repeat]), day, 'day', now);
  const byId = Object.fromEntries(ctx.expanded.map(item => [item.id, item]));
  assert.equal(byId.ending.auto_priority, 27);
  assert.equal(byId.ending.effective_priority, 27);
  assert.equal(byId['repeat~2026-11-13'].auto_priority, null);
  assert.equal(byId['repeat~2026-11-13'].effective_priority, 5);
});

test('effective priority decides the left lane and manual priority breaks ties', () => {
  const byId = Object.fromEntries(model.assignDayColumns([
    {id: 'manual', startMin: 0, endMin: 60, priority: 20, effective_priority: 20},
    {id: 'auto', startMin: 0, endMin: 60, priority: 5, effective_priority: 27},
  ]).map(item => [item.id, item]));
  assert.equal(byId.auto.column, 1);
  assert.equal(byId.manual.column, 2);
  const tied = Object.fromEntries(model.assignDayColumns([
    {id: 'low-manual', startMin: 0, endMin: 60, priority: 5, effective_priority: 27},
    {id: 'high-manual', startMin: 0, endMin: 60, priority: 12, effective_priority: 27},
  ]).map(item => [item.id, item]));
  assert.equal(tied['high-manual'].column, 1);
  assert.equal(tied['low-manual'].column, 2);
});

test('day, week, month and cross-day markup show the effective priority and keep the manual border', () => {
  const day = '2026-11-13';
  const ending = event({id: 'ending', start_at: day + 'T08:00:00+08:00', end_at: new Date(now + 5 * 3600000).toISOString(), priority: 5, priority_scale: 20});
  const cross = event({id: 'cross', start_at: '2026-11-12T20:00:00+08:00', end_at: new Date(now + 5 * 3600000).toISOString(), priority: 5, priority_scale: 20});
  const dayHtml = model.dayHTML(model.project(snapshot([ending, cross]), day, 'day', now));
  assert.match(dayHtml, /data-priority="27"/);
  assert.match(dayHtml, /data-manual-priority="5"/);
  assert.match(dayHtml, /data-auto-priority="1"/);
  assert.match(dayHtml, /--event-priority:5;/);
  assert.match(dayHtml, /优先级 27/);
  const crossHtml = dayHtml.split('calendar-cross-summary')[1].split('</div>')[0];
  assert.match(crossHtml, /data-priority="27"/);
  assert.match(crossHtml, /data-manual-priority="5"/);
  assert.match(crossHtml, /data-auto-priority="1"/);
  assert.match(crossHtml, /--event-priority:5;/);
  assert.match(crossHtml, /优先级 27/);
  const week = model.weekHTML(model.project(snapshot([ending, cross]), day, 'week', now));
  assert.match(week, /data-priority="27"/);
  assert.match(week, /data-manual-priority="5"/);
  assert.match(week, /data-auto-priority="1"/);
  assert.match(week, /--event-priority:5;/);
  assert.match(week, /优先级 27/);
  const month = model.monthHTML(model.project(snapshot([ending, cross]), day, 'month', now));
  assert.match(month, /data-priority="27"/);
  assert.match(month, /data-manual-priority="5"/);
  assert.match(month, /data-auto-priority="1"/);
  assert.match(month, /--event-priority:5;/);
  assert.match(month, /优先级 27/);
});

test('deadline refresh recomputes auto priority, attributes and visible text', () => {
  const hour = 3600000;
  const line = {textContent: '优先级 5'};
  const attrs = {'aria-label': '任务 · 优先级 5 · 08:00–09:00', title: '任务 · 优先级 5'};
  const card = {
    dataset: {deadlineAt: String(now + 5 * hour), deadlineTone: 'today', priority: '5', manualPriority: '5'},
    querySelector: selector => selector === '.event-priority-line' ? line : null,
    getAttribute: name => attrs[name],
    setAttribute: (name, value) => { attrs[name] = value; },
  };
  model.refreshDeadlineTones({querySelectorAll: () => [card]}, now);
  assert.equal(card.dataset.deadlineTone, 'urgent');
  assert.equal(card.dataset.priority, '27');
  assert.equal(card.dataset.autoPriority, '1');
  assert.equal(line.textContent, '优先级 27');
  assert.equal(attrs['aria-label'], '任务 · 优先级 27 · 08:00–09:00');
  assert.equal(attrs.title, '任务 · 优先级 27');
  const later = {...card, dataset: {deadlineAt: String(now + 100 * hour), deadlineTone: 'soon', priority: '27', manualPriority: '5', autoPriority: '1'}};
  model.refreshDeadlineTones({querySelectorAll: () => [later]}, now);
  assert.equal(later.dataset.deadlineTone, '');
  assert.equal(later.dataset.priority, '5');
  assert.equal(later.dataset.autoPriority, undefined);
});

test('week markup collapses to five rows and keeps the toggle for client navigation', () => {
  const day = '2026-11-09';
  const events = Array.from({length: 7}, (_, index) => {
    const date = model.shift(day, index);
    return event({
      id: `w${index}`,
      start_at: `${date}T10:00:00+08:00`,
      end_at: `${date}T11:00:00+08:00`,
      priority: 10 + index,
    });
  });
  const html = model.weekHTML(model.project(snapshot(events), day, 'week', now));
  assert.match(html, /id="calendar-board-columns"/);
  assert.match(html, /--board-rows:5/);
  assert.match(html, /data-board-toggle[^>]*aria-expanded="false"[^>]*aria-controls="calendar-board-columns"/);
  assert.match(html, /展开全部 7 行/);
  assert.equal((html.match(/is-row-hidden/g) || []).length, 2);
  const short = model.weekHTML(model.project(snapshot(events.slice(0, 3)), day, 'week', now));
  assert.doesNotMatch(short, /data-board-toggle/);
  assert.doesNotMatch(short, /is-row-hidden/);
  assert.match(short, /--board-rows:3/);
});

test('day, week and month markup no longer repeat the period title', () => {
  const day = '2026-11-13';
  const data = snapshot([event({id: 'a', start_at: day + 'T09:00:00+08:00', end_at: day + 'T10:00:00+08:00'})]);
  for (const view of ['day', 'week', 'month']) {
    const html = model[view + 'HTML'](model.project(data, day, view, now));
    assert.doesNotMatch(html, /calendar-day-heading/);
    assert.doesNotMatch(html, /项安排<\/h2>/);
  }
});

test('pager date and count are separate lines; month shows only the count', () => {
  const day = '2026-11-13';
  const data = snapshot([
    event({id: 'a', start_at: day + 'T09:00:00+08:00', end_at: day + 'T10:00:00+08:00'}),
    event({id: 'b', start_at: '2026-11-12T09:00:00+08:00', end_at: '2026-11-14T10:00:00+08:00'}),
  ]);
  const dayCtx = model.project(data, day, 'day', now);
  const weekCtx = model.project(data, day, 'week', now);
  const monthCtx = model.project(data, day, 'month', now);
  assert.equal(model.periodDate(dayCtx), '2026-11-13');
  assert.equal(model.periodMeta(dayCtx), '2 项安排');
  assert.equal(model.periodDate(weekCtx), '11-09 — 11-15');
  assert.equal(model.periodMeta(weekCtx), '2 项安排');
  assert.equal(model.periodDate(monthCtx), '');
  assert.equal(model.periodMeta(monthCtx), '2 项安排');
  assert.equal(model.weekdayName(day), '星期五');
  assert.equal(model.weekdayName('2026-11-15'), '星期日');
  assert.equal(model.weekdayName('2026-11-16'), '星期一');
  assert.equal(model.weekdayName('2026-12-22'), '星期二');
});

test('deleted repeat events hide from calendar views but keep completed occurrences in the sidebar', () => {
  const day = '2026-11-13';
  const deleted = event({
    id: 'deleted', title: '已删除重复任务', start_at: day + 'T08:00:00+08:00', end_at: day + 'T09:00:00+08:00',
    repeat_weekdays: [4], deleted_at: '2026-11-13T10:00:00+08:00',
    repeat_completions: {[day]: '2026-11-13T09:30:00+08:00'},
  });
  const data = snapshot([deleted]);
  for (const view of ['day', 'week', 'month']) {
    const ctx = model.project(data, day, view, now);
    const html = model[view + 'HTML'](ctx);
    assert.doesNotMatch(html, /deleted/);
    assert.doesNotMatch(html, /已删除重复任务/);
    assert.equal(model.periodMeta(ctx), '0 项安排');
  }
  const ctx = model.project(data, day, 'day', now);
  const side = model.sideHTML(ctx, '', false);
  assert.match(side, /今日已完成 1/);
  assert.match(side, /deleted~2026-11-13/);
  const [beforeCompleted] = side.split('personal-completed-section');
  assert.doesNotMatch(beforeCompleted, /deleted~2026-11-13/);
});

test('deleted events do not conflict with new events or take deadline priority', () => {
  const deleted = event({id: 'deleted', repeat_weekdays: [0], deleted_at: '2026-11-13T10:00:00+08:00'});
  assert.deepEqual(model.conflictingEvents([deleted], {
    start_at: '2026-11-16T08:00:00+08:00', end_at: '2026-11-16T09:00:00+08:00',
  }), []);
  assert.equal(model.autoPriority({id: 'deleted', end: now + 3600000, deleted_at: '2026-11-13T10:00:00+08:00'}, now), null);
});

test('show more keeps only today\'s repeating task, not future occurrences', () => {
  const day = '2026-11-13';
  const repeat = event({id: 'daily', title: '每日站会', start_at: day + 'T09:00:00+08:00',
    end_at: day + 'T10:00:00+08:00', repeat_weekdays: [0, 1, 2, 3, 4, 5, 6]});
  const future = event({id: 'future', title: '明天会议', start_at: '2026-11-14T10:00:00+08:00',
    end_at: '2026-11-14T11:00:00+08:00'});
  const ctx = model.project(snapshot([repeat, future]), day, 'day', now);
  const more = model.sideHTML(ctx, '', true);
  const upcoming = more.split('personal-upcoming-section')[1].split('</section>')[0];
  assert.match(upcoming, /每日站会/);
  assert.match(upcoming, /明天会议/);
  assert.equal((upcoming.match(/每日站会/g) || []).length, 1);
});

test('expired unfinished events leave active lists but stay labelled in the calendar', () => {
  const day = '2026-11-13';
  const expired = event({id: 'expired', title: '过期任务', start_at: day + 'T08:00:00+08:00',
    end_at: day + 'T09:00:00+08:00', expired_unfinished_at: '2026-11-13T10:00:00+08:00'});
  const overdue = event({id: 'overdue', title: '逾期任务', start_at: day + 'T10:00:00+08:00',
    end_at: day + 'T11:00:00+08:00'});
  const future = event({id: 'future', title: '后续任务', start_at: day + 'T13:00:00+08:00',
    end_at: day + 'T14:00:00+08:00'});
  const ctx = model.project(snapshot([expired, overdue, future]), day, 'day', now);
  const side = model.sideHTML(ctx, '', false);
  assert.doesNotMatch(side, /过期任务/);
  assert.match(side, /逾期任务/);
  assert.match(side, /后续任务/);
  const overdueSection = side.split('personal-overdue-section')[1].split('</section>')[0];
  assert.match(overdueSection, /逾期任务/);
  assert.doesNotMatch(overdueSection, /过期任务/);
  assert.match(overdueSection, /value="expired"/);
  assert.match(overdueSection, /过期未完成/);
  for (const view of ['day', 'week', 'month']) {
    const html = model[view + 'HTML'](model.project(snapshot([expired]), day, view, now));
    assert.match(html, /is-expired/);
    assert.match(html, /过期未完成/);
  }
  const projected = model.project(snapshot([expired]), day, 'day', now).expanded[0];
  assert.equal(projected.auto_priority, null);
  const expiredHtml = model.dayHTML(model.project(snapshot([expired]), day, 'day', now));
  const expiredLinks = [...expiredHtml.matchAll(/<a[^>]+>/g)].map(match => match[0])
    .filter(tag => tag.includes('/events/expired'));
  assert.ok(expiredLinks.length);
  assert.ok(expiredLinks.every(tag => !tag.includes('data-deadline-at')));
  const css = require('node:fs').readFileSync('app/static/css/style.css', 'utf8');
  assert.ok(css.includes('.personal-calendar.hide-completed .is-expired { display: none !important; }'));
  assert.deepEqual(model.conflictingEvents([expired], {
    start_at: day + 'T08:00:00+08:00', end_at: day + 'T09:00:00+08:00',
  }), []);
});
