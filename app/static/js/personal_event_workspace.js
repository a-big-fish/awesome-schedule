/* Compact behaviors for the event workspace: map link, invite panel, repeat panel. */
(() => {
  function initMapFields(root = document) {
    root.querySelectorAll('[data-map-field]').forEach(field => {
      if (field.__mapBound) return;
      field.__mapBound = true;
      const toggle = field.querySelector('[data-map-toggle]');
      const input = field.querySelector('[data-map-input]');
      if (!toggle || !input) return;
      if (input.querySelector('input')?.value) {
        input.hidden = false;
        toggle.hidden = true;
      }
      toggle.addEventListener('click', () => {
        input.hidden = false;
        toggle.hidden = true;
        input.querySelector('input')?.focus();
      });
    });
  }

  function setInviteOpen(panel, open) {
    const body = panel.querySelector('[data-invite-body]');
    const applied = panel.querySelector('[data-invite-applied]');
    const toggles = panel.querySelectorAll('[data-invite-toggle]');
    if (!body) return;
    body.hidden = !open;
    if (applied) applied.hidden = open;
    toggles.forEach(button => {
      button.setAttribute('aria-expanded', String(open));
      button.textContent = open ? '收起' : (applied ? '重新展开' : '展开');
    });
  }

  function initInvitePanels(root = document) {
    root.querySelectorAll('[data-invitation-form]').forEach(panel => {
      if (panel.__inviteBound) return;
      panel.__inviteBound = true;
      panel.querySelectorAll('[data-invite-toggle]').forEach(button => {
        button.addEventListener('click', () => {
          const body = panel.querySelector('[data-invite-body]');
          setInviteOpen(panel, !!body?.hidden);
        });
      });
    });
  }

  function init() {
    initMapFields();
    initInvitePanels();
    focusFirstError();
  }

  function focusFirstError(root = document) {
    const error = root.querySelector('.personal-workspace .parse-tip.error');
    if (!error) return;
    const form = root.querySelector('.personal-workspace-form');
    if (!form) return;
    const title = form.querySelector('[name="title"]');
    if (title && !title.value.trim()) { title.focus(); return; }
    const start = form.querySelector('[name="start_at"]');
    if (start && !start.value) {
      start.closest('.personal-time-field')?.querySelector('[data-time-trigger]')?.focus();
      return;
    }
    error.tabIndex = -1;
    error.focus({preventScroll: true});
    error.scrollIntoView({block: 'center', behavior: 'smooth'});
  }

  function resetSubmitButtons(root = document) {
    root.querySelectorAll('.personal-workspace-form button[data-original-label]').forEach(button => {
      button.disabled = false;
      button.textContent = button.dataset.originalLabel;
      delete button.dataset.originalLabel;
    });
  }

  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('personal:navigated', init);
  document.addEventListener('personal:event-dialog-rendered', init);
  document.addEventListener('pageshow', () => resetSubmitButtons());
  document.addEventListener('change', event => {
    if (!event.target.matches('[data-event-type]')) return;
    const panel = event.target.form?.querySelector('[data-invitation-form]');
    if (panel && !panel.hidden) setInviteOpen(panel, true);
  });
  document.addEventListener('submit', event => {
    const form = event.target;
    const button = event.submitter;
    if (!form.matches?.('.personal-workspace-form') || !button) return;
    // Calendar dialogs and the local outbox manage their own in-flight state.
    setTimeout(() => {
      if (event.defaultPrevented || !button.isConnected) return;
      button.dataset.originalLabel = button.textContent;
      button.disabled = true;
      button.textContent = button.getAttribute('formaction')?.endsWith('/parse') ? '解析中…' : '保存中…';
    }, 0);
  }, true);
})();
