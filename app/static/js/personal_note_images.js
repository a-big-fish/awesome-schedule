(() => {
  const endpoint = '/my-schedule/note-images';
  const imagePath = /^\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp)$/;
  const imageMarker = /!\[备注图片\]\((\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp))\)/g;
  const maxImageBytes = 8 * 1024 * 1024;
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

  function makeImagePreview(src, lazy = false) {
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
    image.src = src;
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

  async function uploadPicture(file, signal) {
    const response = await fetch(endpoint, {
      method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: {'Content-Type': 'application/octet-stream',
        'X-CSRF-Token': document.querySelector('meta[name="calendar-csrf"]')?.content || ''},
      body: file, signal,
    });
    const data = await response.json().catch(() => null);
    if (!response.ok || !imagePath.test(data?.url || '')) {
      throw Error(typeof data?.detail === 'string' ? data.detail : '图片上传失败，请重试。');
    }
    return data.url;
  }

  class NoteImage {
    constructor({data, config, block}) {
      this.url = imagePath.test(data.url || '') ? data.url : '';
      this.file = config.files.get(data.uploadId);
      config.files.delete(data.uploadId);
      this.block = block;
    }

    render() {
      this.figure = document.createElement('figure');
      this.figure.className = 'personal-note-image';
      this.figure.tabIndex = -1;
      if (!this.url && !this.file) return this.figure;
      if (!this.url) this.preview = URL.createObjectURL(this.file);
      const previewButton = makeImagePreview(this.url || this.preview);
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
      if (this.file) this.upload();
      return this.figure;
    }

    async upload() {
      this.figure.dataset.noteState = 'uploading';
      this.status.removeAttribute('data-error');
      this.status.textContent = '正在上传图片…';
      this.retry.disabled = true;
      this.request = new AbortController();
      const timer = setTimeout(() => this.request.abort('timeout'), 45_000);
      try {
        this.url = await uploadPicture(this.file, this.request.signal);
        // Display the persisted bytes so repaired clipboard PNGs are visible while editing.
        this.figure.querySelector('img').src = this.url;
        this.file = null;
        delete this.figure.dataset.noteState;
        this.status.textContent = '';
        if (this.retry === document.activeElement) this.figure.focus();
        this.retry.hidden = true;
        this.block.dispatchChange();
      } catch (error) {
        if (this.request.signal.reason === 'removed') return;
        this.figure.dataset.noteState = 'failed';
        this.status.setAttribute('data-error', '');
        this.status.textContent = this.request.signal.reason === 'timeout' ? '图片上传超时，请重试。' :
          error instanceof TypeError ? '无法连接服务器，请联网后重试。' : error.message;
        this.retry.hidden = false;
        this.retry.disabled = false;
      } finally {
        clearTimeout(timer);
      }
    }

    save() { return {url: this.url}; }

    validate(data) { return imagePath.test(data.url || ''); }

    removed() { this.destroy(); }

    destroy() {
      this.request?.abort('removed');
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
        if (holder.querySelector('[data-note-state="uploading"]')) {
          throw Error('图片正在上传，请稍候再保存。');
        }
        if (holder.querySelector('[data-note-state="failed"]')) {
          throw Error('请重试上传或删除上传失败的图片，再保存日程。');
        }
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

  // The normal save paths await serialization before creating FormData.
  window.awesomeInterviewPrepareEventNote = form => forms.get(form)?.();
  document.addEventListener('personal:completion-dialog', initialize);
  document.addEventListener('personal:navigated', initialize);
  document.addEventListener('personal:event-dialog-rendered', initialize);
  document.addEventListener('close', event => {
    if (event.target.matches?.('[data-event-dialog]')) initialize();
  }, true);
  initialize();
})();
