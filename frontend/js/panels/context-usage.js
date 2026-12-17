/* panels/context-usage.js — context window usage and breakdown */

const ContextUsage = (() => {
  const CIRCUMFERENCE = 37.7;
  const COLORS = {
    system_prompt: 'var(--accent)',
    memory: 'var(--secondary)',
    skill: 'var(--purple)',
    tools: 'var(--green)',
    attachments_project: 'var(--orange)',
    history: 'var(--accent)',
    free: 'var(--text-low)',
  };
  let button, percentLabel, popover, content;
  let refreshTimer = null;
  let requestId = 0;
  let animationId = 0;
  let currentData = null;
  let currentTier = null;

  function init() {
    button = document.getElementById('ctx-pill');
    percentLabel = button.querySelector('.ctx-percent');
    popover = document.getElementById('ctx-popover');
    content = popover.querySelector('.ctx-popover-content');

    button.addEventListener('click', (event) => {
      event.stopPropagation();
      _toggle();
    });
    document.addEventListener('click', (event) => {
      if (!button.parentElement.contains(event.target)) _close();
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') _close();
    });
    window.addEventListener('context-options-changed', refresh);
    WS.on('context_usage', _accept);
    WS.on('stream_end', refresh);
  }

  function refresh() {
    clearTimeout(refreshTimer);
    refreshTimer = setTimeout(_fetch, 200);
  }

  async function _fetch() {
    const chatId = State.get('currentChatId') || '';
    const request = ++requestId;
    try {
      const data = await Api.context.get(chatId);
      if (request !== requestId || (State.get('currentChatId') || '') !== chatId) return;
      _accept(data);
    } catch {
      if (request === requestId) _showUnavailable();
    }
  }

  function _accept(data) {
    if (!data) return;
    const activeChat = State.get('currentChatId') || '';
    if (data.chat_id && data.chat_id !== activeChat) return;
    currentData = data;
    _updatePill(data);
    if (popover.classList.contains('open')) _renderPopover(data, true);
  }

  function _showUnavailable() {
    currentData = null;
    percentLabel.textContent = '--%';
    button.title = 'Context usage unavailable';
    button.setAttribute('aria-label', button.title);
    button.querySelector('.ctx-ring-value').style.strokeDashoffset = CIRCUMFERENCE;
    button.classList.remove('usage-low', 'usage-mid', 'usage-high');
    if (popover.classList.contains('open')) {
      content.innerHTML = '<p class="ctx-unavailable">Context usage is unavailable.</p>';
    }
  }

  function _updatePill(data) {
    const limit = Math.max(1, Number(data.limit) || 1);
    const used = Math.max(0, Number(data.used) || 0);
    const ratio = used / limit * 100;
    const percentage = Math.min(100, Math.round(ratio));
    const tier = ratio > 85 ? 2 : ratio >= 60 ? 1 : 0;
    button.classList.remove('usage-low', 'usage-mid', 'usage-high');
    button.classList.add(['usage-low', 'usage-mid', 'usage-high'][tier]);
    if (currentTier !== null && tier !== currentTier) {
      button.classList.remove('threshold-pulse');
      void button.offsetWidth;
      button.classList.add('threshold-pulse');
    }
    currentTier = tier;
    const prefix = data.exact ? '' : '~';
    percentLabel.textContent = `${prefix}${percentage}%`;
    button.title = `Context: ${prefix}${used.toLocaleString()} / ${limit.toLocaleString()} tokens`;
    button.setAttribute('aria-label', button.title);
    const offset = CIRCUMFERENCE * (1 - percentage / 100);
    button.querySelector('.ctx-ring-value').style.strokeDashoffset = offset;
  }

  function _toggle() {
    if (popover.classList.contains('open')) {
      _close();
      return;
    }
    popover.classList.add('open');
    button.setAttribute('aria-expanded', 'true');
    if (currentData) _renderPopover(currentData, true);
    else content.innerHTML = '<p class="ctx-unavailable">Loading context usage…</p>';
    refresh();
  }

  function _close() {
    popover.classList.remove('open');
    button.setAttribute('aria-expanded', 'false');
  }

  function _renderPopover(data, animate) {
    const limit = Math.max(1, Number(data.limit) || 1);
    const used = Math.max(0, Number(data.used) || 0);
    const displayTotal = Math.max(limit, used);
    const prefix = data.exact ? '' : '~';
    const segments = Array.isArray(data.segments) ? data.segments : [];
    const percentage = used / limit * 100;
    const header = document.createElement('div');
    header.className = 'ctx-header';

    const model = document.createElement('div');
    model.className = 'ctx-model';
    model.textContent = data.model || 'No model selected';
    const mode = document.createElement('span');
    mode.className = 'ctx-mode';
    mode.textContent = data.mode || '';
    header.append(model, mode);

    const total = document.createElement('div');
    total.className = 'ctx-total';
    total.innerHTML = '<strong class="ctx-count-used"></strong><span> / </span><span class="ctx-count-limit"></span><small>tokens</small>';
    const bar = document.createElement('div');
    bar.className = 'ctx-segment-bar';
    bar.setAttribute('aria-label', 'Context usage by category');

    segments.forEach((segment) => {
      const part = document.createElement('span');
      part.className = 'ctx-segment';
      part.dataset.key = segment.key;
      part.style.backgroundColor = COLORS[segment.key] || 'var(--text-low)';
      const tokens = Math.max(0, Number(segment.tokens) || 0);
      const width = Math.min(100, tokens / displayTotal * 100);
      part.style.setProperty('--segment-width', animate ? '0%' : `${width}%`);
      part.dataset.width = `${width}%`;
      bar.appendChild(part);
    });

    const legend = document.createElement('div');
    legend.className = 'ctx-legend';
    segments.forEach((segment, index) => {
      const tokens = Math.max(0, Number(segment.tokens) || 0);
      const row = document.createElement('div');
      row.className = 'ctx-legend-row';
      row.dataset.key = segment.key;
      row.style.setProperty('--row-delay', `${index * 30}ms`);
      const dot = document.createElement('span');
      dot.className = 'ctx-legend-dot';
      dot.style.backgroundColor = COLORS[segment.key] || 'var(--text-low)';
      const label = document.createElement('span');
      label.className = 'ctx-legend-label';
      label.textContent = segment.label || segment.key;
      const count = document.createElement('span');
      count.className = 'ctx-legend-count';
      count.textContent = `${prefix}${tokens.toLocaleString()}`;
      const share = document.createElement('span');
      share.className = 'ctx-legend-share';
      share.textContent = `${prefix}${Math.round(tokens / limit * 100)}%`;
      row.append(dot, label, count, share);
      row.addEventListener('mouseenter', () => {
        bar.querySelectorAll('.ctx-segment').forEach(part => {
          part.classList.toggle('highlight', part.dataset.key === segment.key);
        });
      });
      row.addEventListener('mouseleave', () => {
        bar.querySelectorAll('.ctx-segment').forEach(part => part.classList.remove('highlight'));
      });
      legend.appendChild(row);
    });

    const footer = document.createElement('div');
    footer.className = 'ctx-footer';
    const clearButton = document.createElement('button');
    clearButton.className = 'ghost-btn ctx-clear';
    clearButton.type = 'button';
    clearButton.textContent = 'Clear memory';
    clearButton.addEventListener('click', async () => {
      clearButton.disabled = true;
      try {
        await Api.chat.clearMemory();
        refresh();
      } catch {
        // Api reports explicit action failures; keep the popover available.
      } finally {
        clearButton.disabled = false;
      }
    });
    footer.appendChild(clearButton);
    if (percentage > 85) {
      const hint = document.createElement('span');
      hint.className = 'ctx-hint';
      hint.textContent = 'Context almost full, start a new chat.';
      footer.appendChild(hint);
    }

    content.replaceChildren(header, total, bar, legend, footer);
    const shouldAnimate = animate && _animationsEnabled();
    _animateCounts(
      total.querySelector('.ctx-count-used'),
      total.querySelector('.ctx-count-limit'),
      shouldAnimate ? 0 : used,
      shouldAnimate ? 0 : limit,
      used,
      limit,
      prefix,
    );
    if (shouldAnimate) {
      requestAnimationFrame(() => {
        bar.querySelectorAll('.ctx-segment').forEach(part => {
          part.style.setProperty('--segment-width', part.dataset.width);
        });
      });
    }
  }

  function _animateCounts(usedNode, limitNode, fromUsed, fromLimit, used, limit, prefix) {
    cancelAnimationFrame(animationId);
    if (!_animationsEnabled()) {
      usedNode.textContent = `${prefix}${used.toLocaleString()}`;
      limitNode.textContent = `${prefix}${limit.toLocaleString()}`;
      return;
    }
    const start = performance.now();
    const duration = 600;
    const tick = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      usedNode.textContent = `${prefix}${Math.round(fromUsed + (used - fromUsed) * eased).toLocaleString()}`;
      limitNode.textContent = `${prefix}${Math.round(fromLimit + (limit - fromLimit) * eased).toLocaleString()}`;
      if (progress < 1) animationId = requestAnimationFrame(tick);
    };
    animationId = requestAnimationFrame(tick);
  }

  function _animationsEnabled() {
    return !document.body.classList.contains('no-anim')
      && !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  return { init, refresh };
})();
