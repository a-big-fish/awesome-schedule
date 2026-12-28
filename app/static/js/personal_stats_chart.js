(() => {
  // Hover interaction for the server-rendered stats chart on the profile page.
  // The SVG paths stay server-rendered; this script only samples them to find
  // the nearest curve and the nearest data point under the pointer.
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const HOVER_DISTANCE = 24;
  const SAMPLE_STEP = 4;
  const TOOLTIP_OFFSET = 14;
  const PLOT_MARGIN = 12;

  function nearestCurve(curves, x, y, maxDistance = HOVER_DISTANCE) {
    let best = null;
    for (const curve of curves || []) {
      for (const sample of curve.samples || []) {
        const distance = Math.hypot(sample.x - x, sample.y - y);
        if (distance > maxDistance) continue;
        if (!best || distance < best.distance) {
          best = {key: curve.key, distance, x: sample.x, y: sample.y};
        }
      }
    }
    return best;
  }

  function nearestPointIndex(points, x) {
    if (!Array.isArray(points) || !points.length) return -1;
    let best = 0;
    let bestDistance = Infinity;
    for (let index = 0; index < points.length; index += 1) {
      const distance = Math.abs(points[index].x - x);
      if (distance < bestDistance) {
        bestDistance = distance;
        best = index;
      }
    }
    return best;
  }

  function tooltipModel(series, index, activeKey) {
    if (!Array.isArray(series) || !series.length) return null;
    const rows = [];
    let date = '';
    for (const item of series) {
      const point = item.points?.[index];
      if (!point) continue;
      if (!date && point.date) date = point.date;
      rows.push({key: item.key, label: item.label, value: point.value, active: item.key === activeKey});
    }
    if (!rows.length) return null;
    return {date, rows};
  }

  function clampTooltipPosition({x, y, width, height, chartWidth, chartHeight, offset = TOOLTIP_OFFSET}) {
    let left = x + offset;
    if (left + width > chartWidth) left = x - offset - width;
    left = Math.max(0, Math.min(left, Math.max(0, chartWidth - width)));
    let top = y + offset;
    if (top + height > chartHeight) top = y - offset - height;
    top = Math.max(0, Math.min(top, Math.max(0, chartHeight - height)));
    return {left, top};
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = {
      nearestCurve, nearestPointIndex, tooltipModel, clampTooltipPosition, seriesSamples, HOVER_DISTANCE,
    };
    return;
  }

  const controllers = new Set();
  const initialized = new WeakSet();

  function readChartData(figure) {
    const node = figure.querySelector('[data-stats-chart-data]');
    if (!node) return null;
    try {
      const data = JSON.parse(node.textContent || '');
      return data && Array.isArray(data.series) ? data : null;
    } catch {
      return null;
    }
  }

  function toneKey(element) {
    const match = /(?:^|\s)stats-tone-(\w+)/.exec(element.getAttribute('class') || '');
    return match ? match[1] : '';
  }

  function samplePath(path) {
    let length = 0;
    try { length = path.getTotalLength(); } catch { return []; }
    if (!Number.isFinite(length) || length <= 0) return [];
    const count = Math.max(2, Math.ceil(length / SAMPLE_STEP));
    const samples = [];
    for (let index = 0; index <= count; index += 1) {
      try {
        const point = path.getPointAtLength(length * index / count);
        samples.push({x: point.x, y: point.y});
      } catch { /* Skip a sample the browser cannot resolve. */ }
    }
    return samples;
  }

  function seriesSamples(path, series) {
    const samples = samplePath(path);
    if (samples.length) return samples;
    // A single-point path has zero length; fall back to the data point itself.
    return (series?.points || []).map((point) => ({x: point.x, y: point.y}));
  }

  function svgPoint(svg, event) {
    const ctm = svg.getScreenCTM?.();
    if (ctm && typeof DOMPoint === 'function') {
      const mapped = new DOMPoint(event.clientX, event.clientY).matrixTransform(ctm.inverse());
      return {x: mapped.x, y: mapped.y};
    }
    const rect = svg.getBoundingClientRect();
    const viewBox = svg.viewBox?.baseVal;
    if (!viewBox || !rect.width || !rect.height) return null;
    return {
      x: viewBox.x + (event.clientX - rect.left) / rect.width * viewBox.width,
      y: viewBox.y + (event.clientY - rect.top) / rect.height * viewBox.height,
    };
  }

  function renderTooltip(tooltip, model) {
    tooltip.textContent = '';
    const date = document.createElement('div');
    date.className = 'stats-tooltip-date';
    date.textContent = model.date;
    tooltip.append(date);
    for (const row of model.rows) {
      const line = document.createElement('div');
      line.className = `stats-tooltip-row stats-tone-${row.key}${row.active ? ' is-active' : ''}`;
      const swatch = document.createElement('span');
      swatch.className = 'stats-swatch';
      swatch.setAttribute('aria-hidden', 'true');
      const label = document.createElement('span');
      label.className = 'stats-tooltip-label';
      label.textContent = row.label;
      const value = document.createElement('strong');
      value.className = 'stats-tooltip-value';
      value.textContent = String(row.value);
      line.append(swatch, label, value);
      tooltip.append(line);
    }
  }

  function setup(figure, svg, data) {
    const section = figure.closest('.account-profile-stats');
    const tooltip = figure.querySelector('[data-stats-tooltip]');
    if (!tooltip) return;
    const paths = [...svg.querySelectorAll('.stats-line')];
    const points = [...svg.querySelectorAll('.stats-point')];
    const totals = section ? [...section.querySelectorAll('.stats-total')] : [];
    const legendItems = [...figure.querySelectorAll('.stats-legend-item')];
    const seriesByKey = new Map(data.series.map((item) => [item.key, item]));
    const curves = paths.map((path) => {
      const key = path.dataset.series || toneKey(path);
      return {key, path, samples: seriesSamples(path, seriesByKey.get(key))};
    }).filter((curve) => curve.key && curve.samples.length);
    if (!curves.length) return;

    const plotTop = Number.isFinite(data.plot_top) ? data.plot_top : 16;
    const plotBottom = Number.isFinite(data.plot_bottom) ? data.plot_bottom : 226;
    const plotLeft = Number.isFinite(data.plot_left) ? data.plot_left : 44;
    const plotRight = Number.isFinite(data.plot_right) ? data.plot_right : 704;

    const layer = document.createElementNS(SVG_NS, 'g');
    layer.setAttribute('class', 'stats-hover-layer');
    layer.setAttribute('aria-hidden', 'true');
    const guide = document.createElementNS(SVG_NS, 'line');
    guide.setAttribute('class', 'stats-guide');
    const marker = document.createElementNS(SVG_NS, 'circle');
    marker.setAttribute('class', 'stats-marker');
    marker.setAttribute('r', '5');
    layer.append(guide, marker);
    svg.append(layer);

    let activeKey = '';
    let activeIndex = -1;
    let renderedKey = '';
    let renderedIndex = -1;

    function clear() {
      if (!activeKey && activeIndex < 0 && !svg.classList.contains('is-hovering')) return;
      activeKey = '';
      activeIndex = -1;
      renderedKey = '';
      renderedIndex = -1;
      svg.classList.remove('is-hovering');
      section?.classList.remove('is-hovering');
      for (const path of paths) path.classList.remove('is-active');
      for (const point of points) point.classList.remove('is-active');
      for (const item of totals) item.classList.remove('is-active');
      for (const item of legendItems) item.classList.remove('is-active');
      layer.classList.remove('is-visible');
      tooltip.hidden = true;
      tooltip.textContent = '';
    }

    function positionTooltip(event) {
      if (tooltip.hidden) return;
      const figureRect = figure.getBoundingClientRect();
      const svgRect = svg.getBoundingClientRect();
      const bounds = {
        left: svgRect.left - figureRect.left,
        top: svgRect.top - figureRect.top,
        width: svgRect.width,
        height: svgRect.height,
      };
      const position = clampTooltipPosition({
        x: event.clientX - figureRect.left - bounds.left,
        y: event.clientY - figureRect.top - bounds.top,
        width: tooltip.offsetWidth,
        height: tooltip.offsetHeight,
        chartWidth: bounds.width,
        chartHeight: bounds.height,
      });
      tooltip.style.left = `${bounds.left + position.left}px`;
      tooltip.style.top = `${bounds.top + position.top}px`;
    }

    function apply(key, index, event) {
      const series = seriesByKey.get(key);
      const point = series?.points?.[index];
      if (!point) { clear(); return; }
      if (key !== activeKey || index !== activeIndex) {
        activeKey = key;
        activeIndex = index;
        svg.classList.add('is-hovering');
        section?.classList.add('is-hovering');
        for (const path of paths) path.classList.toggle('is-active', path.dataset.series === key || toneKey(path) === key);
        for (const item of points) item.classList.toggle('is-active', item.dataset.series === key || toneKey(item) === key);
        for (const item of totals) item.classList.toggle('is-active', toneKey(item) === key);
        for (const item of legendItems) item.classList.toggle('is-active', toneKey(item) === key);
        guide.setAttribute('x1', point.x);
        guide.setAttribute('x2', point.x);
        guide.setAttribute('y1', plotTop);
        guide.setAttribute('y2', plotBottom);
        marker.setAttribute('cx', point.x);
        marker.setAttribute('cy', point.y);
        marker.setAttribute('class', `stats-marker stats-tone-${key}`);
        layer.classList.add('is-visible');
      }
      if (key !== renderedKey || index !== renderedIndex) {
        const model = tooltipModel(data.series, index, key);
        if (!model) { clear(); return; }
        renderTooltip(tooltip, model);
        tooltip.hidden = false;
        renderedKey = key;
        renderedIndex = index;
      }
      positionTooltip(event);
    }

    function onMove(event) {
      const point = svgPoint(svg, event);
      if (!point) { clear(); return; }
      if (point.x < plotLeft - PLOT_MARGIN || point.x > plotRight + PLOT_MARGIN ||
          point.y < plotTop - PLOT_MARGIN || point.y > plotBottom + PLOT_MARGIN) {
        clear();
        return;
      }
      const hit = nearestCurve(curves, point.x, point.y, HOVER_DISTANCE);
      if (!hit) { clear(); return; }
      const series = seriesByKey.get(hit.key);
      const index = nearestPointIndex(series?.points || [], point.x);
      if (index < 0) { clear(); return; }
      apply(hit.key, index, event);
    }

    svg.addEventListener('pointermove', onMove);
    svg.addEventListener('pointerdown', onMove);
    svg.addEventListener('pointerleave', clear);
    svg.addEventListener('pointercancel', clear);
    svg.addEventListener('pointerup', (event) => { if (event.pointerType !== 'mouse') clear(); });

    controllers.add({svg, clear});
  }

  function init() {
    for (const figure of document.querySelectorAll('.stats-chart')) {
      const svg = figure.querySelector('.stats-chart-svg');
      if (!svg || initialized.has(svg)) continue;
      const data = readChartData(figure);
      if (!data) continue;
      initialized.add(svg);
      setup(figure, svg, data);
    }
  }

  window.addEventListener('resize', () => {
    for (const controller of controllers) {
      if (!controller.svg.isConnected) { controllers.delete(controller); continue; }
      controller.clear();
    }
  });

  document.addEventListener('personal:navigated', () => {
    for (const controller of controllers) if (!controller.svg.isConnected) controllers.delete(controller);
    init();
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
