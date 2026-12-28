(() => {
  const endpoint = '/my-schedule/note-images';
  const imagePath = /^\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp)$/;
  const imageMarker = /!\[备注图片\]\((\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp))\)/g;
  const maxImageBytes = 8 * 1024 * 1024;
  const settings = {
    timeoutMs: 120_000,
    retries: 2,
    retryDelayMs: 1_000,
    compressMinBytes: 512 * 1024,
    maxEdge: 2560,
    quality: 0.85,
  };
  const active = new Map();
  const forms = new WeakMap();
  let editorLibrary;

  function loadEditor(src) {
    if (window.EditorJS) return Promise.resolve(window.EditorJS);
    editorLibrary ??= new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = src;
      script.onload = () => window.EditorJS ? resolve(window.EditorJS) : reject(Error('Editor.js unavailable'));
      script.onerror = reject;
      document.head.append(script);
    }).catch(error => {
      editorLibrary = undefined;
      throw error;
    });
    return editorLibrary;
  }

  function imageSize(source) {
    const width = source?.naturalWidth || source?.width || 0;
    const height = source?.naturalHeight || source?.height || 0;
    return width > 0 && height > 0 ? {width, height} : null;
  }

  // Reserve the final box before an image loads or swaps src so the note editor
  // never collapses the preview and shifts the paragraphs below it.
  function reserveImageSize(image, size) {
    const box = imageSize(size);
    if (!image || !box) return false;
    const width = String(box.width), height = String(box.height);
    const currentWidth = typeof image.getAttribute === 'function' ? image.getAttribute('width') : image.width;
    const currentHeight = typeof image.getAttribute === 'function' ? image.getAttribute('height') : image.height;
    image.width = box.width;
    image.height = box.height;
    if (typeof image.setAttribute === 'function') {
      image.setAttribute('width', width);
      image.setAttribute('height', height);
    }
    return String(currentWidth ?? '') !== width || String(currentHeight ?? '') !== height;
  }

  async function measureImage(file) {
    let decoded;
    try {
      decoded = await decodeImage(file);
      return imageSize(decoded.source);
    } catch {
      return null;
    } finally {
      decoded?.release();
    }
  }

  function makeImagePreview(src, lazy = false, size = null, defer = false) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'personal-note-image-open';
    button.dataset.noteImageOpen = '';
    button.setAttribute('aria-haspopup', 'dialog');
    button.setAttribute('aria-label', '放大备注图片');
    const image = document.createElement('img');
    image.alt = '备注图片';
    image.draggable = false;
    if (lazy) image.loading = 'lazy';
    reserveImageSize(image, size);
    const retry = document.createElement('span');
    retry.className = 'personal-note-image-retry';
    retry.textContent = '图片加载失败，点击重试';
    retry.hidden = true;
    image.addEventListener('error', () => {
      image.hidden = true;
      retry.hidden = false;
      delete button.dataset.noteImageOpen;
      button.removeAttribute('aria-haspopup');
      button.setAttribute('aria-label', '重新加载备注图片');
    });
    image.addEventListener('load', () => {
      if (!image.getAttribute('width') || !image.getAttribute('height')) reserveImageSize(image, image);
      image.hidden = false;
      retry.hidden = true;
      button.dataset.noteImageOpen = '';
      button.setAttribute('aria-haspopup', 'dialog');
      button.setAttribute('aria-label', '放大备注图片');
    });
    button.addEventListener('click', () => {
      if (retry.hidden) return;
      image.loading = 'eager';
      image.removeAttribute('src');
      image.src = src;
    });
    button.append(image, retry);
    if (!defer) image.src = src;
    return button;
  }

  function noteParts(note) {
    const parts = [];
    let start = 0;
    for (const match of note.matchAll(imageMarker)) {
      if (match.index > start) parts.push({text: note.slice(start, match.index)});
      parts.push({url: match[1]});
      start = match.index + match[0].length;
    }
    if (start < note.length) parts.push({text: note.slice(start)});
    return parts;
  }

  function paragraph(text = '') {
    const node = document.createElement('div');
    node.textContent = text;
    return {type: 'paragraph', data: {text: node.innerHTML.replaceAll('\n', '<br>')}};
  }

  function blockData(note) {
    const blocks = noteParts(note).flatMap(part => part.url ?
      [{type: 'image', data: {url: part.url}}] : part.text.split('\n').map(paragraph));
    if (!blocks.length || blocks.at(-1).type === 'image') blocks.push(paragraph());
    return {blocks};
  }

  function fragmentText(fragment) {
    if (fragment.childNodes.length === 1 && fragment.firstChild.nodeName === 'BR') return '';
    fragment.querySelectorAll('br').forEach(node => node.replaceWith('\n'));
    return fragment.textContent;
  }

  function toNote(blocks) {
    let note = '', previousParagraph = false;
    for (const {type, data} of blocks) {
      if (type === 'paragraph') {
        const template = document.createElement('template');
        template.innerHTML = data.text || '';
        if (previousParagraph) note += '\n';
        note += fragmentText(template.content);
      } else if (type === 'image' && imagePath.test(data.url)) {
        note += '![备注图片](' + data.url + ')';
      }
      previousParagraph = type === 'paragraph';
    }
    return note;
  }

  function mayHaveAlpha(file) {
    return file.type !== 'image/jpeg' && file.type !== 'image/bmp';
  }

  function alphaState(context, width, height) {
    const {data} = context.getImageData(0, 0, width, height);
    let transparent = false;
    let allZero = true;
    for (let index = 3; index < data.length; index += 4) {
      const alpha = data[index];
      if (alpha < 255) transparent = true;
      if (alpha !== 0) allZero = false;
    }
    if (allZero) return 'invisible';
    return transparent ? 'transparent' : 'opaque';
  }

  async function decodeImage(file) {
    if (typeof createImageBitmap === 'function') {
      const bitmap = await createImageBitmap(file);
      return {source: bitmap, release: () => bitmap.close?.()};
    }
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.src = url;
    await (image.decode ? image.decode() : new Promise((resolve, reject) => {
      image.onload = resolve;
      image.onerror = reject;
    }));
    return {source: image, release: () => URL.revokeObjectURL(url)};
  }

  async function prepareImageSize(file) {
    if (!file || typeof file.type !== 'string' || !file.type.startsWith('image/') ||
        file.type === 'image/gif' || file.size <= settings.compressMinBytes) return {file, size: null};
    let decoded;
    try {
      decoded = await decodeImage(file);
      const {source} = decoded;
      const width = source.naturalWidth || source.width || 0;
      const height = source.naturalHeight || source.height || 0;
      if (!width || !height) return {file, size: null};
      const scale = Math.min(1, settings.maxEdge / Math.max(width, height));
      const targetWidth = Math.max(1, Math.round(width * scale));
      const targetHeight = Math.max(1, Math.round(height * scale));
      const canvas = document.createElement('canvas');
      canvas.width = targetWidth;
      canvas.height = targetHeight;
      const context = canvas.getContext('2d');
      if (!context || typeof canvas.toBlob !== 'function') return {file, size: {width, height}};
      context.drawImage(source, 0, 0, targetWidth, targetHeight);
      const alpha = mayHaveAlpha(file) ? alphaState(context, targetWidth, targetHeight) : 'opaque';
      // A fully transparent clipboard PNG may still hide recoverable RGB data; keep its bytes.
      if (alpha === 'invisible') return {file, size: {width, height}};
      const type = alpha === 'transparent' ? 'image/png' : 'image/jpeg';
      const blob = await new Promise(resolve => canvas.toBlob(resolve, type, settings.quality));
      if (!blob || !blob.size || blob.size >= file.size || blob.size > maxImageBytes) {
        return {file, size: {width, height}};
      }
      return {file: blob, size: {width: targetWidth, height: targetHeight}};
    } catch {
      return {file, size: null};
    } finally {
      decoded?.release();
    }
  }

  async function prepareImage(file) {
    return (await prepareImageSize(file)).file;
  }

  async function uploadPicture(file, signal) {
    const response = await fetch(endpoint, {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: {'Content-Type': 'application/octet-stream',
        'X-CSRF-Token': document.querySelector('meta[name="calendar-csrf"]')?.content || ''},
      body: file, signal,
    });
    const data = await response.json().catch(() => null);
    if (!response.ok || !imagePath.test(data?.url || '')) {
      const error = Error(typeof data?.detail === 'string' ? data.detail : '图片上传失败，请重试。');
      error.status = response.status;
      error.retryable = response.status >= 500 || response.status === 408 || response.status === 429;
      throw error;
    }
    return data.url;
  }

  class NoteImage {
    constructor({data, config, block}) {
      this.url = imagePath.test(data.url || '') ? data.url : '';
      this.file = config.files.get(data.uploadId);
      config.files.delete(data.uploadId);
      this.block = block;
      this.removed = false;
    }

    render() {
      this.figure = document.createElement('figure');
      this.figure.className = 'personal-note-image';
      this.figure.tabIndex = -1;
      if (!this.url && !this.file) return this.figure;
      if (!this.url) {
        this.preview = URL.createObjectURL(this.file);
        // Hold a placeholder box until the file dimensions are known so the status
        // overlay never floats above the figure.
        this.figure.dataset.notePending = '';
      }
      const previewButton = makeImagePreview(this.url || this.preview, false, null, !this.url);
      this.image = previewButton.querySelector('img');
      this.image?.addEventListener('load', () => {
        const natural = imageSize(this.image);
        if (natural && !this.preparedSize) {
          this.size = natural;
          reserveImageSize(this.image, natural);
        }
        this.fitImage();
        this.settlePreview();
      });
      if (typeof ResizeObserver === 'function') {
        this.resizeObserver = new ResizeObserver(() => this.fitImage());
        this.resizeObserver.observe(this.figure);
        // The figure is fit-content, so it does not grow back when the dialog widens;
        // observe the block wrapper that actually holds the available width.
        if (typeof queueMicrotask === 'function') queueMicrotask(() => this.observeParent());
        else setTimeout(() => this.observeParent(), 0);
      }
      this.status = document.createElement('figcaption');
      this.status.className = 'personal-note-status';
      this.status.role = 'status';
      this.retry = document.createElement('button');
      this.retry.type = 'button';
      this.retry.className = 'btn secondary small';
      this.retry.textContent = '重试上传图片';
      this.retry.hidden = true;
      this.retry.onclick = () => this.upload();
      this.figure.append(previewButton, this.status, this.retry);
      if (this.file) {
        this.uploading = this.upload();
        this.measuring = this.measurePreview();
      }
      return this.figure;
    }

    async measurePreview() {
      const file = this.file;
      const image = this.image;
      if (!file || !image) return;
      const size = await measureImage(file);
      if (this.removed) return;
      if (size) {
        this.size = size;
        reserveImageSize(image, size);
        this.fitImage();
      }
      if (!image.getAttribute('src')) image.src = this.preview;
      this.settlePreview();
    }

    // Size the preview from the known dimensions so the box never collapses while the
    // image loads or swaps src; the natural CSS fit is reproduced exactly.
    fitImage() {
      const image = this.image;
      const size = this.size;
      if (!image || !size || !this.figure) return;
      const parent = this.figure.parentElement;
      const parentRect = parent && typeof parent.getBoundingClientRect === 'function' ? parent.getBoundingClientRect() : null;
      const rect = typeof this.figure.getBoundingClientRect === 'function' ? this.figure.getBoundingClientRect() : null;
      const width = parentRect?.width || rect?.width || this.figure.clientWidth;
      if (!width) return;
      const maxHeight = typeof getComputedStyle === 'function' ? parseFloat(getComputedStyle(image).maxHeight) : NaN;
      const heightLimit = Number.isFinite(maxHeight) && maxHeight > 0 ? maxHeight : 28 * 16;
      const scale = Math.min(1, width / size.width, heightLimit / size.height);
      image.style.width = `${Math.max(1, Math.round(size.width * scale * 100) / 100)}px`;
      image.style.height = `${Math.max(1, Math.round(size.height * scale * 100) / 100)}px`;
    }

    settlePreview() {
      const image = this.image;
      if (!this.figure?.dataset || !image || typeof image.getAttribute !== 'function') return;
      if (image.getAttribute('width') && image.getAttribute('height')) delete this.figure.dataset.notePending;
      this.observeParent();
    }

    observeParent() {
      const parent = this.figure?.parentElement;
      if (parent && this.resizeObserver) this.resizeObserver.observe(parent);
    }

    async upload() {
      this.figure.dataset.noteState = 'uploading';
      this.status.removeAttribute('data-error');
      this.status.textContent = '正在上传图片…';
      this.retry.disabled = true;
      this.removed = false;
      try {
        if (!this.prepared) {
          const prepared = await prepareImageSize(this.file);
          this.prepared = prepared.file;
          this.preparedSize = prepared.size;
        }
        if (this.preparedSize) this.size = this.preparedSize;
        const image = this.image ??= this.figure.querySelector('img');
        if (this.size) {
          reserveImageSize(image, this.size);
          this.fitImage();
        }
        this.url = await this.uploadWithRetry(this.prepared);
        // The persisted bytes keep the prepared dimensions, so reserve them before
        // swapping src to avoid a collapse while the new image loads.
        if (this.size) {
          reserveImageSize(image, this.size);
          this.fitImage();
        }
        // Display the persisted bytes so repaired clipboard PNGs are visible while editing.
        image.src = this.url;
        this.file = null;
        delete this.figure.dataset.noteState;
        this.status.textContent = '';
        if (this.retry === document.activeElement) this.figure.focus();
        this.retry.hidden = true;
        this.block.dispatchChange();
      } catch (error) {
        if (this.removed) return;
        this.figure.dataset.noteState = 'failed';
        this.status.setAttribute('data-error', '');
        this.status.textContent = error?.timeout ? '图片上传超时，请重试。' :
          error instanceof TypeError ? '无法连接服务器，请联网后重试。' : error?.message || '图片上传失败，请重试。';
        this.retry.hidden = false;
        this.retry.disabled = false;
      }
    }

    async uploadWithRetry(file) {
      let lastError;
      for (let attempt = 0; attempt <= settings.retries; attempt++) {
        if (this.removed) throw Error('removed');
        const controller = new AbortController();
        this.request = controller;
        const timer = setTimeout(() => controller.abort('timeout'), settings.timeoutMs);
        try {
          return await uploadPicture(file, controller.signal);
        } catch (error) {
          clearTimeout(timer);
          lastError = error;
          if (this.removed || controller.signal.reason === 'removed') throw error;
          const timedOut = controller.signal.reason === 'timeout';
          const retryable = timedOut || error instanceof TypeError || error?.retryable === true;
          if (!retryable || attempt === settings.retries) {
            if (timedOut) {
              const timeoutError = Error('图片上传超时，请重试。');
              timeoutError.timeout = true;
              throw timeoutError;
            }
            throw error;
          }
          this.status.textContent = '上传较慢，正在重试…';
          await new Promise(resolve => setTimeout(resolve, settings.retryDelayMs * (attempt + 1)));
        } finally {
          clearTimeout(timer);
        }
      }
      throw lastError;
    }

    save() { return {url: this.url}; }

    validate(data) { return imagePath.test(data.url || ''); }

    removed() { this.destroy(); }

    destroy() {
      this.removed = true;
      this.request?.abort('removed');
      this.resizeObserver?.disconnect();
      if (this.preview) URL.revokeObjectURL(this.preview);
    }
  }

  function pastePictures(event, editor, holder, files, status, focusAfterPaste) {
    const images = [...(event.clipboardData?.files || [])].filter(file => file.type.startsWith('image/'));
    if (!images.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const accepted = images.filter(file => file.size > 0 && file.size <= maxImageBytes);
    status.toggleAttribute('data-error', accepted.length < images.length);
    status.textContent = accepted.length < images.length ? '单张备注图片须小于或等于 8 MB，且不能为空。' : '';
    if (!accepted.length) return;

    const {blocks} = editor;
    const selection = document.getSelection();
    const range = selection?.rangeCount ? selection.getRangeAt(0) : null;
    const first = paragraphElement(range?.startContainer);
    const last = paragraphElement(range?.endContainer);
    let index = Math.max(0, blocks.getCurrentBlockIndex() + 1);
    let trailing = '';
    if (first && last) {
      const before = document.createRange();
      before.selectNodeContents(first);
      before.setEnd(range.startContainer, range.startOffset);
      const after = document.createRange();
      after.selectNodeContents(last);
      after.setStart(range.endContainer, range.endOffset);
      const leading = fragmentText(before.cloneContents());
      trailing = fragmentText(after.cloneContents());
      index = blocks.getBlockIndex(blocks.getBlockByElement(first).id);
      const endIndex = blocks.getBlockIndex(blocks.getBlockByElement(last).id);
      for (let selected = endIndex; selected > index; selected--) blocks.delete(selected);
      if (leading) {
        blocks.insert('paragraph', paragraph(leading).data, undefined, index, false, true);
        index++;
      } else {
        // Replace the emptied paragraph with the first image, also when this is the only block.
        insertImage(accepted.shift(), true);
      }
    }
    for (const file of accepted) insertImage(file);
    const next = blocks.getBlockByIndex(index);
    const existing = !trailing && next?.name === 'paragraph' && next.holder.querySelector('.ce-paragraph');
    // Mark the target as Editor.js's active block without invoking its window-scrolling caret API.
    const target = blocks.insert('paragraph', existing ? {text: existing.innerHTML} : paragraph(trailing).data,
      undefined, index, true, !!existing, existing ? next.id : undefined);
    focusAfterPaste(target.holder.querySelector('.ce-paragraph'));
    holder.dispatchEvent(new Event('input', {bubbles: true}));

    function paragraphElement(node) {
      const editable = (node instanceof Element ? node : node?.parentElement)?.closest('.ce-paragraph');
      return holder.contains(editable) ? editable : null;
    }

    function insertImage(file, replace = false) {
      const uploadId = crypto.randomUUID();
      files.set(uploadId, file);
      blocks.insert('image', {uploadId}, undefined, index, false, replace);
      index++;
    }
  }

  function pasteCaretTracker(holder) {
    let target = null, frame = null;
    const reveal = () => {
      if (!target || frame !== null) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        const selection = document.getSelection();
        if (target !== document.activeElement || !selection?.isCollapsed ||
            !target?.contains(selection.anchorNode) || !selection.rangeCount) {
          target = null;
          return;
        }
        const caret = selection.getRangeAt(0).getBoundingClientRect();
        const paragraph = target.getBoundingClientRect();
        const bounds = holder.getBoundingClientRect();
        // Empty Editor.js paragraphs do not always provide a collapsed range rectangle.
        const top = caret.height ? caret.top : paragraph.top;
        const bottom = caret.height ? caret.bottom : paragraph.bottom;
        const visibleTop = bounds.top + holder.clientTop;
        const visibleBottom = visibleTop + holder.clientHeight;
        if (top < visibleTop) holder.scrollTop += top - visibleTop;
        else if (bottom > visibleBottom) holder.scrollTop += bottom - visibleBottom;
      });
    };
    // Both the local preview and the uploaded image can change block heights.
    holder.addEventListener('load', reveal, true);
    for (const type of ['pointerdown', 'wheel', 'beforeinput']) {
      holder.addEventListener(type, () => {target = null;}, {passive: true, capture: true});
    }
    return paragraph => {
      if (!paragraph) return;
      target = paragraph;
      paragraph.focus({preventScroll: true});
      document.getSelection()?.collapse(paragraph, 0);
      reveal();
    };
  }

  function focusNoteFromBlankClick(event, editor, holder) {
    const target = event.target;
    if (event.defaultPrevented || event.button !== 0 || !(target instanceof Element)) return;
    if (target !== holder && !target.matches('.codex-editor, .codex-editor__redactor, .ce-block, .ce-block__content')) return;
    const selection = document.getSelection();
    if (selection && !selection.isCollapsed && holder.contains(selection.anchorNode)) return;

    // Editor.js handles its redactor separately and may insert a block on a click below the text.
    event.stopPropagation();
    const {blocks, caret} = editor;
    const paragraph = target.closest('.ce-block')?.querySelector('.ce-paragraph');
    let block = paragraph && blocks.getBlockByElement(paragraph);
    if (!block) {
      const count = blocks.getBlocksCount();
      block = count ? blocks.getBlockByIndex(count - 1) : null;
      if (block?.name !== 'paragraph') block = blocks.insert('paragraph', {}, undefined, count, false);
    }
    block.holder.querySelector('.ce-paragraph')?.focus({preventScroll: true});
    caret.setToBlock(blocks.getBlockIndex(block.id), 'end');
  }

  function assertNoteReady(holder) {
    if (holder.querySelector('[data-note-state="uploading"]')) {
      throw Error('图片正在上传，请稍候再保存。');
    }
    if (holder.querySelector('[data-note-state="failed"]')) {
      throw Error('请重试上传或删除上传失败的图片，再保存日程。');
    }
  }

  async function initField(field, state) {
    const textarea = field.querySelector('textarea');
    const holder = field.querySelector('[data-note-holder]');
    const help = field.querySelector('[data-note-help]');
    const status = field.querySelector('[data-note-status]');
    const files = new Map();
    // The page cache can contain the markup of an earlier Editor.js instance.
    holder.replaceChildren();
    holder.hidden = true;
    help.hidden = true;
    textarea.hidden = false;
    status.removeAttribute('data-error');
    status.textContent = '';
    try {
      const EditorJS = await loadEditor(field.dataset.editorSrc);
      if (!field.isConnected || (!window.awesomeInterviewCalendarData && !field.closest('[data-event-dialog]'))) return;
      const initial = textarea.value;
      const editor = state.editor = new EditorJS({
        holder, minHeight: 0, placeholder: '写备注…', inlineToolbar: false,
        data: blockData(initial),
        tools: {paragraph: {config: {preserveBlank: true}},
          image: {class: NoteImage, config: {files}}},
        onChange: () => holder.dispatchEvent(new Event('input', {bubbles: true})),
        i18n: {messages: {
          ui: {toolbar: {toolbox: {Add: '添加内容'}}, blockTunes: {toggler: {'Click to tune': '编辑区块'}}},
          toolNames: {Text: '文字'},
          blockTunes: {delete: {Delete: '删除区块', 'Click to delete': '确认删除'},
            moveUp: {'Move up': '上移'}, moveDown: {'Move down': '下移'}},
        }},
      });
      await editor.isReady;
      if (!field.isConnected) {
        editor.destroy?.();
        return;
      }
      if (textarea.value !== initial) await editor.blocks.render(blockData(textarea.value));
      const hadFocus = textarea === document.activeElement;
      holder.hidden = false;
      help.hidden = false;
      textarea.hidden = true;
      holder.addEventListener('click', event => focusNoteFromBlankClick(event, editor, holder), true);
      const focusAfterPaste = pasteCaretTracker(holder);
      holder.addEventListener('paste', event => pastePictures(event, editor, holder, files, status, focusAfterPaste), true);
      holder.addEventListener('drop', event => event.preventDefault(), true);
      holder.addEventListener('focusin', event => {
        if (event.target.matches('.ce-paragraph')) event.target.setAttribute('aria-label', '备注段落');
      });
      if (hadFocus) editor.caret.setToLastBlock('end');
      forms.set(textarea.form, async () => {
        assertNoteReady(holder);
        try {
          const {blocks} = await editor.save();
          textarea.value = toNote(blocks);
        } catch (error) {
          throw Error('备注暂时无法保存，请重试。', {cause: error});
        }
      });
    } catch {
      state.editor?.destroy?.();
      holder.hidden = true;
      help.hidden = true;
      textarea.hidden = false;
      status.textContent = '暂时无法加载备注编辑器，可以继续编辑文字。';
    }
  }

  function initialize() {
    for (const [field, state] of active) {
      if (field.isConnected) continue;
      state.editor?.destroy?.();
      active.delete(field);
    }
    document.querySelectorAll('[data-note-field]').forEach(field => {
      if (active.has(field)) return;
      const state = {};
      active.set(field, state);
      void initField(field, state);
    });
    document.querySelectorAll('.personal-summary-note').forEach(container => {
      if (container.querySelector('img') || !container.textContent.includes('![备注图片](')) return;
      container.replaceChildren(...noteParts(container.textContent).map(part => {
        if (!part.url) return part.text;
        return makeImagePreview(part.url, true);
      }));
    });
  }

  const api = {prepareImage, prepareImageSize, uploadPicture, NoteImage, assertNoteReady, settings, imagePath,
    maxImageBytes, imageSize, reserveImageSize, measureImage};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    // The normal save paths await serialization before creating FormData.
    window.awesomeInterviewPrepareEventNote = form => forms.get(form)?.();
    document.addEventListener('personal:completion-dialog', initialize);
    document.addEventListener('personal:navigated', initialize);
    document.addEventListener('personal:event-dialog-rendered', initialize);
    document.addEventListener('close', event => {
      if (event.target.matches?.('[data-event-dialog]')) initialize();
    }, true);
    initialize();
  }
})();
