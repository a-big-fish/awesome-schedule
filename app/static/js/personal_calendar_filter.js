(() => {
  let incompletePreference = true;
  const boundCalendars = new WeakSet();
  const dayStart = card => Number(card.style.getPropertyValue('--start-min'));
  const dayDuration = card => Number(card.style.getPropertyValue('--duration'));
  const priorityRank = card => Number(card.dataset.priority) || 10;
  const padded = number => String(Math.floor(number)).padStart(4, '0');
  function priorityOrder(card) {
    const href = card.getAttribute?.('href') || card.id || '';
    const identity = href.split('/').at(-1).split('~')[0].toLowerCase().replace(/[^0-9a-z]/g, '');
    const minutes = dayStart(card);
    const duration = Math.floor(minutes + dayDuration(card)) - Math.floor(minutes);
    return card.dataset.priorityOrder || `m${padded(minutes)}${padded(1440 - duration)}${identity}m`;
  }

  const isRepeat = card => card.classList?.contains('is-repeating') || (card.getAttribute?.('href') || '').includes('~');
  function packGroup(cards, measureWidth, rank, orderKey, manualRank = card => Number(card.dataset.manualPriority) || rank(card)) {
    const placed = [];
    const ordered = cards.slice().sort((a, b) => rank(b) - rank(a)
      || manualRank(b) - manualRank(a)
      || (orderKey(a) < orderKey(b) ? -1 : Number(orderKey(a) > orderKey(b))));
    for (const card of ordered) {
      const start = dayStart(card);
      const end = start + dayDuration(card);
      const width = measureWidth(card);
      const priority = rank(card);
      const manualPriority = manualRank(card);
      const auto = card.dataset.autoPriority === '1' || priority > 20;
      const overlaps = placed.filter(item => item.start < end && item.end > start)
        .sort((a, b) => a.left - b.left);
      let left = Math.max(10, ...overlaps.filter(item => item.priority > priority)
        .map(item => item.left + item.width + 20));
      for (const prior of overlaps) {
        if (left + width + 20 <= prior.left) break;
        left = Math.max(left, prior.left + prior.width + 20);
      }
      placed.push({card, left, width, start, end, priority, manualPriority, auto, order: orderKey(card)});
    }
    return placed;
  }
  // Ordinary and recurring lanes reserve independent horizontal space even
  // when their time ranges do not overlap. Recurring lanes grow from the right.
  function packDayCards(cards, measureWidth, rank = priorityRank, orderKey = priorityOrder, viewport = 0, manualRank) {
    const ordinary = packGroup(cards.filter(card => !isRepeat(card)), measureWidth, rank, orderKey, manualRank);
    const repeats = packGroup(cards.filter(isRepeat), measureWidth, rank, orderKey, manualRank);
    const extent = items => items.length ? Math.max(...items.map(item => item.left + item.width + 10)) : 0;
    const width = Math.max(viewport, extent(ordinary) + extent(repeats));
    return ordinary.map(item => ({...item, repeated: false})).concat(
      repeats.map(item => ({...item, left: width - item.left - item.width, repeated: true})));
  }

  function packOverlaps(elements, bounds, place) {
    const rows = elements.map((element) => ({element, ...bounds(element)}))
      .sort((a, b) => a.start - b.start || b.end - a.end);
    let group = [], lanes = [];
    const finish = () => {
      const width = Math.max(1, lanes.length);
      group.forEach((item) => place(item.element, item.lane, width));
      group = []; lanes = [];
    };
    for (const item of rows) {
      if (group.length && group.every((prior) => prior.end <= item.start)) finish();
      let lane = lanes.findIndex((end) => end <= item.start);
      if (lane < 0) lane = lanes.length;
      lanes[lane] = item.end;
      item.lane = lane;
      group.push(item);
    }
    finish();
  }
  const BOARD_ROW_LIMIT = 5;
  // The week board keeps its priority order. Collapsing only hides whole rows,
  // so a task that spans several days stays on one visual row.
  function repackBoard(calendar) {
    const board = calendar.querySelector('.calendar-board-columns');
    if (!board) return;
    const cards = [...calendar.querySelectorAll('.calendar-board-event')];
    const hideCompleted = calendar.classList.contains('hide-completed');
    const active = cards.filter(card => !hideCompleted
      || (!card.classList.contains('is-completed') && !card.classList.contains('is-cancelled')));
    const rowNumbers = [...new Set(active.map(card => Number(card.dataset.boardRow)))].sort((a, b) => a - b);
    const collapsed = calendar.dataset.boardCollapsed !== 'false';
    const visibleRows = collapsed ? rowNumbers.slice(0, BOARD_ROW_LIMIT) : rowNumbers;
    const visible = new Set(visibleRows);
    for (const card of cards) {
      const row = Number(card.dataset.boardRow);
      card.classList.toggle('is-row-hidden', !visible.has(row));
      const index = rowNumbers.indexOf(row);
      if (index >= 0) card.style.gridRow = String(index + 1);
    }
    board.style.setProperty('--board-rows', String(Math.max(1, visibleRows.length)));
    const toggle = calendar.querySelector('[data-board-toggle]');
    if (!toggle) return;
    const collapsible = rowNumbers.length > BOARD_ROW_LIMIT;
    toggle.hidden = !collapsible;
    toggle.setAttribute('aria-expanded', String(collapsible ? !collapsed : true));
    toggle.textContent = collapsed ? `展开全部 ${rowNumbers.length} 行` : `收起至 ${BOARD_ROW_LIMIT} 行`;
  }
  function repack(calendar) {
    const visible = (selector) => [...calendar.querySelectorAll(selector)]
      .filter((element) => !calendar.classList.contains('hide-completed') || (!element.classList.contains('is-completed') && !element.classList.contains('is-cancelled')));
    const dayCards = visible('.time-grid .event-card');
    const grid = calendar.querySelector('.time-grid');
    if (grid && dayCards.length) {
      const context = document.createElement('canvas').getContext('2d');
      const wrap = grid.closest('.time-grid-wrap');
      const viewport = Math.max(0, wrap.clientWidth - (wrap.querySelector('.time-labels')?.offsetWidth || 0));
      const pack = (cards, measure, rank, order, manual) => packDayCards(cards, measure, rank, order, viewport, manual);
      const placed = pack(dayCards, card => {
        const title = card.querySelector('.event-title'), time = card.querySelector('.event-time');
        const measure = element => {
          if (!element) return 0;
          if (!context) return element.textContent.length * 12;
          context.font = getComputedStyle(element).font;
          return context.measureText(element.textContent).width;
        };
        return Math.ceil(Math.min([...(title?.textContent || '')].length > 12 ? 240 : Infinity,
          Math.max(measure(title), measure(time)) + 24));
      });
      for (const {card, left, width} of placed) {
        card.style.left = `${left}px`; card.style.width = `${width}px`;
      }
      grid.style.minWidth = `${Math.max(0, ...placed.map(item => item.left + item.width + 10))}px`;
      window.awesomeInterviewPriorityDrag?.update(grid, dayCards, placed, pack);
    } else if (grid) {
      grid.style.minWidth = '';
      window.awesomeInterviewPriorityDrag?.update(grid, [], [], packDayCards);
    }
    repackBoard(calendar);
    calendar.querySelectorAll('.personal-week-day').forEach((day) => {
      packOverlaps([...day.querySelectorAll('.personal-week-event')].filter((element) =>
        !calendar.classList.contains('hide-completed') || (!element.classList.contains('is-completed') && !element.classList.contains('is-cancelled'))),
      (element) => {
        const start = parseFloat(element.style.top);
        return {start, end: start + parseFloat(element.style.height)};
      }, (element, lane, width) => {
        element.style.left = `calc(${lane * 100 / width}% + 2px)`;
        element.style.width = `calc(${100 / width}% - 4px)`;
      });
    });
    const days = [...calendar.querySelectorAll('.personal-period-month .personal-period-day')];
    for (let offset = 0; offset < days.length; offset += 7) {
      const week = days.slice(offset, offset + 7);
      const items = week.flatMap((day) => [...day.querySelectorAll('.personal-period-event')]);
      const active = items.filter((item) =>
        !calendar.classList.contains('hide-completed') || (!item.classList.contains('is-completed') && !item.classList.contains('is-cancelled')));
      const lanes = [...new Set(active.map((item) => Number(item.dataset.originalLane)))].sort((a, b) => a - b);
      active.forEach((item) => { item.style.gridRow = String(lanes.indexOf(Number(item.dataset.originalLane)) + 1); });
      const heights = lanes.map(lane => Math.max(24, ...active.filter(item => Number(item.dataset.originalLane) === lane)
        .map(item => item.scrollHeight)));
      week.forEach((day) => { day.querySelector('.personal-period-events').style.gridTemplateRows =
        heights.map(height => `${height}px`).join(' '); });
    }
    const timeWrap = calendar.querySelector('.time-grid-wrap');
    if (timeWrap) fitShortTitles(timeWrap);
  }
  function completeLineHeight(limit, lines) {
    // Move the cut above any line it crosses, including adjacent text on the same row.
    for (const {top, bottom} of lines.sort((a, b) => b.top - a.top)) {
      if (top < limit && bottom > limit) limit = top;
    }
    return Math.max(0, Math.floor(limit));
  }
  // Short slots get a smaller title from CSS; this pure helper shrinks it further
  // until the text fits the line budget, never below minSize.
  function fitTitleSize({baseSize, minSize = 7, textWidth, contentWidth, maxLines}) {
    if (!(baseSize > 0) || !(textWidth > 0) || !(contentWidth > 0) || !(maxLines > 0)) return baseSize;
    if (Math.ceil(textWidth / contentWidth) <= maxLines) return baseSize;
    const scaled = baseSize * (maxLines * contentWidth) / textWidth;
    return Math.max(minSize, Math.floor(scaled * 2) / 2);
  }
  const isShortCard = card => card.classList?.contains?.('is-short') || card.classList?.contains?.('is-compact')
    || card.classList?.contains?.('is-medium') || card.classList?.contains?.('is-brief');
  // The title must stay readable: shrink it to its line budget and hide the
  // secondary lines that no longer fit under a tall title.
  function fitShortTitles(wrap) {
    if (typeof document === 'undefined' || !document.createElement) return;
    const cards = [...wrap.querySelectorAll('.event-card.is-short, .event-card.is-compact, .event-card.is-medium, .event-card.is-brief')];
    if (!cards.length) return;
    const context = document.createElement('canvas').getContext('2d');
    if (!context) return;
    const items = cards.map((card) => {
      const title = card.querySelector('.event-title');
      if (!title || !title.getClientRects?.().length) return null;
      title.style.removeProperty('--event-title-size');
      const cardStyle = getComputedStyle(card);
      const titleStyle = getComputedStyle(title);
      const padding = parseFloat(cardStyle.paddingLeft) + parseFloat(cardStyle.paddingRight);
      const width = Math.max(1, card.clientWidth - padding);
      const maxLines = Number(cardStyle.getPropertyValue('--event-title-lines')) || 2;
      const baseSize = parseFloat(titleStyle.fontSize) || 12;
      context.font = titleStyle.font;
      const textWidth = context.measureText(title.textContent).width;
      return {card, title, width, maxLines, baseSize, textWidth};
    }).filter(Boolean);
    for (const {card, title, width, maxLines, baseSize, textWidth} of items) {
      const size = fitTitleSize({baseSize, textWidth, contentWidth: width, maxLines});
      if (size < baseSize) title.style.setProperty('--event-title-size', `${size}px`);
      const lines = Math.max(1, Math.ceil(textWidth * (size / baseSize) / width));
      card.classList.toggle('is-title-tall', lines > 1);
    }
  }

  function measureDayCard(card, content) {
    const style = getComputedStyle(card);
    const padding = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
    const available = card.clientHeight - padding;
    const fields = [...content.querySelectorAll('.event-title, .event-time, .event-meta, .event-priority-line')];
    const details = fields.map(field => field.textContent.trim()).filter(Boolean);
    if (content.scrollHeight <= available) return {details, padding};

    const top = content.getBoundingClientRect().top;
    const range = document.createRange();
    const lines = fields.flatMap(field => {
      range.selectNodeContents(field);
      return Array.from(range.getClientRects(), rect => ({top: rect.top - top, bottom: rect.bottom - top}));
    });
    return {details, padding, height: completeLineHeight(available - 14, lines)};
  }

  function keepDayTitlesVisible(calendar) {
    const wrap = calendar.querySelector('.time-grid-wrap');
    if (!wrap || !wrap.addEventListener) return;
    let pending = false, measure = true;
    const measurements = new WeakMap();
    const update = () => {
      pending = false;
      if (!wrap.isConnected) return;
      if (measure) fitShortTitles(wrap);
      const viewport = wrap.getBoundingClientRect();
      // Read all geometry before applying styles to avoid layout thrashing.
      const offsets = [...wrap.querySelectorAll('.event-card')].map((card) => {
        const content = card.querySelector('.personal-event-content');
        if (!content || !card.getClientRects().length) return null;
        const cached = measurements.get(card);
        const metrics = measure || !cached ? measureDayCard(card, content) : cached;
        const rect = card.getBoundingClientRect();
        const limit = Math.max(0, card.clientHeight - content.scrollHeight - metrics.padding);
        return {card, content, metrics, changed: metrics !== cached,
          offset: Math.min(limit, Math.max(0, viewport.top - rect.top + 10))};
      });
      for (const item of offsets) {
        if (!item) continue;
        const {card, content, metrics, changed, offset} = item;
        if (changed) {
          // Short cards already show only the title; the "..." overlay would cover it.
          const truncated = metrics.height !== undefined && !isShortCard(card);
          measurements.set(card, metrics);
          card.classList.toggle('is-content-truncated', truncated);
          if (truncated) {
            card.setAttribute('title', metrics.details.join('\n'));
            content.style.setProperty('--event-visible-text-height', metrics.height + 'px');
          } else {
            card.removeAttribute('title');
            content.style.removeProperty('--event-visible-text-height');
          }
          if (metrics.details.length) card.setAttribute('aria-label', metrics.details.join(' · '));
        }
        content.style.setProperty('--content-offset', offset + 'px');
      }
      measure = false;
    };
    const schedule = () => {
      if (!pending) { pending = true; requestAnimationFrame(update); }
    };
    const scheduleMeasure = () => { measure = true; schedule(); };
    wrap.addEventListener('scroll', schedule, {passive: true});
    calendar.addEventListener('click', scheduleMeasure);
    if (typeof ResizeObserver !== 'undefined') new ResizeObserver(scheduleMeasure).observe(wrap);
    schedule();
  }
  function init() {
    const calendar = document.querySelector('.personal-calendar[data-calendar-completed]');
    if (!calendar || boundCalendars.has(calendar)) return;
    boundCalendars.add(calendar);
    if (calendar.dataset.boardCollapsed === undefined) calendar.dataset.boardCollapsed = 'true';
    const button = calendar.querySelector('[data-calendar-toggle]');
    calendar.querySelectorAll('.personal-period-month .personal-period-event').forEach((item) => {
      item.dataset.originalLane ||= item.style.gridRow;
    });
    const apply = (incomplete) => {
      calendar.classList.toggle('hide-completed', incomplete);
      repack(calendar);
      button.textContent = incomplete ? '切换全部日程' : '切换未完成日程';
      button.setAttribute('aria-pressed', String(incomplete));
    };
    apply(incompletePreference);
    const wrap = calendar.querySelector('.time-grid-wrap');
    if (wrap && typeof ResizeObserver !== 'undefined') {
      let width = wrap.clientWidth;
      const observer = new ResizeObserver(() => {
        if (!calendar.isConnected) { observer.disconnect(); return; }
        if (width === wrap.clientWidth) return;
        width = wrap.clientWidth;
        if (!wrap.querySelector('[data-priority-gesture]')) repack(calendar);
      });
      observer.observe(wrap);
      wrap.addEventListener('personal:priority-drag-ended', () => repack(calendar));
    }
    const board = calendar.querySelector('.calendar-board-columns');
    if (board && typeof ResizeObserver !== 'undefined') {
      let width = board.clientWidth;
      const observer = new ResizeObserver(() => {
        if (!calendar.isConnected) { observer.disconnect(); return; }
        if (width === board.clientWidth) return;
        width = board.clientWidth;
        repack(calendar);
      });
      observer.observe(board);
    }
    calendar.addEventListener?.('click', (event) => {
      const toggle = event.target.closest?.('[data-board-toggle]');
      if (!toggle) return;
      const collapsed = calendar.dataset.boardCollapsed !== 'false';
      calendar.dataset.boardCollapsed = String(!collapsed);
      repack(calendar);
    });
    keepDayTitlesVisible(calendar);
    button.addEventListener('click', () => {
      const incomplete = !calendar.classList.contains('hide-completed');
      apply(incomplete);
      incompletePreference = incomplete;
    });
  }
  if (typeof module !== 'undefined' && module.exports) { module.exports = {packDayCards, fitTitleSize}; return; }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
  document.addEventListener('personal:navigated', init);
})();
