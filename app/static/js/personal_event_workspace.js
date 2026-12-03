/* Compact behaviors for the event workspace: map link, invite panel, repeat panel. */
(() => {
  function initMapFields(root = document) {
    root.querySelectorAll('[data-map-field]').forEach(field => {
      if (field.__mapBound) return;
      field.__mapBound = true;
      const toggle = field.querySelector('[data-map-toggle]');
      const input = field.querySelector('[data-map-input]');
      toggle?.addEventListener('click', () => {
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
  }

  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('personal:navigated', init);
  document.addEventListener('personal:event-dialog-rendered', init);
  document.addEventListener('change', event => {
    if (!event.target.matches('[data-event-type]')) return;
    const panel = document.querySelector('[data-invitation-form]');
    if (panel && !panel.hidden) setInviteOpen(panel, true);
  });
  document.addEventListener('submit', event => {
    const button = event.submitter;
    if (!button || !(button.getAttribute('formaction') || '').endsWith('/parse')) return;
    button.disabled = true;
    button.textContent = '解析中…';
  }, true);
})();
