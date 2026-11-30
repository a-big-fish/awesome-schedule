const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/experience_plaza.js', 'utf8');

function browser(initialCards = ['existing']) {
  let cards = initialCards.map(plazaId => ({dataset: {plazaId}}));
  const events = {}, calls = [], historyCalls = [];
  const status = {textContent: ''};
  const more = {hidden: false, href: '', textContent: '加载更多',
    setAttribute() {}, removeAttribute() {},
    addEventListener(name, callback) {this[name] = callback;}};
  const loader = {
    dataset: {q: '', company: '公司 & %_', order: 'oldest', nextPage: '2'},
    querySelector: selector => selector.includes('status') ? status : more,
    getBoundingClientRect: () => ({top: 5000}),
  };
  const grid = {
    querySelectorAll: () => cards,
    append: card => cards.push(card),
    replaceChildren: (...next) => {cards = next;},
  };
  const count = {textContent: ''};
  const empty = {hidden: false};
  const search = {value: '', addEventListener(name, callback) {this[name] = callback;}};
  const form = {
    elements: {company: {value: '公司 & %_'}, order: {value: 'oldest'}},
    addEventListener(name, callback) {this[name] = callback;},
  };
  const parts = {
    '[data-plaza-loader]': loader, '[data-plaza-grid]': grid, '[data-plaza-filters]': form,
    '[data-plaza-search]': search, '[data-plaza-count]': count, '[data-plaza-empty]': empty,
  };
  let observed;
  const context = {
    URL, URLSearchParams, AbortController, innerHeight: 800, setTimeout, clearTimeout,
    history: {replaceState(state, title, url) {historyCalls.push(url);}},
    location: {origin: 'https://test.local', href: 'https://test.local/my-schedule/experiences/plaza',
      assign(url) {this.redirect = url;}},
    document: {
      querySelector: selector => parts[selector] || null,
      addEventListener: (name, callback) => {events[name] = callback;},
    },
    DOMParser: class {parseFromString(html) {return {querySelectorAll: () =>
      html.split(',').filter(Boolean).map(plazaId => ({dataset: {plazaId}}))};}},
    fetch(url, options) {return new Promise((resolve, reject) => calls.push({url, options, resolve, reject}));},
    window: {IntersectionObserver: true},
    IntersectionObserver: class {constructor(callback) {observed = callback;} observe() {} disconnect() {}},
  };
  vm.runInNewContext(source, context);
  return {
    get cards() {return cards;}, calls, loader, status, more, count, empty, search, form, events, historyCalls,
    intersect: () => observed([{isIntersecting: true}]),
    async reply(html, next_page = null, total = 45) {
      calls.at(-1).resolve({url: 'https://test.local/my-schedule/experiences/plaza', ok: true,
        headers: {get: () => 'application/json'}, json: async () => ({html, next_page, total})});
      await new Promise(resolve => setImmediate(resolve));
    },
  };
}

test('scroll and clicks share one request; append without duplicates and stop at end', async () => {
  const app = browser();
  app.intersect(); app.intersect(); app.more.click({preventDefault() {}});
  assert.equal(app.calls.length, 1);
  const params = app.calls[0].url.searchParams;
  assert.equal(params.get('q'), '');
  assert.equal(params.get('company'), '公司 & %_');
  assert.equal(params.get('order'), 'oldest');
  assert.equal(params.get('page'), '2');
  await app.reply('existing,new,new');
  assert.deepEqual(app.cards.map(card => card.dataset.plazaId), ['existing', 'new']);
  assert.equal(app.status.textContent, '已显示全部面经');
  assert.equal(app.more.hidden, true);
  app.intersect();
  assert.equal(app.calls.length, 1);
});

test('failed loads keep position and require retry rather than looping', async () => {
  const app = browser();
  app.intersect();
  app.calls[0].reject(new Error('offline'));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(app.status.textContent, '加载失败，请重试');
  app.intersect();
  assert.equal(app.calls.length, 1);
  app.more.click({preventDefault() {}});
  assert.equal(app.calls.length, 2);
  assert.equal(app.calls[1].url.searchParams.get('page'), '2');
  await app.reply('retried', 3);
  assert.equal(app.loader.dataset.nextPage, 3);
  assert.equal(app.more.hidden, false);
});

test('navigation aborts the old request and its late result cannot append cards', async () => {
  const app = browser();
  app.intersect();
  app.events['personal:navigated']();
  assert.equal(app.calls[0].options.signal.aborted, true);
  await app.reply('late-result');
  assert.deepEqual(app.cards.map(card => card.dataset.plazaId), ['existing']);
});

test('typing filters from the first page and replaces the whole grid', async () => {
  const app = browser();
  app.search.value = '顺丰';
  app.search.input();
  await new Promise(resolve => setTimeout(resolve, 350));
  const params = app.calls.at(-1).url.searchParams;
  assert.equal(params.get('q'), '顺丰');
  assert.equal(params.get('company'), '公司 & %_');
  assert.equal(params.get('order'), 'oldest');
  assert.equal(params.get('page'), '1');
  assert.equal(params.get('batch'), 'true');
  await app.reply('fresh-a,fresh-b', 2, 7);
  assert.deepEqual(app.cards.map(card => card.dataset.plazaId), ['fresh-a', 'fresh-b']);
  assert.equal(app.count.textContent, '找到 7 篇面经');
  assert.equal(app.empty.hidden, true);
  assert.equal(app.loader.dataset.q, '顺丰');
  assert.equal(String(app.loader.dataset.nextPage), '2');
  assert.equal(app.more.hidden, false);
  assert.match(app.historyCalls.at(-1), /q=%E9%A1%BA%E4%B8%B0/);
});

test('an empty result set shows the empty state and hides load-more', async () => {
  const app = browser();
  app.search.value = 'nothing-matches';
  app.form.submit({preventDefault() {}});
  await new Promise(resolve => setImmediate(resolve));
  await app.reply('', null, 0);
  assert.deepEqual(app.cards, []);
  assert.equal(app.count.textContent, '找到 0 篇面经');
  assert.equal(app.empty.hidden, false);
  assert.equal(app.status.textContent, '没有符合条件的面经');
  assert.equal(app.more.hidden, true);
});
