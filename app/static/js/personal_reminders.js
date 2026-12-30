/* Browser schedule reminders: pure planning helpers plus the toolbar toggle and timers. */
(() => {
  const OFFSETS = [0, 10, 30, 60, 180, 1440];
  const HORIZON_MS = 48 * 60 * 60 * 1000;
  const GRACE_MS = 3 * 60 * 1000;
  const FIRE_GRACE_MS = 10 * 60 * 1000;
  const STORAGE_PREFIX = 'awesome-interview-reminders';
  const SW_URL = '/personal-reminder-sw.js';
  // Web reminders are a browser-level channel: the toolbar toggle and Notification
  // permission decide delivery, independent of the per-device phone/Windows switches.

  function eventUrl(id) {
    return `/my-schedule/events/${encodeURIComponent(id)}`;
  }

  function reminderKey(eventId, start, offset) {
    return `${eventId}:${start}:${offset}`;
  }

  function formatClock(ms, zone = 'Asia/Shanghai') {
    const format = timeZone => {
      const parts = new Intl.DateTimeFormat('en-CA', {
        timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
      }).formatToParts(ms);
      const hour = parts.find(part => part.type === 'hour')?.value ?? '00';
      const minute = parts.find(part => part.type === 'minute')?.value ?? '00';
      return `${hour}:${minute}`;
    };
    try {
      return format(zone);
    } catch {
      try {
        return format('Asia/Shanghai');
      } catch {
        const date = new Date(ms);
        return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`;
      }
    }
  }

  function notificationContent(reminder) {
    return {
      title: `日程提醒：${reminder.title}`,
      body: `${formatClock(reminder.start, reminder.timezone)} · ${reminder.title}`,
    };
  }

  function statusFor({ supported, permission, enabled }) {
    if (!supported) return { state: 'unsupported', label: '不支持', pressed: false };
    if (permission === 'denied') return { state: 'denied', label: '权限已拒绝', pressed: false };
    if (enabled && permission === 'granted') return { state: 'enabled', label: '已开启', pressed: true };
    return { state: 'disabled', label: '未开启', pressed: false };
  }

  // Expand repeat occurrences through the calendar model and keep only reminders that
  // are still upcoming (or just past due inside the grace window) for the next horizon.
  function planReminders(snapshot, now, options = {}) {
    const { model, horizonMs = HORIZON_MS, graceMs = GRACE_MS } = options;
    const delivered = options.delivered instanceof Set ? options.delivered : new Set(options.delivered || []);
    if (!snapshot || !Array.isArray(snapshot.events) || !model || typeof model.project !== 'function') return [];
    const today = model.parts(now).day;
    const ctx = model.project(snapshot, today, 'week', now);
    const result = [];
    const seen = new Set();
    for (const event of ctx.expanded || []) {
      if (event.deleted_at || event.completed_at || event.cancelled_at || event.expired_unfinished_at) continue;
      const offsets = Array.isArray(event.reminder_offsets_minutes) ? event.reminder_offsets_minutes : [];
      const start = Number(event.start);
      const end = Number(event.end);
      if (!Number.isFinite(start) || !Number.isFinite(end)) continue;
      for (const raw of offsets) {
        if (raw === null || raw === undefined || raw === '' || typeof raw === 'boolean') continue;
        const offset = Number(raw);
        if (!Number.isInteger(offset) || !OFFSETS.includes(offset)) continue;
        const dueAt = start - offset * 60000;
        if (dueAt > now + horizonMs) continue;
        if (dueAt < now - graceMs) continue;
        // A start reminder stays useful while the event runs; earlier offsets stop at the start.
        if (offset === 0 ? now >= end : now >= start) continue;
        const key = reminderKey(event.id, start, offset);
        if (seen.has(key) || delivered.has(key)) continue;
        seen.add(key);
        result.push({
          key,
          eventId: event.id,
          title: String(event.title || '日程'),
          start,
          end,
          dueAt,
          offset,
          timezone: event.timezone || 'Asia/Shanghai',
          url: eventUrl(event.id),
        });
      }
    }
    return result.sort((a, b) => a.dueAt - b.dueAt || a.key.localeCompare(b.key));
  }

  const api = {
    OFFSETS, HORIZON_MS, GRACE_MS, FIRE_GRACE_MS, SW_URL,
    eventUrl, reminderKey, formatClock, notificationContent, statusFor, planReminders,
  };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
    return;
  }

  const scope = document.querySelector('meta[name="calendar-user"]')?.content;
  if (!scope || document.querySelector('meta[name="guest-browsing"]')) return;

  const calendarModel = () => window.awesomeInterviewCalendarModel;
  const calendarData = () => window.awesomeInterviewCalendarData;
  const enabledKey = () => `${STORAGE_PREFIX}:enabled:${scope}`;
  const deliveredKey = () => `${STORAGE_PREFIX}:delivered:${scope}`;
  const timers = new Map();
  let rescheduleTimer = null;
  let periodic = null;
  let registration = null;
  let registrationPromise = null;

  function readFlag() {
    try {
      return localStorage.getItem(enabledKey()) === '1';
    } catch {
      return false;
    }
  }

  function setEnabled(value) {
    try {
      localStorage.setItem(enabledKey(), value ? '1' : '0');
    } catch {
      // Storage may be unavailable; the in-memory state still reflects the click.
    }
  }

  function readDelivered() {
    try {
      const raw = localStorage.getItem(deliveredKey());
      const parsed = raw ? JSON.parse(raw) : {};
      return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {};
    } catch {
      return {};
    }
  }

  function deliveredSet(now) {
    const keys = new Set();
    for (const [key, due] of Object.entries(readDelivered())) {
      if (Number.isFinite(due) && due >= now - 7 * 86400000) keys.add(key);
    }
    return keys;
  }

  function markDelivered(key, dueAt, now) {
    const data = readDelivered();
    data[key] = dueAt;
    const kept = Object.entries(data)
      .filter(([, due]) => Number.isFinite(due) && due >= now - 7 * 86400000)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 500);
    try {
      localStorage.setItem(deliveredKey(), JSON.stringify(Object.fromEntries(kept)));
    } catch {
      // Without storage the delivered set is best-effort; the timer still fires once.
    }
  }

  function notificationSupported() {
    return typeof window.Notification === 'function' && typeof window.Notification.permission === 'string';
  }

  function effectiveEnabled() {
    return readFlag() && notificationSupported() && window.Notification.permission === 'granted';
  }

  function currentStatus() {
    const supported = notificationSupported();
    return statusFor({
      supported,
      permission: supported ? window.Notification.permission : 'unsupported',
      enabled: readFlag(),
    });
  }

  function renderStatus() {
    const control = document.querySelector('[data-browser-reminders]');
    if (!control) return;
    const info = currentStatus();
    control.dataset.reminderState = info.state;
    const button = control.querySelector('[data-browser-reminders-toggle]');
    if (button) {
      button.setAttribute('aria-pressed', String(info.pressed));
      button.disabled = info.state === 'unsupported';
      button.title = info.state === 'unsupported' ? '当前浏览器不支持系统通知'
        : info.state === 'denied' ? '通知权限已被拒绝，请在浏览器设置中允许'
          : info.pressed ? '点击关闭浏览器提醒' : '点击开启浏览器提醒';
    }
    const status = control.querySelector('[data-browser-reminders-status]');
    if (status) status.textContent = info.label;
  }

  function waitForActive(reg) {
    if (reg.active) return Promise.resolve(reg);
    return new Promise(resolve => {
      const timer = setTimeout(() => resolve(reg), 5000);
      const finish = () => {
        if (!reg.active) return;
        clearTimeout(timer);
        resolve(reg);
      };
      for (const worker of [reg.installing, reg.waiting]) {
        worker?.addEventListener('statechange', finish);
      }
      reg.addEventListener('updatefound', () => {
        reg.installing?.addEventListener('statechange', finish);
      });
      finish();
    });
  }

  function ensureRegistration() {
    if (!('serviceWorker' in navigator)) return Promise.resolve(null);
    if (registration?.active) return Promise.resolve(registration);
    if (!registrationPromise) {
      registrationPromise = Promise.resolve()
        .then(() => registration || navigator.serviceWorker.register(SW_URL, { scope: '/' }))
        .then(reg => {
          registration = reg;
          return waitForActive(reg);
        })
        .catch(() => null)
        .finally(() => {
          registrationPromise = null;
        });
    }
    return registrationPromise;
  }

  async function show(reminder) {
    const { title, body } = notificationContent(reminder);
    const options = {
      body,
      tag: reminder.key,
      data: { url: reminder.url, eventId: reminder.eventId },
      icon: '/static/img/logo2.png',
      badge: '/static/img/logo2.png',
    };
    const reg = await ensureRegistration();
    if (reg && typeof reg.showNotification === 'function') {
      try {
        await reg.showNotification(title, options);
        return;
      } catch {
        // Fall through to the page-level Notification constructor.
      }
    }
    if (typeof window.Notification === 'function') {
      try {
        const notification = new window.Notification(title, options);
        notification.onclick = () => {
          try {
            window.focus();
          } catch {
            // Focusing is best-effort; navigation still happens.
          }
          window.location.href = reminder.url;
          notification.close();
        };
      } catch {
        // Permission or platform restrictions can reject the constructor.
      }
    }
  }

  async function fire(reminder) {
    if (!effectiveEnabled()) return;
    const now = Date.now();
    const delivered = deliveredSet(now);
    if (delivered.has(reminder.key)) return;
    const snapshot = calendarData()?.snapshot?.();
    const model = calendarModel();
    if (!snapshot || !model) return;
    // Re-plan at fire time so a completed, cancelled or deleted event stays silent.
    let current;
    try {
      current = planReminders(snapshot, now, { model, delivered, graceMs: FIRE_GRACE_MS });
    } catch {
      return;
    }
    if (!current.some(item => item.key === reminder.key)) return;
    markDelivered(reminder.key, reminder.dueAt, now);
    await show(reminder);
  }

  function clearReminderTimers() {
    for (const timer of timers.values()) clearTimeout(timer);
    timers.clear();
  }

  function clearAllTimers() {
    clearReminderTimers();
    clearTimeout(rescheduleTimer);
    rescheduleTimer = null;
  }

  function reschedule() {
    clearReminderTimers();
    if (!effectiveEnabled()) return;
    const snapshot = calendarData()?.snapshot?.();
    const model = calendarModel();
    if (!snapshot || !model) return;
    const now = Date.now();
    const delivered = deliveredSet(now);
    let reminders;
    try {
      reminders = planReminders(snapshot, now, { model, delivered });
    } catch {
      return;
    }
    for (const reminder of reminders) {
      const delay = Math.max(0, reminder.dueAt - now);
      const timer = setTimeout(() => {
        timers.delete(reminder.key);
        void fire(reminder).catch(() => {});
      }, delay);
      timers.set(reminder.key, timer);
    }
  }

  function scheduleReschedule(delay = 0) {
    clearTimeout(rescheduleTimer);
    rescheduleTimer = setTimeout(() => {
      rescheduleTimer = null;
      reschedule();
    }, delay);
  }

  async function toggle() {
    if (!notificationSupported()) {
      renderStatus();
      return;
    }
    if (effectiveEnabled()) {
      setEnabled(false);
      clearAllTimers();
      renderStatus();
      return;
    }
    if (window.Notification.permission === 'denied') {
      setEnabled(false);
      clearAllTimers();
      renderStatus();
      return;
    }
    let permission = window.Notification.permission;
    if (permission !== 'granted') {
      try {
        permission = await window.Notification.requestPermission();
      } catch {
        permission = 'denied';
      }
    }
    if (permission !== 'granted') {
      setEnabled(false);
      clearAllTimers();
      renderStatus();
      return;
    }
    setEnabled(true);
    await ensureRegistration();
    renderStatus();
    reschedule();
  }

  function init() {
    renderStatus();
    if (effectiveEnabled()) {
      void ensureRegistration();
      if (calendarData()?.snapshot?.()) {
        reschedule();
      } else if (['/my-schedule', '/my-schedule/experiences/plaza'].includes(location.pathname)) {
        const ensure = calendarData()?.ensure;
        if (typeof ensure === 'function') {
          Promise.resolve(ensure()).then(() => {
            if (effectiveEnabled()) reschedule();
          }).catch(() => {});
        }
      }
    } else {
      clearReminderTimers();
    }
    if (!periodic) periodic = setInterval(() => scheduleReschedule(0), 30 * 60 * 1000);
  }

  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-browser-reminders-toggle]');
    if (!button) return;
    event.preventDefault();
    void toggle();
  });
  document.addEventListener('personal:calendar-mutated', () => scheduleReschedule(0));
  document.addEventListener('personal:database-restored', () => scheduleReschedule(0));
  document.addEventListener('personal:navigated', init);
  document.addEventListener('personal:calendar-session-ended', () => {
    clearAllTimers();
    renderStatus();
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      renderStatus();
      scheduleReschedule(1500);
    }
  });
  window.addEventListener('online', () => scheduleReschedule(1500));
  window.addEventListener('pageshow', () => {
    renderStatus();
    scheduleReschedule(0);
  });
  window.addEventListener('storage', event => {
    if (event.key === enabledKey() || event.key === deliveredKey()) {
      renderStatus();
      scheduleReschedule(0);
    }
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
