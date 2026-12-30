/* Pure helpers for the personal time picker's timeline band.
   No DOM, no storage: timeline range, five-minute snapping, edge drag math and
   the selected day's event projection stay testable in Node. */
(() => {
  const SNAP_MINUTES = 5;
  const MIN_BAND_MINUTES = 15;
  const DEFAULT_WORK_START = 8 * 60;
  const DEFAULT_WORK_END = 18 * 60;
  const MIN_RANGE_MINUTES = 6 * 60;
  const DAY_MINUTES = 24 * 60;
  const MAX_MINUTE = DAY_MINUTES - 1;
  const ZONE = 'Asia/Shanghai';
  const formats = new Map();

  const pad = value => String(value).padStart(2, '0');
  const clamp = (value, min, max) => Math.min(Math.max(value, min), max);
  const hm = minutes => `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`;
  const shiftDay = (day, offset) => new Date(Date.parse(day + 'T00:00:00Z') + offset * 86400000).toISOString().slice(0, 10);
  const weekday = day => (new Date(day + 'T00:00:00Z').getUTCDay() + 6) % 7;
  const weekdayName = day => `星期${'一二三四五六日'[weekday(day)]}`;
  const dayLabel = day => `${day.slice(0, 4)}年${Number(day.slice(5, 7))}月${Number(day.slice(8, 10))}日 ${weekdayName(day)}`;

  function zoneFormat(zone) {
    const key = zone || ZONE;
    if (!formats.has(key)) {
      try {
        formats.set(key, new Intl.DateTimeFormat('en-CA', {
          timeZone: key, year: 'numeric', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
        }));
      } catch {
        formats.set(key, new Intl.DateTimeFormat('en-CA', {
          timeZone: ZONE, year: 'numeric', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
        }));
      }
    }
    return formats.get(key);
  }

  function parts(ms, zone = ZONE) {
    const p = Object.fromEntries(zoneFormat(zone).formatToParts(ms).map(part => [part.type, part.value]));
    return {day: `${p.year}-${p.month}-${p.day}`, minutes: Number(p.hour) * 60 + Number(p.minute)};
  }

  function wallMs(day, minutes, zone = ZONE) {
    if (zone === ZONE) return Date.parse(`${day}T${hm(minutes)}:00+08:00`);
    const target = Date.parse(day + 'T00:00:00Z') + minutes * 60000;
    const offsets = new Set([-36, 0, 36].map(hours => {
      const ms = target + hours * 3600000;
      const p = parts(ms, zone);
      return Date.parse(p.day + 'T00:00:00Z') + p.minutes * 60000 - ms;
    }));
    const candidates = [...offsets].map(offset => target - offset);
    const exact = candidates.filter(ms => {
      const p = parts(ms, zone);
      return p.day === day && p.minutes === minutes;
    });
    return exact.length ? Math.min(...exact) : Math.max(...candidates);
  }

  function parseTime(value) {
    const match = /^(\d{1,2}):(\d{2})$/.exec(String(value ?? ''));
    if (!match) return null;
    const minutes = Number(match[1]) * 60 + Number(match[2]);
    return minutes >= 0 && minutes < DAY_MINUTES ? minutes : null;
  }

  function parseValue(value) {
    const match = /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})$/.exec(String(value ?? ''));
    if (!match) return null;
    const minutes = Number(match[2]) * 60 + Number(match[3]);
    return minutes >= 0 && minutes < DAY_MINUTES ? {day: match[1], minutes} : null;
  }

  function formatValue(day, minutes) {
    return `${day}T${hm(clamp(Math.round(minutes), 0, MAX_MINUTE))}`;
  }

  function snapMinutes(minutes, snap = SNAP_MINUTES) {
    const step = Math.max(1, Math.round(snap));
    return clamp(Math.round(minutes / step) * step, 0, MAX_MINUTE);
  }

  // The timeline covers the account workday plus any event or selected band outside it,
  // rounded to whole hours and at least six hours tall so an empty day still reads as a day.
  function timelineRange(slots, workStart = DEFAULT_WORK_START, workEnd = DEFAULT_WORK_END, band = null) {
    let start = Number.isFinite(workStart) ? workStart : DEFAULT_WORK_START;
    let end = Number.isFinite(workEnd) ? workEnd : DEFAULT_WORK_END;
    for (const slot of slots || []) {
      if (!slot) continue;
      start = Math.min(start, slot.startMin);
      end = Math.max(end, slot.endMin);
    }
    if (band) {
      start = Math.min(start, band.start);
      end = Math.max(end, band.end);
    }
    start = Math.max(0, Math.floor(start / 60) * 60);
    end = Math.min(DAY_MINUTES, Math.ceil(end / 60) * 60);
    if (end - start < MIN_RANGE_MINUTES) end = Math.min(DAY_MINUTES, start + MIN_RANGE_MINUTES);
    if (end <= start) end = Math.min(DAY_MINUTES, start + 60);
    return {startMin: start, endMin: end};
  }

  function fractionOf(minutes, range) {
    if (!range || range.endMin <= range.startMin) return 0;
    return clamp((minutes - range.startMin) / (range.endMin - range.startMin), 0, 1);
  }

  // Maps a vertical offset inside the timeline to a snapped clock time. Click, background
  // drag and edge drag all use this so the pointer and the band cannot disagree.
  function timeFromPointer(y, height, range, snap = SNAP_MINUTES) {
    if (!(height > 0) || !range || range.endMin <= range.startMin) return 0;
    const fraction = clamp(y / height, 0, 1);
    return snapMinutes(range.startMin + fraction * (range.endMin - range.startMin), snap);
  }

  // Drags one edge of the selected band. The top edge moves the start, the bottom edge
  // moves the end; the pointer snaps to five minutes, the edges stay at least
  // minMinutes apart and the moved edge stays inside the timeline range. The other edge
  // is left alone, so dragging the top never changes the end and vice versa.
  function dragBand({start, end, edge, pointer, range, snap = SNAP_MINUTES, minMinutes = MIN_BAND_MINUTES}) {
    const rangeStart = clamp(range.startMin, 0, MAX_MINUTE);
    const rangeEnd = clamp(range.endMin, 0, MAX_MINUTE);
    if (end <= start || end <= rangeStart || start >= rangeEnd) return {start, end};
    const min = Math.max(1, minMinutes);
    const candidate = clamp(snapMinutes(pointer, snap), rangeStart, rangeEnd);
    if (edge === 'top') {
      let nextStart = Math.min(candidate, end - min);
      if (nextStart < rangeStart) nextStart = rangeStart;
      if (nextStart >= end) nextStart = rangeStart;
      return {start: nextStart, end};
    }
    let nextEnd = Math.max(candidate, start + min);
    if (nextEnd > rangeEnd) nextEnd = rangeEnd;
    if (nextEnd <= start) nextEnd = rangeEnd;
    return {start, end: nextEnd};
  }

  // Drags the whole band by a pointer delta while keeping its duration, matching WinApp
  // ScheduleAvailability.MoveBand. The moved start snaps to five minutes and is clamped
  // inside the timeline range; a band longer than the range keeps its duration and starts
  // at the range start, and a band outside the range is pulled back into it.
  function moveBand({start, end, delta = 0, range, snap = SNAP_MINUTES}) {
    const rangeStart = clamp(range.startMin, 0, MAX_MINUTE);
    const rangeEnd = clamp(range.endMin, 0, MAX_MINUTE);
    if (end <= start) return {start, end};
    const duration = end - start;
    const shift = Number.isFinite(delta) ? delta : 0;
    const moved = snapMinutes(start + shift, snap);
    const nextStart = clamp(moved, rangeStart, Math.max(rangeStart, rangeEnd - duration));
    return {start: nextStart, end: nextStart + duration};
  }

  // A background click or drag picks a fresh one-hour window around the pointer. A start
  // picker puts the pointer on the start edge, an end picker on the end edge.
  function pickWindow(pointer, edge, range, duration = 60, minMinutes = MIN_BAND_MINUTES) {
    const min = Math.max(1, minMinutes);
    const rangeStart = clamp(range.startMin, 0, MAX_MINUTE);
    const rangeEnd = clamp(range.endMin, 0, MAX_MINUTE);
    const size = Math.max(min, duration);
    const at = clamp(snapMinutes(pointer), rangeStart, rangeEnd);
    let start = edge === 'bottom' ? at - size : at;
    let end = edge === 'bottom' ? at : at + size;
    if (start < rangeStart) {
      start = rangeStart;
      end = Math.min(rangeEnd, start + size);
    }
    if (end > rangeEnd) {
      end = rangeEnd;
      start = Math.max(rangeStart, end - size);
    }
    if (end - start < min) {
      end = Math.min(rangeEnd, start + min);
      if (end - start < min) start = Math.max(rangeStart, end - min);
    }
    return {start, end};
  }

  function clampBand(band, range, minMinutes = MIN_BAND_MINUTES) {
    const min = Math.max(1, minMinutes);
    const rangeStart = clamp(range.startMin, 0, MAX_MINUTE);
    const rangeEnd = clamp(range.endMin, 0, MAX_MINUTE);
    let start = clamp(Math.round(band.start), rangeStart, Math.max(rangeStart, rangeEnd - min));
    let end = clamp(Math.round(band.end), start + min, rangeEnd);
    if (end <= start) {
      end = Math.min(rangeEnd, start + min);
      if (end <= start) start = Math.max(rangeStart, end - min);
    }
    return {start, end};
  }

  // The band starts from the current form values when they make a valid range. A missing
  // end reserves one hour after the start; a missing start reserves one hour before the
  // end. With no values at all, a start picker begins at the workday start and an end
  // picker ends at the workday end, matching the old one-hour default window.
  function initialBand({startValue = '', endValue = '', openedEdge = 'top',
    workStart = DEFAULT_WORK_START, workEnd = DEFAULT_WORK_END} = {}) {
    const start = parseValue(startValue);
    const end = parseValue(endValue);
    if (start && end && end.minutes > start.minutes) return {start: start.minutes, end: end.minutes};
    if (start) return {start: start.minutes, end: Math.min(MAX_MINUTE, start.minutes + 60)};
    if (end) return {start: Math.max(0, end.minutes - 60), end: end.minutes};
    const workdayStart = clamp(workStart, 0, MAX_MINUTE);
    const workdayEnd = clamp(workEnd, 0, MAX_MINUTE);
    if (openedEdge === 'bottom' && workdayEnd > workdayStart) {
      return {start: Math.max(0, workdayEnd - 60), end: workdayEnd};
    }
    return {start: workdayStart, end: Math.min(MAX_MINUTE, workdayStart + 60)};
  }

  function formatDuration(minutes) {
    const total = Math.max(0, Math.round(minutes));
    const hours = Math.floor(total / 60);
    const rest = total % 60;
    if (hours && rest) return `${hours} 小时 ${rest} 分钟`;
    if (hours) return `${hours} 小时`;
    return `${rest} 分钟`;
  }

  function conflictCount(blocks, start, end) {
    return (blocks || []).filter(block => !block.cancelled && block.startMin < end && block.endMin > start).length;
  }

  // Overlapping events get distinct lanes so the band and each block stay readable.
  function assignLanes(blocks) {
    const lanes = [];
    const placed = [];
    const ordered = [...(blocks || [])].sort((a, b) => a.startMin - b.startMin
      || (b.endMin - b.startMin) - (a.endMin - a.startMin)
      || String(a.id).localeCompare(String(b.id)));
    for (const block of ordered) {
      let lane = lanes.findIndex(last => last <= block.startMin);
      if (lane < 0) {
        lanes.push(block.endMin);
        lane = lanes.length - 1;
      } else {
        lanes[lane] = block.endMin;
      }
      placed.push({...block, lane});
    }
    return {blocks: placed, laneCount: Math.max(1, lanes.length)};
  }

  function repeatsOn(event, day, first) {
    return day >= first && (!event.repeat_closed_on || day < event.repeat_closed_on)
      && event.repeat_weekdays.includes(weekday(day));
  }

  // Projects the selected day's events into minutes from midnight. Repeat series expand
  // on their matching weekdays, deleted events are hidden and workday-only events are
  // clipped to the workday. The picker only needs start/end minutes and display flags.
  function projectDay(events, day, options = {}) {
    const zone = options.zone || ZONE;
    const workStart = Number.isFinite(options.workStart) ? options.workStart : DEFAULT_WORK_START;
    const workEnd = Number.isFinite(options.workEnd) ? options.workEnd : DEFAULT_WORK_END;
    const dayStart = wallMs(day, 0, zone);
    const dayEnd = wallMs(shiftDay(day, 1), 0, zone);
    const blocks = [];
    for (const event of events || []) {
      if (!event || event.deleted_at) continue;
      if (event.skip_weekends && weekday(day) >= 5) continue;
      const startMs = Date.parse(event.start_at);
      const endMs = Date.parse(event.end_at);
      if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || endMs <= startMs) continue;
      const eventZone = event.timezone || zone;
      let occurrenceStart = startMs;
      let occurrenceEnd = endMs;
      if (event.repeat_weekdays?.length) {
        const from = parts(startMs, eventZone);
        const to = parts(endMs, eventZone);
        if (!repeatsOn(event, day, from.day)) continue;
        occurrenceStart = wallMs(day, from.minutes, eventZone);
        occurrenceEnd = wallMs(day, to.minutes, eventZone);
        if (occurrenceEnd <= occurrenceStart) continue;
      }
      const a = Math.max(dayStart, occurrenceStart);
      const b = Math.min(dayEnd, occurrenceEnd);
      if (a >= b) continue;
      let startMin = (a - dayStart) / 60000;
      let endMin = (b - dayStart) / 60000;
      if (event.workday_only) {
        startMin = Math.max(startMin, workStart);
        endMin = Math.min(endMin, workEnd);
        if (startMin >= endMin) continue;
      }
      blocks.push({
        id: event.repeat_weekdays?.length ? `${event.id}~${day}` : String(event.id ?? `${startMs}-${endMs}`),
        title: event.title || '日程',
        type: event.type || 'personal',
        startMin,
        endMin,
        completed: Boolean(event.repeat_weekdays?.length ? event.repeat_completions?.[day] : event.completed_at),
        cancelled: Boolean(event.cancelled_at),
        expired: Boolean(event.expired_unfinished_at),
        priority: event.priority,
      });
    }
    return blocks.sort((a, b) => a.startMin - b.startMin || String(a.id).localeCompare(String(b.id)));
  }

  const api = {
    SNAP_MINUTES, MIN_BAND_MINUTES, DEFAULT_WORK_START, DEFAULT_WORK_END,
    MIN_RANGE_MINUTES, DAY_MINUTES, MAX_MINUTE,
    hm, dayLabel, weekday, weekdayName, shiftDay, parts, wallMs,
    parseTime, parseValue, formatValue, snapMinutes,
    timelineRange, fractionOf, timeFromPointer, dragBand, moveBand, pickWindow,
    clampBand, initialBand, formatDuration, conflictCount, assignLanes,
    repeatsOn, projectDay,
  };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else if (typeof window !== 'undefined') window.awesomeInterviewTimeBand = api;
})();
