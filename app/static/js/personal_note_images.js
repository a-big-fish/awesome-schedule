(() => {
  const endpoint = '/my-schedule/note-images';
  const imagePath = /^\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp)$/;
  const imageMarker = /!\[备注图片\]\((\/my-schedule\/note-images\/[0-9a-f]{64}\.(?:png|jpeg|gif|webp))\)/g;
  const maxImageBytes = 8 * 1024 * 1024;
  const initialized = new WeakSet();
  const updateForm = new WeakMap();
  let nextId = 0;

  function makeImage(src, editable) {
    const image = document.createElement('img');
    image.alt = '备注图片';
    image.src = src;
    image.draggable = false;
    if (editable) image.dataset.noteImage = src;
    else image.loading = 'lazy';
    return image;
  }

  function renderNote(container, note, editable = false) {
    const fragment = document.createDocumentFragment();
    let start = 0;
    for (const match of note.matchAll(imageMarker)) {
      fragment.append(note.slice(start, match.index), makeImage(match[1], editable));
      start = match.index + match[0].length;
    }
    fragment.append(note.slice(start));
    container.replaceChildren(fragment);
  }

  function serialize(container) {
    if (container.childNodes.length === 1 && container.firstChild.nodeName === 'BR') return '';
    let note = '', afterBlock = false;
    for (const node of container.childNodes) {
      const block = node.nodeName === 'DIV' || node.nodeName === 'P';
      if (afterBlock || (block && note && !note.endsWith('\n'))) note += '\n';
      if (node.nodeType === Node.TEXT_NODE) note += node.data;
      else if (node.nodeName === 'BR') note += '\n';
      else if (node.nodeName === 'IMG') {
        const src = node.dataset.noteImage || '';
        if (imagePath.test(src)) note += `![备注图片](${src})`;
      } else if (node.nodeType === Node.ELEMENT_NODE) note += serialize(node);
      afterBlock = block;
    }
    return note;
  }

  function insert(editor, fragment) {
    const selection = window.getSelection();
    let range = selection.rangeCount ? selection.getRangeAt(0) : null;
    if (!range || !editor.contains(range.commonAncestorContainer)) {
      range = document.createRange();
      range.selectNodeContents(editor);
      range.collapse(false);
    }
    const last = fragment.lastChild;
    range.deleteContents();
    range.insertNode(fragment);
    range.setStartAfter(last);
    range.collapse(true);
    selection.removeAllRanges();
    selection.addRange(range);
    editor.dispatchEvent(new Event('input', {bubbles: true}));
  }

  function initField(field) {
    if (initialized.has(field)) return;
    initialized.add(field);
    // Cached pages may contain a serialized editor shell; rebuild it from the form field.
    field.querySelectorAll('[data-note-enhancement]').forEach(node => node.remove());
    const textarea = field.querySelector('textarea');
    const editor = document.createElement('div');
    const help = document.createElement('p');
    const status = document.createElement('p');
    const retry = document.createElement('button');
    const id = ++nextId;
    for (const node of [editor, help, status, retry]) node.dataset.noteEnhancement = '';
    editor.className = 'input personal-note-editor';
    editor.contentEditable = 'true';
    editor.setAttribute('role', 'textbox');
    editor.setAttribute('aria-label', '备注');
    editor.setAttribute('aria-multiline', 'true');
    editor.setAttribute('aria-describedby', `note-help-${id} note-status-${id}`);
    help.id = `note-help-${id}`;
    help.className = 'personal-note-help';
    help.textContent = '可将剪贴板里的图片直接粘贴到备注文字中。';
    status.id = `note-status-${id}`;
    status.className = 'personal-note-status';
    status.role = 'status';
    retry.type = 'button';
    retry.textContent = '重试上传图片';
    retry.className = 'btn secondary small';
    retry.hidden = true;
    textarea.hidden = true;
    textarea.after(editor);
    field.append(help, status, retry);
    renderNote(editor, textarea.value, true);

    const uploads = new WeakMap();
    let pasteError = '';
    const imagesWithState = state => [...editor.querySelectorAll(`img[data-note-state="${state}"]`)];
    function sync() {
      textarea.value = serialize(editor);
      const pending = imagesWithState('uploading').length;
      const failed = imagesWithState('failed');
      const error = (failed.length && uploads.get(failed[0]).error) || pasteError;
      retry.hidden = !failed.length;
      status.toggleAttribute('data-error', Boolean(error));
      const message = error || (pending ? `正在上传 ${pending} 张图片，上传完成后可以保存。` : '');
      if (status.textContent !== message) status.textContent = message;
      return !pending && !failed.length;
    }

    async function upload(image) {
      const item = uploads.get(image);
      image.dataset.noteState = 'uploading';
      sync();
      try {
        const response = await fetch(endpoint, {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: {'Content-Type': 'application/octet-stream',
            'X-CSRF-Token': document.querySelector('meta[name="calendar-csrf"]')?.content || ''},
          body: item.file, signal: AbortSignal.timeout(45_000),
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !imagePath.test(data?.url || '')) {
          throw Error(typeof data?.detail === 'string' ? data.detail : '图片上传失败，请重试。');
        }
        image.dataset.noteImage = data.url;
        delete image.dataset.noteState;
      } catch (error) {
        item.error = error.name === 'TimeoutError' ? '图片上传超时，请重试。' :
          error instanceof TypeError ? '暂时无法连接服务器，请联网后重试。' : error.message;
        image.dataset.noteState = 'failed';
      } finally {
        if (editor.isConnected) sync();
      }
    }

    editor.addEventListener('input', sync);
    editor.addEventListener('drop', event => event.preventDefault());
    editor.addEventListener('paste', event => {
      const clipboard = event.clipboardData;
      if (!clipboard) return;
      event.preventDefault();
      const files = [...clipboard.files].filter(file => file.type.startsWith('image/'));
      pasteError = '';
      if (!files.length) {
        const text = clipboard.getData('text/plain');
        if (text) document.execCommand('insertText', false, text);
        sync();
        return;
      }
      const fragment = document.createDocumentFragment();
      const added = [];
      for (const file of files) {
        if (file.size > maxImageBytes) {
          pasteError = '单张备注图片不能超过 8 MB。';
          continue;
        }
        const preview = URL.createObjectURL(file);
        const image = makeImage(preview, true);
        image.addEventListener('load', () => URL.revokeObjectURL(preview), {once: true});
        image.addEventListener('error', () => URL.revokeObjectURL(preview), {once: true});
        uploads.set(image, {file});
        fragment.append(image);
        added.push(image);
      }
      if (added.length) insert(editor, fragment);
      added.forEach(upload);
      sync();
    });
    retry.addEventListener('click', () => {
      editor.focus();
      imagesWithState('failed').forEach(upload);
    });
    updateForm.set(textarea.form, () => {
      if (sync()) return true;
      editor.focus();
      return false;
    });
  }

  function initialize() {
    document.querySelectorAll('[data-note-field]').forEach(initField);
    document.querySelectorAll('.personal-summary-note').forEach(container => {
      if (initialized.has(container) || !container.textContent.includes('![备注图片](')) return;
      initialized.add(container);
      renderNote(container, container.textContent);
    });
  }

  document.addEventListener('submit', event => {
    if (updateForm.get(event.target)?.() !== false) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  document.addEventListener('personal:navigated', initialize);
  document.addEventListener('personal:event-dialog-rendered', initialize);
  initialize();
})();
