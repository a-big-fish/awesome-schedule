(() => {
  const root = document.querySelector('.bagu-plaza-page, .bagu-detail');
  if (!root) return;
  const modeKey = 'bagu-study-mode';
  const buttons = [...root.querySelectorAll('[data-bagu-mode]')];
  const answer = root.querySelector('[data-bagu-answer]');
  const reveal = root.querySelector('[data-bagu-reveal]');
  let mode = 'quiz';
  try { mode = localStorage.getItem(modeKey) === 'recite' ? 'recite' : 'quiz'; } catch { /* optional */ }

  function setAnswer(visible) {
    if (!answer || !reveal) return;
    answer.dataset.hidden = String(!visible);
    reveal.textContent = visible ? '隐藏答案' : '显示答案';
    reveal.setAttribute('aria-pressed', String(visible));
  }

  function applyMode() {
    root.dataset.baguStudy = mode;
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.baguMode === mode));
    if (answer) setAnswer(mode === 'recite');
  }

  for (const button of buttons) {
    button.addEventListener('click', () => {
      mode = button.dataset.baguMode === 'recite' ? 'recite' : 'quiz';
      try { localStorage.setItem(modeKey, mode); } catch { /* optional */ }
      applyMode();
    });
  }
  if (reveal) {
    reveal.addEventListener('click', () => setAnswer(answer?.dataset.hidden === 'true'));
  }
  applyMode();

  const form = root.querySelector('[data-bagu-filter-form]');
  if (form) {
    let timer = null;
    let composing = false;
    const submit = () => {
      if (timer) clearTimeout(timer);
      timer = null;
      if (form.requestSubmit) form.requestSubmit();
      else form.submit();
    };
    for (const select of form.querySelectorAll('select')) select.addEventListener('change', submit);
    for (const checkbox of form.querySelectorAll('input[type="checkbox"]')) checkbox.addEventListener('change', submit);
    const query = form.elements.q;
    if (query) {
      query.addEventListener('compositionstart', () => { composing = true; });
      query.addEventListener('compositionend', () => {
        composing = false;
        if (timer) clearTimeout(timer);
        timer = setTimeout(submit, 250);
      });
      query.addEventListener('input', () => {
        if (composing) return;
        if (timer) clearTimeout(timer);
        timer = setTimeout(submit, 350);
      });
    }
    const clear = root.querySelector('[data-bagu-clear]');
    clear?.addEventListener('click', () => {
      form.reset();
      if (query) query.value = '';
      const marked = form.querySelector('input[name="marked"]');
      if (marked) marked.checked = false;
      submit();
    });
  }

  const grid = root.querySelector('.experience-plaza-grid');
  if (!grid) return;
  const loader = root.querySelector('[data-bagu-load-status]');
  const revealSize = Number(root.dataset.baguRevealSize || 12);
  const pageSize = Number(root.dataset.baguPageSize || 24);
  let nextPage = Number(root.dataset.baguNextPage || 0);
  let loading = false;
  const allCards = () => [...grid.querySelectorAll('[data-bagu-id]')];

  function setStatus(text) {
    if (loader) loader.textContent = text;
  }

  function refreshStatus() {
    const cards = allCards();
    const shown = cards.filter(card => !card.hidden).length;
    const total = Number(root.dataset.baguTotal || cards.length);
    if (nextPage) setStatus(`已显示 ${shown} / ${total} 张，继续下滑自动加载`);
    else setStatus(`已显示 ${shown} / ${total} 张`);
  }

  function nearBottom() {
    return window.scrollY + window.innerHeight >= document.documentElement.scrollHeight * 0.8;
  }

  function revealNext() {
    const hidden = allCards().filter(card => card.hidden);
    if (!hidden.length) return false;
    hidden.slice(0, revealSize).forEach(card => { card.hidden = false; });
    refreshStatus();
    return true;
  }

  async function loadNext() {
    if (loading || !nextPage) return;
    loading = true;
    setStatus('正在加载更多…');
    try {
      const params = new URLSearchParams(location.search);
      params.set('page', String(nextPage));
      params.set('batch', '1');
      const response = await fetch(`${location.pathname}?${params}`, {
        cache: 'no-store', credentials: 'same-origin',
        headers: {Accept: 'application/json'},
      });
      const data = await response.json().catch(() => null);
      if (!response.ok || !data) throw Error('加载更多失败，请稍后重试。');
      const before = allCards().length;
      grid.insertAdjacentHTML('beforeend', data.html || '');
      const added = allCards().slice(before);
      added.forEach(card => { card.hidden = true; });
      added.slice(0, revealSize).forEach(card => { card.hidden = false; });
      nextPage = Number(data.next_page || 0);
      root.dataset.baguNextPage = String(nextPage);
      root.dataset.baguTotal = String(data.total || root.dataset.baguTotal || before + added.length);
      setStatus(nextPage
        ? `已显示 ${allCards().filter(card => !card.hidden).length} / ${root.dataset.baguTotal} 张，继续下滑自动加载`
        : `已显示 ${allCards().filter(card => !card.hidden).length} / ${root.dataset.baguTotal} 张`);
    } catch (error) {
      setStatus(error.message);
    } finally {
      loading = false;
    }
  }

  // Initial page contains 24 cards; expose only 12 until the reader scrolls.
  const initial = allCards();
  initial.slice(revealSize).forEach(card => { card.hidden = true; });
  refreshStatus();

  let ticking = false;
  const onScroll = () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => {
      ticking = false;
      if (!nearBottom()) return;
      const hidden = allCards().some(card => card.hidden);
      if (hidden) revealNext();
      if (!allCards().some(card => card.hidden)) void loadNext();
    });
  };
  window.addEventListener('scroll', onScroll, {passive: true});
  window.addEventListener('resize', onScroll);
  // If the initial 12 cards do not fill the viewport, do not leave a blank page.
  if (document.documentElement.scrollHeight <= window.innerHeight) revealNext();
})();
