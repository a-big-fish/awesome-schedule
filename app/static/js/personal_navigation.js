(() => {
  document.addEventListener('personal:unavailable', () => {
    if (document.querySelector('.personal-connection-notice')) return;
    const notice = document.createElement('p');
    notice.className = 'personal-connection-notice';
    notice.setAttribute('role', 'status');
    notice.textContent = '连接暂时不可用，当前页面已保留。网络恢复后请稍后再次点击目标页面。';
    document.querySelector('.page > main')?.prepend(notice);
  });
  document.addEventListener('personal:navigated', () => document.querySelector('.personal-connection-notice')?.remove());
  const header = document.querySelector('.personal-app .page-header');
  const button = header?.querySelector('[data-mobile-nav-toggle]');
  if (!header || !button) return;

  // Collapsing the menu changes page height and can move scrollY back across
  // the threshold. Arm each expansion once instead of reopening on scroll.
  const hasSectionIndex = () => document.querySelector('.account-profile-main, .personal-ideas-page') !== null;
  const initiallyOpen = window.scrollY < 96 && !hasSectionIndex();
  let collapseAt = initiallyOpen ? 96 : null;
  const setOpen = (open) => {
    header.dataset.mobileNavOpen = String(open);
    button.setAttribute('aria-expanded', String(open));
    button.setAttribute('aria-label', open ? '收起导航' : '展开导航');
  };
  function updateSettingsNavigation() {
    const section = window.location.hash === '#resume-models' ? '#resume-models' : '#basic-settings';
    for (const link of document.querySelectorAll('.account-profile-nav a')) {
      if (link.hash === section) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }
  function focusIdeaSection(id) {
    const nav = document.querySelector('[data-ideas-nav]');
    const target = document.getElementById(id);
    if (!nav || !target) return;
    for (const link of nav.querySelectorAll('a')) {
      if (link.hash === '#' + id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
    target.scrollIntoView({block: 'start'});
    target.focus({preventScroll: true});
  }
  function restoreIdeaSection() {
    if (!document.querySelector('[data-ideas-nav]')) return;
    const params = new URLSearchParams(window.location.search);
    if (params.has('edit') || document.querySelector('.personal-ideas-section .parse-tip.error')) {
      focusIdeaSection('ideas-compose');
    } else if (params.get('abandoned') === 'true') {
      focusIdeaSection('ideas-shelved');
    }
  }
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest('[data-ideas-nav] a');
    if (!link) return;
    event.preventDefault();
    focusIdeaSection(link.hash.slice(1));
  });
  setOpen(initiallyOpen);
  updateSettingsNavigation();
  restoreIdeaSection();
  window.addEventListener('hashchange', updateSettingsNavigation);
  button.addEventListener('click', () => {
    const open = header.dataset.mobileNavOpen !== 'true';
    collapseAt = open ? window.scrollY + 96 : null;
    setOpen(open);
  });
  window.addEventListener('scroll', () => {
    if (window.matchMedia('(max-width: 1000px)').matches &&
        collapseAt !== null && window.scrollY >= collapseAt) {
      collapseAt = null;
      setOpen(false);
    }
  }, { passive: true });
  header.querySelectorAll('.page-nav a').forEach((link) => {
    link.addEventListener('click', () => { collapseAt = null; setOpen(false); });
  });
  document.addEventListener('personal:navigated', () => {
    const open = !hasSectionIndex();
    collapseAt = open ? 96 : null;
    setOpen(open);
    updateSettingsNavigation();
    restoreIdeaSection();
  });
})();
