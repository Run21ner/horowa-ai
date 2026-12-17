/* components/message-bubble.js — render a chat message bubble with hover actions */

const MessageBubble = (() => {

  function _renderMarkdown(text) {
    try {
      const html = marked.parse(text || '', { breaks: true });
      return DOMPurify.sanitize(html);
    } catch (e) {
      console.error('[markdown] render failed', e);
      return Utils.escapeHtml(text || '');
    }
  }

  /**
   * create({ role, text, onCopy, onEdit, onRegenerate, onSpeak, onDelete })
   * → HTMLElement (the .bubble-row), with a live .bubble-text node for
   *   streaming updates via updateText().
   */
  function create({ role, text, onCopy, onEdit, onRegenerate, onSpeak, onDelete }) {
    const row = document.createElement('div');
    row.className = `bubble-row ${role} fade-in`;
    row.rawMarkdown = text || '';

    if (role === 'system') {
      row.innerHTML = `<div class="bubble system">${Utils.escapeHtml(text)}</div>`;
      return row;
    }

    const wrap = document.createElement('div');
    wrap.className = 'bubble-wrap';
    if (role === 'user') wrap.style.flexDirection = 'row-reverse';

    if (role === 'assistant') {
      const icon = document.createElement('div');
      icon.className = 'bubble-icon';
      icon.textContent = '◈';
      wrap.appendChild(icon);
    }

    const col = document.createElement('div');
    col.style.display = 'flex';
    col.style.flexDirection = 'column';
    col.style.alignItems = role === 'user' ? 'flex-end' : 'flex-start';

    const toolPanel = role === 'assistant' ? document.createElement('div') : null;
    let toolPanelExpanded = false;
    if (toolPanel) {
      toolPanel.className = 'tool-panel';
      toolPanel.hidden = true;
      col.appendChild(toolPanel);
    }

    const bubble = document.createElement('div');
    bubble.className = `bubble ${role}`;
    if (role === 'assistant') {
      bubble.innerHTML = _renderMarkdown(text);
    } else {
      bubble.textContent = text || '';
    }
    col.appendChild(bubble);

    const actions = document.createElement('div');
    actions.className = 'bubble-actions';

    const mkBtn = (icon, title, fn) => {
      const b = document.createElement('button');
      b.textContent = icon;
      b.title = title;
      b.addEventListener('click', (e) => {
        e.stopPropagation();
        fn && fn(title === 'Copy' ? row.rawMarkdown : bubble.textContent);
      });
      actions.appendChild(b);
      return b;
    };

    mkBtn('⧉', 'Copy', (t) => {
      if (onCopy) onCopy(t);
      else navigator.clipboard?.writeText(t).catch(() => {});
    });
    if (role === 'user' && onEdit) mkBtn('✎', 'Edit', onEdit);
    if (role === 'assistant' && onRegenerate) mkBtn('↻', 'Regenerate', onRegenerate);
    if (role === 'assistant' && onSpeak) mkBtn('🔊', 'Speak', onSpeak);
    if (onDelete) mkBtn('🗑', 'Delete', () => { onDelete(row); row.remove(); });

    col.appendChild(actions);
    wrap.appendChild(col);
    row.appendChild(wrap);

    row.updateText = (t) => {
      row.rawMarkdown = t || '';
      if (role === 'assistant') bubble.innerHTML = _renderMarkdown(t);
      else bubble.textContent = t;
    };
    row.setToolCalls = (calls) => {
      if (!toolPanel) return;
      if (!calls?.length) {
        toolPanel.hidden = true;
        return;
      }

      toolPanel.hidden = false;
      toolPanel.replaceChildren();
      const toggle = document.createElement('button');
      toggle.className = 'tool-panel-toggle';
      toggle.type = 'button';
      toggle.setAttribute('aria-expanded', String(toolPanelExpanded));
      const chevron = document.createElement('span');
      chevron.className = 'chevron';
      chevron.textContent = toolPanelExpanded ? '▾' : '▸';
      toggle.append(chevron, document.createTextNode(
        calls.some(call => call.result === null)
          ? 'Running tools…'
          : `Used ${calls.length} tool${calls.length === 1 ? '' : 's'}`
      ));

      const body = document.createElement('div');
      body.className = 'tool-panel-body';
      body.setAttribute('aria-hidden', String(!toolPanelExpanded));
      const bodyInner = document.createElement('div');
      bodyInner.className = 'tool-panel-inner';
      const appendCall = (call, parent) => {
        const entry = document.createElement('div');
        entry.className = parent ? 'tool-entry subagent-tool-entry' : 'tool-entry';
        const name = document.createElement('div');
        name.className = 'tool-entry-name';
        name.textContent = call.subagent_name
          ? `↳ ${call.subagent_name}: ${call.name}`
          : `→ ${call.name}`;
        const args = document.createElement('div');
        args.className = 'tool-entry-args';
        try { args.textContent = JSON.stringify(call.args ?? {}) ?? '{}'; }
        catch { args.textContent = '[arguments unavailable]'; }
        const result = document.createElement('div');
        result.className = 'tool-entry-result';
        result.textContent = call.result === null ? '…' : String(call.result);
        entry.append(name, args, result);
        bodyInner.appendChild(entry);
        (call.children || []).forEach(child => appendCall(child, true));
      };
      calls.forEach(call => appendCall(call, false));
      body.appendChild(bodyInner);

      toggle.addEventListener('click', () => {
        toolPanelExpanded = !toolPanelExpanded;
        toolPanel.classList.toggle('expanded', toolPanelExpanded);
        body.setAttribute('aria-hidden', String(!toolPanelExpanded));
        chevron.textContent = toolPanelExpanded ? '▾' : '▸';
        toggle.setAttribute('aria-expanded', String(toolPanelExpanded));
      });
      toolPanel.append(toggle, body);
      toolPanel.classList.toggle('expanded', toolPanelExpanded);
    };
    row.appendCaret = () => {
      if (!bubble.querySelector('.typing-caret')) {
        const caret = document.createElement('span');
        caret.className = 'typing-caret';
        caret.textContent = '▍';
        bubble.appendChild(caret);
      }
    };
    row.removeCaret = () => {
      bubble.querySelector('.typing-caret')?.remove();
    };

    return row;
  }

  return { create };
})();
