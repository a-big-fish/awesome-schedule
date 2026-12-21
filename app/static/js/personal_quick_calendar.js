(() => {
  const iso = date => date.toISOString().slice(0, 10);
  function monthDays(month) {
    const first = new Date(`${month.slice(0, 7)}-01T00:00:00Z`);
    first.setUTCDate(1 - (first.getUTCDay() + 6) % 7);
    return Array.from({length: 42}, (_, index) => {
      const day = new Date(first); day.setUTCDate(day.getUTCDate() + index); return iso(day);
    });
  }
  function shiftMonth(month, offset) {
    const date = new Date(`${month.slice(0, 7)}-01T00:00:00Z`);
    date.setUTCMonth(date.getUTCMonth() + offset); return iso(date).slice(0, 7);
  }
  const DEFAULT_EXPANDED = false;
  function expandedFor({small, desktop = DEFAULT_EXPANDED, mobile = DEFAULT_EXPANDED}) {
    return small ? mobile : desktop;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = {monthDays, shiftMonth, DEFAULT_EXPANDED, expandedFor}; return;
  }
  const small = window.matchMedia('(max-width: 1150px)');
  const bound = new WeakSet();
  let desktopExpanded = DEFAULT_EXPANDED, mobileExpanded = DEFAULT_EXPANDED;
  const isSmall = () => small.matches;
  const getPanel = () => document.querySelector('[data-quick-calendar]');
  const getToggle = () => document.querySelector('[data-quick-calendar-toggle]');
  const getBackdrop = () => document.querySelector('[data-quick-calendar-backdrop]');
  const currentExpanded = () => expandedFor({small: isSmall(), desktop: desktopExpanded, mobile: mobileExpanded});
  function focusable(root) {
    return [...root.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])')]
      .filter(element => !element.hidden && element.getClientRects().length > 0);
  }
  function setExpanded(value, {restoreFocus = false} = {}) {
    if (isSmall()) mobileExpanded = value; else desktopExpanded = value;
    const panel = getPanel(), toggle = getToggle(), backdrop = getBackdrop();
    if (!panel || !toggle) return;
    const expanded = currentExpanded();
    const wasExpanded = !panel.hidden;
    panel.hidden = !expanded;
    panel.closest('.personal-layout')?.classList.toggle('quick-calendar-collapsed', !expanded);
    toggle.setAttribute('aria-expanded', String(expanded));
    toggle.setAttribute('aria-label', expanded ? '收起快速跳转日历' : '展开快速跳转日历');
    const drawer = isSmall() && expanded;
    if (backdrop) backdrop.hidden = !drawer;
    document.body.classList.toggle('quick-calendar-drawer-open', drawer);
    if (isSmall()) {
      panel.setAttribute('role', 'dialog');
      panel.setAttribute('aria-modal', 'true');
    } else {
      panel.removeAttribute('role');
      panel.removeAttribute('aria-modal');
    }
    if (drawer && !wasExpanded) {
      const close = panel.querySelector('[data-quick-calendar-close]');
      (close || focusable(panel)[0] || panel).focus?.();
    } else if (!drawer && wasExpanded && isSmall()) {
      if (restoreFocus) toggle.focus?.();
    }
  }
  function init() {
    const panel = getPanel();
    const calendar = document.querySelector('.personal-calendar[data-selected-date]');
    if (!panel || !calendar || bound.has(panel)) return;
    bound.add(panel);
    const selected = calendar.dataset.selectedDate;
    const view = calendar.dataset.selectedView || 'day';
    let month = selected.slice(0, 7);
    const today = new Intl.DateTimeFormat('sv-SE', {timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit'}).format(new Date());
    function render() {
      panel.querySelector('[data-mini-heading]').textContent = `${month.slice(0, 4)}年${Number(month.slice(5))}月`;
      const grid = panel.querySelector('[data-mini-days]'); grid.replaceChildren();
      for (const day of monthDays(month)) {
        const link = document.createElement('a');
        link.href = `/my-schedule?view=${view}&date_value=${day}`;
        link.textContent = Number(day.slice(8));
        link.setAttribute('aria-label', `查看 ${day} 的日程`);
        if (day === selected) { link.classList.add('is-selected'); link.setAttribute('aria-current', 'date'); }
        if (day === today) { link.classList.add('is-today'); link.title = '今天'; }
        if (!day.startsWith(month)) link.classList.add('outside-month');
        grid.append(link);
      }
      const todayLink = panel.querySelector('[data-mini-today]');
      todayLink.href = `/my-schedule?view=${view}&date_value=${today}`;
    }
    panel.addEventListener('click', event => {
      const step = event.target.closest('[data-mini-step]');
      if (step) { month = shiftMonth(month, Number(step.dataset.miniStep)); render(); return; }
      if (event.target.closest('[data-quick-calendar-close]')) { setExpanded(false, {restoreFocus: true}); return; }
      if (isSmall() && event.target.closest('a[href]')) setExpanded(false, {restoreFocus: true});
    });
    const toggle = getToggle();
    toggle?.addEventListener('click', () => setExpanded(!currentExpanded()));
    render();
    if (isSmall()) mobileExpanded = false;
    setExpanded(currentExpanded());
  }
  small.addEventListener('change', () => {
    mobileExpanded = false;
    setExpanded(isSmall() ? false : desktopExpanded);
  });
  document.addEventListener('click', event => {
    if (!isSmall() || !mobileExpanded) return;
    if (event.target.closest?.('[data-quick-calendar], [data-quick-calendar-toggle]')) return;
    setExpanded(false, {restoreFocus: true});
  });
  document.addEventListener('keydown', event => {
    if (!isSmall() || !mobileExpanded) return;
    if (event.key === 'Escape') { event.preventDefault(); setExpanded(false, {restoreFocus: true}); return; }
    if (event.key !== 'Tab') return;
    const panel = getPanel();
    if (!panel) return;
    const items = focusable(panel);
    if (!items.length) { event.preventDefault(); panel.focus?.(); return; }
    const first = items[0], last = items.at(-1);
    const inside = panel.contains(document.activeElement);
    if (event.shiftKey && (!inside || document.activeElement === first)) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && (!inside || document.activeElement === last)) { event.preventDefault(); first.focus(); }
  });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
  document.addEventListener('personal:navigated', init);
})();
