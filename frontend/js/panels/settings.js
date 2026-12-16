/* panels/settings.js — API keys, provider/model, timeouts, animations, skills */

const SettingsPanel = (() => {
  let els = {};
  let cfg = {};

  function init() {
    els = { host: document.getElementById('settings-cards') };
    load();
  }

  async function load() {
    try { cfg = await Api.settings.get(); } catch { cfg = {}; }
    State.set('settings', cfg);
    render();
  }

  function _card(title, subtitle) {
    const card = document.createElement('div');
    card.className = 'settings-card card';
    card.innerHTML = `
      <div style="font-size:13px;font-weight:700;color:var(--accent);margin-bottom:2px;">${Utils.escapeHtml(title)}</div>
      ${subtitle ? `<div style="font-size:10px;color:var(--text-low);margin-bottom:8px;">${Utils.escapeHtml(subtitle)}</div>` : ''}
      <div class="settings-card-body" style="margin-top:8px;"></div>
    `;
    els.host.appendChild(card);
    return card.querySelector('.settings-card-body');
  }

  function render() {
    els.host.innerHTML = '';
    const ctx = {
      card: _card,
      getCfg: () => cfg,
      setCfg: (c) => { cfg = c; },
      rerender: render,
    };
    SettingsProvider.render(ctx);
    SettingsTimeouts.render(ctx);
    SettingsSearch.render(ctx);
    SettingsSTT.render(ctx);
    SettingsVosk.render(ctx);
    SettingsOllama.render(ctx);
    SettingsAnimations.render(ctx);
  }

  return { init, load };
})();
