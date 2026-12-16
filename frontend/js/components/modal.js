/* components/modal.js — reusable confirm/prompt dialog overlay */

const Modal = (() => {

  function _overlay() {
    const el = document.createElement('div');
    el.style.cssText = `
      position: fixed; inset: 0; background: rgba(0,0,0,0.5);
      display: flex; align-items: center; justify-content: center; z-index: 2000;
    `;
    return el;
  }

  function _box() {
    const el = document.createElement('div');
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
        ${message ? `<div style="font-size:12px;color:var(--text-med);margin-bottom:16px;">${Utils.escapeHtml(message)}</div>` : ''}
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

  return { confirm, prompt };
})();