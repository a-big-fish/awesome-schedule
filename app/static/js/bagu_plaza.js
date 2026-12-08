(() => {
  const root = document.querySelector('.bagu-plaza-page, .bagu-detail');
  if (!root) return;
  const key = 'bagu-study-mode';
  const buttons = [...root.querySelectorAll('[data-bagu-mode]')];
  const answer = root.querySelector('[data-bagu-answer]');
  const reveal = root.querySelector('[data-bagu-reveal]');
  let mode = 'quiz';
  try { mode = localStorage.getItem(key) === 'recite' ? 'recite' : 'quiz'; } catch { /* optional */ }

  function setAnswer(visible) {
    if (!answer || !reveal) return;
    answer.dataset.hidden = String(!visible);
    reveal.textContent = visible ? '隐藏答案' : '显示答案';
    reveal.setAttribute('aria-pressed', String(visible));
  }

  function applyMode() {
    root.dataset.baguStudy = mode;
    for (const button of buttons) button.setAttribute('aria-pressed', String(button.dataset.baguMode === mode));
    if (answer) setAnswer(mode === 'recite');
  }

  for (const button of buttons) {
    button.addEventListener('click', () => {
      mode = button.dataset.baguMode === 'recite' ? 'recite' : 'quiz';
      try { localStorage.setItem(key, mode); } catch { /* optional */ }
      applyMode();
    });
  }
  if (reveal) {
    reveal.addEventListener('click', () => {
      setAnswer(answer?.dataset.hidden === 'true');
    });
  }
  applyMode();
})();
