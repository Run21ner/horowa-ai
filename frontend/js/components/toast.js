/* components/toast.js — bottom-right stacking toast notifications */

const Toast = (() => {

  const KIND = {
    success: { color: 'var(--green)',  icon: '✓' },
    error:   { color: 'var(--red)',    icon: '✕' },
    info:    { color: 'var(--accent)', icon: 'ⓘ' },
    warning: { color: 'var(--orange)', icon: '⚠' },
    voice:   { color: 'var(--accent)', icon: '🎙' },
  };

  let host = null;
  const _banners = {};   // key -> element (persistent, e.g. "disconnected")

  function _ensureHost() {
    if (!host) host = document.getElementById('toast-host');
    return host;
  }

  function show(kind, title, message = null, lifetime = 4000) {
    const h = _ensureHost();
    if (!h) return null;
    const info = KIND[kind] || KIND.info;

    const el = document.createElement('div');
    el.className = 'toast';
    el.style.cssText = `
      width: 300px; background: var(--surface-2); border: 1px solid var(--border-2);
      border-radius: 12px; padding: 10px 12px; display: flex; gap: 8px;
      align-items: flex-start; margin-top: 8px; box-shadow: 0 4px 16px rgba(0,0,0,0.4);
    `;
    el.innerHTML = `
      <span style="font-size:14px;font-weight:700;color:${info.color};width:22px;">${info.icon}</span>
      <div style="flex:1;min-width:0;">
        <div style="font-size:11px;font-weight:700;color:var(--text-hi);">${Utils.escapeHtml(title)}</div>
        ${message ? `<div style="font-size:10px;color:var(--text-med);margin-top:2px;">${Utils.escapeHtml(message)}</div>` : ''}
      </div>
      <button style="font-size:9px;color:var(--text-low);width:18px;height:18px;flex-shrink:0;">✕</button>
    `;

    let dismissed = false;
    const dismiss = () => {
      if (dismissed) return;
      dismissed = true;
      el.classList.add('dismissing');
      const speed = Number.parseFloat(getComputedStyle(document.body).getPropertyValue('--anim-speed')) || 1;
      const animationsOn = !document.body.classList.contains('no-anim')
        && !document.body.classList.contains('no-anim-modals');
      setTimeout(() => el.remove(), animationsOn ? 180 * speed + 30 : 0);
    };
    el.querySelector('button').addEventListener('click', dismiss);

    h.appendChild(el);
    if (lifetime > 0) setTimeout(dismiss, lifetime);
    return el;
  }

  // ── Persistent banners (e.g. WS disconnected) ─────────────

  function showBanner(key, message) {
    if (_banners[key]) return;
    const el = show('warning', message, null, 0);
    if (el) _banners[key] = el;
  }

  function hideBanner(key) {
    const el = _banners[key];
    if (el) {
      el.remove();
      delete _banners[key];
    }
  }

  return { show, showBanner, hideBanner };
})();
