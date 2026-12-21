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
  assert.match(html, /class="event-card type-personal"[^>]*--start-min:900/);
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
