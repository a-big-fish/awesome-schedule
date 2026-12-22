(() => {
  // Long, narrow windows (half-screen) and very short viewports start with the
  // top region folded so the timetable keeps the height. A manual choice wins
  // over the viewport default and survives client navigation and resize.
  const COMPACT_QUERY = '(min-width: 600px) and (max-width: 1350px), (max-height: 480px)';
  const collapsedFor = ({compact, manual}) => manual ?? compact;
  if (typeof module !== 'undefined' && module.exports) { module.exports = {collapsedFor, COMPACT_QUERY}; return; }
  const compact = window.matchMedia(COMPACT_QUERY);
  let manual = null;
  const isDashboard = () => document.body.classList.contains('personal-dashboard-page');
  const isCollapsed = () => collapsedFor({compact: compact.matches, manual});
  function apply() {
    const collapsed = isCollapsed();
    if (isDashboard()) document.body.classList.toggle('calendar-top-collapsed', collapsed);
    const button = document.querySelector('[data-top-toggle]');
    if (!button) return;
    button.setAttribute('aria-expanded', String(!collapsed));
    button.setAttribute('aria-label', collapsed ? '展开顶部区域' : '收起顶部区域');
    button.textContent = collapsed ? '展开顶部' : '收起顶部';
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
