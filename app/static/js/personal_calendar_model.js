/* Calendar projections are pure functions: no HTTP, storage, or mutation of server data. */
(() => {
  const DAY = 86400000, ZONE = 'Asia/Shanghai', formats = new Map();
  const labels = {interview:'面试',exam:'笔试',course:'课程',recruiting:'招聘活动',meeting:'普通会议',personal:'个人事项'};
  const priorityNumber = (priority, scale = 20) => {
    if (Number.isInteger(priority) && priority >= 1 && priority <= scale) {
      return scale === 100 ? Math.ceil(priority / 5) : priority;
    }
    return priority === 'high' ? 18 : priority === 'low' ? 1 : 10;
  };
  // Deadline affects only background. Use the full end, never a day segment's clipped end.
  function deadlineTone(remaining) {
    if (!Number.isFinite(remaining)) return '';
    if (remaining <= 3600000) return 'imminent';
    if (remaining <= 6 * 3600000) return 'urgent';
    if (remaining <= 24 * 3600000) return 'today';
    return remaining <= 72 * 3600000 ? 'soon' : '';
  }
  const AUTO_PRIORITY_THRESHOLDS = [[1,30],[2,29],[3,28],[6,27],[12,26],[18,25],[24,24],[36,23],[48,22],[72,21]];
  function autoPriorityFromRemaining(remaining) {
    if (!Number.isFinite(remaining)) return null;
    for (const [hours, priority] of AUTO_PRIORITY_THRESHOLDS) if (remaining <= hours * 3600000) return priority;
    return null;
  }
  // Display-only priority 21-30; repeats, completed, cancelled and expired tasks keep the manual value.
  function autoPriority(event, now) {
    if (event.completed_at || event.cancelled_at || event.expired_unfinished_at || event.deleted_at || event.repeat_weekdays?.length || String(event.id).includes('~')) return null;
    const end = Number.isFinite(event.end) ? event.end : Date.parse(event.end_at);
    if (!Number.isFinite(end)) return null;
    return autoPriorityFromRemaining(end - now);
  }
  function effectivePriority(event, now) {
    return autoPriority(event, now) ?? priorityNumber(event.priority, event.priority_scale ?? 20);
  }
  function deadlineAttributes(event, now) {
    if (event.completed_at || event.cancelled_at || event.expired_unfinished_at || event.deleted_at || event.repeat_weekdays?.length || String(event.id).includes("~") || !Number.isFinite(event.end))
      return '';
    return ` data-deadline-at="${event.end}" data-deadline-tone="${deadlineTone(event.end - now)}"`;
  }
  function refreshDeadlineTones(root, now = Date.now()) {
    for (const card of root.querySelectorAll('[data-deadline-at]')) {
      const remaining = Number(card.dataset.deadlineAt) - now;
      const tone = deadlineTone(remaining);
      if (card.dataset.deadlineTone !== tone) card.dataset.deadlineTone = tone;
      if (card.dataset.manualPriority === undefined && card.dataset.priority === undefined) continue;
      const auto = autoPriorityFromRemaining(remaining);
      const manual = Number(card.dataset.manualPriority) || 10;
      const effective = auto ?? manual;
      if (card.dataset.priority !== String(effective)) card.dataset.priority = String(effective);
      if (auto != null) {
        if (card.dataset.autoPriority !== '1') card.dataset.autoPriority = '1';
      } else if (card.dataset.autoPriority !== undefined) {
        delete card.dataset.autoPriority;
      }
      const line = card.querySelector?.('.event-priority-line');
      if (line) line.textContent = `优先级 ${effective}`;
      else if (card.childNodes?.length === 1 && card.firstChild?.nodeType === 3) {
        card.firstChild.textContent = card.firstChild.textContent.replace(/优先级 \d+/, `优先级 ${effective}`);
      }
      for (const name of ['aria-label', 'title']) {
        const value = card.getAttribute?.(name);
        if (value && /优先级 \d+/.test(value)) card.setAttribute(name, value.replace(/优先级 \d+/, `优先级 ${effective}`));
      }
    }
  }
  const effectiveOf = e => e.effective_priority ?? priorityNumber(e.priority);
  const manualOf = e => priorityNumber(e.priority);
  const priorityAttribute = e => ` data-priority="${effectiveOf(e)}" data-manual-priority="${manualOf(e)}" data-priority-order="${esc(e.priority_order)}"${e.auto_priority != null ? ' data-auto-priority="1"' : ''}`;
  const priorityStyle = e => `--event-priority:${manualOf(e)};`;
  const priorityText = e => ` · 优先级 ${effectiveOf(e)}`;
  const esc = text => String(text ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const shift = (day, n) => new Date(Date.parse(day+'T00:00:00Z')+n*DAY).toISOString().slice(0,10);
  const weekday = day => (new Date(day+'T00:00:00Z').getUTCDay()+6)%7;
  const weekdayName = day => `星期${'一二三四五六日'[weekday(day)]}`;
  const hm = minutes => `${String(Math.floor(minutes/60)).padStart(2,'0')}:${String(minutes%60).padStart(2,'0')}`;
  function parts(ms, zone=ZONE) {
    if(!formats.has(zone)) formats.set(zone,new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}));
    const p=Object.fromEntries(formats.get(zone).formatToParts(ms).map(p=>[p.type,p.value]));
    return {day:`${p.year}-${p.month}-${p.day}`, minutes:Number(p.hour)*60+Number(p.minute)};
  }
  function wallMs(day, minutes, zone=ZONE) {
    if(zone===ZONE) return Date.parse(`${day}T${hm(minutes)}:00+08:00`);
    const target=Date.parse(day+'T00:00:00Z')+minutes*60000;
    const offsets=new Set([-36,0,36].map(h=>{const ms=target+h*3600000,p=parts(ms,zone);return Date.parse(p.day+'T00:00:00Z')+p.minutes*60000-ms}));
    const candidates=[...offsets].map(offset=>target-offset);
    const exact=candidates.filter(ms=>{const p=parts(ms,zone);return p.day===day&&p.minutes===minutes});
    // ZoneInfo's fold=0 chooses the earlier fall-back occurrence and pre-gap offset.
    return exact.length?Math.min(...exact):Math.max(...candidates);
  }
  function repeatsOn(event, day, first) {
    return day >= first && (!event.repeat_closed_on || day < event.repeat_closed_on)
      && event.repeat_weekdays.includes(weekday(day));
  }
  function rangesOverlap(proposed, start, end, skipWeekends = false) {
    start = Math.max(proposed.start, start);
    end = Math.min(proposed.end, end);
    if (start >= end) return false;
    if (!proposed.skipWeekends && !skipWeekends) return true;
    const first = parts(start).day;
    for (let offset = 0; offset < 7; offset++) {
      const day = shift(first, offset);
      if (wallMs(day, 0) >= end) break;
      if (weekday(day) < 5) return true;
    }
    return false;
  }
  function conflictingEvents(events, proposed, eventId) {
    const interval = e => ({start: Date.parse(e.start_at), end: Date.parse(e.end_at), skipWeekends: e.skip_weekends});
    const window = interval(proposed);
    return events.filter(event => {
      if (event.id === eventId || event.cancelled_at || event.expired_unfinished_at || event.deleted_at) return false;
      // Always expand the series in the single event's window.
      if (proposed.repeat_weekdays?.length && !event.repeat_weekdays?.length)
        return !event.completed_at && activeOverlap(interval(event), proposed);
      return activeOverlap(window, event);
    });
  }
  function activeOverlap(proposed, event) {
    const start = Date.parse(event.start_at), end = Date.parse(event.end_at);
    if (!event.repeat_weekdays?.length) {
      return !event.completed_at && rangesOverlap(proposed, start, end, event.skip_weekends);
    }

    const zone = event.timezone || ZONE, from = parts(start, zone), to = parts(end, zone);
    const windowStart = parts(proposed.start, zone).day, last = parts(proposed.end, zone).day;
    const first = windowStart > from.day ? windowStart : from.day;
    const span = (Date.parse(last + 'T00:00:00Z') - Date.parse(first + 'T00:00:00Z')) / DAY;
    const firstWeekday = weekday(first);
    const startRemainder = ((start % 60000) + 60000) % 60000;
    const endRemainder = ((end % 60000) + 60000) % 60000;
    for (const dayOfWeek of event.repeat_weekdays) {
      if (proposed.skipWeekends && zone === ZONE && dayOfWeek >= 5) continue;
      for (let offset = (dayOfWeek - firstWeekday + 7) % 7; offset <= span; offset += 7) {
        const day = shift(first, offset);
        if (event.repeat_closed_on && day >= event.repeat_closed_on) break;
        if (event.repeat_completions?.[day]) continue;
        if (rangesOverlap(proposed, wallMs(day, from.minutes, zone) + startRemainder,
          wallMs(day, to.minutes, zone) + endRemainder)) return true;
      }
    }
    return false;
  }
  function scheduledCount(first,last,days) {
    if(last<first)return 0;
    const count=Math.round((Date.parse(last+'T00:00:00Z')-Date.parse(first+'T00:00:00Z'))/DAY)+1;
    let total=Math.floor(count/7)*days.length;
    for(let i=0;i<count%7;i++)if(days.includes((weekday(first)+i)%7))total++;
    return total;
  }
  function repeatStats(event, day, now) {
    const zone=event.timezone||ZONE,start=parts(Date.parse(event.start_at),zone),end=parts(Date.parse(event.end_at),zone),today=parts(now,zone).day;
    const until=day<today?day:today, completions=event.repeat_completions||{};
    const pastToday=wallMs(today,end.minutes,zone)<now;
    const past=until===today&&!pastToday?shift(until,-1):until;
    const count=scheduledCount(start.day,past,event.repeat_weekdays);
    const completed=Object.keys(completions).filter(d=>d>=start.day&&d<=past&&event.repeat_weekdays.includes(weekday(d))).length;
    let streak=0,cursor=until;
    if(cursor===today&&!pastToday&&!completions[cursor])cursor=shift(cursor,-1);
    while(cursor>=start.day) {
      if(event.repeat_weekdays.includes(weekday(cursor))){if(!completions[cursor])break;streak++;}
      cursor=shift(cursor,-1);
    }
    return {repeat_streak:streak,repeat_missed:Math.max(0,count-completed)};
  }
  function datesFor(selected,view) {
    if(view==='day')return [selected];
    const first=view==='week'?shift(selected,-weekday(selected)):selected.slice(0,7)+'-01';
    const start=view==='week'?first:shift(first,-weekday(first));
    return Array.from({length:view==='week'?7:42},(_,i)=>shift(start,i));
  }
  function project(snapshot, selected, view='day', now=Date.now()) {
    const dates=datesFor(selected,view),today=parts(now).day, needed=new Set();
    for(const d of [...dates,...Array.from({length:8},(_,i)=>shift(today,i))]) for(let n=-2;n<=2;n++)needed.add(shift(d,n));
    const syncing = new Set((snapshot.outbox || [])
      .filter(op => op.state !== 'failed' && op.command.action === 'create' && op.command.event?.source_idea_id)
      .map(op => op.command.event_id));
    const expanded=[];
    const firstVisible = wallMs(dates[0], 0), afterVisible = wallMs(dates.at(-1), 0) + DAY;
    const todayStart = wallMs(today, 0);
    for (const event of snapshot.events) {
      // Old completed items outside the grid cannot appear in today's sidebar either.
      if (view === 'month' && !event.repeat_weekdays?.length && (event.cancelled_at || event.expired_unfinished_at ||
          (event.completed_at && Date.parse(event.completed_at) < todayStart)) &&
          (Date.parse(event.end_at) <= firstVisible || Date.parse(event.start_at) >= afterVisible)) continue;
      const source = {...event, priority: priorityNumber(event.priority, event.priority_scale ?? 100),
        priority_scale: 20, awaiting_sync: syncing.has(event.id)};
      if(!source.repeat_weekdays?.length){expanded.push({...source,start:Date.parse(source.start_at),end:Date.parse(source.end_at)});continue;}
      const zone=source.timezone||ZONE,a=parts(Date.parse(source.start_at),zone),b=parts(Date.parse(source.end_at),zone);
      for(const day of needed) {
        if (!repeatsOn(source, day, a.day)) continue;
        expanded.push({...source,id:`${source.id}~${day}`,start:wallMs(day,a.minutes,zone),end:wallMs(day,b.minutes,zone),
          completed_at:source.repeat_completions?.[day]||null,...repeatStats(source,day,now)});
      }
    }
    expanded.sort((a,b)=>a.start-b.start||a.id.localeCompare(b.id));
    for (const item of expanded) {
      item.auto_priority = autoPriority(item, now);
      item.effective_priority = item.auto_priority ?? priorityNumber(item.priority);
    }
    function segment(event,day) {
      const start=wallMs(day,0),end=start+DAY;
      if(event.skip_weekends&&weekday(day)>=5||event.start>=end||event.end<=start)return null;
      let a=Math.max(start,event.start),b=Math.min(end,event.end);
      if(event.workday_only){a=Math.max(a,wallMs(day,Number(snapshot.workday_start.slice(0,2))*60+Number(snapshot.workday_start.slice(3))));b=Math.min(b,wallMs(day,Number(snapshot.workday_end.slice(0,2))*60+Number(snapshot.workday_end.slice(3))));}
      if(a>=b)return null;
      return {...event,startMin:(a-start)/60000,endMin:(b-start)/60000,before:event.start<start,after:event.end>end};
    }
    return {dates,today,expanded,segment,now,selected,view};
  }
  // Short slots shrink their title and drop secondary lines instead of clipping it.
  // The CSS class names below are shared with personal_calendar_workspace.css.
  const SHORT_PLANS = [
    {limit: 30, className: 'is-short', titleSize: 10, titleLines: 1, showTime: false, showMeta: false, showPriority: false},
    {limit: 45, className: 'is-compact', titleSize: 12, titleLines: 2, showTime: true, showMeta: false, showPriority: false},
    {limit: 60, className: 'is-medium', titleSize: 12.5, titleLines: 2, showTime: true, showMeta: false, showPriority: true},
    {limit: 90, className: 'is-brief', titleSize: 13, titleLines: 2, showTime: true, showMeta: true, showPriority: true},
  ];
  function shortEventPlan(minutes) {
    if (!Number.isFinite(minutes) || minutes <= 0) return null;
    return SHORT_PLANS.find(plan => minutes < plan.limit) ?? null;
  }
  const densityClass = minutes => shortEventPlan(minutes)?.className ?? '';
  const classes=e=>{const density=densityClass(e.endMin-e.startMin);return `type-${esc(e.type)}${e.repeat_weekdays?.length?' is-repeating':''}${e.completed_at?' is-completed':''}${e.cancelled_at?' is-cancelled':''}${e.expired_unfinished_at?' is-expired':''}${density?' '+density:''}`;};
  const agendaClasses=e=>`type-${esc(e.type)}${e.repeat_weekdays?.length?' is-repeating':''}${e.completed_at?' is-completed':''}${e.cancelled_at?' is-cancelled':''}${e.expired_unfinished_at?' is-expired':''}`;
  const url=e=>`/my-schedule/events/${encodeURIComponent(e.id)}`;
  const nav=(view,day,more=false)=>`/my-schedule?view=${view}&amp;date_value=${day}${more?'&amp;show_all=1':''}`;
  const title=e=>esc(e.title)+(e.cancelled_at?' · 已废除':'')+(e.expired_unfinished_at?' · 过期未完成':'')+(e.awaiting_sync?' · 待同步':'');
  function summaries(ctx,days) {
    const items=ctx.expanded.filter(e=>!e.deleted_at&&parts(e.start).day!==parts(e.end-1).day).map(e=>({e,indexes:days.map((d,i)=>ctx.segment(e,d)?i:-1).filter(i=>i>=0)})).filter(x=>x.indexes.length);
    if(!items.length)return '';
    return `<div class="calendar-cross-summary" style="--summary-cols:${days.length}"><span class="calendar-cross-label">跨天</span>`+items.map(({e,indexes},i)=>`<a class="calendar-cross-item ${classes(e)}"${priorityAttribute(e)}${deadlineAttributes(e,ctx.now)} style="${priorityStyle(e)}grid-column:${Math.min(...indexes)+1}/${Math.max(...indexes)+2};grid-row:${i+1}" href="${url(e)}">${title(e)}${priorityText(e)} · ${parts(e.start).day.slice(5)}—${parts(e.end).day.slice(5)}</a>`).join('')+'</div>';
  }
  // Same contract as the server's _assign_entry_columns: overlapping events always get
  // distinct lanes, and priority only decides who is placed first (leftmost).
  function assignDayColumns(items) {
    const recurring = items.filter(e => e.repeat_weekdays?.length || e.id.includes('~'));
    const ordinary = items.filter(e => !recurring.includes(e));
    assignGroupColumns(ordinary);
    assignGroupColumns(recurring);
    if (recurring.length) {
      const total = Math.max(0, ...ordinary.map(e => e.columns)) + Math.max(...recurring.map(e => e.columns));
      for (const e of ordinary) e.columns = total;
      for (const e of recurring) {
        e.column = total + 1 - e.column;
        e.columns = total;
      }
    }
    return items;
  }
  function assignGroupColumns(items) {
    const ordered = items.slice().sort((a, b) => a.startMin - b.startMin
      || (b.endMin - b.startMin) - (a.endMin - a.startMin) || a.id.localeCompare(b.id));
    const clusters = [];
    let current = [], currentEnd = null;
    for (const item of ordered) {
      if (current.length && item.startMin >= currentEnd) {
        clusters.push(current);
        current = [];
        currentEnd = null;
      }
      current.push(item);
      currentEnd = currentEnd === null ? item.endMin : Math.max(currentEnd, item.endMin);
    }
    if (current.length) clusters.push(current);
    for (const cluster of clusters) {
      const lanes = [];
      const sorted = cluster.slice().sort((a, b) => (effectiveOf(b) - effectiveOf(a))
        || (manualOf(b) - manualOf(a))
        || ((a.priority_order || '') < (b.priority_order || '') ? -1
          : (a.priority_order || '') > (b.priority_order || '') ? 1 : 0));
      for (const item of sorted) {
        let first = 0;
        lanes.forEach((lane, index) => {
          if (lane.some(entry => entry.start < item.endMin && item.startMin < entry.end && entry.priority > effectiveOf(item)))
            first = Math.max(first, index + 1);
        });
        let lane = first;
        while (lane < lanes.length && lanes[lane].some(entry => entry.start < item.endMin && item.startMin < entry.end))
          lane += 1;
        if (lane === lanes.length) lanes.push([]);
        lanes[lane].push({start: item.startMin, end: item.endMin, priority: effectiveOf(item)});
        item.column = lane + 1;
      }
      for (const item of cluster) item.columns = lanes.length;
    }
    return items;
  }
  // The server renders the agenda list next to the time grid; the local render must
  // keep it so narrow (agenda-only) layouts survive client navigation.
  function agendaHTML(items, ctx) {
    const cards = items.map(e => {
      const zone = e.timezone || ZONE;
      const time = e.workday_only
        ? `${hm(Math.floor(e.startMin))}–${hm(Math.floor(e.endMin))}`
        : `${hm(parts(e.start, zone).minutes)}–${hm(parts(e.end, zone).minutes)}`;
      const stats = e.repeat_weekdays?.length
        ? `<small class="personal-repeat-stats"> · 连续完成 ${e.repeat_streak || 0} 天 · 累积未完成 ${e.repeat_missed || 0} 天</small>` : '';
      return `<a${priorityAttribute(e)}${deadlineAttributes(e, ctx.now)} style="${priorityStyle(e)}" class="personal-event-card ${agendaClasses(e)}" href="${url(e)}">` +
        `<span class="personal-type-pill">${labels[e.type]}</span>` +
        `<span class="personal-event-time">${time}</span>` +
        `<strong>${title(e)}${stats}${e.completed_at ? ' · 已完成' : ''}</strong>` +
        (e.location_text ? `<span class="muted-text">${esc(e.location_text)}</span>` : '') +
        `<span class="event-priority-line">优先级 ${effectiveOf(e)}</span></a>`;
    }).join('');
    return `<div class="personal-event-list${items.length ? ' has-timeline-events' : ''}">` +
      (cards || '<div class="empty-state"><div class="empty-title">这一天还没有安排</div><p>可手动添加，或粘贴会议邀请解析。</p></div>') + '</div>';
  }
  function dayHTML(ctx) {
    const items = assignDayColumns(ctx.expanded.filter(e => !e.deleted_at).map(e => ctx.segment(e, ctx.selected)).filter(Boolean));
    const first=Math.min(6,...items.map(e=>Math.floor(e.startMin/60))),last=Math.max(23,...items.map(e=>Math.ceil(e.endMin/60)));
    const p=parts(ctx.now);
    return summaries(ctx,[ctx.selected])+`<div class="time-table personal-time-table"><div class="time-grid-wrap" style="--hour-height:88px;--start-hour:${first}"><div class="time-labels">`+
      Array.from({length:last-first+1},(_,i)=>`<span class="time-label" style="top:${i*88}px">${hm((first+i)*60)}</span>`).join('')+
      `</div><div class="time-grid" data-now-grid data-calendar-date="${ctx.selected}" data-time-zone="${ZONE}" data-start-minute="${first*60}" data-end-minute="${last*60}" style="height:${(last-first)*88}px"><div class="now-line" data-now-line ${ctx.selected!==ctx.today?'hidden':''} style="top:${(p.minutes/60-first)*88}px"><span class="now-line-label">当前时间 ${hm(p.minutes)}</span></div>`+
      items.map(e=>`<a class="event-card ${classes(e)}"${priorityAttribute(e)}${deadlineAttributes(e,ctx.now)} aria-label="${title(e)}${priorityText(e)} · ${hm(Math.floor(e.startMin))}–${hm(Math.floor(e.endMin))}" href="${url(e)}" style="${priorityStyle(e)}--start-min:${e.startMin};--duration:${e.endMin-e.startMin};--column:${e.column};--columns:${e.columns}"><div class="personal-event-content"><div class="event-head"><span class="event-title">${title(e)}</span><span class="event-time">${hm(Math.floor(e.startMin))}–${hm(Math.floor(e.endMin))}</span></div><div class="event-meta">${labels[e.type]}${e.location_text?' · '+esc(e.location_text):''}${e.before?' · 从前一天延续':''}${e.after?' · 延续到次日':''}${e.completed_at?' · 已完成':''}</div><div class="event-priority-line">优先级 ${effectiveOf(e)}</div></div></a>`).join('')+
      '</div></div></div>'+agendaHTML(items,ctx);
  }
  function weekHTML(ctx) {
    const lists=ctx.dates.map(day=>ctx.expanded.filter(e=>!e.deleted_at).map(e=>ctx.segment(e,day)).filter(Boolean)),keys=[];
    for(const e of lists.flat().sort((a,b)=>effectiveOf(b)-effectiveOf(a)||manualOf(b)-manualOf(a)||Number(parts(a.start).day===parts(a.end-1).day)-Number(parts(b.start).day===parts(b.end-1).day)||a.start-b.start))if(!keys.includes(e.id.split('~')[0]))keys.push(e.id.split('~')[0]);
    const collapsed=keys.length>5,visibleRows=Math.max(1,Math.min(keys.length,5));
    return `<div class="calendar-week-board" aria-label="周日程，按任务对齐"><div class="calendar-board-scroll"><div class="calendar-board-heading">`+ctx.dates.map((d,i)=>`<a href="${nav('day',d)}" class="${d===ctx.today?'is-today':''}"><span>周${'一二三四五六日'[i]}</span><strong>${Number(d.slice(8))}</strong><small>${lists[i].length} 项安排</small></a>`).join('')+'</div>'+summaries(ctx,ctx.dates)+
      `<div class="calendar-board-columns" id="calendar-board-columns" style="--board-rows:${visibleRows}">`+ctx.dates.map((d,i)=>`<div class="calendar-board-day ${d===ctx.today?'is-today':''}">`+lists[i].map(e=>{const key=e.id.split('~')[0],row=keys.indexOf(key)+1;return `<a class="calendar-board-event ${classes(e)}${collapsed&&row>5?' is-row-hidden':''}"${priorityAttribute(e)}${deadlineAttributes(e,ctx.now)} href="${url(e)}" data-board-key="${esc(key)}" data-board-row="${row}" style="${priorityStyle(e)}grid-row:${row}"><span class="calendar-board-label">${e.repeat_weekdays?.length?'重复任务':e.before||e.after?'跨天 · 当日安排':labels[e.type]}</span><strong>${title(e)}</strong><small>${hm(e.startMin)}—${hm(e.endMin)}</small><small class="event-priority-line">优先级 ${effectiveOf(e)}</small>${e.before&&ctx.segment(e,shift(d,-1))?'<span class="calendar-task-arrow from-left" aria-label="从前一天延续">←</span>':''}${e.after&&ctx.segment(e,shift(d,1))?'<span class="calendar-task-arrow to-right" aria-label="延续到次日">→</span>':''}</a>`}).join('')+'</div>').join('')+'</div></div>'+(collapsed?`<div class="calendar-board-footer"><button type="button" class="calendar-board-toggle" data-board-toggle aria-expanded="false" aria-controls="calendar-board-columns">展开全部 ${keys.length} 行</button></div>`:'')+'</div>';
  }
  function monthHTML(ctx) {
    let html=`<div class="personal-period-calendar personal-period-month"><div class="personal-period-weekdays">${[...'一二三四五六日'].map(d=>`<span>周${d}</span>`).join('')}</div><div class="personal-period-grid">`;
    for(let offset=0;offset<42;offset+=7){const days=ctx.dates.slice(offset,offset+7),lists=days.map(d=>ctx.expanded.filter(e=>!e.deleted_at).map(e=>ctx.segment(e,d)).filter(Boolean)),keys=[];
      for(const e of lists.flat())if(!keys.includes(e.id.split('~')[0]))keys.push(e.id.split('~')[0]);
      html+=days.map((d,i)=>`<div class="personal-period-day ${d.slice(0,7)!==ctx.selected.slice(0,7)?'outside-month':''} ${d===ctx.today?'is-today':''}${d===ctx.selected?' is-selected':''}"><a class="personal-period-date" href="${nav('day',d)}" aria-label="查看 ${d} 的日程">${d.slice(0,7)!==ctx.selected.slice(0,7)?d.slice(5).replace('-','/'):Number(d.slice(8))}</a><div class="personal-period-events">`+lists[i].map(e=>`<a class="personal-period-event ${classes(e)}"${priorityAttribute(e)}${deadlineAttributes(e,ctx.now)} style="${priorityStyle(e)}grid-row:${keys.indexOf(e.id.split('~')[0])+1}" href="${url(e)}" title="${esc(e.title)}${priorityText(e)}" aria-label="${title(e)}${priorityText(e)}">${e.before?'← ':''}${e.completed_at?'✓ ':''}${title(e)}${e.after?' →':''}</a>`).join('')+'</div></div>').join('');
    }return html+'</div></div>';
  }
  // Pager date block: the middle line is the date (day) or range (week), empty in month view.
  function periodDate(ctx) {
    if (ctx.view === 'day') return ctx.selected;
    if (ctx.view === 'week') return `${ctx.dates[0].slice(5)} — ${ctx.dates.at(-1).slice(5)}`;
    return '';
  }
  // The count always sits on its own last line, so it never shares a line with the date.
  function periodMeta(ctx) {
    if (ctx.view === 'day') {
      return `${ctx.expanded.filter(e => !e.deleted_at).map(e => ctx.segment(e, ctx.selected)).filter(Boolean).length} 项安排`;
    }
    if (ctx.view === 'week') {
      const unique = new Set();
      for (const day of ctx.dates) for (const e of ctx.expanded) if (!e.deleted_at && ctx.segment(e, day)) unique.add(e.id);
      return `${unique.size} 项安排`;
    }
    const first = ctx.selected.slice(0, 7) + '-01';
    const next = shift(first, 32).slice(0, 7) + '-01';
    const start = wallMs(first, 0), end = wallMs(next, 0);
    return `${ctx.expanded.filter(e => !e.deleted_at && e.start < end && e.end > start).length} 项安排`;
  }
  const csrfField=csrf=>csrf?`<input type="hidden" name="csrf_token" value="${esc(csrf)}">`:'';
  function sideHTML(ctx,csrf,more) {
    const todayStart=wallMs(ctx.today,0),tomorrow=todayStart+DAY;
    const remaining=ctx.expanded.filter(e=>!e.deleted_at&&!e.completed_at&&!e.cancelled_at&&!e.expired_unfinished_at&&(e.end>ctx.now||e.repeat_weekdays?.length&&parts(e.start).day===ctx.today));
    const upcoming=more?remaining:remaining.filter(e=>e.start<tomorrow&&!(e.skip_weekends&&weekday(ctx.today)>=5));
    const completed=ctx.expanded.filter(e=>e.completed_at&&parts(Date.parse(e.completed_at)).day===ctx.today).sort((a,b)=>Date.parse(b.completed_at)-Date.parse(a.completed_at));
    const overdue=ctx.expanded.filter(e=>!e.deleted_at&&!e.completed_at&&!e.cancelled_at&&!e.expired_unfinished_at&&!e.repeat_weekdays?.length&&e.end<=ctx.now).sort((a,b)=>a.end-b.end||a.id.localeCompare(b.id));
    const stats=e=>e.repeat_weekdays?.length?`<small class="personal-repeat-stats"> · 连续完成 ${e.repeat_streak||0} 天 · 累积未完成 ${e.repeat_missed||0} 天</small>`:'';
    const card=e=>`<a href="${url(e)}" class="personal-upcoming-item"${deadlineAttributes(e,ctx.now)}><span>${parts(e.start).day.slice(5)} ${hm(parts(e.start).minutes)} · ${labels[e.type]}</span><strong>${title(e)}${stats(e)}</strong></a>`;
    const completion=(e,done)=>`<form action="${url(e)}/completion" method="post">${csrfField(csrf)}<input type="hidden" name="completed" value="${done}"><button class="personal-side-action" type="submit">${done?'完成':'恢复'}</button>${done?'<button type="button" class="personal-side-action" data-complete-note>备注完成</button>':''}</form>`;
    return `<section class="personal-upcoming-section"><div class="personal-side-heading"><h2>接下来的安排</h2>${more||remaining.length>upcoming.length?`<a href="${nav(ctx.view,ctx.selected,!more)}">${more?'收起':'显示更多'}</a>`:''}</div><div class="personal-side-list">`+upcoming.map(e=>`<div class="personal-side-row">${card(e)}${completion(e,true)}</div>`).join('')+(!upcoming.length?'<p class="muted-text">今天暂无待完成安排</p>':'')+'</div></section>'+
      (overdue.length?`<section class="personal-overdue-section"><div class="personal-side-heading"><h2>未完成日程 <span class="muted-text">${overdue.length}</span></h2></div><div class="personal-side-list">`+overdue.map(e=>{const min=parts(Math.max(ctx.now+60000,e.end)),id='defer-'+e.id;return `<div class="personal-overdue-row">${card(e)}<div class="personal-overdue-actions"><button type="button" class="personal-side-action" data-defer-open="${esc(id)}">延期</button>${completion(e,true)}<form action="${url(e)}/overdue" method="post">${csrfField(csrf)}<input type="hidden" name="action" value="cancel"><button type="submit" class="personal-side-action">废除</button></form><form action="${url(e)}/overdue" method="post">${csrfField(csrf)}<input type="hidden" name="action" value="expired"><button type="submit" class="personal-side-action">过期未完成</button></form></div><dialog id="${esc(id)}" class="personal-defer-dialog"><h2>延期：${title(e)}</h2><p>新的结束时间不可早于原结束时间或当前时间。</p><form action="${url(e)}/overdue" method="post" data-defer-form>${csrfField(csrf)}<input type="hidden" name="action" value="defer"><label>新的结束时间<input class="input" type="datetime-local" name="end_at" required min="${min.day}T${hm(min.minutes)}"></label><p role="alert" data-defer-error></p><div class="settings-actions"><button type="button" class="btn secondary" data-defer-close>取消</button><button type="submit" class="btn">确认延期</button></div></form></dialog></div>`}).join('')+'</div></section>':'')+
      `<details class="personal-completed-section" ${completed.length?'open':''}><summary>今日已完成 ${completed.length||''}</summary><div class="personal-side-list">`+completed.map(e=>`<div class="personal-side-row is-completed">${card(e)}${completion(e,false)}</div>`).join('')+(!completed.length?'<p class="muted-text">今天还没有完成的安排</p>':'')+'</div></details><a class="btn secondary personal-workspace-link" href="/my-schedule/interviews">打开我的面试工作台</a>';
  }
  function localPage(template, title, activePath, bodyClass = '') {
    const source = document.getElementById(template);
    if (!source) return null;
    const page = document.implementation.createHTMLDocument(title);
    page.body.className = 'page-wide personal-app personal-scroll-page ' + bodyClass;
    const root = page.createElement('div');
    root.className = 'page';
    root.append(page.importNode(source.content, true));
    const nav = page.createElement('nav'), link = page.createElement('a');
    nav.className = 'page-nav';
    link.setAttribute('href', activePath);
    link.setAttribute('aria-current', 'page');
    nav.append(link);
    root.prepend(nav);
    page.body.append(root);
    return page;
  }
  const api={parts,wallMs,shift,weekday,weekdayName,periodDate,periodMeta,datesFor,scheduledCount,repeatStats,conflictingEvents,project,assignDayColumns,dayHTML,weekHTML,monthHTML,sideHTML,esc,localPage,priorityNumber,deadlineTone,autoPriority,effectivePriority,refreshDeadlineTones,shortEventPlan,densityClass};
  if(typeof module!=='undefined'&&module.exports) module.exports=api;
  else {
    window.awesomeInterviewCalendarModel=api;
    const refresh = () => {
      if (!document.hidden) refreshDeadlineTones(document);
    };
    document.addEventListener('visibilitychange', refresh);
    document.addEventListener('personal:navigated', refresh);
    window.addEventListener('pageshow', refresh);
    window.setInterval(refresh, 3600000);
  }
})();
