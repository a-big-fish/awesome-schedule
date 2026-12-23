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
      return {style: {}, dataset: {}, setAttribute() {}, append() {}, addEventListener() {}};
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
