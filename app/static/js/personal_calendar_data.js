(() => {
  const scope=document.querySelector('meta[name="calendar-user"]')?.content;
  if(!scope||document.querySelector('meta[name="guest-browsing"]'))return;
  const model=window.awesomeInterviewCalendarModel,outbox=window.awesomeInterviewCalendarOutbox,TTL=18*60*60*1000;
  const database = window.awesomeInterviewDatabaseStatus;
  if(!model||!outbox)return;
  let snapshot=null,pending=null,hydratePromise=null,generation=0,stopped=false,controller=null,localError='';
  const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('awesome-interview-calendar-data-v1'):null;
  const fresh=entry=>entry?.schema_version===1&&entry.user_id===scope&&Array.isArray(entry.events)&&Date.now()-entry.fetched_at>=0&&Date.now()-entry.fetched_at<TTL;
  const csrf=()=>document.querySelector('meta[name="calendar-csrf"]')?.content||'';
  let deviceId;
  try{deviceId=localStorage.getItem('awesome-interview-device-id');if(!deviceId){deviceId=crypto.randomUUID();localStorage.setItem('awesome-interview-device-id',deviceId)}}catch{deviceId='memory-only'}
  function stored(action,value) {
    const version=generation;
    return new Promise((resolve,reject)=>{
      let db,finished=false;
      const done=(error,result)=>{if(finished)return;finished=true;clearTimeout(timer);db?.close();error?reject(error):resolve(result)};
      const timer=setTimeout(()=>done(Error('Browser storage unavailable')),1500);
      let open;try{open=indexedDB.open('awesome-interview-calendar-v1',1)}catch(error){done(error);return}
      open.onupgradeneeded=()=>{if(!open.result.objectStoreNames.contains('snapshots'))open.result.createObjectStore('snapshots',{keyPath:'user_id'})};
      open.onerror=()=>done(open.error);open.onblocked=()=>done(Error('Browser storage blocked'));
      open.onsuccess=()=>{
        db=open.result;if(finished){db.close();return}
        if(action==='put'&&(stopped||version!==generation)){done(null);return}
        const tx=db.transaction('snapshots',action==='get'?'readonly':'readwrite'),store=tx.objectStore('snapshots');
        const request=action==='get'?store.get(scope):action==='put'?store.put(value):store.delete(scope);
        let result;request.onsuccess=()=>{result=request.result};
        tx.oncomplete=()=>done(null,result);tx.onerror=()=>done(tx.error);tx.onabort=()=>done(tx.error||Error('Browser storage transaction aborted'));
      };
    });
  }
  // One record contains confirmed data, projected UI data AND the outbox: one atomic commit.
  function updateState(change, {duringPull = false} = {}) {
    if(stopped)return Promise.reject(Error('登录状态已结束'));
    generation++;
    if (!duringPull) {controller?.abort();pending=null;}
    return new Promise((resolve,reject)=>{
      let db,tx,finished=false;
      const finish=error=>{if(finished)return;finished=true;clearTimeout(timer);db?.close();error?reject(error):resolve(snapshot)};
      const timer=setTimeout(()=>{tx?.abort();finish(Error('浏览器存储不可用，未保存本次修改，请检查站点存储权限。'))},3000);
      let open;try{open=indexedDB.open('awesome-interview-calendar-v1',1)}catch(error){finish(error);return}
      open.onupgradeneeded=()=>{if(!open.result.objectStoreNames.contains('snapshots'))open.result.createObjectStore('snapshots',{keyPath:'user_id'})};
      open.onerror=()=>finish(open.error);open.onblocked=()=>finish(Error('浏览器存储被占用，请关闭旧页面后重试。'));
      open.onsuccess=()=>{
        db=open.result;if(finished||stopped){db.close();finish(Error('登录状态已结束'));return}
        tx=db.transaction('snapshots','readwrite');const store=tx.objectStore('snapshots'),get=store.get(scope);let next;
        get.onsuccess=()=>{try{
          const current=structuredClone(get.result||snapshot);
          if(!current)throw Error('请先加载一次日程再保存');
          current.confirmed_events ||= structuredClone(current.events);current.outbox ||= [];
          next=outbox.rebase(change(current));
          delete next.shell;
          delete next.form_shell;
          store.put(next);
        }catch(error){tx.abort();finish(error)}};
        tx.oncomplete=()=>{if(!stopped)snapshot=next;finish()};
        tx.onerror=()=>finish(tx.error);tx.onabort=()=>finish(tx.error||Error('本地保存失败，未提交修改。'));
      };
    });
  }
  function settings(){
    if (database?.fallback) return;
    if(!snapshot)return;
    const start=document.querySelector('meta[name="workday-start"]')?.content,end=document.querySelector('meta[name="workday-end"]')?.content;
    if(/^\d{2}:\d{2}$/.test(start||'')&&/^\d{2}:\d{2}$/.test(end||'')&&start<end){snapshot.workday_start=start;snapshot.workday_end=end;}
  }
  async function hydrate() {
    if(hydratePromise)return hydratePromise;
    const version=generation;
    hydratePromise=(async()=>{
      let saved;try{saved=await stored('get')}catch{}
      if(stopped||version!==generation)return;
      const initial=document.querySelector('[data-calendar-initial]');
      if(initial){try{const data=JSON.parse(initial.textContent);if(data.user_id===scope&&Array.isArray(data.events)){
        snapshot={...data,fetched_at:Date.now(),device_id:deviceId};
        await updateState(old=>({...snapshot,confirmed_events:data.events,outbox:(old.outbox||[]).map(op=>op.state==='auth'?{...op,state:'pending',next_attempt:0}:op)}));return;
      }}catch{}}
      if(saved?.user_id===scope && saved.schema_version===1 && Array.isArray(saved.events)){
        snapshot=outbox.rebase(saved);
        if (saved.shell || saved.form_shell || saved.outbox?.some(op=>op.state==='auth')) await updateState(s=>{s.outbox.forEach(op=>{if(op.state==='auth'){op.state='pending';op.next_attempt=0}});return s});
      }
      settings();
    })();return hydratePromise;
  }
  async function ensure(force=false) {
    await hydrate();if(stopped)return null;
    settings();if(snapshot?.outbox?.length||!force&&fresh(snapshot))return snapshot;
    await pull();
    return snapshot;
  }
  function pull() {
    if (engine.stopped) return Promise.resolve(false);
    if(pending)return pending;
    const version=generation,requestController=new AbortController();controller=requestController;
    const timeout=setTimeout(()=>requestController.abort(),12000);
    const task=Promise.resolve().then(async()=>{
      try{
        const response=await fetch('/my-schedule/calendar-data?format=json',{credentials:'same-origin',cache:'no-store',signal:requestController.signal,headers:{Accept:'application/json'}});
        if(response.status===401||response.status===403||new URL(response.url).pathname.startsWith('/auth/')){
          document.dispatchEvent(new Event('awesome-interview:session-expired'));return false;
        }
        if(!response.ok){database?.report(response, await response.json().catch(()=>null));return false}
        const data=await response.json();
        database?.report(response, data);
        if(stopped||version!==generation||data.schema_version!==1||data.user_id!==scope||!Array.isArray(data.events))return false;
        const {shell, form_shell, ...resource} = data;
        const next={...resource,fetched_at:Date.now(),device_id:deviceId};
        snapshot ||= next;
        const writeVersion = generation + 1;
        try{await updateState(old=>({...next,confirmed_events:data.events,outbox:old.outbox||[]}), {duringPull:true})}
        catch{
          if(stopped||writeVersion!==generation)return false;
          snapshot=outbox.rebase({...next,confirmed_events:data.events,outbox:snapshot.outbox||[]});
        }
        return !stopped && writeVersion === generation;
      }catch{return false}finally{clearTimeout(timeout);if(pending===task)pending=null}
    });pending=task;return task;
  }
  let lastRefresh = -Infinity;
  async function refresh() {
    if (stopped || document.hidden || navigator.onLine === false || Date.now() - lastRefresh < 60000) return;
    lastRefresh = Date.now();
    const previous = snapshot;
    const next = await ensure(true);
    if (next && next !== previous && !document.querySelector('dialog[open]')) {
      await window.awesomeInterviewCalendarChanged?.();
    }
  }
  let notificationRepaintPending = false;
  function repaintNotification() {
    notificationRepaintPending = document.hidden || !!document.querySelector('dialog[open]');
    if (!notificationRepaintPending) void window.awesomeInterviewRefreshCalendar?.();
  }
  document.addEventListener('close', () => {
    if (notificationRepaintPending && !stopped) repaintNotification();
  }, true);
  async function refreshFromNotification() {
    await hydrate();
    // An existing read may have started before the server committed this revision.
    if (pending) await pending;
    if (stopped || document.hidden || navigator.onLine === false) return false;
    lastRefresh = Date.now();
    if (!(await pull())) return false;
    changed(false);
    repaintNotification();
    return true;
  }
  function forget(broadcast=true) {
    generation++;stopped=true;snapshot=null;controller?.abort();pending=null;engine.stop();
    document.dispatchEvent(new Event('personal:calendar-session-ended'));
    void stored('clear').catch(()=>{});if(broadcast)channel?.postMessage({type:'logout',user_id:scope});
  }
  async function applyMutation(result,broadcast=true) {
    if(stopped||result?.user_id!==scope||result.schema_version!==1)return false;
    generation++;controller?.abort();pending=null;
    if(!snapshot)await ensure();if(!snapshot||stopped)return false;
    const id=result.deleted_id||result.event?.id;
    if(id){
      const tombstones=snapshot.tombstones||{};
      if(result.deleted_id){
        const existing=snapshot.events.find(e=>e.id===id);
        if(existing?.repeat_weekdays?.length){
          // Repeat series are soft-deleted so completed occurrences stay in the sidebar.
          snapshot.events=snapshot.events.map(e=>e.id===id?{...e,deleted_at:result.server_time,updated_at:result.server_time}:e);
        } else {
          snapshot.events=snapshot.events.filter(e=>e.id!==id);tombstones[id]=result.server_time;
        }
      }
      else if(result.event){
        const old=snapshot.events.find(e=>e.id===id),time=Date.parse(result.event.updated_at)||0;
        if(time>=(Date.parse(tombstones[id])||0)&&time>=(Date.parse(old?.updated_at)||0)){
          snapshot.events=snapshot.events.filter(e=>e.id!==id);snapshot.events.push(result.event);
        }
      }
      snapshot.tombstones=tombstones;
    }
    snapshot.confirmed_events=structuredClone(snapshot.events);
    snapshot.last_modified_at=result.server_time;await updateState(old=>({...snapshot,outbox:old.outbox||[]}));
    if(broadcast)channel?.postMessage({type:'mutation',result});
    document.dispatchEvent(new CustomEvent('personal:calendar-mutated'));return true;
  }
  function render(data,target) {
    const view=['day','week','month'].includes(target.searchParams.get('view'))?target.searchParams.get('view'):'day';
    const day=target.searchParams.get('date_value')||model.parts(Date.now()).day;
    const parsedDay=new Date(day+'T00:00:00Z');
    if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!Number.isFinite(parsedDay.getTime())||parsedDay.toISOString().slice(0,10)!==day)return null;
    const doc = model.localPage('local-calendar-template', '日程表 - Awesome Schedule', '/my-schedule', 'personal-dashboard-page');
    if (!doc) return null;
    for (const [name, value] of [['workday-start', data.workday_start], ['workday-end', data.workday_end]]) {
      const meta = doc.createElement('meta');
      meta.name = name;
      meta.content = value;
      doc.head.append(meta);
    }
    const calendar = doc.querySelector('.personal-calendar');
    const ctx=model.project(data,day,view),more=['1','true'].includes(target.searchParams.get('show_all'));
    const viewContainer = calendar.querySelector('[data-local-calendar-view]');
    viewContainer.insertAdjacentHTML('beforebegin', view==='day'?model.dayHTML(ctx):view==='week'?model.weekHTML(ctx):model.monthHTML(ctx));
    viewContainer.remove();
    calendar.dataset.selectedDate=day;calendar.dataset.selectedView=view;
    const future=ctx.expanded.filter(e=>!e.deleted_at&&!e.completed_at&&!e.cancelled_at&&!e.expired_unfinished_at&&e.end>ctx.now).map(e=>e.end);
    calendar.dataset.nextDeadline=future.length?new Date(Math.min(...future)).toISOString():'';
    const first=day.slice(0,7)+'-01',month=n=>{const d=new Date(first+'T00:00:00Z');d.setUTCMonth(d.getUTCMonth()+n);return d.toISOString().slice(0,10)};
    const previous=view==='day'?model.shift(day,-1):view==='week'?model.shift(day,-7):month(-1);
    const next=view==='day'?model.shift(day,1):view==='week'?model.shift(day,7):month(1);
    const navigate=d=>`/my-schedule?view=${view}&date_value=${d}`;
    const dates=calendar.querySelectorAll('.calendar-date-navigation a');dates[0].href=navigate(previous);dates[1].href=navigate(next);
    calendar.querySelector('.calendar-date-navigation strong').textContent=view==='day'?day:`${day.slice(0,4)} 年 ${day.slice(5,7)} 月`;
    const periodDate=calendar.querySelector('[data-calendar-period-date]');if(periodDate)periodDate.textContent=view==='day'?model.weekdayName(day):model.periodDate(ctx);
    const periodMeta=calendar.querySelector('[data-calendar-period-meta]');if(periodMeta)periodMeta.textContent=model.periodMeta(ctx);
    calendar.querySelector('.personal-today-link').href=navigate(ctx.today);
    calendar.querySelectorAll('.personal-view-switch a').forEach(link=>{const v=new URL(link.getAttribute('href'),location.origin).searchParams.get('view');link.href=`/my-schedule?view=${v}&date_value=${day}`;if(v===view)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current')});
    doc.querySelector('.personal-upcoming').innerHTML=model.sideHTML(ctx,csrf(),more);
    return doc;
  }
  async function page(url) {
    const target=new URL(url,location.href);if(target.origin!==location.origin||target.pathname!=='/my-schedule')return null;
    await hydrate();
    const data = snapshot || await ensure();
    if (data && !fresh(data)) void refresh();
    return data && !stopped ? render(data, target) : null;
  }
  // Old cached pages put the quick-date row inside the flex row, which squeezed the hint.
  // Normalise the markup on use so cached dialogs also render correctly.
  function normalizeQuickDates(section) {
    const options = section?.querySelector?.('.personal-date-options');
    const quick = options?.querySelector?.('[data-quick-dates]');
    if (!options || !quick) return;
    if (typeof options.after === 'function') options.after(quick);
    else options.parentNode?.insertBefore(quick, options.nextSibling);
  }
  async function newPage() {
    if (!database?.isUnavailable()) return null;
    await hydrate();
    if (stopped || !snapshot) return null;
    const doc = model.localPage('local-event-form-template', '添加日程 - Awesome Schedule', '/my-schedule/new');
    if (!doc) return null;
    normalizeQuickDates(doc);
    const day = model.parts(Date.now()).day;
    doc.querySelector('[name="start_at"]').value = day + 'T' + snapshot.workday_start;
    doc.querySelector('[name="end_at"]').value = day + 'T' + snapshot.workday_end;
    return doc;
  }
  // A form control named "action" (the overdue forms) shadows form.action; read the
  // attribute so completion/defer/cancel/expired all take the local-first path.
  const formAction=form=>form.getAttribute?.('action') || (typeof form.action === 'string' ? form.action : '');
  const handlesMutation=(form,submitter)=>form.method?.toUpperCase()==='POST'&&/^\/my-schedule\/events(?:\/[^/]+\/(?:edit|priority|completion|delete|overdue|close-repeat))?$/.test(new URL(submitter?.getAttribute?.('formaction') || formAction(form),location.href).pathname);
  // The sidebar lists are server-rendered, so a queued completion/defer/cancel must also leave the DOM
  // immediately; otherwise the local-first write looks like it did nothing until the next refresh.
  function reflectLocalRow(form) {
    const match=new URL(formAction(form),location.href).pathname.match(/\/events\/[^/]+\/(completion|delete|overdue|close-repeat)$/);
    if(!match)return;
    const payload=new FormData(form);
    const action=match[1]==='overdue'?(payload.get('action')||'defer'):match[1];
    if(action==='completion'&&payload.get('completed')!=='true')return;  // 恢复完成：留在“今日已完成”
    if(!['completion','delete','defer','cancel','expired'].includes(action))return;
    const row=form.closest('.personal-side-row, .personal-overdue-row');
    if(!row)return;
    const section=row.closest('.personal-overdue-section');
    const counter=section?.querySelector('.personal-side-heading .muted-text');
    row.remove();
    if(counter&&/^\d+$/.test(counter.textContent.trim())){
      const left=Math.max(0,Number(counter.textContent)-1);
      counter.textContent=String(left);
      if(!left)section.querySelector('.personal-side-list')?.replaceChildren();
    }
  }
  function notifyOverlap(titles, action) {
    document.querySelector('.calendar-overlap-notice')?.remove();
    const unique = [...new Set(titles)];
    if (!unique.length) return;
    const notice = document.createElement('div');
    notice.className = 'calendar-overlap-notice';
    notice.setAttribute('role', 'status');
    notice.textContent = (action === 'edit' ? '修改后的日程与' : '新建的日程与')
      + unique.slice(0, 3).map(t => '「' + t + '」').join('、')
      + (unique.length > 3 ? '等安排' : '') + '有所重叠。';
    document.body.append(notice);
    setTimeout(() => notice.remove(), 4500);
  }
  // The server-rendered fallback redirects with the conflicting titles; show them once and clean the URL.
  function showServerOverlapNotice() {
    if (!location.search) return;
    const url = new URL(location.href);
    const titles = url.searchParams.getAll('overlap');
    if (!titles.length) return;
    notifyOverlap(titles, url.searchParams.get('overlap_action') === 'edit' ? 'edit' : 'create');
    url.searchParams.delete('overlap');
    url.searchParams.delete('overlap_action');
    history.replaceState(history.state, '', url.pathname + url.search + url.hash);
  }

  async function acceptOverlap(command, titles, confirmed) {
    // Overlaps are saved directly; the notice explains what was overlapped.
    command.confirm_overlap = command.action === 'edit' || confirmed || titles.length > 0;
    return true;
  }
  function formValues(form) {
    const values=new FormData(form),get=name=>String(values.get(name)||''),nullable=name=>get(name)||null;
    const flag=name=>values.has(name)?values.getAll(name).includes('true'):true;
    const zone=get('timezone')||'Asia/Shanghai';
    const instant=value=>{
      if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(value))throw Error('请选择有效日期和时间');
      return new Date(model.wallMs(value.slice(0,10),Number(value.slice(11,13))*60+Number(value.slice(14,16)),zone)).toISOString();
    };
    const event={title:get('title').trim(),type:get('event_type'),timezone:zone,
      start_at:instant(get('start_at')),end_at:instant(get('end_at')),
      skip_weekends:get('skip_weekends')==='true',workday_only:get('workday_only')==='true',
      repeat_weekdays:get('repeat_enabled')==='true'?values.getAll('repeat_weekdays').map(Number):[],
      reminder_offsets_minutes:values.getAll('reminder_offsets_minutes').map(Number),
      reminder_phone_enabled:flag('reminder_phone_enabled'),reminder_windows_enabled:flag('reminder_windows_enabled'),
      note:nullable('note'),position:nullable('position'),location_text:nullable('location_text'),location_url:nullable('location_url'),
      source:get('source')==='invitation'?'invitation':'manual',raw_text:get('raw_text'),
      platform:nullable('platform'),meeting_url:nullable('meeting_url'),source_idea_id:nullable('source_idea_id'),
      reference_links:values.getAll('reference_url').map((url,i)=>({url:String(url).trim(),title:String(values.getAll('reference_title')[i]||'').trim()})).filter(link=>link.url)};
    if(!event.title||event.title.length>200)throw Error('标题须为 1 至 200 个字符');
    if(event.end_at<=event.start_at)throw Error('结束时间必须晚于开始时间');
    if(get('repeat_enabled')==='true'&&!event.repeat_weekdays.length)throw Error('请选择重复的星期');
    if(event.repeat_weekdays.length){if(get('start_at').slice(0,10)!==get('end_at').slice(0,10))throw Error('重复任务不允许跨天');event.skip_weekends=false}
    return event;
  }
  async function requireSnapshot() {
    await hydrate();
    if(!snapshot && !await ensure())throw Error('尚未加载日程，联网加载一次后即可本地保存');
  }
  async function queueForm(form) {
    const path=new URL(formAction(form),location.href).pathname,match=path.match(/\/events\/([^/]+)\/(.+)$/);
    if (!match || match[2] === 'edit' || form.dataset?.completionForm !== undefined) await window.awesomeInterviewPrepareEventNote?.(form);
    await requireSnapshot();
    const data=new FormData(form),get=name=>String(data.get(name)||'');
    const id=crypto.randomUUID(),target=match?decodeURIComponent(match[1]):null;
    const [parent,day]=target?.split('~')||[],old=snapshot.events.find(e=>e.id===parent);
    const command={action:match?match[2].replaceAll('-','_'):'create',event_id:parent};
    if(day)command.occurrence_day=day;
    if(command.action==='overdue')command.action=get('action');
    if(command.action==='priority'){
      if(!old)throw Error('请先保存日程，再调整优先级');
      command.priority=readPriority(get('priority'));
      command.priority_scale=20;
    }
    let recoveredEventId, draftIds, overlapTitles;
    if(['create','edit'].includes(command.action)){
      command.event=formValues(form);
      if(data.has('priority')){
        command.event.priority=readPriority(get('priority'));
        command.priority_scale=20;
      }
      if(command.action==='create')command.event_id=await outbox.eventId(command.event.source_idea_id?`idea:${scope}:${command.event.source_idea_id}`:`calendar:${scope}:${id}`);
      const recovery=snapshot.outbox?.find(op=>op.state==='failed'&&op.command.event_id===command.event_id&&op.command.action==='create');
      if (recovery) {
        recoveredEventId = recovery.command.event_id;
        command.action = 'create';
        command.event.source_idea_id = recovery.command.event.source_idea_id;
        if (!command.event.source_idea_id) command.event_id = await outbox.eventId(`calendar:${scope}:${id}`);
      }
      if (command.action === 'edit') {
        if (!form.dataset.baseEvent) throw Error('编辑器版本已更新，请重新打开日程后保存。');
        command.base_event = JSON.parse(form.dataset.baseEvent);
      }
      if (form.dataset.draftIds) draftIds = JSON.parse(form.dataset.draftIds);
      const conflicts = model.conflictingEvents(snapshot.events, command.event, command.event_id);
      overlapTitles = conflicts.map(e => e.title);
      if (!await acceptOverlap(command, overlapTitles, !recoveredEventId && get('confirm_overlap') === 'true')) return null;
    }
    if(command.action==='completion'){
      command.completed=get('completed')==='true';
      if (command.completed && data.has('completion_note')) {
        const note = get('completion_note').trim();
        if (!note) throw Error('请填写完成注释或粘贴图片。');
        if (note.length > 100000) throw Error('完成注释过长，请精简后重试。');
        command.completion_note = note;
      }
      if(old?.repeat_weekdays?.length&&!command.occurrence_day)command.occurrence_day=model.parts(Date.now(),old.timezone).day;
    }
    if(command.action==='defer'){
      const value=get('end_at');command.end_at=new Date(model.wallMs(value.slice(0,10),Number(value.slice(11,13))*60+Number(value.slice(14,16)),old?.timezone)).toISOString();
      if(Date.parse(command.end_at)<Date.now()||Date.parse(command.end_at)<Date.parse(old?.end_at))throw Error('新结束时间不可早于原结束时间或当前时间');
    }
    const result = await enqueue(command,id,old,recoveredEventId,draftIds);
    if (overlapTitles?.length) notifyOverlap(overlapTitles, command.action);
    return result;
  }
  async function queuePriority(eventId, priority, order) {
    await requireSnapshot();
    const parent = eventId.split('~', 1)[0];
    const old = snapshot.events.find(event => event.id === parent);
    if (!old) throw Error('日程已不存在');
    const command = {action:'priority',event_id:parent,priority:readPriority(String(priority)),priority_scale:20};
    if (order) command.priority_order = order;
    await enqueue(command, crypto.randomUUID(), old);
  }
  async function enqueue(command,id,old,recoveredEventId,draftIds) {
    const op={id,command,created_at:new Date().toISOString(),state:'pending',attempts:0,next_attempt:0,
      title:command.event?.title||old?.title||'日程',closed_on:model.shift(model.parts(Date.now(),old?.timezone).day,1)};
    await updateState(state=>{
      if (draftIds) {
        const group = state.outbox.filter(item => item.state==='failed' && item.command.event_id===(recoveredEventId || command.event_id));
        if (JSON.stringify(group.map(item => item.id)) !== JSON.stringify(draftIds))
          throw Error('草稿已变更，请重新打开。');
        state.outbox = state.outbox.filter(item => !group.includes(item));
        state.outbox.push(op);
        for (const item of group) {
          if (item.command.event) continue;
          item.command.event_id = command.event_id;
          state.outbox.push({...item, state:'pending', attempts:0, next_attempt:0, status:undefined, error:''});
        }
      } else state.outbox.push(op);
      if(state.outbox.length>200)throw Error('待同步操作较多，请先联网同步后再继续');
      return state;
    });
    localError='';changed();engine.wake();
    return {event:snapshot.events.find(e=>e.id===command.event_id)||old};
  }
  async function showQueued(result) {
    if(location.pathname==='/my-schedule')await window.awesomeInterviewCalendarChanged?.();
    else {
      const selected=result.event?model.parts(Date.parse(result.event.start_at)).day:model.parts(Date.now()).day;
      const url=`/my-schedule?view=day&date_value=${selected}`;
      if(!window.awesomeInterviewNavigate?.(url))location.assign(url);
    }
  }
  function readPriority(value) {
    if (['low', 'normal', 'high'].includes(value)) return model.priorityNumber(value);
    const number = Number(value);
    if (!/^\d+$/.test(value) || number < 1 || number > 20) throw Error('优先级必须是 1 至 20 的整数');
    return number;
  }
  function showPriority(control, value) {
    if (!control) return;
    const input = control.querySelector('[name=priority]');
    input.value = value;
    input.setAttribute('value', value);
    control.querySelector('[data-priority-value]').textContent = value;
  }
  function lockPriority(container, effective) {
    if (!container) return;
    const note = container.ownerDocument.createElement('p');
    note.className = 'personal-priority-locked';
    note.dataset.priorityLocked = '';
    const value = container.ownerDocument.createElement('span');
    value.className = 'personal-priority-locked-value';
    value.textContent = `优先级 ${effective}`;
    note.append(value, ' 日程逼近结束日期，暂不允许调整优先级。');
    // Old cached templates predate the wrapper; replace the slider itself in that case.
    if (container.matches?.('[data-priority-field]')) container.replaceChildren(note);
    else container.replaceWith(note);
  }
  document.addEventListener('input', event => {
    const control = event.target.closest('[data-priority-control]');
    if (control) control.querySelector('[data-priority-value]').textContent = event.target.value;
  });
  async function eventPage(url) {
    const path=new URL(url,location.href).pathname,match=path.match(/^\/my-schedule\/events\/([^/]+)(\/edit)?$/);
    if(!match)return null;
    await hydrate();
    if (!snapshot && !await ensure()) return null;
    const target=decodeURIComponent(match[1]),[parent,day]=target.split('~');
    const draft = match[2] && outbox.failedDraft(snapshot, parent);
    if (draft?.conflict && !await pull()) throw Error('请联网读取其他设备的修改后再核对草稿。');
    const current = snapshot.events.find(event => event.id === parent);
    let e = draft?.event || current;
    if(!e)return null;
    if(match[2]){
      let base = draft?.base || current;
      if (draft?.conflict) {
        if (!current) throw Error('日程已删除，本机草稿仍保留。');
        const same = (key, a, b) => key === 'start_at' || key === 'end_at'
          ? Date.parse(a) === Date.parse(b) : JSON.stringify(a) === JSON.stringify(b);
        const conflicts = [];
        for (const key of Object.keys(outbox.editBase(base))) {
          if (same(key, e[key], base[key])) e[key] = current[key];
          else if (!same(key, current[key], base[key]) && !same(key, current[key], e[key]))
            conflicts.push(key + '（其他设备）' + JSON.stringify(current[key]) + '\n（本机）' + JSON.stringify(e[key]));
        }
        if (conflicts.length && !window.confirm(conflicts.join('\n')+'\n保留本机冲突字段继续编辑？取消可保留草稿。'))
          throw Error('草稿仍保留。');
        base = current;
      }
      const doc = model.localPage('local-event-form-template', '编辑日程 - Awesome Schedule', '/my-schedule');
      if (!doc) return null;
      const section = doc.querySelector('.personal-form-page'), form = section.querySelector('.personal-event-form');
      normalizeQuickDates(section);
      section.classList.add('personal-edit-workspace');
      // The cached template is shared with creation. Parsing starts a new event.
      section.querySelector('[data-invitation-form]')?.remove();
      section.querySelectorAll('[data-time-mode]').forEach(field => {
        field.dataset.timeMode = 'time';
        field.querySelector('[data-time-value]').dataset.timeRequired = '1';
      });
      const eventUrl = '/my-schedule/events/' + encodeURIComponent(parent);
      section.querySelector('h1').textContent = '编辑日程';
      form.action = eventUrl + '/edit';
      form.dataset.baseEvent = JSON.stringify(outbox.editBase(base));
      if (draft) form.dataset.draftIds = JSON.stringify(draft.ids);
      const set=(name,value)=>form.querySelectorAll(`[name="${name}"]`).forEach(node=>{
        if(node.type==='checkbox'){node.checked=Array.isArray(value)?value.map(String).includes(node.value):!!value;if(node.checked)node.setAttribute('checked','');else node.removeAttribute('checked')}
        else if(node.tagName==='SELECT'){[...node.options].forEach(option=>{if(option.value===String(value??''))option.setAttribute('selected','');else option.removeAttribute('selected')})}
        else{node.value=value??'';node.setAttribute('value',value??'');if(node.tagName==='TEXTAREA')node.textContent=value??'';}
      });
      const setSwitch=(name,value)=>{
        const enabled=value!==false;
        form.querySelectorAll(`input[type="checkbox"][name="${name}"]`).forEach(node=>{
          node.checked=enabled;
          if(enabled)node.setAttribute('checked','');else node.removeAttribute('checked');
        });
      };
      for(const name of ['title','timezone','note','position','location_text','location_url','source','raw_text','platform','meeting_url','source_idea_id'])set(name,e[name]);
      set('event_type',e.type);set('skip_weekends',e.skip_weekends);set('workday_only',e.workday_only);set('repeat_enabled',!!e.repeat_weekdays?.length);set('repeat_weekdays',e.repeat_weekdays||[]);set('reminder_offsets_minutes',e.reminder_offsets_minutes||[]);
      setSwitch('reminder_phone_enabled',e.reminder_phone_enabled);setSwitch('reminder_windows_enabled',e.reminder_windows_enabled);
      const auto = model.autoPriority(e, Date.now());
      if (auto) lockPriority(form.querySelector('[data-priority-field]') || form.querySelector('[data-priority-control]'), auto);
      else showPriority(form.querySelector('[data-priority-control]'), model.priorityNumber(e.priority,e.priority_scale??100));
      for(const name of ['start_at','end_at']){const p=model.parts(Date.parse(e[name]),e.timezone);set(name,p.day+'T'+String(Math.floor(p.minutes/60)).padStart(2,'0')+':'+String(p.minutes%60).padStart(2,'0'))}
      const rows=section.querySelector('[data-reference-rows]'),template=rows?.querySelector('[data-reference-row]')?.cloneNode(true);
      if(rows&&template){rows.replaceChildren();for(const link of e.reference_links?.length?e.reference_links:[{title:'',url:''}]){const row=template.cloneNode(true);row.querySelector('[name=reference_title]').setAttribute('value',link.title||'');row.querySelector('[name=reference_url]').setAttribute('value',link.url||'');rows.append(row)}}
      let csrfInput=form.querySelector('[name=csrf_token]');if(!csrfInput){csrfInput=document.createElement('input');csrfInput.type='hidden';csrfInput.name='csrf_token';form.append(csrfInput)}csrfInput.setAttribute('value',csrf());
      section.querySelector('[data-workspace-save]').textContent = '保存修改';
      section.querySelector('[data-workspace-cancel]').href = eventUrl;
      const deletion = section.querySelector('[data-workspace-delete]');
      deletion.action = eventUrl + '/delete';
      const deleteToken = deletion.querySelector('[name=csrf_token]');
      if (deleteToken) deleteToken.value = csrf();
      deletion.hidden = false;
      return section;
    }
    const esc=model.esc,safeLink=value=>{try{const url=new URL(value);return ['https:','http:'].includes(url.protocol)?esc(url.href):''}catch{return ''}};
    const completionNote = day && e.repeat_weekdays?.length
      ? e.repeat_completions?.[day] && e.repeat_completion_notes?.[day]
      : e.completed_at && e.completion_note;
    const priority = model.priorityNumber(e.priority,e.priority_scale??100);
    const auto = model.autoPriority(e, Date.now());
    let priorityField;
    if (auto) priorityField = `<p class="personal-priority-locked"><span class="personal-priority-locked-value">优先级 ${auto}</span> 日程逼近结束日期，暂不允许调整优先级。</p>`;
    else {
      const control = document.querySelector('#local-event-form-template')?.content.querySelector('[data-priority-control]')?.cloneNode(true);
      showPriority(control, priority);
      priorityField = control ? `<form class="personal-priority-form" action="/my-schedule/events/${encodeURIComponent(parent)}/priority" method="post"><input type="hidden" name="csrf_token" value="${esc(csrf())}">${control.outerHTML}<button class="btn secondary small" type="submit">保存优先级</button></form>` : priority;
    }
    const deleteForm = `<form class="personal-detail-delete" action="/my-schedule/events/${encodeURIComponent(parent)}/delete" method="post"><input type="hidden" name="csrf_token" value="${esc(csrf())}"><button class="btn secondary small personal-delete-button" type="submit" data-delete-confirm>删除日程</button></form>`;
    let start=e.start_at,end=e.end_at;
    if(day&&e.repeat_weekdays?.length){const a=model.parts(Date.parse(start),e.timezone),b=model.parts(Date.parse(end),e.timezone);start=new Date(model.wallMs(day,a.minutes,e.timezone)).toISOString();end=new Date(model.wallMs(day,b.minutes,e.timezone)).toISOString()}
    const date=value=>{const p=model.parts(Date.parse(value));return p.day+' '+String(Math.floor(p.minutes/60)).padStart(2,'0')+':'+String(p.minutes%60).padStart(2,'0')};
    return `<section class="card personal-form-page"${e.repeat_weekdays?.length?' data-repeat-event':''}><div class="personal-event-summary"><span class="personal-type-pill">${esc({personal:'个人事项',meeting:'普通会议',interview:'面试',exam:'笔试',course:'课程',recruiting:'招聘活动'}[e.type])}</span><div class="personal-event-title-row"><h1>${esc(e.title)}</h1>${deleteForm}</div>${e.expired_unfinished_at?'<p class="personal-repeat-stats">过期未完成</p>':''}<dl><div><dt>时间</dt><dd>${date(start)} — ${date(end)}</dd></div>`+
      `<div><dt>优先级</dt><dd>${priorityField}</dd></div>`+
      (e.room_number?`<div><dt>会议号</dt><dd>${esc(e.room_number)}</dd></div>`:'')+
      (safeLink(e.meeting_url)?`<div><dt>会议链接</dt><dd><a class="btn" href="${safeLink(e.meeting_url)}" target="_blank" rel="noopener noreferrer">点击入会</a></dd></div>`:'')+
      (e.location_text||safeLink(e.location_url)?`<div><dt>地点</dt><dd>${esc(e.location_text||'')} ${safeLink(e.location_url)?`<a href="${safeLink(e.location_url)}" target="_blank" rel="noopener noreferrer">查看地图</a>`:''}</dd></div>`:'')+
      (e.reference_links?.length?'<div><dt>参考资料</dt><dd><ol class="personal-reference-list">'+e.reference_links.filter(link=>safeLink(link.url)).map((link,i)=>`<li><a href="${safeLink(link.url)}" target="_blank" rel="noopener noreferrer">${esc(link.title||'参考资料 '+(i+1))}</a><span>${esc(new URL(link.url).hostname)} · 新窗口打开</span></li>`).join('')+'</ol></dd></div>':'')+
      `<div><dt>备注</dt><dd class="personal-summary-note">${esc(e.note||'未填写')}</dd></div>`+
      (completionNote ? `<div><dt>完成注释</dt><dd class="personal-summary-note">${esc(completionNote)}</dd></div>` : '')+
      `</dl><div class="settings-actions"><a class="btn" href="/my-schedule/events/${parent}/edit">编辑日程</a><a class="btn secondary" href="/my-schedule">返回日程表</a></div>`+
      (e.repeat_weekdays?.length&&!e.repeat_closed_on?`<form action="/my-schedule/events/${parent}/close-repeat" method="post"><button class="btn secondary" type="submit">关闭该重复任务</button></form>`:'')+'</div></section>';
  }
  document.addEventListener('click', event => {
    const trigger = event.target.closest('[data-complete-note]');
    if (!trigger) return;
    const dialog = document.getElementById('completion-note-template').content.querySelector('dialog').cloneNode(true);
    const form = dialog.querySelector('form');
    form.action = trigger.form.action;
    dialog.querySelector('[data-completion-title]').textContent =
      trigger.closest('.personal-side-row, .personal-overdue-row').querySelector('strong').textContent;
    dialog.querySelector('[data-cancel]').onclick = () => { if (!form.dataset.calendarSaving) dialog.close(); };
    dialog.oncancel = e => { if (form.dataset.calendarSaving) e.preventDefault(); };
    const initialize = () => document.dispatchEvent(new Event('personal:completion-dialog'));
    dialog.onclose = () => {dialog.remove(); initialize();};
    document.body.append(dialog);
    dialog.showModal();
    initialize();
  });
  // Gate logout before any other submit handler can clear private stores.
  let checkingLogout = false, approvedLogout = null;
  document.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.matches('form[action="/auth/logout"]') || event.defaultPrevented) return;
    if (approvedLogout === form) {forget(); return;}
    event.preventDefault();
    event.stopImmediatePropagation();
    if (checkingLogout) return;
    checkingLogout = true;
    try {
      let warning;
      const ideas = window.awesomeInterviewIdeaData;
      try {
        const [saved, pendingIdeas] = await Promise.all([stored('get'), ideas?.hasStoredPending?.()]);
        if (snapshot?.outbox?.length || saved?.outbox?.length || pendingIdeas || ideas?.hasPending())
          warning = '仍有未同步的日程、点子修改或失败草稿。';
      } catch {warning = '无法检查本机待同步修改。';}
      if (warning && !window.confirm(warning + '退出会清除本机数据，确认退出吗？')) return;
      approvedLogout = form;
      form.requestSubmit();
    } finally {checkingLogout = false; approvedLogout = null;}
  }, true);
  document.addEventListener('submit',async event=>{
    const form=event.target;
    if(event.defaultPrevented||!handlesMutation(form,event.submitter)||form.closest('[data-event-dialog]'))return;
    event.preventDefault();event.stopImmediatePropagation();
    if(form.dataset.calendarSaving)return;form.dataset.calendarSaving='1';
    const button=event.submitter||form.querySelector('button[type=submit], button:not([type])');if(button)button.disabled=true;
    let error=form.querySelector('[data-calendar-save-error]');
    if(!error){error=document.createElement('p');error.dataset.calendarSaveError='';error.setAttribute('role','alert');form.append(error)}error.textContent='';
    try{
      const result=await queueForm(form);if(!result)return;
      reflectLocalRow(form);
      form.closest('dialog')?.close();
      await showQueued(result);
    }catch(reason){localError=reason.name==='QuotaExceededError'?'浏览器存储空间不足，本次修改未保存，请释放空间后重试。':reason.message||'本地保存失败，已保留输入内容。';error.textContent=localError;statusUI()}
    finally{delete form.dataset.calendarSaving;if(button)button.disabled=false}
  });
  function changed(broadcast=true) {
    document.dispatchEvent(new CustomEvent('personal:calendar-mutated'));
    if(broadcast)channel?.postMessage({type:'state',user_id:scope});
    statusUI();
  }
  let repaintTimer;
  function synced() {
    changed();clearTimeout(repaintTimer);
    repaintTimer=setTimeout(()=>{if(!document.querySelector('dialog[open]'))void window.awesomeInterviewCalendarChanged?.()},50);
  }
  const engine=new outbox.SyncEngine({
    read:async()=>{const saved=await stored('get');return saved?.user_id===scope?saved:snapshot},
    update:updateState,notify:synced,online:()=>navigator.onLine!==false,
    lock:fn=>navigator.locks?navigator.locks.request('calendar-sync:'+scope,fn):fn(),
    notice:({action,titles})=>notifyOverlap(titles,action),
    send:async op=>{
      const session = await database?.session();
      if (session?.status) return session;
      const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),15000);
      try{
        if (op.command.action === 'create' && op.command.event?.source_idea_id) {
          const blocked = await window.awesomeInterviewIdeaData?.flushForIdea(op.command.event.source_idea_id);
          if (blocked) return blocked;
        }
        const command = op.command.priority_scale === undefined
          && (op.command.priority !== undefined || op.command.event?.priority !== undefined)
          ? {...op.command, priority_scale:100} : op.command;
        const response=await fetch('/my-schedule/calendar-sync/'+op.id,{method:'POST',credentials:'same-origin',cache:'no-store',signal:abort.signal,
          headers:{'Content-Type':'application/json',Accept:'application/json','X-CSRF-Token':session?.token ?? csrf()},body:JSON.stringify(command)});
        if(response.redirected&&new URL(response.url).pathname.startsWith('/auth/'))return {status:401};
        const body=await response.json().catch(()=>null);
        database?.report(response, body);
        return {status:response.status,body};
      }finally{clearTimeout(timer)}
    }
  });
  document.addEventListener('awesome-interview:session-expired',()=>{
    engine.stop();
    controller?.abort();
    localError='登录已过期，本机待同步修改已保留，请重新登录后同步。';
    statusUI();
  });
  channel?.addEventListener('message',async event=>{
    if(event.data?.type==='logout'&&event.data.user_id===scope)forget(false);
    else if(event.data?.type==='state'&&event.data.user_id===scope&&!stopped){generation++;controller?.abort();pending=null;snapshot=await stored('get');changed(false);engine.wake();if(!document.querySelector('dialog[open]'))void window.awesomeInterviewCalendarChanged?.()}
  });
  window.addEventListener('online',()=>{void updateState(state=>{state.outbox.filter(op=>op.state==='pending').forEach(op=>op.next_attempt=0);return state}).then(()=>engine.wake(0)).catch(()=>{})});
  function statusUI() {
    const toolbar=document.querySelector('.calendar-workspace-subtoolbar');
    if(!toolbar)return;
    let status=document.querySelector('[data-calendar-outbox-status]');
    if(!status){status=document.createElement('div');status.dataset.calendarOutboxStatus='';status.className='calendar-outbox-status';status.setAttribute('role','status');toolbar.after(status)}
    status.replaceChildren();
    const queue=snapshot?.outbox||[];status.hidden=!queue.length&&!localError;
    if(localError){const error=document.createElement('p');error.textContent=localError;error.setAttribute('role','alert');status.append(error)}
    if(!queue.length)return;
    const pending=queue.filter(outbox.active),failed=queue.filter(op=>op.state==='failed');
    const label=document.createElement('span');
    if (pending.length) {
      label.textContent = pending[0].error || `已保存到本机，${pending.length} 项待同步${navigator.onLine===false?'（离线）':''}。`;
      status.append(label);
    }
    if(engine.stopped || pending.some(op=>op.state==='auth')){const login=document.createElement('a');login.className='btn secondary';login.href='/auth/login';login.textContent='重新登录';status.append(login)}
    const displayed = new Set();
    for(const op of failed){
      // Only the rejected head can be retried. Its dependent edits share a draft.
      if (displayed.has(op.command.event_id)) continue;
      displayed.add(op.command.event_id);
      const row=document.createElement('div'),text=document.createElement('span');text.textContent=`${op.title}：${op.error}，已恢复同步前状态。`;row.append(text);
      const button=(label,fn)=>{const b=document.createElement('button');b.className='btn secondary';b.type='button';b.textContent=label;b.onclick=async()=>{try{await fn()}catch(error){localError=error.message||'本地保存失败';statusUI()}};row.append(b)};
      if (op.status !== 412) button('重试',async()=>{
        const retry = op.status === 409
          ? await outbox.retryPlan(op, scope, crypto.randomUUID())
          : s => {
            for (const item of s.outbox.filter(x => x.state === 'failed' && x.command.event_id === op.command.event_id)) {
              Object.assign(item, {state: 'pending', next_attempt: 0, attempts: 0, error: ''});
            }
            return s;
          };
        await updateState(retry);
        changed();
        void window.awesomeInterviewCalendarChanged?.();
        engine.wake(0);
      });
      if(failed.some(item=>item.command.event_id===op.command.event_id&&item.command.event))button('修改草稿',()=>window.awesomeInterviewOpenEvent?.('/my-schedule/events/'+op.command.event_id+'/edit'));
      button('放弃本次更改',async()=>{await updateState(s=>{s.outbox=s.outbox.filter(x=>x.command.event_id!==op.command.event_id);return s});changed();void window.awesomeInterviewCalendarChanged?.()});status.append(row);
    }
  }
  let initialProjection=false,initialLoadDone=false;
  function init() {
    showServerOverlapNotice();
    const toolbar=document.querySelector('.calendar-toolbar-end');
    if(toolbar&&!toolbar.querySelector('[data-calendar-sync]')){
      const button=document.createElement('button');button.type='button';button.className='btn secondary';button.dataset.calendarSync='';button.textContent='同步';button.title='从服务器同步最新日程';
      button.onclick=async()=>{button.disabled=true;button.textContent='同步中';try{if(snapshot?.outbox?.some(op=>op.state==='pending'))await updateState(s=>{s.outbox.filter(op=>op.state==='pending').forEach(op=>op.next_attempt=0);return s});await engine.flush();if(!snapshot?.outbox?.length)await ensure(true);await window.awesomeInterviewCalendarChanged?.()}catch(error){localError=error.message||'同步失败';statusUI()}finally{button.disabled=false;button.textContent='同步'}};toolbar.append(button);
    }
    if(location.pathname==='/my-schedule'||location.pathname==='/my-schedule/experiences/plaza'){
      if(initialLoadDone){statusUI();engine.wake();return}
      initialLoadDone=true;
      void ensure().then(()=>{
      statusUI();engine.wake();
      if(location.pathname==='/my-schedule'&&!initialProjection){initialProjection=true;if(snapshot?.outbox?.length)void window.awesomeInterviewCalendarChanged?.()}
      });
    }
  }
  window.awesomeInterviewCalendarData={page,newPage,ensure,refresh,refreshFromNotification,applyMutation,handlesMutation,forget,queueForm,queuePriority,showQueued,eventPage,reflectLocalRow,formValues,snapshot:()=>snapshot};
  document.addEventListener('personal:database-restored',()=>{
    lastRefresh=-Infinity;
    engine.wake(0);
    void refresh();
  });
  let hiddenSince = null;
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {hiddenSince = Date.now(); return;}
    if (hiddenSince !== null && Date.now() - hiddenSince >= 60000 && location.pathname === '/my-schedule') void refresh();
    if (notificationRepaintPending && !stopped) repaintNotification();
    hiddenSince = null;
  });
  window.addEventListener('online', () => {if (location.pathname === '/my-schedule') void refresh();});
  document.addEventListener('personal:navigated',init);
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
