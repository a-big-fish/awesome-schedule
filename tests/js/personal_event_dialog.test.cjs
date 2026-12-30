const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_event_dialog.js', 'utf8');

function noticeHarness() {
  const appended = [];
  const document = {
    querySelector: () => null,
    createElement: () => ({setAttribute() {}, remove() {}}),
    body: {append(node) {appended.push(node);}},
  };
  return {appended, document};
}

test('the event dialog fallback notice distinguishes create and edit and caps titles', () => {
  const {appended, document} = noticeHarness();
  const notice = vm.runInNewContext(
    source.slice(source.indexOf('  function showOverlapNotice'), source.indexOf('  // The server-rendered fallback'))
      + 'showOverlapNotice',
    {document, setTimeout: fn => fn()},
  );
  notice(['课程'], 'create');
  assert.equal(appended.at(-1).textContent, '新建的日程与「课程」有所重叠。');
  notice(['课程', '会议'], 'edit');
  assert.equal(appended.at(-1).textContent, '修改后的日程与「课程」、「会议」有所重叠。');
  notice(['一', '二', '三', '四'], 'create');
  assert.equal(appended.at(-1).textContent, '新建的日程与「一」、「二」、「三」等安排有所重叠。');
});

test('the event dialog fallback shows the redirect notice once and cleans the URL', () => {
  const {appended, document} = noticeHarness();
  const replaced = [];
  const location = {
    href: 'https://test.local/my-schedule?view=day&date_value=2026-10-02&overlap_action=edit&overlap=%E8%AF%BE%E7%A8%8B',
    search: '?view=day&date_value=2026-10-02&overlap_action=edit&overlap=%E8%AF%BE%E7%A8%8B',
  };
  const history = {state: null, replaceState(state, title, url) {
    replaced.push(url);
    location.href = 'https://test.local' + url;
    location.search = new URL(location.href).search;
  }};
  const run = vm.runInNewContext(
    source.slice(source.indexOf('  function showOverlapNotice'), source.indexOf('  showRedirectOverlapNotice();'))
      + 'showRedirectOverlapNotice',
    {document, location, history, URL, setTimeout: fn => fn()},
  );
  run();
  assert.equal(appended.at(-1).textContent, '修改后的日程与「课程」有所重叠。');
  assert.equal(replaced[0], '/my-schedule?view=day&date_value=2026-10-02');
  run();
  assert.equal(appended.length, 1);
});

test('the event dialog fallback navigates to the overlap redirect instead of reloading', () => {
  assert.match(source, /if \(result\.redirect\) redirect = result\.redirect;/);
  assert.match(source, /else if \(response\.redirected && response\.url\)/);
  assert.match(source, /if \(redirect\) \{ location\.href = redirect; return; \}/);
});
