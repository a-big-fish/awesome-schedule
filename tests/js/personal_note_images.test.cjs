const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('app/static/js/personal_note_images.js', 'utf8');
const imageUrl = '/my-schedule/note-images/' + 'a'.repeat(64) + '.png';

function makeCanvas({alpha = 255, blobSize = 1000} = {}) {
  const canvas = {
    width: 0, height: 0, draws: [], blobType: null,
    getContext() {
      return {
        drawImage: (...args) => canvas.draws.push(args),
        getImageData: () => ({data: new Uint8ClampedArray([0, 0, 0, alpha])}),
      };
    },
    toBlob(callback, type) {
      canvas.blobType = type;
      callback({size: blobSize, type});
    },
  };
  return canvas;
}

function loadNoteImages({fetch, createImageBitmap, canvas} = {}) {
  const calls = {fetch: [], bitmaps: 0, canvases: []};
  const document = {
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener() {},
    createElement(tag) {
      if (tag === 'canvas') {
        const created = canvas ? canvas() : makeCanvas();
        calls.canvases.push(created);
        return created;
      }
      return new FakeElement(tag);
    },
    get activeElement() { return null; },
    getSelection: () => null,
  };
  const module = {exports: {}};
  const context = {
    module, document,
    window: {},
    crypto: {randomUUID: () => 'test-id'},
    URL: {createObjectURL: () => 'blob:test', revokeObjectURL() {}},
    AbortController,
    setTimeout, clearTimeout,
    fetch: async (url, options) => {
      calls.fetch.push({url, options});
      return fetch ? fetch(url, options) : Promise.reject(Error('unexpected fetch'));
    },
    createImageBitmap: async file => {
      calls.bitmaps++;
      return createImageBitmap ? createImageBitmap(file) : {width: 100, height: 100, close() {}};
    },
    Image: class { decode() { return Promise.resolve(); } },
    console,
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  return {api: module.exports, calls, TypeError: vm.runInContext('TypeError', context)};
}

function matches(element, selector) {
  if (selector.startsWith('.')) return String(element.className).split(/\s+/).includes(selector.slice(1));
  return element.tagName === selector.toUpperCase();
}

function findElement(root, selector) {
  for (const child of root.children) {
    if (matches(child, selector)) return child;
    const nested = findElement(child, selector);
    if (nested) return nested;
  }
  return null;
}

// Minimal DOM node with the attribute, style and listener surface the note image tool uses.
class FakeElement {
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.children = [];
    this.attributes = {};
    this.dataset = {};
    this.style = {};
    this.listeners = {};
    this.log = [];
    this.className = '';
    this.textContent = '';
    this.hidden = false;
    this.clientWidth = 0;
    this.naturalWidth = 0;
    this.naturalHeight = 0;
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
    this.log.push(`attr:${name}=${value}`);
  }
  getAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attributes, name) ? this.attributes[name] : null;
  }
  removeAttribute(name) { delete this.attributes[name]; }
  append(...nodes) {
    for (const node of nodes) {
      node.parent = this;
      this.children.push(node);
    }
  }
  addEventListener(type, handler) { (this.listeners[type] ||= []).push(handler); }
  emit(type, event = {}) { for (const handler of this.listeners[type] || []) handler(event); }
  querySelector(selector) { return findElement(this, selector); }
  focus() {}
  getBoundingClientRect() { return {width: this.clientWidth, height: 0, top: 0, left: 0, right: this.clientWidth, bottom: 0}; }
  get width() { return Number(this.getAttribute('width')) || 0; }
  set width(value) { this.setAttribute('width', value); }
  get height() { return Number(this.getAttribute('height')) || 0; }
  set height(value) { this.setAttribute('height', value); }
  get src() { return this.getAttribute('src') || ''; }
  set src(value) {
    this.attributes.src = String(value);
    this.log.push(`src:${value}`);
  }
}

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return {promise, resolve, reject};
}

function renderNote(api, file, {width = 544.8} = {}) {
  const files = new Map([['upload-1', file]]);
  const changes = [];
  const note = new api.NoteImage({
    data: {uploadId: 'upload-1'},
    config: {files},
    block: {dispatchChange: () => changes.push('change')},
  });
  const figure = note.render();
  figure.clientWidth = width;
  return {
    note,
    figure,
    changes,
    image: figure.querySelector('img'),
    status: figure.querySelector('.personal-note-status'),
    retry: figure.querySelector('.btn'),
  };
}

function makeNote(api, file) {
  const files = new Map([['upload-1', file]]);
  const changes = [];
  const note = new api.NoteImage({
    data: {uploadId: 'upload-1'},
    config: {files},
    block: {dispatchChange: () => changes.push('change')},
  });
  const image = {src: ''};
  note.figure = {
    dataset: {},
    querySelector: selector => selector === 'img' ? image : null,
    focus() {},
  };
  note.status = {
    textContent: '',
    setAttribute() {},
    removeAttribute() {},
  };
  note.retry = {hidden: true, disabled: false};
  return {note, image, changes};
}

test('a timed-out upload is retried and then succeeds', async () => {
  let attempts = 0;
  const {api} = loadNoteImages({
    fetch: async (url, options) => {
      attempts++;
      if (attempts === 1) {
        return await new Promise((resolve, reject) => {
          options.signal.addEventListener('abort', () => reject(options.signal.reason));
        });
      }
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  api.settings.timeoutMs = 10;
  api.settings.retryDelayMs = 0;
  const {note, image, changes} = makeNote(api, {type: 'image/jpeg', size: 100});
  await note.upload();
  assert.equal(attempts, 2);
  assert.equal(note.url, imageUrl);
  assert.equal(image.src, imageUrl);
  assert.equal(note.figure.dataset.noteState, undefined);
  assert.equal(note.retry.hidden, true);
  assert.deepEqual(changes, ['change']);
});

test('a network error is retried and then succeeds', async () => {
  let attempts = 0;
  let VmTypeError;
  const loaded = loadNoteImages({
    fetch: async () => {
      attempts++;
      if (attempts === 1) throw new VmTypeError('Failed to fetch');
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  VmTypeError = loaded.TypeError;
  const {api} = loaded;
  api.settings.retryDelayMs = 0;
  const {note} = makeNote(api, {type: 'image/jpeg', size: 100});
  await note.upload();
  assert.equal(attempts, 2);
  assert.equal(note.url, imageUrl);
  assert.equal(note.figure.dataset.noteState, undefined);
});

test('a temporary server failure is retried', async () => {
  let attempts = 0;
  const {api} = loadNoteImages({
    fetch: async () => {
      attempts++;
      if (attempts === 1) {
        return {ok: false, status: 503, json: async () => ({detail: '暂时无法上传图片，请重试。'})};
      }
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  api.settings.retryDelayMs = 0;
  const {note} = makeNote(api, {type: 'image/jpeg', size: 100});
  await note.upload();
  assert.equal(attempts, 2);
  assert.equal(note.url, imageUrl);
});

test('timeouts stop after the configured retries and show the timeout message', async () => {
  let attempts = 0;
  const {api} = loadNoteImages({
    fetch: async (url, options) => {
      attempts++;
      return await new Promise((resolve, reject) => {
        options.signal.addEventListener('abort', () => reject(options.signal.reason));
      });
    },
  });
  api.settings.timeoutMs = 10;
  api.settings.retryDelayMs = 0;
  const {note} = makeNote(api, {type: 'image/jpeg', size: 100});
  await note.upload();
  assert.equal(attempts, 3);
  assert.equal(note.figure.dataset.noteState, 'failed');
  assert.equal(note.status.textContent, '图片上传超时，请重试。');
  assert.equal(note.retry.hidden, false);
  assert.equal(note.retry.disabled, false);
});

test('a failed upload can be retried manually', async () => {
  let attempts = 0;
  const {api} = loadNoteImages({
    fetch: async () => {
      attempts++;
      if (attempts === 1) {
        return {ok: false, status: 422, json: async () => ({detail: '图片损坏或格式不支持'})};
      }
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  const {note} = makeNote(api, {type: 'image/jpeg', size: 100});
  await note.upload();
  assert.equal(attempts, 1);
  assert.equal(note.figure.dataset.noteState, 'failed');
  assert.equal(note.status.textContent, '图片损坏或格式不支持');
  assert.equal(note.retry.hidden, false);
  assert.equal(note.retry.disabled, false);
  await note.upload();
  assert.equal(attempts, 2);
  assert.equal(note.figure.dataset.noteState, undefined);
  assert.equal(note.retry.hidden, true);
});

test('large photos are resized and re-encoded before the upload request', async () => {
  const canvas = makeCanvas({alpha: 255, blobSize: 1000});
  const bodies = [];
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 4000, height: 3000, close() {}}),
    canvas: () => canvas,
    fetch: async (url, options) => {
      bodies.push(options.body);
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  const file = {type: 'image/jpeg', size: 2 * 1024 * 1024};
  const {note} = makeNote(api, file);
  await note.upload();
  assert.equal(canvas.width, 2560);
  assert.equal(canvas.height, 1920);
  assert.equal(canvas.blobType, 'image/jpeg');
  assert.equal(bodies.length, 1);
  assert.equal(bodies[0].size, 1000);
  assert.equal(bodies[0].type, 'image/jpeg');
});

test('transparent PNG keeps PNG output', async () => {
  const canvas = makeCanvas({alpha: 128, blobSize: 1000});
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 3000, height: 2000, close() {}}),
    canvas: () => canvas,
  });
  const file = {type: 'image/png', size: 2 * 1024 * 1024};
  const result = await api.prepareImage(file);
  assert.equal(canvas.blobType, 'image/png');
  assert.equal(result.type, 'image/png');
});

test('fully transparent clipboard PNG keeps its original bytes for server recovery', async () => {
  const canvas = makeCanvas({alpha: 0, blobSize: 1000});
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 3000, height: 2000, close() {}}),
    canvas: () => canvas,
  });
  const file = {type: 'image/png', size: 2 * 1024 * 1024};
  assert.equal(await api.prepareImage(file), file);
});

test('opaque PNG is converted to JPEG', async () => {
  const canvas = makeCanvas({alpha: 255, blobSize: 1000});
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 3000, height: 2000, close() {}}),
    canvas: () => canvas,
  });
  const file = {type: 'image/png', size: 2 * 1024 * 1024};
  const result = await api.prepareImage(file);
  assert.equal(canvas.blobType, 'image/jpeg');
  assert.equal(result.type, 'image/jpeg');
});

test('GIF animations are uploaded without re-encoding', async () => {
  const bodies = [];
  const {api, calls} = loadNoteImages({
    createImageBitmap: () => { throw Error('GIF must not be decoded'); },
    fetch: async (url, options) => {
      bodies.push(options.body);
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  const file = {type: 'image/gif', size: 2 * 1024 * 1024};
  const {note} = makeNote(api, file);
  await note.upload();
  assert.equal(calls.bitmaps, 0);
  assert.equal(bodies[0], file);
});

test('small images are uploaded untouched', async () => {
  const bodies = [];
  const {api, calls} = loadNoteImages({
    createImageBitmap: () => { throw Error('small image must not be decoded'); },
    fetch: async (url, options) => {
      bodies.push(options.body);
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  const file = {type: 'image/jpeg', size: 100 * 1024};
  const {note} = makeNote(api, file);
  await note.upload();
  assert.equal(calls.bitmaps, 0);
  assert.equal(bodies[0], file);
});

test('compression is skipped when it does not shrink the file', async () => {
  const canvas = makeCanvas({alpha: 255, blobSize: 3 * 1024 * 1024});
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 3000, height: 2000, close() {}}),
    canvas: () => canvas,
  });
  const file = {type: 'image/jpeg', size: 2 * 1024 * 1024};
  assert.equal(await api.prepareImage(file), file);
});

test('compression never produces a file above the 8 MB limit', async () => {
  const canvas = makeCanvas({alpha: 255, blobSize: 9 * 1024 * 1024});
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 3000, height: 2000, close() {}}),
    canvas: () => canvas,
  });
  const file = {type: 'image/jpeg', size: 2 * 1024 * 1024};
  assert.equal(await api.prepareImage(file), file);
});

test('saving is blocked while an image is still uploading', async () => {
  let release;
  const pending = new Promise(resolve => { release = resolve; });
  const {api} = loadNoteImages({
    fetch: async () => {
      await pending;
      return {ok: true, status: 201, json: async () => ({url: imageUrl})};
    },
  });
  const {note} = makeNote(api, {type: 'image/jpeg', size: 100});
  const upload = note.upload();
  assert.equal(note.figure.dataset.noteState, 'uploading');
  const holder = {
    querySelector: selector => selector === '[data-note-state="uploading"]' &&
      note.figure.dataset.noteState === 'uploading' ? note.figure : null,
  };
  assert.throws(() => api.assertNoteReady(holder), /图片正在上传，请稍候再保存。/);
  release();
  await upload;
  assert.equal(note.figure.dataset.noteState, undefined);
  assert.equal(holder.querySelector('[data-note-state="uploading"]'), null);
});

test('saving is blocked after an upload fails', () => {
  const {api} = loadNoteImages();
  const holder = {
    querySelector: selector => selector === '[data-note-state="failed"]' ? {} : null,
  };
  assert.throws(() => api.assertNoteReady(holder), /请重试上传或删除上传失败的图片，再保存日程。/);
});

test('imageSize and reserveImageSize store the intrinsic box on the image', () => {
  const {api} = loadNoteImages();
  const image = new FakeElement('img');
  assert.equal(api.reserveImageSize(image, {width: 1200, height: 800}), true);
  assert.equal(image.getAttribute('width'), '1200');
  assert.equal(image.getAttribute('height'), '800');
  assert.equal(api.reserveImageSize(image, {width: 1200, height: 800}), false);
  assert.equal(api.reserveImageSize(image, null), false);
  const natural = api.imageSize({naturalWidth: 640, naturalHeight: 480});
  assert.equal(natural.width, 640);
  assert.equal(natural.height, 480);
  const intrinsic = api.imageSize({width: 320, height: 200});
  assert.equal(intrinsic.width, 320);
  assert.equal(intrinsic.height, 200);
  assert.equal(api.imageSize({naturalWidth: 0, naturalHeight: 0}), null);
});

test('measureImage reads the decoded dimensions and releases the bitmap', async () => {
  let closed = 0;
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 640, height: 480, close() { closed++; }}),
  });
  const size = await api.measureImage({type: 'image/png', size: 100});
  assert.equal(size.width, 640);
  assert.equal(size.height, 480);
  assert.equal(closed, 1);
});

test('measureImage yields no size when the file cannot be decoded', async () => {
  const {api} = loadNoteImages({
    createImageBitmap: () => { throw Error('cannot decode'); },
  });
  assert.equal(await api.measureImage({type: 'image/png', size: 100}), null);
});

test('the preview waits for the file dimensions before setting src', async () => {
  const bitmap = deferred();
  const upload = deferred();
  const {api} = loadNoteImages({
    createImageBitmap: () => bitmap.promise,
    fetch: async () => upload.promise,
  });
  const {note, figure, image} = renderNote(api, {type: 'image/png', size: 100});
  assert.equal(figure.dataset.noteState, 'uploading');
  assert.equal(figure.dataset.notePending, '', 'the figure holds a placeholder box while measuring');
  assert.equal(image.getAttribute('src'), null, 'src waits for the measured dimensions');
  bitmap.resolve({width: 1200, height: 800, close() {}});
  await note.measuring;
  assert.equal(image.getAttribute('width'), '1200');
  assert.equal(image.getAttribute('height'), '800');
  assert.equal(image.getAttribute('src'), 'blob:test');
  assert.equal(image.style.width, '544.8px');
  assert.equal(image.style.height, '363.2px');
  assert.equal(figure.dataset.notePending, undefined);
  upload.resolve({ok: true, status: 201, json: async () => ({url: imageUrl})});
  await note.uploading;
});

test('the preview reserves the file box and keeps it when the upload replaces src', async () => {
  const upload = deferred();
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 1200, height: 800, close() {}}),
    fetch: async () => upload.promise,
  });
  const {note, figure, image, status, retry} = renderNote(api, {type: 'image/png', size: 100});
  await note.measuring;
  assert.equal(image.style.width, '544.8px');
  assert.equal(image.style.height, '363.2px');
  const before = {width: image.style.width, height: image.style.height};
  upload.resolve({ok: true, status: 201, json: async () => ({url: imageUrl})});
  await note.uploading;
  assert.equal(image.getAttribute('src'), imageUrl);
  assert.equal(image.getAttribute('width'), '1200');
  assert.equal(image.getAttribute('height'), '800');
  assert.equal(image.style.width, before.width);
  assert.equal(image.style.height, before.height);
  assert.equal(figure.dataset.noteState, undefined);
  assert.equal(status.textContent, '');
  assert.equal(retry.hidden, true);
  const widthIndex = image.log.lastIndexOf('attr:width=1200');
  const srcIndex = image.log.lastIndexOf(`src:${imageUrl}`);
  assert.ok(widthIndex >= 0 && srcIndex > widthIndex, 'the box is reserved before src is swapped');
});

test('upload reserves the prepared dimensions before replacing src', async () => {
  const upload = deferred();
  const canvas = makeCanvas({alpha: 255, blobSize: 1000});
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 4000, height: 3000, close() {}}),
    canvas: () => canvas,
    fetch: async () => upload.promise,
  });
  const {note, image} = renderNote(api, {type: 'image/jpeg', size: 2 * 1024 * 1024});
  await note.measuring;
  // The preview shows the original, but the upload reserves the re-encoded size.
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.equal(canvas.width, 2560);
  assert.equal(canvas.height, 1920);
  assert.equal(image.getAttribute('width'), '2560');
  assert.equal(image.getAttribute('height'), '1920');
  upload.resolve({ok: true, status: 201, json: async () => ({url: imageUrl})});
  await note.uploading;
  assert.equal(image.getAttribute('src'), imageUrl);
  assert.equal(image.getAttribute('width'), '2560');
  assert.equal(image.getAttribute('height'), '1920');
  assert.equal(image.style.height, '408.6px');
  const widthIndex = image.log.lastIndexOf('attr:width=2560');
  const srcIndex = image.log.lastIndexOf(`src:${imageUrl}`);
  assert.ok(widthIndex >= 0 && srcIndex > widthIndex, 'the prepared box is reserved before src is swapped');
});

test('a failed upload keeps the reserved image box and shows the retry overlay', async () => {
  const {api} = loadNoteImages({
    createImageBitmap: () => ({width: 1200, height: 800, close() {}}),
    fetch: async () => ({ok: false, status: 422, json: async () => ({detail: '图片损坏或格式不支持'})}),
  });
  const {note, figure, image, status, retry} = renderNote(api, {type: 'image/png', size: 100});
  await note.measuring;
  await note.uploading;
  assert.equal(figure.dataset.noteState, 'failed');
  assert.equal(image.getAttribute('width'), '1200');
  assert.equal(image.getAttribute('height'), '800');
  assert.equal(image.style.width, '544.8px');
  assert.equal(image.style.height, '363.2px');
  assert.equal(status.textContent, '图片损坏或格式不支持');
  assert.equal(retry.hidden, false);
  assert.equal(retry.disabled, false);
});

test('note image status and retry overlays never add height to the figure', () => {
  const css = fs.readFileSync('app/static/css/personal_calendar_workspace.css', 'utf8');
  const rule = selector => {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return css.match(new RegExp(escaped + '\\s*\\{([^}]*)\\}'))?.[1] ?? '';
  };
  assert.match(rule('.personal-note-image'), /position:\s*relative/);
  assert.match(rule('.personal-note-image[data-note-pending]'), /min-height:\s*8rem/);
  assert.match(rule('.personal-note-image .personal-note-status'), /position:\s*absolute/);
  assert.match(rule('.personal-note-image .personal-note-status'), /bottom:\s*0/);
  assert.match(rule('.personal-note-image .personal-note-status'), /pointer-events:\s*none/);
  assert.match(rule('.personal-note-image .btn'), /position:\s*absolute/);
  assert.doesNotMatch(rule('.personal-note-image .btn'), /margin-top/);
  assert.match(rule('.personal-note-image[data-note-state="failed"] .personal-note-status'), /bottom:\s*46px/);
  assert.match(rule('.personal-note-status:empty'), /display:\s*none/);
  assert.match(rule('.personal-note-image .personal-note-status[data-error]'), /color:\s*var\(--danger\)/);
});
