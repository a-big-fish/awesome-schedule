(() => {
  const endpoint = '/my-schedule/note-images';
  const imagePath = /^\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp)$/;
  const imageMarker = /!\[备注图片\]\((\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp))\)/g;
  const maxImageBytes = 8 * 1024 * 1024;
  const active = new Map();
  const forms = new WeakMap();
  const resubmitting = new WeakSet();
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

  function makeImage(src) {
    const image = document.createElement('img');
    image.alt = '备注图片';
    image.draggable = false;
    image.src = src;
    return image;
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
      this.picture = makeImage(this.url || this.preview);
      this.status = document.createElement('figcaption');
      this.status.className = 'personal-note-status';
      this.status.role = 'status';
      this.retry = document.createElement('button');
      this.retry.type = 'button';
      this.retry.className = 'btn secondary small';
      this.retry.textContent = '重试上传图片';
      this.retry.hidden = true;
      this.retry.onclick = () => this.upload();
      this.figure.append(this.picture, this.status, this.retry);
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
        // Keep the decoded preview while editing. The saved block uses the private URL.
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

  function pastePictures(event, editor, holder, files, status) {
    const images = [...(event.clipboardData?.files || [])].filter(file => file.type.startsWith('image/'));
    if (!images.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const accepted = images.filter(file => file.size > 0 && file.size <= maxImageBytes);
    status.toggleAttribute('data-error', accepted.length < images.length);
    status.textContent = accepted.length < images.length ? '单张备注图片须小于或等于 8 MB，且不能为空。' : '';
    if (!accepted.length) return;

    const {blocks, caret} = editor;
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
    if (trailing || blocks.getBlockByIndex(index)?.name !== 'paragraph') {
      blocks.insert('paragraph', paragraph(trailing).data, undefined, index, false);
    }
    caret.setToBlock(index, 'start');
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
      if (!field.isConnected) return;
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
      holder.addEventListener('paste', event => pastePictures(event, editor, holder, files, status), true);
      holder.addEventListener('drop', event => event.preventDefault(), true);
      holder.addEventListener('focusin', event => {
        if (event.target.matches('.ce-paragraph')) event.target.setAttribute('aria-label', '备注段落');
      });
      if (hadFocus) editor.caret.setToLastBlock('end');
      state.save = async () => {
        if (holder.querySelector('[data-note-state="uploading"]')) {
          status.textContent = '图片正在上传，请稍候再保存。';
          return false;
        }
        if (holder.querySelector('[data-note-state="failed"]')) {
          status.textContent = '请重试上传或删除上传失败的图片，再保存日程。';
          return false;
        }
        const {blocks} = await editor.save();
        textarea.value = toNote(blocks);
        status.textContent = '';
        return true;
      };
      forms.set(textarea.form, state);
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
        const image = makeImage(part.url);
        image.loading = 'lazy';
        return image;
      }));
    });
  }

  document.addEventListener('submit', async event => {
    const form = event.target;
    const state = forms.get(form);
    if (!state || resubmitting.has(form)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (state.saving) return;
    state.saving = true;
    try {
      if (!await state.save() || !form.isConnected) return;
      resubmitting.add(form);
      form.requestSubmit(event.submitter || undefined);
    } catch {
      form.querySelector('[data-note-status]').textContent = '备注暂时无法保存，请重试。';
    } finally {
      resubmitting.delete(form);
      state.saving = false;
    }
  }, true);
  document.addEventListener('personal:navigated', initialize);
  document.addEventListener('personal:event-dialog-rendered', initialize);
  document.addEventListener('close', event => {
    if (event.target.matches?.('[data-event-dialog]')) initialize();
  }, true);
  initialize();
})();
