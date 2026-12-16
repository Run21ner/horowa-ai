/* panels/model-picker.js — select local and cloud models */

const ModelPicker = (() => {
  let btn, panel, localList, cloudList;

  async function init() {
    btn = document.getElementById('model-picker-btn');
    panel = document.getElementById('model-picker-panel');
    localList = document.getElementById('mp-local');
    cloudList = document.getElementById('mp-cloud');

    btn.addEventListener('click', (e) => { e.stopPropagation(); toggle(); });
    document.addEventListener('click', (e) => {
      if (!panel.contains(e.target) && e.target !== btn) _close();
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') _close();
    });
    panel.querySelectorAll('.mp-tab').forEach(tab => {
      tab.addEventListener('click', () => switchTab(tab.dataset.tab));
    });

    await _initLabel();
  }

  async function _initLabel() {
    let cfg, health;
    try {
      cfg = await Api.settings.get();
      health = await Api.health();
    } catch { return; }

    const mode = health.mode || 'OFFLINE';
    State.set('mode', mode);

    if (mode === 'ONLINE' && cfg.online_model) {
      _refreshBtn(cfg.online_model, mode);
    } else if (mode === 'OFFLINE') {
      try {
        const data = await Api.models.list();
        if (data.active_model) _refreshBtn(data.active_model, mode);
      } catch {}
    }
  }

  function toggle() {
    const open = panel.classList.toggle('open');
    btn.setAttribute('aria-expanded', String(open));
    if (open) {
      switchTab(State.get('mode') === 'ONLINE' ? 'cloud' : 'local');
      loadLocal();
      loadCloud();
    }
  }

  function _close() {
    panel.classList.remove('open');
    btn.setAttribute('aria-expanded', 'false');
  }

  function switchTab(tab) {
    panel.querySelectorAll('.mp-tab').forEach(t => {
      t.classList.toggle('active', t.dataset.tab === tab);
    });
    localList.style.display = tab === 'local' ? '' : 'none';
    cloudList.style.display = tab === 'cloud' ? '' : 'none';
  }

  async function loadLocal() {
    let data;
    try { data = await Api.models.list(); } catch { return; }
    localList.innerHTML = '';
    if (State.get('mode') === 'OFFLINE') {
      _refreshBtn(data.active_model || 'Select Model', 'OFFLINE');
    }
    if (!data.models?.length) {
      localList.innerHTML = '<p class="status-text">No local models found.</p>';
      return;
    }
    data.models.forEach(model => {
      const active = model.name === data.active_model && State.get('mode') === 'OFFLINE';
      const row = document.createElement('div');
      row.className = `mp-item ${active ? 'active' : ''}`;
      row.innerHTML = `<span>${Utils.escapeHtml(model.name)}</span>${active ? '<span>●</span>' : ''}`;
      row.addEventListener('click', async () => {
        try {
          await Api.models.select(model.name);
          const result = await Api.post('/api/mode', { mode: 'OFFLINE' });
          const mode = result.mode || 'OFFLINE';
          _refreshBtn(model.name, mode);
          _close();
          loadLocal();
        } catch { /* toast already shown by Api._req */ }
      });
      localList.appendChild(row);
    });
  }

  async function loadCloud() {
    let cfg;
    try { cfg = await Api.settings.get(); } catch { return; }
    cloudList.innerHTML = '<p class="status-text">Loading…</p>';
    const keys = Object.entries(cfg.api_keys || {}).filter(([, key]) => key);
    if (!keys.length) {
      cloudList.innerHTML = '<p class="status-text">No providers connected. Add a key in Settings.</p>';
      if (State.get('mode') === 'ONLINE') _refreshBtn(cfg.online_model || 'Select Model', 'ONLINE');
      return;
    }

    cloudList.innerHTML = '';
    for (const [provider, key] of keys) {
      let models = [];
      try { models = (await Api.settings.fetchModels(provider, key)).models || []; } catch {}
      if (!models.length && cfg.online_model) models = [cfg.online_model];
      models.forEach(name => {
        const active = State.get('mode') === 'ONLINE' && cfg.online_provider === provider && cfg.online_model === name;
        const row = document.createElement('div');
        row.className = `mp-item ${active ? 'active' : ''}`;
        row.innerHTML = `<span>${Utils.escapeHtml(provider)}: ${Utils.escapeHtml(name)}</span>${active ? '<span>●</span>' : ''}`;
        row.addEventListener('click', async () => {
          try {
            await Api.settings.save({ online_provider: provider, online_model: name });
            const result = await Api.post('/api/mode', { mode: 'ONLINE' });
            const mode = result.mode || 'ONLINE';
            _refreshBtn(name, mode);
            _close();
            loadCloud();
          } catch { /* toast already shown by Api._req */ }
        });
        cloudList.appendChild(row);
      });
    }
    if (State.get('mode') === 'ONLINE') {
      _refreshBtn(cfg.online_model || 'Select Model', 'ONLINE');
    }
  }

  function _refreshBtn(name, mode) {
    const label = name || 'Select Model';
    btn.textContent = `◈ ${Utils.truncate(label, 18)} ▾`;
    btn.setAttribute('aria-label', `Selected model: ${label}. Open model picker`);
    App._setMode(mode);
  }

  return { init };
})();