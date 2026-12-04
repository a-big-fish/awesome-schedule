(() => {
  const dialog = document.querySelector('[data-note-image-viewer]');
  if (!dialog) return;
  const stage = dialog.querySelector('[data-note-viewer-stage]');
  const image = dialog.querySelector('[data-note-viewer-image]');
  const status = dialog.querySelector('[data-note-viewer-status]');
  const level = dialog.querySelector('[data-note-zoom-level]');
  const zoomIn = dialog.querySelector('[data-note-zoom="in"]');
  const zoomOut = dialog.querySelector('[data-note-zoom="out"]');
  const fit = dialog.querySelector('[data-note-zoom="fit"]');
  const minZoom = 0.5;
  const maxZoom = 8;
  let zoom = 1;
  let fitScale = 1;
  let pan = null;

  function render() {
    image.style.width = `${image.naturalWidth * fitScale * zoom}px`;
    level.textContent = `${Math.round(zoom * 100)}%`;
    zoomOut.disabled = zoom <= minZoom;
    zoomIn.disabled = zoom >= maxZoom;
    fit.disabled = zoom === 1;
    const canPan = stage.scrollWidth > stage.clientWidth || stage.scrollHeight > stage.clientHeight;
    stage.classList.toggle('is-pannable', canPan);
    if (!canPan) stopPan();
  }

  function fitImage() {
    fitScale = Math.min(1, stage.offsetWidth / image.naturalWidth, stage.offsetHeight / image.naturalHeight);
    zoom = 1;
    render();
    stage.scrollTo(0, 0);
  }

  function zoomAt(factor, x, y) {
    if (image.hidden) return;
    const next = Math.max(minZoom, Math.min(maxZoom, zoom * factor));
    if (next === zoom) return;
    const before = image.getBoundingClientRect();
    zoom = next;
    render();
    const after = image.getBoundingClientRect();
    stage.scrollBy(
      after.left + (x - before.left) * after.width / before.width - x,
      after.top + (y - before.top) * after.height / before.height - y,
    );
  }

  function zoomAtCenter(factor) {
    const bounds = stage.getBoundingClientRect();
    zoomAt(factor, bounds.left + stage.clientWidth / 2, bounds.top + stage.clientHeight / 2);
  }

  stage.addEventListener('wheel', event => {
    if (image.hidden || event.deltaY === 0) return;
    event.preventDefault();
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? stage.clientHeight : 1;
    const distance = Math.max(-125, Math.min(125, event.deltaY * unit));
    zoomAt(Math.exp(-distance * 0.002), event.clientX, event.clientY);
  }, {passive: false});

  function stopPan() {
    if (!pan) return;
    const pointerId = pan.id;
    pan = null;
    stage.classList.remove('is-panning');
    if (image.hasPointerCapture(pointerId)) image.releasePointerCapture(pointerId);
  }

  image.addEventListener('pointerdown', event => {
    if (event.pointerType !== 'mouse' || event.button !== 0 || pan || !stage.classList.contains('is-pannable')) return;
    event.preventDefault();
    image.setPointerCapture(event.pointerId);
    pan = {id: event.pointerId, x: event.clientX, y: event.clientY};
    stage.classList.add('is-panning');
  });
  image.addEventListener('pointermove', event => {
    if (pan?.id !== event.pointerId) return;
    if (!(event.buttons & 1)) {
      stopPan();
      return;
    }
    stage.scrollBy(pan.x - event.clientX, pan.y - event.clientY);
    pan.x = event.clientX;
    pan.y = event.clientY;
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    image.addEventListener(type, event => {
      if (pan?.id === event.pointerId) stopPan();
    });
  }

  zoomIn.addEventListener('click', () => zoomAtCenter(1.25));
  zoomOut.addEventListener('click', () => zoomAtCenter(1 / 1.25));
  fit.addEventListener('click', fitImage);
  window.addEventListener('resize', () => {
    if (dialog.open && !image.hidden) fitImage();
  });
  image.addEventListener('load', () => {
    if (!dialog.open) return;
    image.hidden = false;
    status.textContent = '';
    fitImage();
  });
  image.addEventListener('error', () => {
    if (dialog.open) status.textContent = '图片暂时无法加载。';
  });

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-note-image-open]');
    if (!button || dialog.open) return;
    const thumbnail = button.querySelector('img');
    button.focus({preventScroll: true});
    dialog.showModal();
    image.hidden = true;
    status.textContent = '正在加载图片…';
    level.textContent = '—';
    zoomIn.disabled = zoomOut.disabled = fit.disabled = true;
    image.src = thumbnail.currentSrc || thumbnail.src;
  });
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', () => {
    stopPan();
    stage.classList.remove('is-pannable');
    image.hidden = true;
    image.removeAttribute('src');
  });
  document.addEventListener('personal:navigated', () => {
    if (dialog.open) dialog.close();
  });
})();
