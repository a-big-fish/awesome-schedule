const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('app/static/js/personal_note_images.js', 'utf8');

async function noteEditor() {
  const listeners = {};
  const moves = [];
  let selection = null;
  let focused = null;
  class Element {
    constructor(selector, parent = null) { this.selector = selector; this.parent = parent; }
    matches(selectors) { return selectors.split(', ').includes(this.selector); }
    closest(selector) { return this.matches(selector) ? this : this.parent?.closest(selector); }
    focus() { focused = this; }
  }
  const holder = new Element('[data-note-holder]');
  const redactor = new Element('.codex-editor__redactor', holder);
  holder.contains = node => Boolean(node?.closest(holder.selector));
  holder.replaceChildren = () => {};
  holder.addEventListener = (name, handler) => { listeners[name] = handler; };
  const makeBlock = (name, id) => {
    const wrapper = new Element('.ce-block', redactor);
    const content = new Element('.ce-block__content', wrapper);
    const paragraph = name === 'paragraph' ? new Element('.ce-paragraph', content) : null;
    const preview = name === 'image' ? new Element('.personal-note-image-open', content) : null;
    wrapper.querySelector = selector => selector === '.ce-paragraph' ? paragraph : null;
    return {id, name, holder: wrapper, content, paragraph, preview};
  };
  const blocks = [makeBlock('paragraph', 'first'), makeBlock('paragraph', 'last')];
  class EditorJS {
    isReady = Promise.resolve();
    blocks = {
      getBlocksCount: () => blocks.length,
      getBlockByIndex: index => blocks[index],
      getBlockByElement: node => blocks.find(block => block.paragraph === node),
      getBlockIndex: id => blocks.findIndex(block => block.id === id),
      insert: (name, _data, _config, index) => {
        const block = makeBlock(name, 'inserted');
        blocks.splice(index, 0, block);
        return block;
      },
    };
    caret = {setToBlock: (index, position) => moves.push([index, position])};
  }
  const fields = {
    textarea: {value: '', form: {}},
    '[data-note-holder]': holder,
    '[data-note-help]': {},
    '[data-note-status]': {removeAttribute() {}},
  };
  const field = {isConnected: true, dataset: {}, querySelector: selector => fields[selector]};
  vm.runInNewContext(source, {
    Element,
    window: {EditorJS, awesomeInterviewCalendarData: {}},
    document: {
      querySelectorAll: selector => selector === '[data-note-field]' ? [field] : [],
      getSelection: () => selection,
      createElement: () => ({innerHTML: ''}),
      addEventListener() {},
    },
  });
  await new Promise(resolve => setImmediate(resolve));
  return {
    holder, redactor, blocks, moves, makeBlock, get focused() { return focused; },
    select: anchorNode => { selection = {isCollapsed: false, anchorNode}; },
    click(target) {
      let handled = false;
      listeners.click?.({button: 0, target, stopPropagation() { handled = true; }});
      return handled;
    },
  };
}

test('clicking the border, empty redactor or paragraph gutter places a typing caret', async () => {
  const editor = await noteEditor();
  assert.equal(editor.click(editor.holder), true);
  assert.equal(editor.focused, editor.blocks[1].paragraph);
  assert.equal(editor.click(editor.redactor), true);
  assert.equal(editor.click(editor.blocks[0].content), true);
  assert.equal(editor.focused, editor.blocks[0].paragraph);
  assert.deepEqual(editor.moves, [[1, 'end'], [1, 'end'], [0, 'end']]);
  assert.equal(editor.blocks.length, 2);
});

test('blank space after an image opens a paragraph while text selection keeps its native behavior', async () => {
  const editor = await noteEditor();
  const paragraph = editor.blocks[0].paragraph;
  assert.equal(editor.click(paragraph), false);
  const image = editor.makeBlock('image', 'image');
  editor.blocks.push(image);
  assert.equal(editor.click(image.preview), false);
  assert.equal(editor.click(editor.redactor), true);
  assert.equal(editor.blocks.at(-1).name, 'paragraph');
  assert.equal(editor.focused, editor.blocks.at(-1).paragraph);
  editor.select(paragraph);
  assert.equal(editor.click(editor.redactor), false);
  assert.deepEqual(editor.moves, [[3, 'end']]);
});
