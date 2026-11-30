(() => {
  let cleanup = () => {};
  function init() {
    cleanup();
    const loader = document.querySelector('[data-plaza-loader]');
    const grid = document.querySelector('[data-plaza-grid]');
    if (!loader || !grid) return;
    const more = loader.querySelector('[data-plaza-more]');
    const status = loader.querySelector('[data-plaza-status]');
    const form = document.querySelector('[data-plaza-filters]');
    const search = document.querySelector('[data-plaza-search]');
    const count = document.querySelector('[data-plaza-count]');
    const empty = document.querySelector('[data-plaza-empty]');
    let busy = false, active = true, failed = false, observer, controller, timer;
    cleanup = () => { active = false; observer?.disconnect(); controller?.abort(); clearTimeout(timer); };
    const fields = () => ({
      q: (loader.dataset.q || '').trim(),
      company: (loader.dataset.company || '').trim(),
      order: loader.dataset.order || 'newest',
    });
    const urlFor = (page, batch = true) => {
      const url = new URL('/my-schedule/experiences/plaza', location.origin);
      const {q, company, order} = fields();
      url.search = new URLSearchParams({q, company, order, page});
      if (batch) url.searchParams.set('batch', 'true');
      return url;
    };
    const valid = batch => typeof batch.html === 'string'
      && (batch.next_page === null || Number.isInteger(batch.next_page))
      && Number.isInteger(batch.total);
    function applyBatch(batch, {replace}) {
      const fragment = new DOMParser().parseFromString(batch.html, 'text/html');
      const cards = [...fragment.querySelectorAll('[data-plaza-id]')];
      if (replace) {
        grid.replaceChildren(...cards);
      } else {
        const ids = new Set([...grid.querySelectorAll('[data-plaza-id]')].map(card => card.dataset.plazaId));
        cards.forEach(card => {
          if (!ids.has(card.dataset.plazaId)) { grid.append(card); ids.add(card.dataset.plazaId); }
        });
      }
      if (count) count.textContent = `找到 ${batch.total} 篇面经`;
      if (empty) empty.hidden = batch.total !== 0;
      loader.dataset.nextPage = batch.next_page || '';
      status.textContent = batch.next_page ? '下滑加载更多面经'
        : (batch.total ? '已显示全部面经' : '没有符合条件的面经');
      if (more) {
        more.hidden = !batch.next_page;
        if (batch.next_page) more.href = urlFor(batch.next_page, false).href;
      }
      if (!batch.next_page) observer?.disconnect();
    }
    async function request(url) {
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 10000);
      try {
        const response = await fetch(url, {
          credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
          headers: {Accept: 'application/json'},
        });
        if (new URL(response.url).pathname.startsWith('/auth/login') || response.status === 401) {
          if (active) location.assign('/auth/login');
          return null;
        }
        if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw Error('load');
        const batch = await response.json();
        if (!active) return null;
        if (!valid(batch)) throw Error('batch');
        return batch;
      } finally {
        clearTimeout(timeout);
      }
    }
    async function load() {
      if (!active || busy || !loader.dataset.nextPage) return;
      busy = true;
      failed = false;
      more?.setAttribute('aria-disabled', 'true');
      status.textContent = '正在加载…';
      try {
        const batch = await request(urlFor(loader.dataset.nextPage));
        if (!batch) return;
        applyBatch(batch, {replace: false});
      } catch {
        if (active) {
          failed = true;
          status.textContent = '加载失败，请重试';
          if (more) { more.textContent = '重新加载'; more.hidden = false; }
        }
      } finally {
        busy = false;
        more?.removeAttribute('aria-disabled');
        if (active && !failed && loader.dataset.nextPage && loader.getBoundingClientRect().top < innerHeight + 200)
          setTimeout(load, 0);
      }
    }
    async function searchNow() {
      if (!active) return;
      controller?.abort();
      failed = false;
      if (search) loader.dataset.q = search.value.trim();
      if (form?.elements?.company) loader.dataset.company = form.elements.company.value.trim();
      if (form?.elements?.order) loader.dataset.order = form.elements.order.value;
      status.textContent = '正在搜索…';
      if (more) { more.hidden = true; more.textContent = '加载更多'; }
      try {
        const url = urlFor('1');
        const batch = await request(url);
        if (!batch) return;
        applyBatch(batch, {replace: true});
        history.replaceState(null, '', urlFor(1, false).href);
        if (loader.dataset.nextPage && loader.getBoundingClientRect().top < innerHeight + 200) setTimeout(load, 0);
      } catch (error) {
        if (active && error.name !== 'AbortError') {
          failed = true;
          status.textContent = '搜索失败，请重试';
        }
      }
    }
    more?.addEventListener('click', event => { event.preventDefault(); load(); });
    search?.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(searchNow, 300);
    });
    form?.addEventListener('submit', event => {
      event.preventDefault();
      clearTimeout(timer);
      searchNow();
    });
    if ('IntersectionObserver' in window) {
      observer = new IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting) && !failed) load();
      }, {rootMargin: '200px'});
      observer.observe(loader);
    }
    if (loader.dataset.nextPage && loader.getBoundingClientRect().top < innerHeight + 200) setTimeout(load, 0);
  }
  document.addEventListener('personal:navigated', init);
  init();
})();
