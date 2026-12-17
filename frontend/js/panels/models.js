/* panels/models.js — Ollama model list, pull/select/delete */

const ModelsPanel = (() => {

  let els = {};
  let source = 'local';
  let _sbModel = null;

  const MODEL_FIELDS = [
    ['system_prompt', 'System prompt', 'textarea'],
    ['tools_enabled', 'Enable tools (asks permission before write/run)', 'switch',
      'Only works on tool-capable models (llama3.1+, qwen2.5/3, mistral-nemo). Needs ≥8192 context.'],
    ['thinking_enabled', 'Enable thinking (shows reasoning panel)', 'switch',
      'Only for reasoning models (deepseek-r1, qwq, qwen3, etc). Leave off for llama3.2, mistral, phi3.'],
    ['temperature', 'Temperature', 'number'],
    ['top_p', 'Top-p', 'number'],
    ['top_k', 'Top-k', 'number'],
    ['repeat_penalty', 'Repeat penalty', 'number'],
    ['context_length', 'Context length', 'number'],
    ['num_gpu_layers', 'GPU layers (-1 = auto)', 'number'],
    ['num_threads', 'CPU threads', 'number'],
    ['keep_alive', 'Keep alive', 'text'],
    ['seed', 'Seed (-1 = random)', 'number'],
    ['max_tokens', 'Max output tokens (-1 = unlimited)', 'number'],
    ['batch_size', 'Batch size', 'number'],
    ['stop_sequences', 'Stop sequences (comma-separated)', 'text'],
  ];

  const RECOMMENDED_MODELS = [
    ['llama3.2', '~2.0 GB'], ['llama3.2:1b', '~1.3 GB'], ['mistral', '~4.1 GB'],
    ['phi3:mini', '~2.2 GB'], ['gemma2:2b', '~1.6 GB'], ['deepseek-r1:1.5b', '~1.1 GB'],
    ['qwen2.5:3b', '~2.0 GB'],
  ];

  function init() {
    els = {
      panelHeader:  document.querySelector('#panel-models .panel-header'),
      refreshBtn:   document.getElementById('models-refresh-btn'),
      panelTitle:   document.querySelector('#panel-models .panel-header h2'),
      engineStatus: document.getElementById('engine-status'),
      list:         document.getElementById('model-list'),
      pullCard:     document.querySelector('#panel-models .pull-card'),
      pullInput:    document.getElementById('pull-input'),
      pullBtn:      document.getElementById('pull-btn'),
      pullStatus:   document.getElementById('pull-status'),
      dirInput:     document.getElementById('models-dir-input'),
      dirBrowseBtn: document.getElementById('models-dir-browse-btn'),
      chips:        document.getElementById('model-chips'),
      hfBtn:        document.getElementById('hf-gguf-btn'),
      localBtn:     document.getElementById('local-gguf-btn'),
    };
    _initSidebar();

    els.panelHeader.insertAdjacentHTML('afterend', `
      <div class="mp-tabs models-source-tabs" id="models-tabs" role="tablist">
        <button class="mp-tab active" type="button" data-src="local" role="tab" aria-selected="true">Local</button>
        <button class="mp-tab" type="button" data-src="cloud" role="tab" aria-selected="false">Cloud</button>
      </div>
      <div id="models-cloud-host" class="models-cloud-host" style="display:none;"></div>
    `);
    els.cloudHost = document.getElementById('models-cloud-host');
    ModelsCloud.init({ cloudHost: els.cloudHost, refreshBtn: els.refreshBtn });
    document.querySelectorAll('#models-tabs .mp-tab').forEach(tab => {
      tab.addEventListener('click', () => _switchSource(tab.dataset.src));
    });

    els.refreshBtn.addEventListener('click', refresh);
    els.pullBtn.addEventListener('click', _pull);
    els.pullInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') _pull(); });
    els.hfBtn?.addEventListener('click', _openHfDialog);
    els.localBtn?.addEventListener('click', () => Toast.show('info', 'Register local GGUF', 'Use the desktop app to browse local files.'));
    els.dirBrowseBtn?.addEventListener('click', _changeDir);

    _renderChips();
    _loadDir();

    WS.on('download_complete', (data) => {
      if (data.key !== 'vosk' && data.key !== 'ollama_engine') refresh();
    });
    WS.on('error', (data) => {
      if (els.pullBtn.disabled) _pullDone(false, data.message);
    });

    refresh();
  }

  function _initSidebar() {
    els.sb = document.getElementById('model-sidebar');
    document.getElementById('ms-close').addEventListener('click', _closeSidebar);
    document.getElementById('ms-save').addEventListener('click', _saveSidebar);
    document.getElementById('ms-reset').addEventListener('click', async () => {
      await Api.models.resetConfig(_sbModel).catch(() => {});
      _openSidebar(_sbModel);
      Toast.show('info', 'Reset to defaults');
    });
  }

  async function _openSidebar(name) {
    _sbModel = name;
    document.getElementById('ms-title').textContent = name;
    let cfg = {};
    try { cfg = await Api.models.getConfig(name); } catch { return; }

    const body = document.getElementById('ms-body');
    body.innerHTML = '';
    MODEL_FIELDS.forEach(([key, label, type, note]) => {
      const field = document.createElement('div');
      field.className = 'ms-field';
      const value = cfg[key] ?? '';
      if (type === 'textarea') {
        field.innerHTML = `<label>${label}</label><textarea data-key="${key}">${Utils.escapeHtml(String(value))}</textarea>`;
      } else if (type === 'switch') {
        field.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;">
          <label style="margin:0;">${label}</label>
          <div class="switch ${value ? 'on' : ''}" data-key="${key}" data-switch></div></div>`;
        field.querySelector('[data-switch]').addEventListener('click', event => event.currentTarget.classList.toggle('on'));
      } else {
        field.innerHTML = `<label>${label}</label><input type="text" data-key="${key}" data-type="${type}" value="${Utils.escapeHtml(String(value))}">`;
      }
      if (note) field.insertAdjacentHTML('beforeend', `<div class="ms-note">${note}</div>`);
      body.appendChild(field);
    });
    els.sb.classList.add('open');
  }

  function _closeSidebar() {
    els.sb.classList.remove('open');
    _sbModel = null;
  }

  async function _saveSidebar() {
    const values = {};
    els.sb.querySelectorAll('[data-key]').forEach(element => {
      const key = element.dataset.key;
      if (element.hasAttribute('data-switch')) values[key] = element.classList.contains('on');
      else if (element.dataset.type === 'number') values[key] = Number(element.value);
      else values[key] = element.value;
    });
    try {
      await Api.models.saveConfig(_sbModel, values);
      Toast.show('success', 'Model settings saved');
    } catch {}
  }

  function _renderChips() {
    if (!els.chips) return;
    els.chips.innerHTML = '';
    RECOMMENDED_MODELS.forEach(([name, size]) => {
      const chip = document.createElement('button');
      chip.className = 'model-chip';
      chip.textContent = `${name}  ·  ${size}`;
      chip.addEventListener('click', () => {
        els.pullInput.value = name;
        _pull();
      });
      els.chips.appendChild(chip);
    });
  }

  async function _loadDir() {
    if (!els.dirInput) return;
    try {
      const s = await Api.settings.get();
      els.dirInput.value = s.ollama_models_dir || '(default)';
    } catch {
      els.dirInput.value = '(default)';
    }
  }

  async function _changeDir() {
    const api = window.pywebview?.api;
    const path = api?.pick_folder
      ? await api.pick_folder()
      : await Modal.prompt('Models folder', 'Path containing blobs/ and manifests/');
    if (!path) return;
    Toast.show('info', 'Restarting engine…');
    try {
      const r = await Api.post('/api/models/models-dir', { path });
      if (!r.success) return Toast.show('error', 'Invalid folder', r.error);
      Toast.show('success', 'Models folder updated', r.path);
      _loadDir();
      refresh();
    } catch (e) {
      Toast.show('error', 'Could not update models folder', e.message);
    }
  }

  async function _openHfDialog() {
    const url = await Modal.prompt(
      'Register HuggingFace model',
      'Repo URL (optionally :QUANT), e.g. https://huggingface.co/owner/repo:Q4_K_M'
    );
    if (!url) return;
    Toast.show('info', 'Fetching…', 'Looking up repo on HuggingFace.');
    Api.post('/api/models/register-gguf-hf', { url })
      .then(() => { Toast.show('success', 'Registered'); refresh(); })
      .catch(() => Toast.show('error', 'HuggingFace pull failed'));
  }

  async function refresh() {
    if (source === 'cloud') return ModelsCloud.render();
    els.refreshBtn.disabled = true;
    const showSkeletons = !els.list.children.length;
    if (showSkeletons) {
      els.list.classList.add('skeleton-list');
      els.list.innerHTML = '<div class="skeleton-card"></div><div class="skeleton-card"></div><div class="skeleton-card"></div>';
    }
    let data;
    try {
      data = await Api.models.list();
    } catch {
      if (showSkeletons) {
        els.list.classList.remove('skeleton-list');
        els.list.innerHTML = '<p class="status-text">Could not load models.</p>';
      }
      els.refreshBtn.disabled = false;
      return;
    }
    State.set('models.list', data.models || []);
    State.set('models.active', data.active_model || '');
    _renderEngineStatus(data.engine_installed);
    _renderList(data.models || [], data.active_model || '');
    els.refreshBtn.disabled = false;
  }

  function _switchSource(nextSource) {
    source = nextSource === 'cloud' ? 'cloud' : 'local';
    document.querySelectorAll('#models-tabs .mp-tab').forEach(tab => {
      const active = tab.dataset.src === source;
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    const local = source === 'local';
    els.panelTitle.textContent = local ? '⬡ Local Models' : '☁ Online Models';
    els.engineStatus.style.display = local ? '' : 'none';
    els.pullCard.style.display = local ? '' : 'none';
    els.list.style.display = local ? '' : 'none';
    els.cloudHost.style.display = local ? 'none' : '';
    if (local) {
      ModelsCloud.invalidate();
      refresh();
    } else {
      ModelsCloud.reset();
      ModelsCloud.render();
    }
  }

  function _renderEngineStatus(installed) {
    els.engineStatus.innerHTML = `
      <span style="color:${installed ? 'var(--green)' : 'var(--orange)'};font-size:11px;">
        ${installed ? '✓' : '○'}  Ollama Engine — ${installed ? 'Installed' : 'Not found. Download in Settings.'}
      </span>`;
  }

  function _renderList(models, activeModel) {
    els.list.innerHTML = '';
    els.list.classList.remove('skeleton-list');
    if (!models.length) {
      els.list.innerHTML = `<p style="text-align:center;color:var(--text-low);padding:40px 0;">No models found.<br>Is Ollama running?</p>`;
      return;
    }
    models.forEach(m => {
      const isActive = m.name === activeModel;
      const [baseName] = m.name.split(':');
      const card = document.createElement('div');
      card.className = 'model-card card';
      card.style.cssText = `
        display:flex; align-items:center; justify-content:space-between;
        border-color:${isActive ? 'var(--accent)' : 'var(--border)'};
        background:${isActive ? 'var(--surface-3)' : 'var(--surface-2)'}; cursor:pointer;
      `;
      card.innerHTML = `
        <div>
          <div style="font-size:14px;font-weight:700;color:${isActive ? 'var(--accent)' : '#eee'};">${Utils.escapeHtml(baseName)}</div>
          <div style="font-size:10px;color:var(--text-low);margin-top:2px;">
            SIZE ${Utils.fmtSize(m.size)} ${m.running ? ' · RUNNING' : ''}
          </div>
        </div>
        <button class="launch-btn ${isActive ? 'ghost-btn' : 'primary-btn'}" ${isActive ? 'disabled' : ''}>
          ${isActive ? '● Active' : '▶ Launch'}
        </button>
      `;
      card.querySelector('.launch-btn').addEventListener('click', (e) => {
        e.stopPropagation();
        if (!isActive) _select(m.name);
      });
      card.addEventListener('click', () => _openSidebar(m.name));
      els.list.appendChild(card);
    });
  }

  async function _select(name) {
    await Api.models.select(name).catch(() => {});
    refresh();
  }

  function _pull() {
    const name = els.pullInput.value.trim();
    if (!name) {
      els.pullStatus.textContent = 'Enter a model name.';
      els.pullStatus.style.color = 'var(--red)';
      return;
    }
    els.pullBtn.disabled = true;
    els.pullBtn.textContent = 'Pulling…';
    els.pullStatus.textContent = `⟳ Pulling ${name}…`;
    els.pullStatus.style.color = 'var(--orange)';
    Api.models.pull(name).catch(() => _pullDone(false, 'Request failed'));

    const unsub = WS.on('download_complete', (data) => {
      if (data.key === name) { unsub(); _pullDone(true); }
    });
  }

  function _pullDone(success, err) {
    els.pullBtn.disabled = false;
    els.pullBtn.textContent = '⬇ Pull';
    if (success) {
      els.pullStatus.textContent = `✓ ${els.pullInput.value.trim()} pulled successfully.`;
      els.pullStatus.style.color = 'var(--green)';
      els.pullInput.value = '';
      refresh();
    } else {
      els.pullStatus.textContent = `Error: ${err || 'unknown'}`;
      els.pullStatus.style.color = 'var(--red)';
    }
  }

  return { init, refresh };
})();