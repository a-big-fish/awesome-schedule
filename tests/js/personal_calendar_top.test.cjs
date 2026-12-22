const {test}=require('node:test');
const assert=require('node:assert/strict');
const top=require('../../app/static/js/personal_calendar_top.js');

test('top region follows the viewport default until the user toggles', () => {
  assert.equal(top.collapsedFor({compact: true, manual: null}), true);
  assert.equal(top.collapsedFor({compact: false, manual: null}), false);
  assert.equal(top.collapsedFor({compact: true, manual: false}), false);
  assert.equal(top.collapsedFor({compact: false, manual: true}), true);
});

test('narrow, half-screen and very short viewports default to the compact top', () => {
  assert.match(top.COMPACT_QUERY, /max-width: 1350px/);
  assert.match(top.COMPACT_QUERY, /max-height: 480px/);
  assert.doesNotMatch(top.COMPACT_QUERY, /min-width/);
});
