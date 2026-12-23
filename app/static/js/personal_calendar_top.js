(() => {
  // Anything narrower than a full desktop window, plus very short viewports,
  // starts with the top region folded so the timetable keeps the height. A manual
  // choice wins over the viewport default and survives client navigation and resize.
  const COMPACT_QUERY = '(max-width: 1350px), (max-height: 480px)';
  const collapsedFor = ({compact, manual}) => manual ?? compact;
  if (typeof module !== 'undefined' && module.exports) { module.exports = {collapsedFor, COMPACT_QUERY}; return; }
  const compact = window.matchMedia(COMPACT_QUERY);
  let manual = null;
  const isDashboard = () => document.body.classList.contains('personal-dashboard-page');
  const isCollapsed = () => collapsedFor({compact: compact.matches, manual});
  function apply() {
    const collapsed = isCollapsed();
    if (isDashboard()) document.body.classList.toggle('calendar-top-collapsed', collapsed);
    // Two controls share the state: the thin grey strip that only exists while the
    // top is folded, and the subtoolbar button that only exists while it is open.
    document.querySelectorAll('[data-top-toggle]').forEach((button) => {
      button.setAttribute('aria-expanded', String(!collapsed));
      button.setAttribute('aria-label', collapsed ? '展开顶部区域' : '收起顶部区域');
    });
  }
  document.addEventListener('click', (event) => {
    if (!event.target.closest?.('[data-top-toggle]')) return;
    manual = !isCollapsed();
    apply();
  });
  compact.addEventListener('change', () => { if (manual === null) apply(); });
  document.addEventListener('personal:navigated', apply);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', apply);
  else apply();
})();
