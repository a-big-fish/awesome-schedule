const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/static/js/personal_repeats.js', 'utf8');

test('repeat toggle hides weekday inputs, weekend option and quick date ranges', () => {
  const listeners = {};
  const inputs = [{disabled: false}, {disabled: false}];
  const days = {hidden: false, querySelectorAll: () => inputs};
  const fieldset = {querySelector: selector => selector === '.personal-repeat-days' ? days : null};
  const weekend = {hidden: false};
  const quick = {hidden: false};
  const form = {querySelector: selector => selector === '.personal-weekend-option' ? weekend
    : selector === '[data-quick-dates]' ? quick : null};
  const toggle = {checked: false, listeners: {},
    closest: selector => selector === 'fieldset' ? fieldset : selector === 'form' ? form : null,
    addEventListener(name, fn) {this.listeners[name] = fn;}};
  const document = {
    querySelectorAll: selector => selector === '[data-repeat-enabled]' ? [toggle] : [],
    addEventListener(name, fn) {listeners[name] = fn;},
  };
  vm.runInNewContext(source, {document});
  listeners['personal:navigated']();
  assert.equal(days.hidden, true);
  assert.equal(inputs.every(input => input.disabled), true);
  assert.equal(weekend.hidden, false);
  assert.equal(quick.hidden, false);
  toggle.checked = true;
  toggle.listeners.change();
  assert.equal(days.hidden, false);
  assert.equal(inputs.every(input => !input.disabled), true);
  assert.equal(weekend.hidden, true);
  assert.equal(quick.hidden, true);
  toggle.checked = false;
  toggle.listeners.change();
  assert.equal(quick.hidden, false);
});
