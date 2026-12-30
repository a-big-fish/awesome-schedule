const {test}=require('node:test');
const assert=require('node:assert/strict');
const {failedDraft,editBase,rebase,acknowledge,reject,eventId,retryPlan,SyncEngine}=require('../../app/static/js/personal_calendar_outbox.js');
const base=()=>({user_id:'owner',events:[],confirmed_events:[{id:'one',title:'原任务',repeat_weekdays:[],completed_at:null}],outbox:[]});
const operation=(action,extra={})=>({id:'operation',state:'pending',created_at:'2026-11-13T04:00:00Z',command:{event_id:'one',action,...extra}});
const tick=()=>new Promise(resolve=>setImmediate(resolve));

test('optimistic changes render immediately and an earlier acknowledgement preserves later edits',()=>{
  const state=base(),done=operation('completion',{completed:true}),edit={...operation('edit',{event:{title:'后续修改'}}),id:'later'};
  state.outbox=[done,edit];rebase(state);
  assert.equal(state.events[0].title,'后续修改');assert.ok(state.events[0].completed_at);
  assert.equal(state.confirmed_events[0].title,'原任务');
  acknowledge(state,done,{event:{...state.confirmed_events[0],completed_at:done.created_at}});
  assert.equal(state.events[0].title,'后续修改');assert.equal(state.outbox.length,1);
  // A late response from another tab must not overwrite newer confirmed data.
  state.confirmed_events[0].title='新确认';acknowledge(state,done,{event:{id:'one',title:'旧响应'}});
  assert.equal(state.confirmed_events[0].title,'新确认');
});

test('permanent rejection rolls back the event chain, preserving drafts and unrelated work',()=>{
  const state=base(),edit=operation('edit',{event:{title:'失败修改'}}),later={...operation('delete'),id:'later'},other={...operation('create',{event_id:'two',event:{title:'另一任务'}}),id:'other'};
  state.outbox=[edit,later,other];rebase(state);assert.ok(!state.events.some(e=>e.id==='one'));
  reject(state,edit,'参数错误',422);
  assert.equal(state.events.find(e=>e.id==='one').title,'原任务');
  assert.ok(state.events.some(e=>e.id==='two'));assert.equal(state.outbox[0].command.event.title,'失败修改');
  assert.equal(state.outbox[1].state,'failed');assert.equal(state.outbox[2].state,'pending');
});

test('daily completion and restore affect only that repeat occurrence',()=>{
  const state=base();state.confirmed_events[0].repeat_weekdays=[4];state.confirmed_events[0].repeat_completions={'2026-11-06':'earlier'};
  state.outbox=[operation('completion',{occurrence_day:'2026-11-13',completed:true})];rebase(state);
  assert.ok(state.events[0].repeat_completions['2026-11-13']);assert.equal(state.events[0].repeat_completions['2026-11-06'],'earlier');
  state.outbox.push({...operation('completion',{occurrence_day:'2026-11-13',completed:false}),id:'restore'});rebase(state);
  assert.ok(!state.events[0].repeat_completions['2026-11-13']);assert.equal(state.events[0].repeat_completions['2026-11-06'],'earlier');
});

test('UUID generation matches the server namespace UUIDv5',async()=>{
  assert.equal(await eventId('https://example.com'),'4fd35a71-71ef-5a55-a9d9-aa75c889a6d0');
});

test('confirming a rejected overlap sends a new command and keeps the arranged idea event identity', async () => {
  const op = operation('create', {event:{title:'安排草稿', source_idea_id:'idea'}});
  const state = {...base(), confirmed_events:[], outbox:[op]};
  reject(state, op, '时间冲突', 409);
  assert.deepEqual(state.events, []);
  const retry = await retryPlan(op, state.user_id, 'replacement');
  rebase(retry(state));
  assert.equal(state.outbox[0].id, 'replacement');
  assert.equal(state.outbox[0].command.confirm_overlap, true);
  assert.equal(state.events[0].id, 'one');
});

function harness(send, {outbox, notice} = {}){
  let state=base(),updates=0;state.outbox=outbox||[operation('completion',{completed:true})];rebase(state);
  const engine=new SyncEngine({read:async()=>structuredClone(state),update:async fn=>{state=fn(structuredClone(state));updates++;return state},send,notice});
  return {engine,get:()=>state,updates:()=>updates};
}

test('a pending server response never delays optimistic local state; queue advances in order',async()=>{
  let finish;const app=harness(op=>new Promise(resolve=>finish=()=>resolve({status:200,body:{operation_id:op.id,user_id:'owner',event:{id:'one',completed_at:'confirmed'}}})));
  const flushing=app.engine.flush();await tick();
  assert.ok(app.get().events[0].completed_at);assert.equal(app.get().outbox.length,1);
  finish();await flushing;assert.equal(app.get().outbox.length,0);assert.equal(app.get().events[0].completed_at,'confirmed');app.engine.stop();
});

test('network failure retains the same ID with backoff, then retry confirms without any pull',async()=>{
  const ids=[];let calls=0;
  const app=harness(async op=>{ids.push(op.id);if(!calls++)throw Error('response lost');return {status:200,body:{operation_id:op.id,user_id:'owner',event:{id:'one',completed_at:'confirmed'}}}});
  await app.engine.flush();assert.equal(app.get().outbox[0].attempts,1);assert.ok(app.get().outbox[0].next_attempt>Date.now());
  assert.ok(app.get().events[0].completed_at);
  app.get().outbox[0].next_attempt=0;await app.engine.flush();app.engine.stop();
  assert.deepEqual(ids,['operation','operation']);assert.equal(app.get().outbox.length,0);
});

test('authorization failure pauses rather than retrying or discarding the durable draft',async()=>{
  let calls=0;const app=harness(async()=>{calls++;return {status:403}});
  await app.engine.flush();await app.engine.flush();app.engine.stop();
  assert.equal(calls,1);assert.equal(app.get().outbox[0].state,'auth');assert.ok(app.get().events[0].completed_at);
});

test('a 422 rolls back, while an invalid successful response remains queued safely',async()=>{
  const app=harness(async()=>({status:422,body:{detail:'不允许修改'}}));
  await app.engine.flush();app.engine.stop();assert.equal(app.get().events[0].completed_at,null);assert.equal(app.get().outbox[0].error,'不允许修改');
  const invalid=harness(async op=>({status:200,body:{operation_id:op.id,user_id:'another-account'}}));
  await invalid.engine.flush();invalid.engine.stop();assert.equal(invalid.get().outbox.length,1);assert.ok(invalid.get().events[0].completed_at);
});

test('a corrected draft replays V2 while retaining the pre-V1 base', () => {
  const state=base(), original=editBase({...state.confirmed_events[0], note:'initial', reminder_offsets_minutes:[0,30,180]});
  const first=operation('edit',{base_event:original,event:{...original,note:'V1'}});
  const later={...operation('edit',{base_event:first.command.event,event:{...original,note:'V2'}}),id:'later'};
  state.outbox=[first,later];
  reject(state,first,'重叠',409);
  const draft=failedDraft(state,'one');
  assert.equal(draft.base.note,'initial');
  assert.equal(draft.event.note,'V2');
  assert.deepEqual(draft.event.reminder_offsets_minutes,[0,30,180]);
  assert.deepEqual(draft.ids,['operation','later']);
  assert.ok(state.outbox.every(item => item.state==='failed'));
});

test('edit base includes both reminder channel switches and defaults old events on', () => {
  const legacy = editBase({title: '旧任务', reminder_offsets_minutes: [0]});
  assert.equal(legacy.reminder_phone_enabled, true);
  assert.equal(legacy.reminder_windows_enabled, true);
  const muted = editBase({title: '新任务', reminder_phone_enabled: false, reminder_windows_enabled: false});
  assert.equal(muted.reminder_phone_enabled, false);
  assert.equal(muted.reminder_windows_enabled, false);
});

test('412 is an actionable edit conflict, not a network retry or overlap',async()=>{
  const app=harness(async()=>({status:412,body:{detail:{code:'edit_conflict',message:'备注已变更'}}}));
  await app.engine.flush();app.engine.stop();
  const [item]=app.get().outbox;
  assert.equal(item.state,'failed');
  assert.equal(item.status,412);
  assert.equal(item.error,'备注已变更');
});

test('a 409 overlap auto-confirms and retries the same operation with a notice',async()=>{
  let calls=0;const notices=[];
  const app=harness(async op=>{
    calls++;
    if(calls===1)return {status:409,body:{detail:'日程时间有重叠',conflicts:['已有任务']}};
    return {status:200,body:{operation_id:op.id,user_id:'owner',event:{id:'one',title:'新任务'}}};
  },{outbox:[operation('create',{event:{title:'新任务'}})],notice:info=>notices.push(info)});
  await app.engine.flush();app.engine.stop();
  assert.equal(calls,2);
  assert.deepEqual(notices,[{action:'create',titles:['已有任务']}]);
  assert.equal(app.get().outbox.length,0);
});

test('a repeated 409 after auto-confirm keeps the existing failure handling',async()=>{
  let calls=0;
  const app=harness(async()=>{
    calls++;
    return {status:409,body:{detail:'日程时间有重叠',conflicts:['已有任务']}};
  },{outbox:[operation('create',{event:{title:'新任务'}})]});
  await app.engine.flush();app.engine.stop();
  assert.equal(calls,2);
  const [item]=app.get().outbox;
  assert.equal(item.state,'failed');
  assert.equal(item.status,409);
  assert.equal(item.command.confirm_overlap,true);
});

test('completion remarks preserve the original note, restore clears only the selected occurrence',()=>{
  const state=base();
  state.confirmed_events[0].note='原始备注';
  const note='已完成![备注图片](/my-schedule/note-images/'+'a'.repeat(64)+'.png)';
  state.outbox=[operation('completion',{completed:true,completion_note:note})];
  assert.equal(rebase(state).events[0].completion_note,note);
  assert.equal(state.events[0].note,'原始备注');
  state.outbox.push(operation('completion',{completed:false}));
  assert.equal(rebase(state).events[0].completion_note,null);
  const day='2026-11-13', other='2026-11-12';
  Object.assign(state.confirmed_events[0],{repeat_weekdays:[3,4], repeat_completion_notes:{[other]:'昨日'}});
  state.outbox=[operation('completion',{completed:true,completion_note:note,occurrence_day:day})];
  assert.deepEqual(rebase(state).events[0].repeat_completion_notes,{[day]:note,[other]:'昨日'});
  state.outbox.push(operation('completion',{completed:false,occurrence_day:day}));
  assert.deepEqual(rebase(state).events[0].repeat_completion_notes,{[other]:'昨日'});
});

test('deleting a repeat series keeps its completed occurrences while a single event is removed',()=>{
  const state=base();
  state.confirmed_events[0].repeat_weekdays=[4];
  state.confirmed_events[0].repeat_completions={'2026-11-13':'done'};
  state.outbox=[operation('delete')];
  rebase(state);
  assert.equal(state.events.length,1);
  assert.ok(state.events[0].deleted_at);
  assert.equal(state.events[0].repeat_completions['2026-11-13'],'done');
  acknowledge(state,state.outbox[0],{deleted_id:'one',server_time:'2026-11-13T05:00:00Z'});
  assert.equal(state.events.length,1);
  assert.equal(state.events[0].deleted_at,'2026-11-13T05:00:00Z');
  assert.equal(state.events[0].repeat_completions['2026-11-13'],'done');
  const single=base();
  single.outbox=[operation('delete')];
  rebase(single);
  assert.deepEqual(single.events,[]);
  acknowledge(single,single.outbox[0],{deleted_id:'one',server_time:'2026-11-13T05:00:00Z'});
  assert.deepEqual(single.confirmed_events,[]);
});

test('expired unfinished keeps the record, clears reminders and survives acknowledgement',()=>{
  const state=base();
  state.confirmed_events[0].reminder_offsets_minutes=[10];
  state.outbox=[operation('expired')];
  rebase(state);
  assert.equal(state.events[0].expired_unfinished_at,'2026-11-13T04:00:00Z');
  assert.deepEqual(state.events[0].reminder_offsets_minutes,[]);
  assert.equal(state.events[0].cancelled_at,undefined);
  acknowledge(state,state.outbox[0],{event:{...state.confirmed_events[0],
    expired_unfinished_at:'2026-11-13T04:00:00Z',reminder_offsets_minutes:[]},
    server_time:'2026-11-13T04:00:01Z'});
  assert.equal(state.outbox.length,0);
  assert.equal(state.events[0].expired_unfinished_at,'2026-11-13T04:00:00Z');
});
