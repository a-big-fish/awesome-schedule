/* One-click date ranges for the personal event form (create, edit, and dialog shell). */
(() => {
  const pad = value => String(value).padStart(2, '0');
  const format = date => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
    + `T${pad(date.getHours())}:${pad(date.getMinutes())}`;

  function quickRange(kind, now, workdayStart, workdayEnd, keepTime = false) {
    const [startHour, startMinute] = (workdayStart || '08:00').split(':').map(Number);
    const [endHour, endMinute] = (workdayEnd || '18:00').split(':').map(Number);
    const year = now.getFullYear();
    const month = now.getMonth();
    const day = now.getDate();
    const start = new Date(year, month, day,
      keepTime ? now.getHours() : (startHour || 0),
      keepTime ? now.getMinutes() : (startMinute || 0), 0, 0);
    let end;
    switch (kind) {
      case 'three_days':
        end = new Date(year, month, day + 2, endHour, endMinute, 0, 0);
        break;
      case 'this_week':
        end = new Date(year, month, day + (7 - now.getDay()) % 7, endHour, endMinute, 0, 0);
        break;
      case 'week':
        end = new Date(year, month, day + 6, endHour, endMinute, 0, 0);
        break;
      case 'month':
        end = new Date(year, month + 1, 0, endHour, endMinute, 0, 0);
        break;
      default:
        end = new Date(year, month, day, endHour, endMinute, 0, 0);
    }
    if (end <= start) end = new Date(start.getTime() + 60 * 60000);
    return {start: format(start), end: format(end)};
  }

  function apply(button) {
    const form = button.closest('form');
    if (!form) return;
    const group = button.closest('[data-quick-dates]');
    const startInput = form.querySelector('[name="start_at"]');
    const current = startInput?.value ? new Date(startInput.value) : null;
    const manual = current && !Number.isNaN(current.getTime());
    const range = quickRange(button.dataset.quickDate, manual ? current : new Date(),
      group?.dataset.workdayStart, group?.dataset.workdayEnd, Boolean(manual));
    for (const [name, value] of [['start_at', range.start], ['end_at', range.end]]) {
      const input = form.querySelector(`[name="${name}"]`);
      if (!input) continue;
      input.value = value;
      input.dispatchEvent(new Event('input', {bubbles: true}));
      input.dispatchEvent(new Event('change', {bubbles: true}));
    }
    const status = form.querySelector('[data-quick-date-status]');
    if (status) {
      status.textContent = `已设置为 ${range.start.replace('T', ' ')} 至 ${range.end.replace('T', ' ')}。`;
    }
  }

  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-quick-date]');
    if (!button) return;
    event.preventDefault();
    apply(button);
  });

  if (typeof window !== 'undefined') {
    window.awesomeInterviewQuickDates = {quickRange, apply};
  }
})();
