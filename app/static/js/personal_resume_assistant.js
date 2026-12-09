(() => {
  const categories = {stack: '技术栈与岗位', project: '项目与实习', evidence: '数据与证据',
    structure: '篇幅与结构', wording: '措辞'};
  let dispose = () => {};
  const element = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };

  async function readEvents(response, receive) {
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw Error(typeof error.detail === 'string' ? error.detail : '请求失败，请稍后重试。');
    }
    if (!response.headers.get('Content-Type')?.includes('text/event-stream') || !response.body) {
      throw Error('无法接收 AI 回复，请检查网络或登录状态。');
    }
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    let complete = false;
    try {
      while (!complete) {
        const {done, value} = await reader.read();
        if (done) break;
        buffer += value;
        const frames = buffer.split('\n\n');
        buffer = frames.pop();
        for (const frame of frames) {
          if (!frame.startsWith('data: ')) continue;
          const event = JSON.parse(frame.slice(6));
          if (event.type === 'error') throw Error(event.message);
          if (event.type === 'done') { complete = true; break; }
          receive(event);
        }
      }
      if (!complete) throw Error('连接已中断，请重试。');
    } finally {
      void reader.cancel().catch(() => {});
    }
  }

  const assistantUrl = '/my-schedule/resume/assistant';
  const csrfHeader = () => ({'X-CSRF-Token': document.querySelector('meta[name="calendar-csrf"]')?.content || ''});

  async function modelRequest(path, signal, method = 'GET', payload) {
    const headers = {Accept: 'application/json', ...csrfHeader()};
    if (payload) headers['Content-Type'] = 'application/json';
    const response = await fetch(assistantUrl + '/models' + path, {
      method, cache: 'no-store', credentials: 'same-origin', headers, signal,
      body: payload && JSON.stringify(payload),
    });
    if (response.status === 204) return;
    const data = await response.json().catch(() => null);
    if (!response.ok || !data) {
      throw Error(typeof data?.detail === 'string' ? data.detail : '无法加载模型配置，请检查网络或登录状态。');
    }
    return data;
  }

  function initModels(find, onSelection) {
    const picker = find('[data-resume-model-picker]');
    const choices = find('[data-resume-model-buttons]');
    const add = find('[data-resume-model-add]');
    const dialog = find('[data-resume-model-dialog]');
    const form = find('[data-resume-model-form]');
    const discover = find('[data-resume-model-discover]');
    const save = form.querySelector('[type=submit]');
    const close = find('[data-resume-model-close]');
    const status = find('[data-resume-model-status]');
    const selectionStatus = find('[data-resume-model-selection-status]');
    const management = find('[data-resume-model-management]');
    const saved = find('[data-resume-model-saved]');
    const lifecycle = new AbortController();
    const {base_url: baseUrl, api_key: key, model, name} = form.elements;
    let models = [], selected = [], loaded = false, loading = false, pending = false;

    function message(text, isError = false, target = status) {
      target.textContent = text;
      target.toggleAttribute('data-error', isError);
    }

    function selectionChanged() {
      for (const button of choices.children) {
        button.setAttribute('aria-pressed', String(selected.includes(button.dataset.modelId)));
      }
      onSelection();
    }

    function render() {
      choices.replaceChildren();
      saved.replaceChildren();
      for (const entry of models) {
        const button = element('button', entry.name);
        button.type = 'button';
        button.className = 'btn secondary small';
        button.title = entry.model;
        button.dataset.modelId = entry.id;
        button.addEventListener('click', () => {
          if (selected.includes(entry.id)) {
            selected = selected.filter(id => id !== entry.id);
          } else if (selected.length >= 2) {
            message('每次最多选择两个模型。请先取消选中一个。', true, selectionStatus);
            return;
          } else {
            selected.push(entry.id);
          }
          message(selected.length ? '' : '请选择至少一个模型。', false, selectionStatus);
          selectionChanged();
        });
        choices.append(button);

        if (entry.id === 'default') continue;
        const item = element('li', '');
        const remove = element('button', '移除');
        remove.type = 'button';
        remove.className = 'btn secondary small';
        remove.setAttribute('aria-label', '移除模型 ' + entry.name);
        remove.addEventListener('click', async () => {
          if (!confirm('移除模型「' + entry.name + '」？')) return;
          remove.disabled = true;
          try {
            await modelRequest('/' + encodeURIComponent(entry.id), lifecycle.signal, 'DELETE');
            models = models.filter(item => item.id !== entry.id);
            selected = selected.filter(id => id !== entry.id);
            render();
            close.focus();
          } catch (error) {
            if (!lifecycle.signal.aborted) message(error.message, true);
          } finally {
            remove.disabled = false;
          }
        });
        item.append(element('span', entry.name), remove);
        saved.append(item);
      }
      management.hidden = !saved.childElementCount;
      selectionChanged();
    }

    async function load() {
      if (loaded || loading) return;
      loading = true;
      add.disabled = true;
      message('正在加载模型配置…', false, selectionStatus);
      try {
        ({models} = await modelRequest('', lifecycle.signal));
        selected = models.length ? [models[0].id] : [];
        loaded = true;
        render();
        message(models.length ? '' : '请点击「+」添加一个模型。', false, selectionStatus);
      } catch (error) {
        if (!lifecycle.signal.aborted) message(error.message, true, selectionStatus);
      } finally {
        loading = false;
        add.disabled = false;
      }
    }

    function resetModelList() {
      model.replaceChildren(new Option('请先获取可用模型', ''));
      model.disabled = true;
      save.disabled = true;
      message('');
    }

    function setPending(value) {
      pending = value;
      for (const input of [baseUrl, key, name, discover, close]) input.disabled = value;
      form.setAttribute('aria-busy', String(value));
    }

    add.addEventListener('click', () => {
      form.reset();
      resetModelList();
      dialog.showModal();
    });
    close.addEventListener('click', () => dialog.close());
    dialog.addEventListener('cancel', event => { if (pending) event.preventDefault(); });
    dialog.addEventListener('close', () => {
      form.reset();
      resetModelList();
      add.focus();
    });
    for (const input of [baseUrl, key]) input.addEventListener('input', resetModelList);
    model.addEventListener('change', () => { save.disabled = pending || !model.value; });

    discover.addEventListener('click', async () => {
      if (pending || !baseUrl.reportValidity() || !key.reportValidity()) return;
      resetModelList();
      const credentials = {base_url: baseUrl.value.trim(), api_key: key.value.trim()};
      setPending(true);
      message('正在获取模型列表…');
      try {
        const data = await modelRequest('/discover', lifecycle.signal, 'POST', credentials);
        if (!data.models.length) {
          message('这个接口没有返回可用模型。', true);
          return;
        }
        model.replaceChildren(new Option('请选择模型', ''), ...data.models.map(id => new Option(id, id)));
        model.disabled = false;
        message(`已获取 ${data.models.length} 个模型，请选择一个。`);
        model.focus();
      } catch (error) {
        if (!lifecycle.signal.aborted) message(error.message, true);
      } finally {
        setPending(false);
      }
    });

    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (pending || !model.value) return;
      const payload = {name: name.value.trim(), base_url: baseUrl.value.trim(),
        api_key: key.value.trim(), model: model.value};
      setPending(true);
      save.disabled = true;
      model.disabled = true;
      message('正在保存模型…');
      try {
        const entry = await modelRequest('', lifecycle.signal, 'POST', payload);
        models.push(entry);
        const didSelect = selected.length < 2;
        if (didSelect) selected.push(entry.id);
        render();
        message(didSelect ? '' : '模型已保存。取消选中一个模型后即可切换。', false, selectionStatus);
        dialog.close();
      } catch (error) {
        if (!lifecycle.signal.aborted) message(error.message, true);
      } finally {
        setPending(false);
        model.disabled = !dialog.open;
        save.disabled = !dialog.open || !model.value;
      }
    });

    return {
      show: visible => {
        picker.hidden = !visible;
        selectionStatus.hidden = !visible;
        if (visible) void load();
      },
      selected: () => selected.map(id => models.find(model => model.id === id)),
      clearNotice: () => message('', false, selectionStatus),
      dispose: () => {
        lifecycle.abort();
        if (dialog.open) dialog.close();
      },
    };
  }

  function init() {
    dispose();
    const panel = document.querySelector('[data-resume-assistant]');
    if (!panel) return;
    const resume = document.querySelector('[data-resume-cache]');
    const toggle = resume.querySelector('[data-resume-assistant-toggle]');
    const plan = document.querySelector('[data-interview-plan]');
    const find = selector => panel.querySelector(selector);
    const heading = find('h2');
    const status = find('[data-assistant-notice]');
    const modeButtons = [...panel.querySelectorAll('[data-assistant-mode]')];
    const setup = find('[data-practice-setup]');
    const session = find('[data-practice-session]');
    const transcript = find('[data-practice-turns]');
    const answerForm = find('[data-practice-answer]');
    const answerInput = answerForm.elements.answer;
    const resetButton = find('[data-practice-reset]');
    const reviewButton = find('[data-practice-review]');
    const sourceBox = find('[data-practice-sources]');
    const mockSetup = find('[data-mock-setup]');
    const mockSession = find('[data-mock-session]');
    const mockTurns = find('[data-mock-turns]');
    const mockAnswerForm = find('[data-mock-answer]');
    const mockAnswerInput = mockAnswerForm.elements.answer;
    const mockProgress = find('[data-mock-progress]');
    const mockSources = find('[data-mock-sources]');
    const mockSourceList = find('[data-mock-source-list]');
    const mockDialogueHeading = find('#mock-dialogue-heading');
    const mockReport = find('[data-mock-report]');
    const mockReset = find('[data-mock-reset]');
    const mockEnd = find('[data-mock-end]');
    const mockHistory = find('[data-mock-history]');
    const mockHistoryList = find('[data-mock-history-list]');
    const mockHistoryStatus = find('[data-mock-history-status]');
    let mockRequest = null, mockSessionId = '', mockDone = false, mockPendingTurn = null;
    let mockHistoryLoaded = false, mockDetailRequest = null;
    const mockStorageKey = () => 'mockInterviewSession:' + version;
    const optimizeForm = find('[data-optimize-form]');
    const results = find('[data-optimize-results]');
    const resultTemplate = find('[data-optimize-result-template]');
    const reviewHistory = find('[data-review-history]');
    const reviewHistoryList = find('[data-review-history-list]');
    const reviewHistoryStatus = find('[data-review-history-status]');
    let historyLoaded = false;
    const notices = {practice: '', mock: '', optimize: '', audit: ''};
    let mode = 'mock', version = resume.dataset.resumeVersion || '', request = null;
    let options = {}, history = [], ended = false;
    let error = {practice: false, mock: false, optimize: false, audit: false};
    const modelPicker = initModels(find, controls);

    function showStatus(text, isError = false, target = mode) {
      notices[target] = text;
      error[target] = isError;
      if (target !== mode) return;
      status.textContent = text;
      status.toggleAttribute('data-error', isError);
    }

    function switchMode(next) {
      mode = next;
      modeButtons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.assistantMode === mode)));
      panel.querySelectorAll('[data-assistant-pane]').forEach(pane => {pane.hidden = pane.dataset.assistantPane !== mode;});
      modelPicker.show(mode === 'optimize');
      showStatus(notices[mode], error[mode]);
      if (mode === 'optimize') loadHistory();
      if (mode === 'audit') loadAuditHistory();
    }

    const auditForm = find('[data-audit-form]');
    const auditStatus = find('[data-audit-status]');
    const auditInfo = find('[data-audit-info]');
    const auditTooltip = find('[data-audit-info-tooltip]');
    const auditResult = find('[data-audit-result]');
    const auditSummary = find('[data-audit-summary]');
    const auditList = find('[data-audit-suggestions]');
    const auditEmpty = find('[data-audit-empty]');
    const auditHistory = find('[data-audit-history]');
    const auditHistoryList = find('[data-audit-history-list]');
    const auditHistoryStatus = find('[data-audit-history-status]');
    let auditRequest = null, auditHistoryLoaded = false;

    function auditMessage(text, isError = false) {
      if (!auditStatus) return;
      auditStatus.textContent = text;
      auditStatus.toggleAttribute('data-error', isError);
    }

    function auditListBlock(title, values) {
      if (!values || !values.length) return null;
      const block = element('div', '');
      block.append(element('strong', title));
      const list = document.createElement('ul');
      for (const value of values) list.append(element('li', String(value)));
      block.append(list);
      return block;
    }

    function auditSources(sources) {
      if (!auditInfo || !auditTooltip) return;
      const skills = (sources && sources.skills) || [];
      const experiences = (sources && sources.experiences) || [];
      auditTooltip.replaceChildren();
      auditTooltip.append(element('strong', '使用的 Skill'));
      if (skills.length) {
        const list = document.createElement('ul');
        for (const skill of skills) {
          const label = typeof skill === 'string' ? skill
            : `${skill.name} · v${skill.version}（${skill.license}）`;
          list.append(element('li', label));
        }
        auditTooltip.append(list);
      } else {
        auditTooltip.append(element('p', '未使用外部 Skill'));
      }
      auditTooltip.append(element('strong', `参考面经（${experiences.length} 条）`));
      if (experiences.length) {
        const list = document.createElement('ul');
        for (const item of experiences) {
          if (typeof item === 'string') {
            list.append(element('li', item));
            continue;
          }
          const label = [item.company, item.position, item.round].filter(Boolean).join(' · ');
          const source = item.source === 'own' ? '我的面经' : '广场面经';
          list.append(element('li', `${label}（${source}，${item.questions || 0} 题）`));
        }
        auditTooltip.append(list);
      } else {
        auditTooltip.append(element('p', '未参考面经'));
      }
      auditInfo.hidden = false;
    }

    function auditRender(report, sources) {
      if (!auditSummary || !auditList) return;
      const summary = report.summary || {};
      auditSummary.replaceChildren();
      const verdict = element('h3', summary.verdict || '分析完成');
      auditSummary.append(verdict);
      const highlights = auditListBlock('亮点', summary.highlights);
      const risks = auditListBlock('风险', summary.risks);
      if (highlights) auditSummary.append(highlights);
      if (risks) auditSummary.append(risks);
      if (summary.coverage && summary.coverage.length) {
        const statusLabels = {covered: '已覆盖', partial: '部分覆盖', missing: '缺失'};
        const sourceLabels = {jd: 'JD', own_experience: '我的面经', plaza: '广场面经'};
        const block = element('div', '');
        block.append(element('strong', '覆盖检查'));
        const list = document.createElement('ul');
        for (const item of summary.coverage) {
          const source = sourceLabels[item.source] || item.source || '';
          const text = `${item.requirement} · ${statusLabels[item.status] || item.status}${source ? ` · ${source}` : ''}`
            + (item.evidence ? ` · ${item.evidence}` : '');
          list.append(element('li', text));
        }
        block.append(list);
        auditSummary.append(block);
      }
      auditList.replaceChildren();
      const severityLabels = {high: '高', medium: '中', low: '低'};
      const sourceLabels = {skill: 'Skill', jd: 'JD', own_experience: '我的面经', plaza: '广场面经', review: '综合'};
      for (const item of report.suggestions || []) {
        const row = element('li', '');
        row.className = 'resume-audit-item';
        row.dataset.severity = item.severity || 'medium';
        const meta = element('p', `${severityLabels[item.severity] || '中'} · 第 ${item.page || '?'} 页 · ${sourceLabels[item.source] || item.source || ''}`);
        meta.className = 'resume-audit-meta';
        row.append(meta, element('strong', item.issue || ''));
        if (item.original) {
          const original = element('blockquote', item.original);
          original.className = 'resume-audit-original';
          row.append(original);
        }
        if (item.advice) {
          const advice = element('p', item.advice);
          advice.className = 'resume-audit-advice';
          row.append(advice);
        }
        if (item.sample_improvement) {
          const sample = element('p', '');
          sample.className = 'resume-audit-sample';
          sample.append(element('strong', '[示范改进（仅作参考）]'), document.createTextNode(' ' + item.sample_improvement));
          row.append(sample);
        }
        auditList.append(row);
      }
      auditEmpty.hidden = (report.suggestions || []).length > 0;
      auditResult.hidden = false;
      if (sources) auditSources(sources);
    }

    async function loadAuditHistory() {
      if (auditHistoryLoaded || !auditHistory) return;
      auditHistoryLoaded = true;
      try {
        const response = await fetch(assistantUrl + '/reviews', {
          cache: 'no-store', credentials: 'same-origin', headers: {Accept: 'application/json', ...csrfHeader()},
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Error('无法加载分析历史。');
        const items = (data.reviews || []).filter(record => record.kind === 'review').slice(0, 10).map(record => {
          const item = document.createElement('li');
          const button = element('button',
            `${formatReviewTime(record.created_at)} · ${record.suggestion_count || 0} 条建议`);
          button.type = 'button';
          button.className = 'btn secondary small';
          button.addEventListener('click', async () => {
            auditHistoryStatus.textContent = '正在加载记录…';
            try {
              const detail = await fetch(`${assistantUrl}/reviews/${encodeURIComponent(record.id)}`, {
                cache: 'no-store', credentials: 'same-origin',
                headers: {Accept: 'application/json', ...csrfHeader()},
              });
              const document_ = await detail.json().catch(() => null);
              if (!detail.ok || !document_ || !document_.report) throw Error('无法加载这条审阅记录。');
              auditRender(document_.report, document_.sources);
              auditHistoryStatus.textContent = '';
            } catch (error) {
              auditHistoryStatus.textContent = error.message;
            }
          });
          item.append(button);
          return item;
        });
        auditHistoryList.replaceChildren(...items);
        auditHistory.hidden = false;
        auditHistoryStatus.textContent = items.length ? '' : '暂无历史分析记录。完成一次简历分析后，记录会保存在这里。';
      } catch (error) {
        auditHistoryStatus.textContent = error.message;
      }
    }

    async function submitAudit(event) {
      event.preventDefault();
      if (auditRequest) return;
      if (!version) {
        auditMessage('请先上传 PDF 简历。', true);
        return;
      }
      const form = event.target;
      const value = name => String(form.elements[name]?.value || '').trim();
      const payload = {
        version, jd: value('jd'), company: value('company'), role: value('role'),
        requirements: value('requirements'),
        use_skill: form.elements.use_skill.checked,
        use_experiences: form.elements.use_experiences.checked,
      };
      const controller = new AbortController();
      auditRequest = controller;
      const button = form.querySelector('[type=submit]');
      if (button) button.disabled = true;
      if (auditInfo) auditInfo.hidden = true;
      auditMessage('正在组装分析材料…');
      try {
        const response = await fetch('/my-schedule/resume/review', {
          method: 'POST', cache: 'no-store', credentials: 'same-origin', signal: controller.signal,
          headers: {'Content-Type': 'application/json', Accept: 'text/event-stream', ...csrfHeader()},
          body: JSON.stringify(payload),
        });
        await readEvents(response, event_ => {
          if (event_.type === 'stage') {
            const labels = {assembling: '正在组装分析材料…', reviewing: '正在分析简历…', refining: '正在复核建议…'};
            auditMessage(labels[event_.phase] || '正在处理…');
          }
          if (event_.type === 'report') {
            auditRender(event_.report);
            auditMessage('分析完成。');
          }
          if (event_.type === 'sources') {
            auditSources({skills: event_.skills, experiences: event_.experiences});
          }
          if (event_.type === 'saved') {
            auditMessage('分析完成，已保存到历史。');
            auditHistoryLoaded = false;
            loadAuditHistory();
          }
        });
      } catch (error) {
        if (error.name !== 'AbortError') auditMessage(error.message, true);
      } finally {
        if (button) button.disabled = false;
        if (auditRequest === controller) auditRequest = null;
      }
    }

    if (auditForm) auditForm.addEventListener('submit', submitAudit);

    function formatReviewTime(value) {
      const date = new Date(value);
      return Number.isNaN(date.getTime()) ? String(value || '') : date.toLocaleString('zh-CN', {hour12: false});
    }

    async function loadHistory() {
      if (historyLoaded) return;
      historyLoaded = true;
      try {
        const response = await fetch(assistantUrl + '/reviews', {
          cache: 'no-store', credentials: 'same-origin', headers: {Accept: 'application/json', ...csrfHeader()},
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Error('无法加载历史记录。');
        const items = (data.reviews || []).map(review => {
          const item = document.createElement('li');
          const button = document.createElement('button');
          button.type = 'button';
          button.className = 'btn secondary small';
          button.textContent = `${formatReviewTime(review.created_at)} · ${review.position || '未填写方向'}`
            + ` · ${review.suggestion_count} 条 · ${(review.models || []).join(' / ')}`;
          button.addEventListener('click', () => showSavedReview(review.id));
          item.append(button);
          return item;
        });
        reviewHistoryList.replaceChildren(...items);
        reviewHistory.hidden = !items.length;
        reviewHistoryStatus.textContent = items.length ? '' : '完成一次简历分析后，结果会保存在这份简历旁边。';
      } catch (error) {
        reviewHistoryStatus.textContent = error.message;
      }
    }

    async function showSavedReview(reviewId) {
      if (request) return;
      reviewHistoryStatus.textContent = '正在加载记录…';
      try {
        const response = await fetch(`${assistantUrl}/reviews/${encodeURIComponent(reviewId)}`, {
          cache: 'no-store', credentials: 'same-origin', headers: {Accept: 'application/json', ...csrfHeader()},
        });
        const record = await response.json().catch(() => null);
        if (!response.ok || !record) {
          throw Error(typeof record?.detail === 'string' ? record.detail : '无法加载这条记录。');
        }
        const panels = createResultPanels(record.models.map(model => (
          {id: model.model_id, name: model.name || model.model_id, model: model.model || ''}
        )));
        let total = 0;
        for (const model of record.models) {
          const card = panels.get(model.model_id);
          if (!card) continue;
          const suggestions = model.suggestions || [];
          for (const suggestion of suggestions) appendSuggestion(card, suggestion);
          total += suggestions.length;
          card.querySelector('[data-optimize-summary]').textContent =
            `${suggestions.length} 条建议 · ${formatReviewTime(record.created_at)}`;
          card.querySelector('[data-optimize-empty]').hidden = suggestions.length > 0;
        }
        reviewHistoryStatus.textContent = '';
        showStatus(`正在查看 ${formatReviewTime(record.created_at)} 的分析记录（${total} 条）。`, false, 'optimize');
      } catch (error) {
        reviewHistoryStatus.textContent = error.message;
        showStatus(error.message, true, 'optimize');
      }
    }

    function showPanel(open, focus = true) {
      panel.hidden = !open;
      plan.hidden = open;
      toggle.setAttribute('aria-expanded', String(open));
      toggle.textContent = open ? '显示面试计划' : '打开简历助手';
      if (focus) (open ? heading : toggle).focus();
    }

    function controls() {
      const busy = Boolean(request);
      setup.hidden = history.length > 0;
      session.hidden = history.length === 0 && !busy;
      answerForm.hidden = ended || history.length === 0;
      setup.querySelector('button').disabled = busy || !version;
      optimizeForm.querySelector('button').disabled = busy || !version || !modelPicker.selected().length;
      answerForm.querySelector('[type=submit]').disabled = busy || !version;
      answerInput.disabled = busy;
      resetButton.disabled = busy;
      reviewButton.disabled = busy || !history.some(turn => turn.role === 'user');
    }

    function resetPractice() {
      history = [];
      ended = false;
      transcript.replaceChildren();
      sourceBox.replaceChildren();
      sourceBox.hidden = true;
      answerInput.value = '';
      showStatus('', false, 'practice');
      controls();
    }

    function mockMessage(text, isError = false) {
      showStatus(text, isError, 'mock');
    }

    function mockProgressText(progress) {
      if (!progress) return '';
      return `进度：主问题 ${progress.asked}/${progress.total} · `
        + `八股 ${progress.knowledge_asked}/${progress.knowledge_target} · `
        + `项目 ${progress.project_asked}/${progress.project_target}`;
    }

    const mockSourceLabels = {
      resume: '简历项目', agenda: '面试计划', card: '八股卡片',
      follow_up: '根据本场回答追问', template: '通用题', experience: '公开面经方向', profile: '公司画像方向',
    };

    function showMockSources(sources) {
      mockSources.hidden = !sources;
      if (!sources) { mockSourceList.replaceChildren(); return; }
      const profileStatus = {
        loaded: '画像已加载', not_requested: '未指定公司或未启用参考', not_found: '未找到匹配画像',
        timeout: '画像查询超时', error: '画像查询失败', unknown: '历史记录未保存加载结果',
      };
      const experienceStatus = {
        loaded: '已加载公开面经方向', disabled: '已关闭参考', not_found: '未找到可用的公开面经',
        timeout: '面经查询超时', error: '面经查询失败', unknown: '历史记录未保存加载结果',
      };
      const scopeNames = {
        company_role_round: '目标公司及岗位轮次', company_same_role: '目标公司的同类岗位',
        company_round: '目标公司的同类轮次', company_all: '目标公司的全部样本',
        cross_company_same_role: '跨公司同类岗位', cross_company_all: '跨公司样本',
        generic_fundamentals: '通用主题',
      };
      const scope = Object.hasOwn(scopeNames, sources.profile_scope) ? scopeNames[sources.profile_scope] : '';
      const profile = profileStatus[sources.profile_status] || profileStatus.unknown;
      const experiences = experienceStatus[sources.experience_status] || experienceStatus.unknown;
      const profileCounts = sources.profile_status === 'loaded'
        ? `（${scope ? scope + ' · ' : ''}${sources.profile_sample_count || 0} 份样本，${sources.profile_topic_count || 0} 个主题）` : '';
      const experienceCounts = sources.experience_status === 'loaded'
        ? `（${sources.experience_count || 0} 篇，${sources.reference_question_count || 0} 个参考问题）` : '';
      mockSourceList.replaceChildren(
        element('li', `公司画像：${profile}${profileCounts}`),
        element('li', `面经广场：${experiences}${experienceCounts}`),
      );
    }

    function addMockTurn(role, label, text = '', source = '') {
      const turn = document.createElement('li');
      turn.dataset.role = role;
      const body = element('p', text);
      turn.append(element('strong', label), body);
      if (Object.hasOwn(mockSourceLabels, source)) {
        const origin = element('small', `出题来源：${mockSourceLabels[source]}`);
        origin.className = 'mock-turn-source';
        turn.append(origin);
      }
      mockTurns.append(turn);
      return {turn, body};
    }

    function scrollMockToBottom() {
      if (!mockTurns) return;
      mockTurns.scrollTop = mockTurns.scrollHeight;
    }

    function clearMockPending() {
      if (!mockPendingTurn) return;
      mockPendingTurn.turn.remove();
      mockPendingTurn = null;
    }

    function addMockPending(text) {
      clearMockPending();
      mockPendingTurn = addMockTurn('assistant', '面试官', text);
      mockPendingTurn.turn.classList.add('is-pending');
      scrollMockToBottom();
    }

    function failMockPending(message) {
      if (!mockPendingTurn) {
        addMockPending(message);
        mockPendingTurn.turn.classList.add('is-error');
        mockPendingTurn = null;
        return;
      }
      mockPendingTurn.body.textContent = message;
      mockPendingTurn.turn.classList.add('is-error');
      mockPendingTurn = null;
    }

    function showMockQuestion(event) {
      if (!event || !event.question) return;
      clearMockPending();
      if (event.session_id) {
        mockSessionId = event.session_id;
        localStorage.setItem(mockStorageKey(), mockSessionId);
      }
      mockSetup.hidden = true;
      mockSession.hidden = false;
      mockAnswerForm.hidden = false;
      addMockTurn('assistant', '面试官', event.question, event.source);
      if (event.progress) mockProgress.textContent = mockProgressText(event.progress);
      if (mode === 'mock' && !panel.hidden) mockAnswerInput.focus({preventScroll: true});
      scrollMockToBottom();
    }

    function renderMockReport(report) {
      mockReport.replaceChildren();
      if (!report || !Object.keys(report).length) {
        mockReport.append(element('p', '面试已结束。'));
        mockReport.hidden = false;
        return;
      }
      const technical = report.technical || {};
      const denominator = technical.valid_correctness_denominator || 0;
      if (!denominator) {
        mockReport.append(element('h3', '面试结束'));
        mockReport.append(element('p', `本次共 ${report.actual_question_count || 0} 个有效问题。`));
        mockReport.append(element('p', '当前没有足够的可验证技术证据，因此不生成技术正确率、薄弱点或自动练习建议。'));
        mockReport.append(element('p', '你已经完成了一次完整的模拟面试，这本身就是进步。先回看自己的回答，保留真实做过的内容，下一次把项目背景、个人职责和验证方式讲清楚即可，不需要为了“完整”补造细节。'));
        mockReport.hidden = false;
        return;
      }
      mockReport.append(element('h3', '模拟面试报告'));
      mockReport.append(element('p', report.summary || '面试已结束。'));
      const ratio = report.category_ratio || {};
      mockReport.append(element('p', `实际问题 ${report.actual_question_count || 0} 道 · `
        + `八股 ${ratio.fundamentals || 0} · 项目 ${ratio.project || 0} · `
        + `算法 ${ratio.algorithm || 0}`));
      if (technical.correctness_rate !== null && technical.correctness_rate !== undefined) {
        mockReport.append(element('p', `技术正确率 ${Math.round(technical.correctness_rate * 100)}% · `
          + `验证覆盖 ${Math.round((technical.verification_coverage || 0) * 100)}%`));
      }
      const weak = report.weak_points || [];
      if (weak.length) {
        const list = document.createElement('ul');
        for (const item of weak) list.append(element('li', `需复习：${item.topic} · ${item.reason || ''}`));
        mockReport.append(element('strong', '薄弱知识点'), list);
      }
      const unknown = report.unverifiable_items || [];
      if (unknown.length) {
        const list = document.createElement('ul');
        for (const item of unknown.slice(0, 8)) list.append(element('li', `无法验证：${item.topic || item.question}`));
        mockReport.append(element('strong', '无法验证的技术内容'), list);
      }
      const suggestions = report.practice_suggestions || [];
      if (suggestions.length) {
        const list = document.createElement('ul');
        for (const item of suggestions.slice(0, 8)) list.append(element('li', `${item.topic}：${item.reason}`));
        mockReport.append(element('strong', '后续练习建议'), list);
      }
      mockReport.hidden = false;
    }

    function mockEvent(event) {
      if (event.type === 'sources') showMockSources(event.sources);
      if (event.type === 'question') showMockQuestion(event);
      if (event.type === 'progress') {
        if (event.progress) mockProgress.textContent = mockProgressText(event.progress);
        if (event.message && event.stage !== 'analyzing') mockMessage(event.message);
      }
      if (event.type === 'end') {
        clearMockPending();
        mockDone = true;
        mockAnswerForm.hidden = true;
        mockProgress.textContent = mockProgressText(event);
        mockMessage('面试已结束，可以生成报告。');
        scrollMockToBottom();
      }
      if (event.type === 'report') {
        clearMockPending();
        mockDone = true;
        mockAnswerForm.hidden = true;
        renderMockReport(event.report);
        scrollMockToBottom();
      }
    }

    async function mockRun(action, config = {}) {
      if (mockRequest || mockDetailRequest) return;
      if (action === 'start' && !version) {
        mockMessage('请先上传 PDF 简历。', true);
        return;
      }
      const controller = new AbortController();
      mockRequest = controller;
      const timeout = setTimeout(() => controller.abort(), 120000);
      if (action === 'answer') {
        mockMessage('');
        addMockPending('正在分析回答…');
      } else if (action === 'review') {
        addMockPending('正在生成面试报告…');
        mockMessage('');
      } else {
        mockMessage('正在准备模拟面试…');
      }
      try {
        const payload = {version, mode: 'mock_interview', action, ...config};
        if (action === 'answer') {
          payload.session_id = mockSessionId;
          payload.request_id = crypto.randomUUID ? crypto.randomUUID() : String(Date.now());
        }
        if (action === 'review') payload.session_id = mockSessionId;
        const response = await fetch(assistantUrl, {
          method: 'POST', cache: 'no-store', credentials: 'same-origin', signal: controller.signal,
          headers: {'Content-Type': 'application/json', Accept: 'text/event-stream', ...csrfHeader()},
          body: JSON.stringify(payload),
        });
        await readEvents(response, mockEvent);
        clearMockPending();
        mockMessage('');
        if (action === 'review') {
          mockHistoryLoaded = false;
          void loadMockHistory();
        }
      } catch (error) {
        if (mockRequest !== controller) return;
        if (error.name !== 'AbortError') failMockPending(error.message);
        else failMockPending('等待超时，请重试。');
      } finally {
        clearTimeout(timeout);
        if (mockRequest === controller) mockRequest = null;
      }
    }

    async function openMockSession(sessionId, {focus = false} = {}) {
      if (mockRequest) throw Error('请等待当前面试请求完成。');
      mockDetailRequest?.abort();
      const controller = new AbortController();
      mockDetailRequest = controller;
      try {
        const response = await fetch(`${assistantUrl}/mock/${encodeURIComponent(sessionId)}`, {
          cache: 'no-store', credentials: 'same-origin', signal: controller.signal,
          headers: {Accept: 'application/json', ...csrfHeader()},
        });
        if (!response.ok) throw Error('无法加载这次模拟面试。');
        const data = await response.json();
        if (controller.signal.aborted) return;
        mockSessionId = sessionId;
        mockDone = data.phase === 'FINISHED';
        mockPendingTurn = null;
        mockTurns.replaceChildren();
        mockReport.replaceChildren();
        mockReport.hidden = true;
        mockSetup.hidden = true;
        mockSession.hidden = false;
        mockAnswerInput.value = '';
        mockAnswerForm.hidden = mockDone || !data.question;
        showMockSources(data.sources);
        for (const turn of data.turns || []) {
          addMockTurn('assistant', `第 ${turn.turn_id} 题 · 面试官`, turn.question, turn.source);
          if (turn.answer) addMockTurn('user', '你的回答', turn.answer);
        }
        const unanswered = data.unanswered_question || data.question;
        if (unanswered) {
          const label = mockDone ? '面试官 · 未作答' : '面试官 · 待回答';
          addMockTurn('assistant', label, unanswered.question, unanswered.source);
        }
        if (!mockTurns.childElementCount) {
          addMockTurn('assistant', '对话记录', '这次会话没有保存可显示的问题或回答。');
        }
        mockProgress.textContent = mockDone ? '' : mockProgressText(data.progress);
        if (data.report || mockDone) renderMockReport(data.report);
        if (!mockDone && version) localStorage.setItem(mockStorageKey(), sessionId);
        mockMessage(mockDone ? '' : '已恢复面试进度。');
        mockTurns.scrollTop = 0;
        if (focus && !panel.hidden && mode === 'mock') mockDialogueHeading.focus();
      } catch (error) {
        if (error.name !== 'AbortError') throw error;
      } finally {
        if (mockDetailRequest === controller) mockDetailRequest = null;
      }
    }

    async function loadMockHistory() {
      if (mockHistoryLoaded || !mockHistoryList) return;
      mockHistoryLoaded = true;
      mockHistoryStatus.textContent = '正在加载历史…';
      try {
        const response = await fetch(`${assistantUrl}/mock/sessions?limit=20`, {
          cache: 'no-store', credentials: 'same-origin',
          headers: {Accept: 'application/json', ...csrfHeader()},
        });
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) throw Error('无法加载模拟面试历史。');
        const items = (data.sessions || []).map(session => {
          const item = document.createElement('li');
          const button = document.createElement('button');
          button.type = 'button';
          button.className = 'btn secondary small';
          const label = [session.company, session.role, session.round].filter(Boolean).join(' · ')
            || '未填写公司/岗位';
          button.textContent = `${formatReviewTime(session.updated_at)} · ${label} · `
            + `${session.actual_question_count || 0} 题 · ${session.phase === 'FINISHED' ? '已结束' : '进行中'}`;
          button.addEventListener('click', async () => {
            mockHistoryStatus.textContent = '正在加载面试对话…';
            try {
              await openMockSession(session.session_id, {focus: true});
              if (!mockDetailRequest) mockHistoryStatus.textContent = '';
            } catch (error) {
              mockHistoryStatus.textContent = error.message;
            }
          });
          item.append(button);
          return item;
        });
        mockHistoryList.replaceChildren(...items);
        mockHistoryStatus.textContent = items.length ? '' : '完成一次模拟面试后，记录会保存在这里。';
      } catch (error) {
        mockHistoryLoaded = false;
        mockHistoryStatus.textContent = error.message;
      }
    }

    async function restoreMock() {
      if (!version) return;
      const sessionId = localStorage.getItem(mockStorageKey());
      if (!sessionId) return;
      try {
        await openMockSession(sessionId);
      } catch {
        if (localStorage.getItem(mockStorageKey()) === sessionId) localStorage.removeItem(mockStorageKey());
      }
    }

    function resetMock() {
      mockDetailRequest?.abort();
      mockDetailRequest = null;
      mockRequest?.abort();
      mockRequest = null;
      localStorage.removeItem(mockStorageKey());
      mockSessionId = '';
      mockDone = false;
      mockPendingTurn = null;
      mockTurns.replaceChildren();
      mockReport.replaceChildren();
      mockReport.hidden = true;
      mockAnswerInput.value = '';
      mockSetup.hidden = false;
      mockSession.hidden = true;
      mockProgress.textContent = '';
      showMockSources(null);
      mockMessage('');
    }

    function syncVersion() {
      const next = resume.dataset.resumeVersion || '';
      if (version === next) return;
      request?.abort();
      request = null;
      version = next;
      resetPractice();
      if (!mockSessionId && !mockDetailRequest && !mockRequest) void restoreMock();
      results.hidden = true;
      results.replaceChildren();
      const message = version ? '简历已更新，可重新开始练习或分析。' : '请先上传 PDF 简历。';
      showStatus(message, false, 'practice');
      if (!mockSessionId) showStatus(version ? '' : message, false, 'mock');
      showStatus(message, false, 'optimize');
    }

    function addTurn(role, label, text = '') {
      const turn = document.createElement('li');
      turn.dataset.role = role;
      const body = element('p', text);
      turn.append(element('strong', label), body);
      transcript.append(turn);
      transcript.scrollTop = transcript.scrollHeight;
      return {turn, body};
    }

    function showSources(sources) {
      sourceBox.replaceChildren();
      sourceBox.hidden = !options.reference_experiences;
      if (sourceBox.hidden) return;
      sourceBox.append(sources.length ? '参考面经 · ' : '未找到相关的个人面经，本轮根据简历提问。');
      for (const source of sources) {
        const link = element('a', source.title || '查看面经');
        link.href = '/my-schedule/experiences/' + encodeURIComponent(source.id);
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        sourceBox.append(link);
      }
    }

    function appendSuggestion(resultPanel, suggestion) {
      const items = resultPanel.querySelector('[data-optimize-items]');
      const item = document.createElement('li');
      item.append(element('h4', categories[suggestion.category]));
      if (suggestion.page) {
        const link = element('a', `查看 PDF 第 ${suggestion.page} 页`);
        const url = new URL(resume.querySelector('[data-resume-open]').href);
        url.hash = `page=${suggestion.page}`;
        link.href = url.href;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        item.append(link, element('blockquote', suggestion.original));
      }
      item.append(element('p', suggestion.issue));
      if (suggestion.rewrite) {
        item.append(element('p', '建议改写 · ' + suggestion.rewrite));
        const button = element('button', '复制改写');
        button.type = 'button';
        button.className = 'btn secondary small';
        button.addEventListener('click', async () => {
          try {
            await navigator.clipboard.writeText(suggestion.rewrite);
            showStatus('已复制改写。', false, 'optimize');
          } catch {
            showStatus('无法访问剪贴板，可以选中文字后手动复制。', true, 'optimize');
          }
        });
        item.append(button);
      }
      items.append(item);
    }

    function updateModelSummary(card, pageCount) {
      const count = card.querySelector('[data-optimize-items]').childElementCount;
      const summary = card.querySelector('[data-optimize-summary]');
      summary.textContent = pageCount === undefined
        ? `正在分析 · 已收到 ${count} 条建议`
        : `当前简历 ${pageCount} 页 · ${count} 条建议`;
      card.querySelector('[data-optimize-empty]').hidden = pageCount === undefined || count > 0;
    }

    function createResultPanels(models) {
      const panels = new Map();
      results.replaceChildren();
      for (const model of models) {
        const card = resultTemplate.content.firstElementChild.cloneNode(true);
        const title = card.querySelector('[data-optimize-model-name]');
        title.textContent = model.name;
        title.title = model.model;
        card.querySelector('[data-optimize-scroll]').setAttribute('aria-label', model.name + '的简历建议');
        results.append(card);
        panels.set(model.id, card);
      }
      results.toggleAttribute('data-comparison', models.length === 2);
      results.hidden = false;
      return panels;
    }

    function showModelError(card, message) {
      const summary = card.querySelector('[data-optimize-summary]');
      const count = card.querySelector('[data-optimize-items]').childElementCount;
      summary.textContent = count ? `已保留 ${count} 条建议。 ${message}` : message;
      summary.setAttribute('data-error', '');
    }

    async function run(action, input = {}, models = []) {
      if (request) return;
      const target = action === 'optimize' ? 'optimize' : 'practice';
      if (!version || navigator.onLine === false) {
        showStatus(version ? '请联网后重试。' : '请先上传 PDF 简历。', true, target);
        return;
      }
      const pending = new AbortController();
      request = pending;
      const timeout = setTimeout(() => pending.abort(), target === 'optimize' ? 135000 : 90000);
      const modelPanels = models.length ? createResultPanels(models) : new Map();
      const waiting = new Set(modelPanels.keys());
      const user = input.answer ? addTurn('user', '你', input.answer) : null;
      const ai = target === 'practice' ? addTurn('assistant', action === 'review' ? '练习复盘' : '面试教练') : null;
      let responseText = '', sources, saved = false;
      controls();
      showStatus(target === 'practice' ? '正在生成回复…' : '', false, target);
      try {
        const response = await fetch(assistantUrl, {
          method: 'POST', cache: 'no-store', credentials: 'same-origin', signal: pending.signal,
          headers: {'Content-Type': 'application/json', Accept: 'text/event-stream',
            ...csrfHeader()},
          body: JSON.stringify({version, action, ...input}),
        });
        await readEvents(response, event => {
          if (request !== pending) return;
          if (event.type === 'delta' && ai) {
            responseText += event.content;
            ai.body.textContent = responseText;
            transcript.scrollTop = transcript.scrollHeight;
          }
          if (event.type === 'sources') sources = event.sources;
          if (event.type === 'saved') saved = true;
          if (waiting.has(event.model_id)) {
            const card = modelPanels.get(event.model_id);
            switch (event.type) {
              case 'model_progress':
                card.querySelector('[data-optimize-summary]').textContent =
                  event.phase === 'answer' ? '正在生成建议…' : '模型端已接收并正在思考…';
                break;
              case 'model_suggestion':
                appendSuggestion(card, event.item);
                updateModelSummary(card);
                break;
              case 'model_done':
                updateModelSummary(card, event.page_count);
                waiting.delete(event.model_id);
                break;
              case 'model_error':
                showModelError(card, event.message);
                waiting.delete(event.model_id);
                break;
            }
          }
        });
        if (request !== pending) return;
        if (target === 'practice') {
          if (input.answer) {
            history.push({role: 'user', content: input.answer});
            answerInput.value = '';
          }
          history.push({role: 'assistant', content: responseText});
          if (sources) showSources(sources);
          ended = action === 'review';
        }
        if (waiting.size) throw Error('有模型未返回分析结果，请重试。');
        if (saved && target === 'optimize') {
          historyLoaded = false;
          loadHistory();
          showStatus('本次分析已保存，可在「以往分析记录」中查看。', false, 'optimize');
        } else if (ended && target === 'practice') {
          showStatus('本轮练习已结束。', false, 'practice');
        } else {
          showStatus('', false, target);
        }
      } catch (error) {
        if (request !== pending) return;
        user?.turn.remove();
        ai?.turn.remove();
        const message = error.name === 'AbortError' ? '等待 AI 回复超时，请重试。' : error.message;
        for (const id of waiting) showModelError(modelPanels.get(id), message);
        if (!modelPanels.size) showStatus(message, true, target);
        else showStatus('', false, target);
      } finally {
        clearTimeout(timeout);
        if (request === pending) {
          request = null;
          controls();
          if (target === 'practice' && mode === target && !panel.hidden && !answerForm.hidden) answerInput.focus();
        }
      }
    }

    const recentHistory = () => history.slice(-12).map(turn => ({...turn, content: turn.content.slice(0, 3000)}));
    toggle.hidden = false;
    toggle.addEventListener('click', () => showPanel(panel.hidden));
    find('[data-assistant-close]').addEventListener('click', () => showPanel(false));
    modeButtons.forEach(button => button.addEventListener('click', () => switchMode(button.dataset.assistantMode)));
    resetButton.addEventListener('click', () => {
      resetPractice();
      setup.elements.position.focus();
    });
    setup.addEventListener('submit', event => {
      event.preventDefault();
      options = {position: setup.elements.position.value.trim(), focus: setup.elements.focus.value.trim(),
        reference_experiences: setup.elements.reference_experiences.checked};
      void run('start', options);
    });
    answerForm.addEventListener('submit', event => {
      event.preventDefault();
      const answer = answerInput.value.trim();
      if (answer) void run('answer', {...options, answer, history: recentHistory()});
    });
    reviewButton.addEventListener('click', () => void run('review', {...options, history: recentHistory()}));
    mockSetup.addEventListener('submit', event => {
      event.preventDefault();
      if (!version) {
        mockMessage('请先上传 PDF 简历。', true);
        return;
      }
      const value = name => String(mockSetup.elements[name]?.value || '').trim();
      const ratio = Number(value('knowledge_ratio') || 0.3);
      const budget = Number(value('question_budget') || 20);
      void mockRun('start', {
        mock_config: {
          company: value('company'), role: value('role'), round: value('round'),
          focus: value('focus'), persona_preset: value('persona_preset') || 'warm',
          question_budget: Number.isFinite(budget) ? budget : 20,
          knowledge_ratio: Number.isFinite(ratio) ? ratio : 0.3,
          max_followups: 2, max_clarifications: 2,
          include_algorithm: false, use_llm: true,
          reference_experiences: mockSetup.elements.reference_experiences?.checked !== false,
        },
      });
    });
    mockAnswerForm.addEventListener('submit', event => {
      event.preventDefault();
      if (!mockSessionId || mockRequest || mockDone) return;
      const answer = mockAnswerInput.value.trim();
      if (!answer) return;
      addMockTurn('user', '你', answer);
      scrollMockToBottom();
      mockAnswerInput.value = '';
      void mockRun('answer', {answer});
    });
    mockEnd.addEventListener('click', () => {
      if (!mockSessionId || mockRequest) return;
      void mockRun('review');
    });
    mockReset.addEventListener('click', () => resetMock());
    mockHistory.addEventListener('toggle', () => { if (mockHistory.open) void loadMockHistory(); });
    optimizeForm.addEventListener('submit', event => {
      event.preventDefault();
      const models = modelPicker.selected();
      if (!models.length) return;
      modelPicker.clearNotice();
      void run('optimize', {
        position: optimizeForm.elements.position.value.trim(),
        model_ids: models.map(model => model.id),
        stream_suggestions: true,
      }, models);
    });
    const observer = new MutationObserver(syncVersion);
    observer.observe(resume, {attributeFilter: ['data-resume-version']});
    if (!version) {
      showStatus('请先上传 PDF 简历。', false, 'mock');
      showStatus('请先上传 PDF 简历。', false, 'audit');
    }
    switchMode(mode);
    controls();
    void loadMockHistory();
    void restoreMock();
    dispose = () => {
      observer.disconnect();
      mockDetailRequest?.abort();
      mockRequest?.abort();
      modelPicker.dispose();
      const pending = request;
      request = null;
      pending?.abort();
    };
  }

  document.addEventListener('personal:navigated', init);
  addEventListener('pagehide', () => dispose());
  init();
})();
