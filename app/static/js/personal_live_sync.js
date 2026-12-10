(() => {
  const calendar = window.awesomeInterviewCalendarData;
  const ideas = window.awesomeInterviewIdeaData;
  if (typeof EventSource !== 'function' || !calendar || !ideas) return;

  const resources = [calendar, ideas].map(data => ({data, applied: null}));
  const changeDelay = 150;
  const maxRetryDelay = 30000;
  let source = null;
  let timer = null;
  let latest = null;
  let retryDelay = 1000;
  let refreshing = false;
  let pageActive = true;
  let sessionEnded = false;

  function shouldListen() {
    return !sessionEnded && pageActive && !document.hidden && navigator.onLine !== false &&
      ['/my-schedule', '/my-schedule/ideas'].includes(location.pathname.replace(/\/$/, ''));
  }

  function cancelRefresh() {
    clearTimeout(timer);
    timer = null;
  }

  function scheduleRefresh(delay) {
    if (!shouldListen() || refreshing || timer !== null || latest === null ||
        resources.every(resource => resource.applied === latest)) return;
    timer = setTimeout(() => {
      timer = null;
      void refresh();
    }, delay);
  }

  async function refresh() {
    if (!shouldListen()) return;
    const revision = latest;
    refreshing = true;
    await Promise.all(resources.map(async resource => {
      if (resource.applied === revision) return;
      try {
        if (await resource.data.refreshFromNotification()) resource.applied = revision;
      } catch {
        // Leave this revision unapplied so a failed resource can retry independently.
      }
    }));
    refreshing = false;
    if (latest !== revision) scheduleRefresh(changeDelay);
    else if (resources.some(resource => resource.applied !== revision)) {
      scheduleRefresh(retryDelay);
      retryDelay = Math.min(retryDelay * 2, maxRetryDelay);
    }
  }

  function disconnect() {
    source?.close();
    source = null;
    cancelRefresh();
  }

  function reconnectIfVisible() {
    if (!shouldListen()) {disconnect(); return;}
    if (source) return;
    const connection = new EventSource('/api/mobile/v1/sync/events');
    source = connection;
    connection.addEventListener('calendar', event => {
      if (source !== connection || !shouldListen()) return;
      let revision;
      try {revision = JSON.parse(event.data)?.revision;} catch {return;}
      if (typeof revision !== 'string' || !/^[0-9]+$/.test(revision)) return;
      if (latest !== revision) {
        latest = revision;
        retryDelay = 1000;
        cancelRefresh();
      }
      scheduleRefresh(changeDelay);
    });
    // EventSource reconnects transient failures. With an unsupported endpoint the
    // regular foreground, online and manual refresh paths still work.
  }

  function endSession() {
    sessionEnded = true;
    disconnect();
  }

  document.addEventListener('visibilitychange', reconnectIfVisible);
  document.addEventListener('personal:navigated', reconnectIfVisible);
  document.addEventListener('personal:database-restored', () => {
    if (source?.readyState === EventSource.CLOSED) disconnect();
    reconnectIfVisible();
  });
  document.addEventListener('awesome-interview:session-expired', endSession);
  document.addEventListener('personal:calendar-session-ended', endSession);
  window.addEventListener('online', reconnectIfVisible);
  window.addEventListener('offline', disconnect);
  window.addEventListener('pagehide', () => {pageActive = false; disconnect();});
  window.addEventListener('pageshow', () => {pageActive = true; reconnectIfVisible();});
  reconnectIfVisible();
})();
