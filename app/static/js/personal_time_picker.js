(() => {
const timeBand = () => (typeof window !== 'undefined' ? window.awesomeInterviewTimeBand : null);
const isEndName = name => ['end_at', 'reviewed_end'].includes(name);
// Bind once; resolve the current dialog after navigation or cached-shell replacement.
document.addEventListener('click', event => {
  const trigger = event.target.closest?.('[data-time-trigger]');
  const dialog = document.querySelector('[data-time-dialog]');
  if (!trigger || !dialog) return;
  const field = trigger.closest('.personal-time-field');
  if (field) dialog.dispatchEvent(new CustomEvent('time:open', {detail: field}));
});
function repeatEnabled(form) {
  return Boolean(form?.querySelector?.('[data-repeat-enabled]')?.checked);
}
function seriesDay(form) {
  const start = form?.querySelector?.('[name="start_at"]');
  return /^\d{4}-\d{2}-\d{2}/.test(start?.value || '') ? start.value.slice(0, 10) : '';
}
// Repeat tasks only choose a time: both dates stay on the series start day.
function syncRepeatMode(form, notify = true) {
  if (!form?.querySelector) return;
  const repeat = repeatEnabled(form);
  const start = form.querySelector('[name="start_at"]');
  const end = form.querySelector('[name="end_at"]');
  const startValue = start?.value || '';
  const endValue = end?.value || '';
  if (repeat && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(startValue)) {
    const day = startValue.slice(0, 10);
    let nextEnd = endValue;
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(endValue) || endValue.slice(0, 10) !== day) {
      nextEnd = day + 'T' + (endValue.slice(11, 16) || '09:00');
    }
    if (nextEnd <= startValue) {
      const [hour, minute] = startValue.slice(11, 16).split(':').map(Number);
      const total = Math.min(hour * 60 + minute + 60, 23 * 60 + 59);
      nextEnd = day + 'T' + String(Math.floor(total / 60)).padStart(2, '0') + ':' + String(total % 60).padStart(2, '0');
    }
    if (end && nextEnd !== endValue) {
      end.value = nextEnd;
      if (notify) {
        end.dispatchEvent(new Event('input', {bubbles: true}));
        end.dispatchEvent(new Event('change', {bubbles: true}));
      }
    }
  }
  form.querySelectorAll?.('.personal-time-field')?.forEach(field => {
    if (repeat) {
      if (field.__timeMode !== 'time') field.__repeatPreviousMode = field.__timeMode;
      field.__timeMode = 'time';
    } else if (field.__repeatPreviousMode) {
      field.__timeMode = field.__repeatPreviousMode;
      delete field.__repeatPreviousMode;
    }
  });
}
document.addEventListener('change', event => {
  if (!event.target.matches?.('[data-repeat-enabled]')) return;
  syncRepeatMode(event.target.closest('form'));
});
function initTimePicker() {
  document.querySelectorAll('[data-repeat-enabled]').forEach(toggle => {
    if (toggle.__repeatModeSynced) return;
    toggle.__repeatModeSynced = true;
    syncRepeatMode(toggle.closest('form'), false);
  });
  upgrade(document);
  document.querySelectorAll('[data-event-type]').forEach(eventType => {
    const form = eventType.form;
    if (!form || eventType.__timePickerReady) return;
    // Properties avoid serialising an "already bound" marker into cached pages.
    eventType.__timePickerReady = true;
    const positionField = form.querySelector('[data-position-field]');
    const invitationForm = form.querySelector('[data-invitation-form]');
    const updateEventFields = () => {
      const isInterview = eventType.value === 'interview';
      if (positionField) {
        positionField.hidden = !isInterview;
        positionField.querySelector('input').disabled = !isInterview;
      }
      if (invitationForm) invitationForm.hidden = !(isInterview || eventType.value === 'meeting');
    };
    eventType.addEventListener('change', updateEventFields);
    updateEventFields();
  });

  const dialog = document.querySelector('[data-time-dialog]');
  // Cached shells are injected after load (dialog edit / local navigation) and arrive with the
  // picker markup already applied but unbound, so upgrade and label every field lazily.
  function upgrade(root) {
    root.querySelectorAll?.('input[type="datetime-local"]').forEach(input => {
      // JS properties, not data attributes: cached shells serialise data-* from the live DOM,
      // and a serialised "already bound" marker would leave the injected picker dead.
      if (input.__timeUpgraded) return;
      input.__timeUpgraded = true;
      const field = document.createElement('div');
      field.className = 'personal-time-field';
      const label = document.createElement('span');
      label.hidden = true;
      label.textContent = input.closest('label')?.childNodes[0]?.textContent.trim() || '日期和时间';
      const trigger = document.createElement('button');
      trigger.type = 'button';
      trigger.className = 'input personal-time-trigger';
      trigger.dataset.timeTrigger = '';
      trigger.setAttribute('aria-label', `选择${label.textContent}`);
      trigger.setAttribute('aria-haspopup', 'dialog');
      input.before(field);
      input.dataset.timeValue = '';
      input.dataset.timeRequired = input.required ? '1' : '';
      input.type = 'hidden';
      field.append(label, input, trigger);
    });
    root.querySelectorAll?.('.personal-time-field').forEach(field => {
      const input = field.querySelector('[data-time-value]');
      const trigger = field.querySelector('[data-time-trigger]');
      if (!input || !trigger) return;
      // Server-rendered fields carry their date-only intent in data-time-mode; cached shells
      // can arrive before any commit has set the JS property, so adopt it once here.
      if (!field.__timeMode) field.__timeMode = field.dataset?.timeMode === 'date' ? 'date' : 'time';
      const paint = () => {
        const current = input.value;
        trigger.textContent = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(current)
          ? `${current.slice(0, 4)}/${current.slice(5, 7)}/${current.slice(8, 10)} ${current.slice(11)}`
          : current || '请选择日期和时间';
      };
      paint();
      if (field.__timeBound) return;
      field.__timeBound = true;
      input.addEventListener('change', paint);
    });
    root.querySelectorAll?.('[data-skip-weekends]').forEach(checkbox => {
      if (checkbox.__bound) return;
      checkbox.__bound = true;
      const form = checkbox.closest('form');
      const start = form.querySelector('[name="start_at"]');
      const hint = form.querySelector('[data-weekend-hint]');
      let wasWeekend = false;
      const update = () => {
        const day = new Date(`${start.value.slice(0, 10)}T00:00:00Z`).getUTCDay();
        const weekend = day === 0 || day === 6;
        checkbox.disabled = weekend;
        if (weekend) checkbox.checked = false;
        else if (wasWeekend) checkbox.checked = true;
        hint.textContent = weekend ? '周末开始的任务不能跳过周末' : '';
        wasWeekend = weekend;
      };
      start.addEventListener('change', update);
      update();
    });
  }
  upgrade(document);
  if (!dialog || dialog.dataset.timePickerReady) return;
  dialog.dataset.timePickerReady = '1';

  const heading = dialog.querySelector('[data-time-heading]');
  const progress = dialog.querySelector('[data-time-progress]');
  const options = dialog.querySelector('[data-time-options]');
  const back = dialog.querySelector('[data-time-back]');
  const nowButton = dialog.querySelector('[data-time-now]');
  let activeField = null;
  let step = 0;
  let selectedDate = '';
  let onlyDate = false;
  let repeatMode = false;
  let viewYear = 0;
  let viewMonth = 0;
  let calendarMode = 'days';
  let yearPageStart = 0;
  let timeMode = 'timeline';
  let clockEdge = 'top';
  let band = {start: 8 * 60, end: 9 * 60};
  let range = {startMin: 8 * 60, endMin: 18 * 60};
  let dayBlocks = [];
  let bandDate = '';
  let timelineView = null;
  let clockView = null;
  let summaryView = null;
  let dragState = null;
  let errorElement = null;

  const pad = number => String(number).padStart(2, '0');
  const validValue = value => /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value);
  const formatValue = value => validValue(value)
    ? `${value.slice(0, 4)}/${value.slice(5, 7)}/${value.slice(8, 10)} ${value.slice(11)}`
    : value || '请选择日期和时间';
  const todayDay = () => {
    const today = new Date();
    return `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
  };
  const formOf = () => activeField?.closest?.('form') || null;
  const isEndField = field => isEndName(field?.querySelector?.('[data-time-value]')?.name);
  const currentEdge = () => (isEndField(activeField) ? 'bottom' : 'top');
  const startEndInputs = form => ({
    startInput: form?.querySelector?.('[name="start_at"], [name="reviewed_start"]') || null,
    endInput: form?.querySelector?.('[name="end_at"], [name="reviewed_end"]') || null,
  });
  // The two-edge band only makes sense when the form has both a start and an end field.
  // Single datetime fields (interview time, defer end time) keep the old clock-grid picker.
  const hasStartAndEnd = () => {
    const {startInput, endInput} = startEndInputs(formOf());
    return Boolean(startInput && endInput);
  };

  function workTime(end = false) {
    return document.querySelector(`meta[name="workday-${end ? 'end' : 'start'}"]`)?.content || (end ? '18:00' : '08:00');
  }
  function workStartMinutes() {
    return timeBand()?.parseTime(workTime(false)) ?? 8 * 60;
  }
  function workEndMinutes() {
    return timeBand()?.parseTime(workTime(true)) ?? 18 * 60;
  }
  function formZone() {
    return formOf()?.querySelector?.('[name="timezone"]')?.value || 'Asia/Shanghai';
  }
  function eventsForDay(day) {
    const api = timeBand();
    if (!api) return [];
    const snapshot = typeof window !== 'undefined' ? window.awesomeInterviewCalendarData?.snapshot?.() : null;
    const events = snapshot?.events || snapshot?.confirmed_events || [];
    return api.projectDay(events, day, {
      zone: formZone(), workStart: workStartMinutes(), workEnd: workEndMinutes(),
    });
  }
  function ensureBandForDate(day, {reset = false} = {}) {
    const api = timeBand();
    if (!api) return;
    const blocks = eventsForDay(day);
    const singleField = !hasStartAndEnd();
    const fullDay = {startMin: 0, endMin: api.DAY_MINUTES};
    if (reset || bandDate !== day) {
      const {startInput, endInput} = startEndInputs(formOf());
      let startValue = startInput?.value || '';
      let endValue = endInput?.value || '';
      if (!startInput && !endInput) {
        const activeValue = activeField?.querySelector?.('[data-time-value]')?.value || '';
        if (currentEdge() === 'bottom') endValue = activeValue;
        else startValue = activeValue;
      }
      const initial = api.initialBand({
        startValue, endValue,
        openedEdge: currentEdge(), workStart: workStartMinutes(), workEnd: workEndMinutes(),
      });
      const initialRange = singleField
        ? fullDay
        : api.timelineRange(blocks, workStartMinutes(), workEndMinutes(), initial);
      band = api.clampBand(initial, initialRange);
      range = initialRange;
      dayBlocks = blocks;
      bandDate = day;
      return;
    }
    dayBlocks = blocks;
    range = singleField
      ? fullDay
      : api.timelineRange(blocks, workStartMinutes(), workEndMinutes(), band);
    band = api.clampBand(band, range);
  }
  function applyBand(next) {
    if (!next) return;
    band = timeBand().clampBand(next, range);
    paintBand();
  }
  function paintClockSelection() {
    if (!clockView) return;
    const api = timeBand();
    if (!api) return;
    const current = clockEdge === 'top' ? band.start : band.end;
    const hour = Math.floor(current / 60);
    const minute = current % 60;
    for (const target of clockView.targets) {
      const value = target.edge === 'top' ? band.start : band.end;
      target.button.textContent = `${target.edge === 'top' ? '开始' : '结束'} ${api.hm(value)}`;
      const selected = target.edge === clockEdge;
      target.button.classList.toggle('selected', selected);
      target.button.setAttribute('aria-pressed', String(selected));
    }
    clockView.hourButtons.forEach((button, index) => {
      const selected = index === hour;
      button.classList.toggle('selected', selected);
      button.setAttribute('aria-pressed', String(selected));
    });
    clockView.minuteButtons.forEach((button, index) => {
      const selected = index === minute;
      button.classList.toggle('selected', selected);
      button.setAttribute('aria-pressed', String(selected));
    });
  }
  function paintBand() {
    const api = timeBand();
    if (!api) return;
    if (timelineView) {
      const top = api.fractionOf(band.start, range);
      const bottom = api.fractionOf(band.end, range);
      timelineView.bandEl.style.top = `${top * 100}%`;
      timelineView.bandEl.style.height = `${Math.max(0, bottom - top) * 100}%`;
      timelineView.bandEl.dataset.start = String(band.start);
      timelineView.bandEl.dataset.end = String(band.end);
      // The two edge labels sit at the band's top-right and bottom-right corners, so the
      // current start and end stay readable while the band or either edge is dragged.
      timelineView.bandStartTime.textContent = api.hm(band.start);
      timelineView.bandEndTime.textContent = api.hm(band.end);
      for (const [handle, value] of [[timelineView.topHandle, band.start], [timelineView.bottomHandle, band.end]]) {
        handle.setAttribute('aria-valuemin', String(range.startMin));
        handle.setAttribute('aria-valuemax', String(range.endMin));
        handle.setAttribute('aria-valuenow', String(value));
        handle.setAttribute('aria-valuetext', api.hm(value));
      }
      for (const entry of timelineView.events) {
        entry.element.classList.toggle('is-conflict',
          !entry.block.cancelled && entry.block.startMin < band.end && entry.block.endMin > band.start);
      }
    }
    if (summaryView) {
      if (summaryView.singleField) {
        const chosen = clockEdge === 'top' ? band.start : band.end;
        summaryView.rangeLabel.textContent = api.hm(chosen);
        summaryView.durationLabel.hidden = true;
        summaryView.conflictLabel.hidden = true;
      } else {
        summaryView.rangeLabel.textContent = `${api.hm(band.start)} – ${api.hm(band.end)}`;
        summaryView.durationLabel.hidden = false;
        summaryView.conflictLabel.hidden = false;
        summaryView.durationLabel.textContent = api.formatDuration(band.end - band.start);
        const conflicts = api.conflictCount(dayBlocks, band.start, band.end);
        summaryView.conflictLabel.textContent = conflicts ? `与 ${conflicts} 项日程重叠` : '所选时段空闲';
        summaryView.conflictLabel.classList.toggle('is-conflict', conflicts > 0);
      }
    }
    paintClockSelection();
  }
  function pointerMinutes(clientY) {
    if (!timelineView) return band.start;
    const rect = timelineView.track.getBoundingClientRect();
    return timeBand().timeFromPointer(clientY - rect.top, rect.height, range);
  }
  function updateEdgeDrag(event) {
    if (!dragState || dragState.type !== 'edge' || !timelineView) return;
    const pointer = pointerMinutes(event.clientY);
    applyBand(timeBand().dragBand({start: band.start, end: band.end, edge: dragState.edge, pointer, range}));
  }
  function updateBandDrag(event) {
    if (!dragState || dragState.type !== 'band' || !timelineView) return;
    const pointer = pointerMinutes(event.clientY);
    applyBand(timeBand().moveBand({
      start: dragState.start, end: dragState.end, delta: pointer - dragState.pointerStart, range,
    }));
  }
  function updateBackgroundDrag(event) {
    if (!dragState || dragState.type !== 'background' || !timelineView) return;
    const pointer = pointerMinutes(event.clientY);
    applyBand(timeBand().pickWindow(pointer, currentEdge(), range));
  }
  function startEdgeDrag(event, edge, handle) {
    if (event.button !== undefined && event.button !== 0) return;
    event.preventDefault?.();
    event.stopPropagation?.();
    dragState = {type: 'edge', edge, pointerId: event.pointerId, handle};
    handle.focus?.();
    try { handle.setPointerCapture?.(event.pointerId); } catch { /* pointer capture is optional */ }
    updateEdgeDrag(event);
  }
  // Dragging the band body moves the whole band without changing its length. The edge
  // handles are children of the band and stop propagation, so they keep precedence.
  function startBandDrag(event) {
    if (event.button !== undefined && event.button !== 0) return;
    if (event.target?.closest?.('[data-band-handle]')) return;
    event.preventDefault?.();
    event.stopPropagation?.();
    dragState = {
      type: 'band', pointerId: event.pointerId,
      start: band.start, end: band.end, pointerStart: pointerMinutes(event.clientY),
    };
    try { timelineView?.bandEl.setPointerCapture?.(event.pointerId); } catch { /* pointer capture is optional */ }
  }
  function startBackgroundDrag(event) {
    if (event.button !== undefined && event.button !== 0) return;
    if (event.target?.closest?.('[data-band-handle], .personal-timeline-band, .personal-timeline-event')) return;
    event.preventDefault?.();
    dragState = {type: 'background', pointerId: event.pointerId};
    try { timelineView?.track.setPointerCapture?.(event.pointerId); } catch { /* pointer capture is optional */ }
    updateBackgroundDrag(event);
  }
  function onPointerMove(event) {
    if (!dragState) return;
    if (dragState.pointerId !== undefined && event.pointerId !== undefined && dragState.pointerId !== event.pointerId) return;
    if (dragState.type === 'edge') updateEdgeDrag(event);
    else if (dragState.type === 'band') updateBandDrag(event);
    else updateBackgroundDrag(event);
    event.preventDefault?.();
  }
  function onPointerEnd(event) {
    if (!dragState) return;
    if (dragState.pointerId !== undefined && event.pointerId !== undefined && dragState.pointerId !== event.pointerId) return;
    try {
      if (dragState.type === 'edge') dragState.handle?.releasePointerCapture?.(dragState.pointerId);
      else if (dragState.type === 'band') timelineView?.bandEl.releasePointerCapture?.(dragState.pointerId);
      else timelineView?.track.releasePointerCapture?.(dragState.pointerId);
    } catch { /* pointer capture is optional */ }
    dragState = null;
  }
  function onHandleKeydown(event, edge) {
    const api = timeBand();
    if (!api) return;
    const stepSize = event.shiftKey ? 15 : 5;
    let delta = 0;
    if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') delta = -stepSize;
    else if (event.key === 'ArrowDown' || event.key === 'ArrowRight') delta = stepSize;
    else if (event.key === 'PageUp') delta = -30;
    else if (event.key === 'PageDown') delta = 30;
    else if (event.key === 'Home' || event.key === 'End') {
      event.preventDefault?.();
      const pointer = event.key === 'Home' ? range.startMin : range.endMin;
      applyBand(api.dragBand({start: band.start, end: band.end, edge, pointer, range}));
      return;
    }
    if (!delta) return;
    event.preventDefault?.();
    const pointer = (edge === 'top' ? band.start : band.end) + delta;
    applyBand(api.dragBand({start: band.start, end: band.end, edge, pointer, range}));
  }
  function makeBandHandle(edge) {
    const handle = document.createElement('button');
    handle.type = 'button';
    handle.className = `personal-band-handle is-${edge === 'top' ? 'top' : 'bottom'}`;
    handle.dataset.bandHandle = edge;
    handle.setAttribute('role', 'slider');
    handle.setAttribute('aria-orientation', 'vertical');
    handle.setAttribute('aria-label', edge === 'top' ? '开始时间' : '结束时间');
    handle.setAttribute('title', edge === 'top'
      ? '拖动调整开始时间；方向键微调（Shift 加大步长）'
      : '拖动调整结束时间；方向键微调（Shift 加大步长）');
    handle.setAttribute('aria-valuemin', String(range.startMin));
    handle.setAttribute('aria-valuemax', String(range.endMin));
    const grip = document.createElement('span');
    grip.className = 'personal-band-grip';
    grip.setAttribute('aria-hidden', 'true');
    handle.append(grip);
    handle.addEventListener('pointerdown', event => startEdgeDrag(event, edge, handle));
    handle.addEventListener('keydown', event => onHandleKeydown(event, edge));
    return handle;
  }

  function updateEndFromStart(startValue, sameDay = false) {
    const {endInput} = startEndInputs(formOf());
    const endField = endInput?.closest?.('.personal-time-field');
    if (!validValue(startValue) || !endInput) return;
    const year = Number(startValue.slice(0, 4));
    const month = Number(startValue.slice(5, 7)) - 1;
    const day = Number(startValue.slice(8, 10));
    const hour = Number(startValue.slice(11, 13));
    const minute = Number(startValue.slice(14, 16));
    let end = new Date(Date.UTC(year, month, day, hour + 1, minute));
    if (sameDay && (end.getUTCFullYear() !== year || end.getUTCMonth() !== month || end.getUTCDate() !== day)) {
      end = new Date(Date.UTC(year, month, day, 23, 59));
    }
    const endValue = `${end.getUTCFullYear()}-${pad(end.getUTCMonth() + 1)}-${pad(end.getUTCDate())}T${pad(end.getUTCHours())}:${pad(end.getUTCMinutes())}`;
    endInput.value = endValue;
    const trigger = endField?.querySelector?.('[data-time-trigger]');
    if (trigger) trigger.textContent = formatValue(endValue);
  }
  const withinBounds = (input, value) =>
    (!input?.min || value >= input.min) && (!input?.max || value <= input.max);
  function showError(input) {
    let error = errorElement || options.querySelector?.('[data-time-error]');
    if (!error) {
      error = document.createElement('p');
      error.dataset.timeError = '';
      error.setAttribute('role', 'alert');
      options.append(error);
      errorElement = error;
    }
    const limits = [];
    if (input?.min) limits.push(`最早 ${input.min.replace('T', ' ')}`);
    if (input?.max) limits.push(`最晚 ${input.max.replace('T', ' ')}`);
    error.textContent = `请选择允许范围内的时间${limits.length ? `（${limits.join('，')}）` : ''}`;
  }
  function writeValue(input, value) {
    input.value = value;
    const trigger = input.closest?.('.personal-time-field')?.querySelector?.('[data-time-trigger]');
    if (trigger) trigger.textContent = formatValue(value);
  }
  function dispatchInput(input) {
    input.dispatchEvent(new Event('input', {bubbles: true}));
    input.dispatchEvent(new Event('change', {bubbles: true}));
  }
  function closeAndFocus() {
    dialog.close();
    activeField.querySelector('[data-time-trigger]')?.focus?.();
  }

  function enterTimeStep() {
    if (!selectedDate) return;
    ensureBandForDate(selectedDate, {reset: bandDate !== selectedDate});
    step = 1;
    render();
  }

  function commitSelection(dateOnly) {
    const activeInput = activeField.querySelector('[data-time-value]');
    if (!activeInput) return;
    if (dateOnly) {
      const isEnd = isEndName(activeInput.name);
      const next = `${selectedDate}T${workTime(isEnd)}`;
      if (!withinBounds(activeInput, next)) { showError(activeInput); return; }
      activeInput.value = next;
      activeField.__timeMode = 'date';
      activeField.querySelector('[data-time-trigger]').textContent = formatValue(next);
      if (!isEnd) {
        const {endInput} = startEndInputs(formOf());
        const endField = endInput?.closest?.('.personal-time-field');
        if (endInput) {
          // A date-only start moves the whole event: pull the end onto the same day when it
          // would otherwise stay behind (previously this compared a wrapper element and threw).
          if (!validValue(endInput.value) || endInput.value <= next) updateEndFromStart(next);
          else if (endField) endField.__timeMode = 'date';
        }
      }
      dispatchInput(activeInput);
      closeAndFocus();
      return;
    }
    const api = timeBand();
    if (!api) return;
    const {startInput, endInput} = startEndInputs(formOf());
    const startValue = api.formatValue(selectedDate, band.start);
    const endValue = api.formatValue(selectedDate, band.end);
    if (!startInput || !endInput) {
      const value = isEndName(activeInput.name) ? endValue : startValue;
      if (!withinBounds(activeInput, value)) { showError(activeInput); return; }
      writeValue(activeInput, value);
      activeField.__timeMode = 'time';
      dispatchInput(activeInput);
      closeAndFocus();
      return;
    }
    if (!withinBounds(startInput, startValue)) { showError(startInput); return; }
    if (!withinBounds(endInput, endValue)) { showError(endInput); return; }
    if (endValue <= startValue) { showError(endInput); return; }
    writeValue(startInput, startValue);
    writeValue(endInput, endValue);
    const startField = startInput.closest?.('.personal-time-field');
    const endField = endInput.closest?.('.personal-time-field');
    if (startField) startField.__timeMode = 'time';
    if (endField) endField.__timeMode = 'time';
    dispatchInput(startInput);
    if (endInput !== startInput) dispatchInput(endInput);
    closeAndFocus();
  }

  function calendarButton(label, className, onClick, ariaLabel = label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.textContent = label;
    button.setAttribute('aria-label', ariaLabel);
    button.addEventListener('click', onClick);
    return button;
  }

  function renderCalendar() {
    if (repeatMode) return;
    progress.textContent = onlyDate ? '选择日期 · 使用默认工作时间' : '选择日期 → 在时间线上拖动选择时段';
    options.replaceChildren();
    errorElement = null;
    const calendar = document.createElement('div');
    calendar.className = 'personal-calendar-picker';
    const header = document.createElement('div');
    header.className = 'personal-calendar-header';

    if (calendarMode === 'years') {
      header.append(
        calendarButton('‹', 'personal-calendar-nav', () => { yearPageStart -= 12; renderCalendar(); }, '前 12 年'),
        Object.assign(document.createElement('strong'), { textContent: `${yearPageStart}—${yearPageStart + 11} 年` }),
        calendarButton('›', 'personal-calendar-nav', () => { yearPageStart += 12; renderCalendar(); }, '后 12 年')
      );
      const grid = document.createElement('div');
      grid.className = 'personal-calendar-pick-grid';
      for (let year = yearPageStart; year < yearPageStart + 12; year += 1) {
        const choice = calendarButton(String(year), 'personal-calendar-pick', () => {
          viewYear = year;
          calendarMode = 'months';
          renderCalendar();
        });
        if (year === viewYear) choice.classList.add('selected');
        grid.append(choice);
      }
      calendar.append(header, grid, calendarButton('返回日历', 'personal-calendar-return', () => {
        calendarMode = 'days';
        renderCalendar();
      }));
      options.append(calendar);
      return;
    }

    if (calendarMode === 'months') {
      header.append(
        calendarButton('‹', 'personal-calendar-nav', () => { viewYear -= 1; renderCalendar(); }, '上一年'),
        Object.assign(document.createElement('strong'), { textContent: `${viewYear} 年` }),
        calendarButton('›', 'personal-calendar-nav', () => { viewYear += 1; renderCalendar(); }, '下一年')
      );
      const grid = document.createElement('div');
      grid.className = 'personal-calendar-pick-grid';
      for (let month = 1; month <= 12; month += 1) {
        const choice = calendarButton(`${month} 月`, 'personal-calendar-pick', () => {
          viewMonth = month;
          calendarMode = 'days';
          renderCalendar();
        });
        if (month === viewMonth) choice.classList.add('selected');
        grid.append(choice);
      }
      calendar.append(header, grid, calendarButton('返回日历', 'personal-calendar-return', () => {
        calendarMode = 'days';
        renderCalendar();
      }));
      options.append(calendar);
      return;
    }

    const moveMonth = delta => {
      const target = new Date(viewYear, viewMonth - 1 + delta, 1);
      viewYear = target.getFullYear();
      viewMonth = target.getMonth() + 1;
      renderCalendar();
    };
    header.append(
      calendarButton('‹', 'personal-calendar-nav', () => moveMonth(-1), '上个月'),
      calendarButton(`${viewYear} 年`, 'personal-calendar-title', () => {
        yearPageStart = Math.floor(viewYear / 12) * 12;
        calendarMode = 'years';
        renderCalendar();
      }, '选择年份'),
      calendarButton(`${viewMonth} 月`, 'personal-calendar-title', () => {
        calendarMode = 'months';
        renderCalendar();
      }, '选择月份'),
      calendarButton('›', 'personal-calendar-nav', () => moveMonth(1), '下个月')
    );
    const grid = document.createElement('div');
    grid.className = 'personal-calendar-day-grid';
    for (const weekday of ['一', '二', '三', '四', '五', '六', '日']) {
      const label = document.createElement('span');
      label.className = 'personal-calendar-weekday';
      label.textContent = weekday;
      grid.append(label);
    }
    const firstWeekday = (new Date(viewYear, viewMonth - 1, 1).getDay() + 6) % 7;
    const days = new Date(viewYear, viewMonth, 0).getDate();
    const previousDays = new Date(viewYear, viewMonth - 1, 0).getDate();
    const isoDay = value => `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
    const cells = [];
    for (let index = firstWeekday; index > 0; index -= 1) {
      const value = new Date(viewYear, viewMonth - 2, previousDays - index + 1);
      cells.push({date: isoDay(value), label: String(value.getDate()), outside: true,
        aria: `${value.getFullYear()}年${value.getMonth() + 1}月${value.getDate()}日`});
    }
    for (let day = 1; day <= days; day += 1) {
      cells.push({date: `${viewYear}-${pad(viewMonth)}-${pad(day)}`, label: String(day), outside: false,
        aria: `${viewYear}年${viewMonth}月${day}日`});
    }
    const trailing = (7 - (firstWeekday + days) % 7) % 7;
    for (let day = 1; day <= trailing; day += 1) {
      const value = new Date(viewYear, viewMonth, day);
      cells.push({date: isoDay(value), label: String(day), outside: true,
        aria: `${value.getFullYear()}年${value.getMonth() + 1}月${value.getDate()}日`});
    }
    for (const cell of cells) {
      const choice = calendarButton(cell.label, `personal-calendar-day${cell.outside ? ' is-outside' : ''}`, () => {
        selectedDate = cell.date;
        const [year, month] = cell.date.split('-').map(Number);
        if (year !== viewYear || month !== viewMonth) {
          viewYear = year;
          viewMonth = month;
        }
        if (onlyDate) commitSelection(true);
        else enterTimeStep();
      }, cell.aria);
      if (cell.date === selectedDate) choice.classList.add('selected');
      grid.append(choice);
    }
    const modes = document.createElement('div');
    modes.className = 'personal-date-mode';
    for (const [dateOnly, label] of [[true, '只选日期'], [false, '指定时间']]) {
      const button = calendarButton(label, 'personal-date-mode-button', () => { onlyDate = dateOnly; renderCalendar(); });
      button.classList.toggle('selected', onlyDate === dateOnly);
      button.setAttribute('aria-pressed', String(onlyDate === dateOnly));
      modes.append(button);
    }
    const hint = document.createElement('p');
    hint.className = 'personal-date-hint';
    hint.textContent = onlyDate ? `使用默认工作时间 ${workTime()}–${workTime(true)}，可在个人设置中修改` : '先选择日期，再在时间线上拖动选择时段';
    const error = document.createElement('p');
    error.dataset.timeError = '';
    error.setAttribute('role', 'alert');
    errorElement = error;
    calendar.append(header, grid);
    options.append(modes, hint, calendar, error);

    if (selectedDate.startsWith(`${viewYear}-${pad(viewMonth)}-`)) {
      const next = calendarButton(onlyDate ? '确认日期' : '下一步：选择时间', 'btn personal-time-next', () => {
        if (onlyDate) commitSelection(true);
        else enterTimeStep();
      });
      options.append(next);
    }
  }

  function renderTimeStep() {
    const api = timeBand();
    if (!api) return;
    if (!selectedDate) selectedDate = todayDay();
    ensureBandForDate(selectedDate, {reset: bandDate !== selectedDate});
    const singleField = !hasStartAndEnd();
    if (singleField) timeMode = 'clock';
    const stepEl = document.createElement('div');
    stepEl.className = 'personal-time-step';

    const rail = document.createElement('aside');
    rail.className = 'personal-time-rail';
    const dateCard = document.createElement('div');
    dateCard.className = 'personal-time-date-card';
    const dateLabel = document.createElement('span');
    dateLabel.className = 'personal-time-date-label';
    dateLabel.textContent = '已选日期';
    const dateValue = document.createElement('strong');
    dateValue.textContent = api.dayLabel(selectedDate);
    dateCard.append(dateLabel, dateValue);
    if (!repeatMode) {
      dateCard.append(calendarButton('更改日期', 'personal-time-change-date', () => {
        step = 0;
        render();
      }, '返回选择日期'));
    } else {
      const repeatHint = document.createElement('p');
      repeatHint.className = 'personal-time-repeat-hint';
      repeatHint.textContent = '重复任务只在系列开始日选择时间，开始与结束日期固定为同一天。';
      dateCard.append(repeatHint);
    }

    const summary = document.createElement('div');
    summary.className = 'personal-time-summary';
    const summaryLabel = document.createElement('span');
    summaryLabel.textContent = singleField ? '已选时间' : '已选时段';
    const rangeLabel = document.createElement('strong');
    rangeLabel.dataset.timeRange = '';
    rangeLabel.setAttribute('aria-live', 'polite');
    const durationLabel = document.createElement('span');
    durationLabel.dataset.timeDuration = '';
    const conflictLabel = document.createElement('span');
    conflictLabel.className = 'personal-time-conflict';
    conflictLabel.dataset.timeConflict = '';
    summary.append(summaryLabel, rangeLabel, durationLabel, conflictLabel);
    summaryView = {rangeLabel, durationLabel, conflictLabel, singleField};

    const modeSwitch = document.createElement('div');
    modeSwitch.className = 'personal-time-mode-switch';
    modeSwitch.hidden = singleField;
    modeSwitch.setAttribute('role', 'group');
    modeSwitch.setAttribute('aria-label', '时间选择方式');
    for (const [mode, label] of [['timeline', '时间线'], ['clock', '精确输入']]) {
      const button = calendarButton(label, 'personal-time-mode-button', () => {
        if (timeMode === mode) return;
        timeMode = mode;
        render();
      }, mode === 'timeline' ? '在时间线上拖动选择时段' : '用小时和分钟精确输入');
      button.dataset.timeModeButton = mode;
      const selected = timeMode === mode;
      button.classList.toggle('selected', selected);
      button.setAttribute('aria-pressed', String(selected));
      modeSwitch.append(button);
    }

    const railHint = document.createElement('p');
    railHint.className = 'personal-time-rail-hint';
    railHint.textContent = singleField
      ? '点小时和分钟选择时间；按 5 分钟取整。'
      : timeMode === 'clock'
        ? '精确输入按 5 分钟取整；开始和结束至少间隔 15 分钟。'
        : '拖动蓝色时段整体平移，拖动上、下边缘调整开始和结束时间；方向键每次 5 分钟，按住 Shift 每次 15 分钟。';
    rail.append(dateCard, summary, modeSwitch, railHint);

    const main = document.createElement('div');
    main.className = 'personal-time-main';

    const timelineCard = document.createElement('div');
    timelineCard.className = 'personal-timeline-card';
    timelineCard.hidden = singleField || timeMode !== 'timeline';
    const timelineHead = document.createElement('div');
    timelineHead.className = 'personal-timeline-head';
    const timelineTitle = document.createElement('strong');
    timelineTitle.textContent = '当天日程与空闲';
    const timelineCount = document.createElement('span');
    timelineCount.textContent = dayBlocks.length ? `当天 ${dayBlocks.length} 项日程` : '当天暂无日程';
    timelineHead.append(timelineTitle, timelineCount);

    const scroll = document.createElement('div');
    scroll.className = 'personal-timeline-scroll';
    const timeline = document.createElement('div');
    timeline.className = 'personal-timeline';
    const labels = document.createElement('div');
    labels.className = 'personal-timeline-labels';
    labels.setAttribute('aria-hidden', 'true');
    const track = document.createElement('div');
    track.className = 'personal-timeline-track';
    track.dataset.timeTrack = '';
    track.dataset.rangeStart = String(range.startMin);
    track.dataset.rangeEnd = String(range.endMin);
    track.style.height = `${((range.endMin - range.startMin) / 60) * 48}px`;
    track.addEventListener('pointerdown', startBackgroundDrag);
    const grid = document.createElement('div');
    grid.className = 'personal-timeline-grid';
    grid.setAttribute('aria-hidden', 'true');
    const rangeHours = (range.endMin - range.startMin) / 60;
    const labelStep = rangeHours <= 10 ? 1 : rangeHours <= 16 ? 2 : 3;
    const firstHour = Math.ceil(range.startMin / 60);
    const lastHour = Math.floor(range.endMin / 60);
    for (let hour = firstHour; hour <= lastHour; hour += 1) {
      const fraction = api.fractionOf(hour * 60, range);
      if ((hour - firstHour) % labelStep === 0) {
        const label = document.createElement('span');
        label.className = 'personal-timeline-label';
        label.textContent = `${pad(hour)}:00`;
        label.style.top = `${fraction * 100}%`;
        labels.append(label);
      }
      const line = document.createElement('span');
      line.className = 'personal-timeline-hour-line';
      line.style.top = `${fraction * 100}%`;
      grid.append(line);
      if (hour < lastHour) {
        const half = document.createElement('span');
        half.className = 'personal-timeline-half-line';
        half.style.top = `${api.fractionOf(hour * 60 + 30, range) * 100}%`;
        grid.append(half);
      }
    }

    const eventsLayer = document.createElement('div');
    eventsLayer.className = 'personal-timeline-events';
    const placed = api.assignLanes(dayBlocks);
    const eventEntries = [];
    for (const block of placed.blocks) {
      const blockTop = api.fractionOf(block.startMin, range);
      const blockBottom = api.fractionOf(block.endMin, range);
      const duration = block.endMin - block.startMin;
      const element = document.createElement('button');
      element.type = 'button';
      element.className = `personal-timeline-event type-${block.type}${duration < 30 ? ' is-short' : ''}${block.completed ? ' is-completed' : ''}${block.cancelled ? ' is-cancelled' : ''}${block.expired ? ' is-expired' : ''}`;
      element.dataset.timeEvent = '';
      element.style.top = `${blockTop * 100}%`;
      element.style.height = `${Math.max(0, blockBottom - blockTop) * 100}%`;
      element.style.left = `${(block.lane / placed.laneCount) * 100}%`;
      element.style.width = `${100 / placed.laneCount}%`;
      const time = document.createElement('span');
      time.className = 'personal-timeline-event-time';
      time.textContent = `${api.hm(block.startMin)}–${api.hm(block.endMin)}`;
      const title = document.createElement('strong');
      title.textContent = block.title;
      element.append(time, title);
      element.setAttribute('aria-label', `${block.title}，${api.hm(block.startMin)}–${api.hm(block.endMin)}，点击使用该时间`);
      element.setAttribute('title', `${api.hm(block.startMin)}–${api.hm(block.endMin)}  ${block.title}（点击使用该时间）`);
      element.addEventListener('click', () => {
        const start = Math.min(block.startMin, Math.max(range.startMin, range.endMin - 15));
        const end = Math.max(block.endMin, start + 15);
        applyBand({start, end});
      });
      eventsLayer.append(element);
      eventEntries.push({block, element});
    }

    const bandEl = document.createElement('div');
    bandEl.className = 'personal-timeline-band';
    bandEl.dataset.timeBand = '';
    bandEl.title = '拖动蓝色时段整体平移，不改变时长';
    const bandStartTime = document.createElement('span');
    bandStartTime.className = 'personal-timeline-band-time is-start';
    bandStartTime.dataset.bandStartTime = '';
    bandStartTime.setAttribute('aria-hidden', 'true');
    const bandEndTime = document.createElement('span');
    bandEndTime.className = 'personal-timeline-band-time is-end';
    bandEndTime.dataset.bandEndTime = '';
    bandEndTime.setAttribute('aria-hidden', 'true');
    const topHandle = makeBandHandle('top');
    const bottomHandle = makeBandHandle('bottom');
    bandEl.append(bandStartTime, bandEndTime, topHandle, bottomHandle);
    bandEl.addEventListener('pointerdown', startBandDrag);
    track.append(grid, eventsLayer, bandEl);
    timeline.append(labels, track);
    scroll.append(timeline);
    const timelineHint = document.createElement('p');
    timelineHint.className = 'personal-timeline-hint';
    timelineHint.textContent = '拖动蓝色时段整体平移，拖动上、下边缘调整开始和结束时间；点击空白处可快速选时，点击日程可套用它的时段。';
    timelineCard.append(timelineHead, scroll, timelineHint);

    const clockCard = document.createElement('div');
    clockCard.className = 'personal-clock-card';
    clockCard.hidden = timeMode !== 'clock';
    const clockTarget = document.createElement('div');
    clockTarget.className = 'personal-clock-target';
    clockTarget.hidden = singleField;
    clockTarget.setAttribute('role', 'group');
    clockTarget.setAttribute('aria-label', '选择要调整的时间');
    const targets = [];
    for (const [edge, label] of [['top', '开始'], ['bottom', '结束']]) {
      const button = calendarButton(`${label} ${api.hm(edge === 'top' ? band.start : band.end)}`, 'personal-clock-target-button', () => {
        clockEdge = edge;
        paintClockSelection();
      }, `调整${label}时间`);
      button.dataset.clockEdge = edge;
      clockTarget.append(button);
      targets.push({edge, button});
    }
    const clockHint = document.createElement('p');
    clockHint.className = 'personal-clock-hint';
    clockHint.textContent = singleField
      ? '点小时和分钟选择时间；按 5 分钟取整。'
      : '先选择要调整的开始或结束时间，再点小时和分钟。另一条边保持不变。';
    const columns = document.createElement('div');
    columns.className = 'personal-clock-columns';
    const hourButtons = [];
    const minuteButtons = [];
    for (const [kind, count, titleText] of [['hour', 24, '小时'], ['minute', 60, '分钟']]) {
      const column = document.createElement('section');
      const caption = document.createElement('h3');
      caption.textContent = titleText;
      const grid = document.createElement('div');
      grid.className = 'personal-time-grid';
      grid.dataset.kind = kind;
      grid.setAttribute('role', 'group');
      grid.setAttribute('aria-label', titleText);
      for (let index = 0; index < count; index += 1) {
        const number = pad(index);
        const choice = calendarButton(number, 'personal-time-choice', () => {
          const edge = clockEdge;
          const current = edge === 'top' ? band.start : band.end;
          const hour = kind === 'hour' ? index : Math.floor(current / 60);
          const minute = kind === 'minute' ? index : current % 60;
          const pointer = hour * 60 + minute;
          if (singleField) applyBand(api.pickWindow(pointer, edge, range));
          else applyBand(api.dragBand({start: band.start, end: band.end, edge, pointer, range}));
        }, `${number}${kind === 'hour' ? '时' : '分'}`);
        if (kind === 'hour') hourButtons.push(choice); else minuteButtons.push(choice);
        grid.append(choice);
      }
      column.append(caption, grid);
      columns.append(column);
    }
    clockCard.append(clockTarget, clockHint, columns);

    main.append(timelineCard, clockCard);
    const error = document.createElement('p');
    error.dataset.timeError = '';
    error.setAttribute('role', 'alert');
    errorElement = error;
    const confirm = calendarButton('确认时间', 'btn personal-time-next', () => commitSelection(false));
    main.append(error, confirm);
    stepEl.append(rail, main);
    options.append(stepEl);

    timelineView = {track, bandEl, bandStartTime, bandEndTime, topHandle, bottomHandle, events: eventEntries};
    clockView = {targets, hourButtons, minuteButtons};
    paintBand();
    requestAnimationFrame(() => {
      if (step !== 1) return;
      if (timeMode === 'clock') {
        const current = clockEdge === 'top' ? band.start : band.end;
        (hourButtons[Math.floor(current / 60)] || hourButtons[0] || confirm)?.focus?.();
      } else {
        (currentEdge() === 'bottom' ? bottomHandle : topHandle).focus?.();
      }
    });
  }

  function render() {
    if (repeatMode) step = 1;
    const labels = ['选择日期', '选择时间'];
    heading.textContent = `${activeField.querySelector('span').textContent} · ${labels[step]}`;
    progress.textContent = repeatMode ? '拖动时间线选择时段' : labels.map((label, index) => index === step ? `● ${label}` : label).join('  →  ');
    back.hidden = repeatMode || step === 0;
    dialog.classList.toggle('is-calendar', step === 0);
    dialog.classList.toggle('is-clock', step === 1);
    dialog.classList.toggle('is-timeline', step === 1 && timeMode === 'timeline');
    options.replaceChildren();
    timelineView = null;
    clockView = null;
    summaryView = null;
    errorElement = null;
    dragState = null;
    if (step === 0) {
      renderCalendar();
      requestAnimationFrame(() => {
        if (step !== 0) return;
        const selected = options.querySelector?.('.personal-calendar-day.selected');
        const next = options.querySelector?.('.personal-time-next');
        (selected || next || dialog.querySelector('[data-time-close]'))?.focus?.();
      });
      return;
    }
    renderTimeStep();
  }

  dialog.addEventListener('time:open', event => {
    activeField = event.detail;
    const value = activeField.querySelector('[data-time-value]');
    const form = activeField.closest('form');
    repeatMode = repeatEnabled(form);
    step = repeatMode ? 1 : 0;
    onlyDate = !repeatMode && activeField.__timeMode === 'date';
    timeMode = hasStartAndEnd() ? 'timeline' : 'clock';
    clockEdge = currentEdge();
    const today = todayDay();
    selectedDate = repeatMode
      ? (seriesDay(form) || today)
      : (validValue(value.value) ? value.value.slice(0, 10) : '');
    const shownDate = selectedDate || today;
    viewYear = Number(shownDate.slice(0, 4));
    viewMonth = Number(shownDate.slice(5, 7));
    calendarMode = 'days';
    ensureBandForDate(selectedDate || today, {reset: true});
    render();
    dialog.showModal();
  });

  nowButton.addEventListener('click', () => {
    const api = timeBand();
    if (!api) return;
    const now = api.parts(Date.now(), formZone());
    if (!repeatMode) selectedDate = now.day;
    const day = selectedDate || now.day;
    const blocks = eventsForDay(day);
    const fullDay = {startMin: 0, endMin: api.DAY_MINUTES};
    const proposed = api.pickWindow(now.minutes, currentEdge(), fullDay, 60, api.MIN_BAND_MINUTES);
    const nextRange = hasStartAndEnd()
      ? api.timelineRange(blocks, workStartMinutes(), workEndMinutes(), proposed)
      : fullDay;
    band = api.clampBand(api.pickWindow(now.minutes, currentEdge(), nextRange, 60, api.MIN_BAND_MINUTES), nextRange);
    range = nextRange;
    dayBlocks = blocks;
    bandDate = day;
    commitSelection(false);
  });
  back.addEventListener('click', () => {
    if (repeatMode) return;
    if (step > 0) {
      step = 0;
      render();
    }
  });
  dialog.querySelector('[data-time-close]').addEventListener('click', () => dialog.close());
  dialog.querySelector('[data-time-cancel]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('pointermove', onPointerMove);
  dialog.addEventListener('pointerup', onPointerEnd);
  dialog.addEventListener('pointercancel', onPointerEnd);
  dialog.addEventListener('close', () => { dragState = null; });
  dialog.addEventListener('cancel', () => { dragState = null; });
}
document.addEventListener('DOMContentLoaded', initTimePicker);
document.addEventListener('personal:navigated', initTimePicker);
document.addEventListener('personal:event-dialog-rendered', initTimePicker);
if (typeof MutationObserver === 'function') new MutationObserver(records => {
  if (records.some(record => [...record.addedNodes].some(node => node.nodeType === 1 &&
    (node.matches?.('input[type="datetime-local"], .personal-time-field') ||
     node.querySelector?.('input[type="datetime-local"], .personal-time-field'))))) initTimePicker();
}).observe(document.documentElement, {childList: true, subtree: true});
document.addEventListener('submit', event => {
  if (event.submitter?.matches?.('[formaction="/my-schedule/parse"]')) return;
  const missing = [...event.target.querySelectorAll('[data-time-required="1"]')].find(input => !input.value);
  if (missing) {
    event.preventDefault();
    missing.closest('.personal-time-field').querySelector('[data-time-trigger]').click();
  }
}, true);
})();
