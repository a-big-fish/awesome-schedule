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

  const INVITE_PARSE_ACTION = '/my-schedule/parse';

  function isInviteParse(button) {
    return button?.getAttribute?.('formaction') === INVITE_PARSE_ACTION;
  }

  function invitePanel(form) {
    return form?.querySelector?.('[data-invitation-form]') ?? null;
  }

  function clearInviteError(panel) {
    const error = panel?.querySelector?.('[data-invite-error]');
    if (!error) return;
    error.hidden = true;
    error.textContent = '';
  }

  function showInviteError(panel, message) {
    if (!panel) return;
    setInviteOpen(panel, true);
    let error = panel.querySelector('[data-invite-error]');
    if (!error) {
      error = document.createElement('p');
      error.className = 'parse-tip error personal-invite-error';
      error.setAttribute('role', 'alert');
      error.dataset.inviteError = '';
      panel.querySelector('[data-invite-body]')?.append(error);
    }
    error.hidden = false;
    error.textContent = message;
    error.tabIndex = -1;
    error.focus?.({preventScroll: true});
    error.scrollIntoView?.({block: 'center', behavior: 'smooth'});
  }

  function setFormValue(form, name, value) {
    const input = form.querySelector(`[name="${name}"]`);
    if (!input) return null;
    input.value = value ?? '';
    return input;
  }

  function wallTime(value) {
    const match = /^\d{4}-\d{2}-\d{2}T(\d{2}:\d{2})/.exec(value || '');
    return match ? match[1] : '';
  }

  function syncWorkdayOnly(form) {
    const workdayOnly = form?.querySelector?.('[name="workday_only"]');
    if (!workdayOnly?.checked) return;
    const start = wallTime(form.querySelector('[name="start_at"]')?.value);
    const end = wallTime(form.querySelector('[name="end_at"]')?.value);
    if (!start || !end) return;
    const workStart = document.querySelector('meta[name="workday-start"]')?.content || '08:00';
    const workEnd = document.querySelector('meta[name="workday-end"]')?.content || '18:00';
    if (!/^\d{2}:\d{2}$/.test(workStart) || !/^\d{2}:\d{2}$/.test(workEnd)) return;
    const outside = time => time < workStart || time > workEnd;
    if (outside(start) || outside(end)) workdayOnly.checked = false;
  }

  function applyInvitation(form, event) {
    const type = setFormValue(form, 'event_type', event.event_type);
    // Keep the position field and invitation panel in step with the parsed type.
    type?.dispatchEvent(new Event('change', {bubbles: true}));
    setFormValue(form, 'title', event.title);
    setFormValue(form, 'timezone', event.timezone);
    setFormValue(form, 'platform', event.platform);
    setFormValue(form, 'meeting_url', event.meeting_url);
    setFormValue(form, 'position', event.position);
    setFormValue(form, 'source', 'invitation');
    for (const name of ['start_at', 'end_at']) {
      setFormValue(form, name, event[name])?.dispatchEvent(new Event('change', {bubbles: true}));
    }
    const resultFields = form.querySelector('[data-invite-result-fields]');
    if (resultFields) resultFields.hidden = false;
    // The server preview path starts a new invitation event; an arranged idea is not linked.
    const idea = form.querySelector('[name="source_idea_id"]');
    if (idea) {
      idea.disabled = true;
      form.querySelector('[data-source-idea-note]')?.remove?.();
    }
  }

  async function parseInvitation(form, button, panel) {
    const raw = form.querySelector('[name="raw_text"]');
    if (raw && !raw.value.trim()) {
      showInviteError(panel, '请先粘贴邀请文本');
      raw.focus?.();
      return;
    }
    clearInviteError(panel);
    const original = button.textContent;
    button.disabled = true;
    button.textContent = '解析中…';
    try {
      const response = await fetch(INVITE_PARSE_ACTION, {
        method: 'POST',
        credentials: 'same-origin',
        cache: 'no-store',
        headers: {Accept: 'application/json', 'X-Requested-With': 'fetch'},
        body: new FormData(form),
      });
      const data = await response.json().catch(() => null);
      if (response.redirected && new URL(response.url, location.href).pathname.startsWith('/auth/')) {
        throw new Error('登录状态已过期，请重新登录后再解析。');
      }
      if (!response.ok || !data?.event) {
        const detail = typeof data?.detail === 'string' ? data.detail : '';
        const expired = response.status === 401 || response.status === 403;
        throw new Error(detail || (expired ? '登录状态已过期，请刷新页面后重试。' : '解析失败，请检查邀请内容。'));
      }
      applyInvitation(form, data.event);
      setInviteOpen(panel, false);
    } catch (error) {
      const message = error?.name === 'TypeError' ? '网络异常，请稍后重试。' : error?.message;
      showInviteError(panel, message || '解析失败，请稍后重试。');
    } finally {
      button.disabled = false;
      button.textContent = original;
    }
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
  for (const type of ['input', 'change']) {
    document.addEventListener(type, event => {
      if (!event.target.matches?.('[name="start_at"], [name="end_at"]')) return;
      const form = event.target.form ?? event.target.closest?.('.personal-workspace-form');
      if (form) syncWorkdayOnly(form);
    });
  }
  document.addEventListener('submit', event => {
    const form = event.target;
    const button = event.submitter;
    if (!form.matches?.('.personal-workspace-form') || !button) return;
    if (isInviteParse(button)) {
      const panel = invitePanel(form);
      if (panel) {
        event.preventDefault();
        event.stopImmediatePropagation();
        void parseInvitation(form, button, panel);
        return;
      }
    }
    // Calendar dialogs and the local outbox manage their own in-flight state.
    setTimeout(() => {
      if (event.defaultPrevented || !button.isConnected) return;
      button.dataset.originalLabel = button.textContent;
      button.disabled = true;
      button.textContent = button.getAttribute('formaction')?.endsWith('/parse') ? '解析中…' : '保存中…';
    }, 0);
  }, true);
})();
