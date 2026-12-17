/* components/modal.js — reusable confirm/prompt dialog overlay */

const Modal = (() => {

  function _overlay() {
    const el = document.createElement('div');
    el.className = 'modal-overlay-anim';
    el.style.cssText = `
      position: fixed; inset: 0; background: rgba(0,0,0,0.5);
      display: flex; align-items: center; justify-content: center; z-index: 2000;
    `;
    return el;
  }

  function _box() {
    const el = document.createElement('div');
    el.className = 'modal-box-anim';
    el.style.cssText = `
      background: var(--surface); border: 1px solid var(--border);
      border-radius: var(--r-lg); padding: 20px; width: 340px;
      box-shadow: 0 12px 40px rgba(0,0,0,0.5);
    `;
    return el;
  }

  function confirm(title, message) {
    return new Promise((resolve) => {
      const overlay = _overlay();
      const box = _box();
      box.innerHTML = `
        <div style="font-size:14px;font-weight:700;color:var(--text-hi);margin-bottom:8px;">${Utils.escapeHtml(title)}</div>
        ${message ? `<div style="font-size:12px;color:var(--text-med);margin-bottom:16px;white-space:pre-wrap;overflow-wrap:anywhere;max-height:50vh;overflow-y:auto;">${Utils.escapeHtml(message)}</div>` : ''}
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button class="ghost-btn" data-act="cancel">Cancel</button>
          <button class="danger-btn" data-act="ok">Confirm</button>
        </div>
      `;
      overlay.appendChild(box);
      document.body.appendChild(overlay);

      const close = (result) => { overlay.remove(); resolve(result); };
      box.querySelector('[data-act="ok"]').addEventListener('click', () => close(true));
      box.querySelector('[data-act="cancel"]').addEventListener('click', () => close(false));
      overlay.addEventListener('click', (e) => { if (e.target === overlay) close(false); });
    });
  }

  function prompt(title, label, initialValue = '') {
    return new Promise((resolve) => {
      const overlay = _overlay();
      const box = _box();
      box.innerHTML = `
        <div style="font-size:14px;font-weight:700;color:var(--text-hi);margin-bottom:8px;">${Utils.escapeHtml(title)}</div>
        ${label ? `<div style="font-size:11px;color:var(--text-low);margin-bottom:6px;">${Utils.escapeHtml(label)}</div>` : ''}
        <input type="text" style="width:100%;margin-bottom:16px;" value="${Utils.escapeHtml(initialValue)}">
        <div style="display:flex;gap:8px;justify-content:flex-end;">
          <button class="ghost-btn" data-act="cancel">Cancel</button>
          <button class="primary-btn" data-act="ok">OK</button>
        </div>
      `;
      overlay.appendChild(box);
      document.body.appendChild(overlay);

      const input = box.querySelector('input');
      input.focus();
      input.select();

      const close = (result) => { overlay.remove(); resolve(result); };
      box.querySelector('[data-act="ok"]').addEventListener('click', () => close(input.value.trim() || null));
      box.querySelector('[data-act="cancel"]').addEventListener('click', () => close(null));
      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') close(input.value.trim() || null);
        if (e.key === 'Escape') close(null);
      });
      overlay.addEventListener('click', (e) => { if (e.target === overlay) close(null); });
    });
  }

  function ollamaUpdate(payload, actions = {}) {
    const overlay = _overlay();
    const box = _box();
    const latest = Utils.escapeHtml(payload.latest || 'unknown');
    const installed = Utils.escapeHtml(payload.installed || 'unknown');
    const noteSource = payload.notes || 'No release notes were provided.';
    const notesHtml = typeof marked !== 'undefined' && typeof DOMPurify !== 'undefined'
      ? DOMPurify.sanitize(marked.parse(noteSource, { breaks: true }))
      : `<pre>${Utils.escapeHtml(noteSource)}</pre>`;
    const externallyManaged = Boolean(payload.managed_externally);
    const actionLabel = externallyManaged
      ? 'Managed externally'
      : payload.install_available ? 'Install Ollama' : 'Update now';

    box.style.cssText += 'width:min(600px,calc(100vw - 32px));max-height:84vh;display:flex;flex-direction:column;';
    box.innerHTML = `
      <div style="font-size:15px;font-weight:700;color:var(--text-hi);margin-bottom:6px;">
        Ollama ${latest} available
      </div>
      <div style="font-size:11px;color:var(--text-med);margin-bottom:12px;">      ${payload.install_available ? 'Ollama is not installed yet.' : `You have ${installed}.`}</div>
      <div style="font-size:10px;font-weight:700;color:var(--text-low);margin-bottom:5px;">RELEASE NOTES</div>
      <div data-notes style="overflow-y:auto;min-height:80px;max-height:42vh;padding:10px;background:var(--surface-2);border:1px solid var(--border);border-radius:var(--r-sm);font-size:11px;color:var(--text-med);"></div>
      <ol data-steps style="display:grid;grid-template-columns:repeat(4,1fr);gap:6px;list-style:none;padding:0;margin:12px 0 4px;font-size:9px;color:var(--text-low);">
        <li data-step="downloading">1. Download</li>
        <li data-step="installing">2. Install</li>
        <li data-step="restarting">3. Restart</li>
        <li data-step="done">4. Verify</li>
      </ol>
      <div data-status role="status" style="min-height:16px;margin:2px 0 12px;font-size:10px;color:var(--text-med);"></div>
      <div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;">
        <button class="ghost-btn" data-act="snooze">Remind me later</button>
        <button class="ghost-btn" data-act="skip">Skip this version</button>
        <button class="primary-btn" data-act="update" ${externallyManaged ? 'disabled' : ''}>${actionLabel}</button>
      </div>
    `;
    box.querySelector('[data-notes]').innerHTML = notesHtml;
    overlay.appendChild(box);
    document.body.appendChild(overlay);

    const status = box.querySelector('[data-status]');
    const updateButton = box.querySelector('[data-act="update"]');
    let completed = false;
    let started = false;
    const close = () => overlay.remove();
    const setState = (step, message = '') => {
      status.textContent = message;
      status.style.color = step === 'error' ? 'var(--red)' : step === 'done' ? 'var(--green)' : 'var(--text-med)';
      const stepOrder = ['downloading', 'installing', 'restarting', 'done'];
      const activeIndex = stepOrder.indexOf(step);
      box.querySelectorAll('[data-step]').forEach((item, index) => {
        item.style.color = index <= activeIndex ? 'var(--accent)' : 'var(--text-low)';
        item.style.fontWeight = index === activeIndex ? '700' : '400';
      });
      if (step === 'error') {
        started = false;
        updateButton.disabled = externallyManaged;
      }
      if (step === 'done') {
        completed = true;
        updateButton.disabled = true;
        box.querySelector('[data-act="snooze"]').textContent = 'Close';
        box.querySelector('[data-act="skip"]').style.display = 'none';
      }
    };
    const runAction = async (action, shouldClose) => {
      try {
        await action?.();
        if (shouldClose) close();
      } catch (error) {
        setState('error', error.message || 'The request failed.');
      }
    };

    const start = async () => {
      if (started || externallyManaged) return;
      started = true;
      updateButton.disabled = true;
      setState('downloading', 'Starting the update…');
      try {
        await actions.onUpdate?.({ setState, close });
      } catch (error) {
        started = false;
        setState('error', error.message || 'The update could not be started.');
      }
    };

    updateButton.addEventListener('click', start);
    box.querySelector('[data-act="snooze"]').addEventListener('click', () =>
      completed ? close() : runAction(actions.onSnooze, true));
    box.querySelector('[data-act="skip"]').addEventListener('click', () =>
      runAction(actions.onSkip, true));

    return { setState, close, start };
  }

  return { confirm, prompt, ollamaUpdate };
})();