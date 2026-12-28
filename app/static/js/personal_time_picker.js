(() => {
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
  let activeField = null;
  let step = 0;
  let selectedDate = '';
  let selectedHour = '';
  let selectedMinute = '';
  let onlyDate = false;
  let repeatMode = false;
  let viewYear = 0;
  let viewMonth = 0;
  let calendarMode = 'days';
  let yearPageStart = 0;

  const pad = number => String(number).padStart(2, '0');
  const validValue = value => /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value);
  const formatValue = value => validValue(value)
    ? `${value.slice(0, 4)}/${value.slice(5, 7)}/${value.slice(8, 10)} ${value.slice(11)}`
    : value || '请选择日期和时间';
  function updateEndFromStart(startValue, sameDay = false) {
    const endField = activeField.closest('form')?.querySelector('[name="end_at"], [name="reviewed_end"]')?.closest('.personal-time-field');
    if (!validValue(startValue) || !endField) return;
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
    endField.querySelector('[data-time-value]').value = endValue;
    endField.querySelector('[data-time-trigger]').textContent = formatValue(endValue);
  }

  dialog.addEventListener('time:open', event => {
      activeField = event.detail;
      const value = activeField.querySelector('[data-time-value]');
      const form = activeField.closest('form');
      repeatMode = repeatEnabled(form);
      step = repeatMode ? 1 : 0;
      onlyDate = !repeatMode && activeField.__timeMode === 'date';
      const today = new Date();
      const todayDay = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`;
      selectedDate = repeatMode
        ? (seriesDay(form) || todayDay)
        : (validValue(value.value) ? value.value.slice(0, 10) : '');
      selectedHour = validValue(value.value) ? value.value.slice(11, 13) : '';
      selectedMinute = validValue(value.value) ? value.value.slice(14, 16) : '';
      const shownDate = selectedDate || todayDay;
      viewYear = Number(shownDate.slice(0, 4));
      viewMonth = Number(shownDate.slice(5, 7));
      calendarMode = 'days';
      render();
      dialog.showModal();
  });

  function calendarButton(label, className, onClick, ariaLabel = label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.textContent = label;
    button.setAttribute('aria-label', ariaLabel);
    button.addEventListener('click', onClick);
    return button;
  }

  function workTime(end = false) {
    return document.querySelector(`meta[name="workday-${end ? 'end' : 'start'}"]`)?.content || (end ? '18:00' : '08:00');
  }

  function commitSelection(dateOnly) {
    const value = activeField.querySelector('[data-time-value]');
    const isEnd = ['end_at', 'reviewed_end'].includes(value.name);
    const next = `${selectedDate}T${dateOnly ? workTime(isEnd) : selectedHour + ':' + selectedMinute}`;
    if ((value.min && next < value.min) || (value.max && next > value.max)) {
      let error = options.querySelector('[data-time-error]');
      if (!error) {
        error = document.createElement('p');
        error.dataset.timeError = '';
        error.setAttribute('role', 'alert');
        options.append(error);
      }
      error.textContent = `请选择允许范围内的时间${value.min ? '（最早 ' + value.min.replace('T', ' ') + '）' : ''}`;
      return;
    }
    value.value = next;
    activeField.__timeMode = dateOnly ? 'date' : 'time';
    activeField.querySelector('[data-time-trigger]').textContent = formatValue(next);
    if (['start_at', 'reviewed_start'].includes(value.name)) {
      const endField = activeField.closest('form')?.querySelector('[name="end_at"], [name="reviewed_end"]')?.closest('.personal-time-field');
      const endValue = endField?.querySelector('[data-time-value]');
      if (!endValue) {
        /* the form has no end field */
      } else if (dateOnly) {
        // A date-only start moves the whole event: pull the end onto the same day when it
        // would otherwise stay behind (previously this compared a wrapper element and threw).
        if (!validValue(endValue.value) || endValue.value <= next) updateEndFromStart(next);
        else endField.__timeMode = 'date';
      } else {
        // Keep an end that still follows the new start; only repair an empty, invalid or
        // no-longer-later end. Repeat tasks must stay on the series day.
        const keepEnd = validValue(endValue.value) && endValue.value > next
          && (!repeatMode || endValue.value.slice(0, 10) === next.slice(0, 10));
        if (!keepEnd) updateEndFromStart(next, repeatMode);
      }
    }
    value.dispatchEvent(new Event('input', {bubbles: true}));
    value.dispatchEvent(new Event('change', {bubbles: true}));
    dialog.close();
    activeField.querySelector('[data-time-trigger]').focus();
  }

  function renderCalendar() {
    if (repeatMode) return;
    progress.textContent = onlyDate ? '选择日期 · 使用默认工作时间' : '选择日期 → 选择时间';
    options.replaceChildren();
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
        else { step = 1; render(); }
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
    hint.textContent = onlyDate ? `使用默认工作时间 ${workTime()}–${workTime(true)}，可在个人设置中修改` : '先选择日期，再选择小时和分钟';
    const error = document.createElement('p');
    error.dataset.timeError = '';
    error.setAttribute('role', 'alert');
    calendar.append(header, grid);
    options.append(modes, hint, calendar, error);

    if (selectedDate.startsWith(`${viewYear}-${pad(viewMonth)}-`)) {
      const next = calendarButton(onlyDate ? '确认日期' : '下一步：选择时间', 'btn personal-time-next', () => {
        if (onlyDate) commitSelection(true);
        else { step = 1; render(); }
      });
      options.append(next);
    }
  }

  function render() {
    if (repeatMode) step = 1;
    const labels = ['选择日期', '选择时间'];
    heading.textContent = `${activeField.querySelector('span').textContent} · ${labels[step]}`;
    progress.textContent = repeatMode ? labels[1] : labels.map((label, index) => index === step ? `● ${label}` : label).join('  →  ');
    back.hidden = repeatMode || step === 0;
    dialog.classList.toggle('is-calendar', step === 0);
    dialog.classList.toggle('is-clock', step === 1);
    options.replaceChildren();

    if (step === 0) {
      renderCalendar();
      return;
    }

    const columns = document.createElement('div');
    columns.className = 'personal-clock-columns';
    for (const [kind, count, title] of [['hour', 24, '小时'], ['minute', 60, '分钟']]) {
      const column = document.createElement('section');
      const caption = document.createElement('h3');
      caption.textContent = title;
      const grid = document.createElement('div');
      grid.className = 'personal-time-grid';
      grid.dataset.kind = kind;
      grid.setAttribute('role', 'group');
      grid.setAttribute('aria-label', title);
      for (let index = 0; index < count; index += 1) {
        const number = pad(index);
        const choice = calendarButton(number, 'personal-time-choice', () => {
          if (kind === 'hour') selectedHour = number;
          else selectedMinute = number;
          grid.querySelectorAll('button').forEach(button => {
            const selected = button === choice;
            button.classList.toggle('selected', selected);
            button.setAttribute('aria-pressed', String(selected));
          });
          confirm.disabled = !selectedHour || !selectedMinute;
        }, `${number}${title === '小时' ? '时' : '分'}`);
        const selected = number === (kind === 'hour' ? selectedHour : selectedMinute);
        choice.classList.toggle('selected', selected);
        choice.setAttribute('aria-pressed', String(selected));
        grid.append(choice);
      }
      column.append(caption, grid);
      columns.append(column);
    }
    const error = document.createElement('p');
    error.dataset.timeError = '';
    error.setAttribute('role', 'alert');
    const confirm = calendarButton('确认时间', 'btn personal-time-next', () => commitSelection(false));
    confirm.disabled = !selectedHour || !selectedMinute;
    options.append(columns, error, confirm);
    requestAnimationFrame(() => {
      columns.querySelectorAll('.selected').forEach(choice => choice.scrollIntoView({block: 'nearest'}));
      (columns.querySelector('.personal-time-grid .selected') || columns.querySelector('button'))?.focus();
    });
  }

  dialog.querySelector('[data-time-now]').addEventListener('click', () => {
    const requestedZone = activeField.closest('form')?.querySelector('[name="timezone"]')?.value || 'Asia/Shanghai';
    const settings = {year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'};
    let formatter;
    try { formatter = new Intl.DateTimeFormat('en-GB', {...settings, timeZone: requestedZone}); }
    catch { formatter = new Intl.DateTimeFormat('en-GB', {...settings, timeZone: 'Asia/Shanghai'}); }
    const parts = Object.fromEntries(formatter.formatToParts(new Date()).map(part => [part.type, part.value]));
    if (!repeatMode) selectedDate = `${parts.year}-${parts.month}-${parts.day}`;
    selectedHour = parts.hour;
    selectedMinute = parts.minute;
    commitSelection(false);
  });
  back.addEventListener('click', () => {
    if (repeatMode) return;
    if (step > 0) {
      step -= 1;
      render();
    }
  });
  dialog.querySelector('[data-time-close]').addEventListener('click', () => dialog.close());
  dialog.querySelector('[data-time-cancel]').addEventListener('click', () => dialog.close());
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
