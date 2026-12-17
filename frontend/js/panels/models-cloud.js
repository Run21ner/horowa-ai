const ModelsCloud = (() => {
  let cloudHost;
  let refreshBtn;
  let _cloudView = 'providers';
  let _cloudProvider = null;
  let _cloudRenderId = 0;

  const PROVIDER_INFO = {
    gemini:    { label: 'Google Gemini', color: '#4285F4' },
    openai:    { label: 'OpenAI / ChatGPT', color: '#10a37f' },
    anthropic: { label: 'Anthropic / Claude', color: '#b5836e' },
  };

  function init({ cloudHost: host, refreshBtn: button }) {
    cloudHost = host;
    refreshBtn = button;
  }

  function reset() {
    _cloudView = 'providers';
    _cloudProvider = null;
  }

  function invalidate() {
    _cloudRenderId++;
  }

  async function render() {
    const renderId = ++_cloudRenderId;
    refreshBtn.disabled = true;
    cloudHost.innerHTML = '';
    let cfg;
    try {
      cfg = await Api.settings.get();
    } catch {
      if (renderId === _cloudRenderId) {
        cloudHost.innerHTML = '<p class="status-text">Could not load provider settings.</p>';
      }
      if (renderId === _cloudRenderId) refreshBtn.disabled = false;
      return;
    }

    if (renderId !== _cloudRenderId) return;

    if (_cloudView === 'providers') {
      Object.entries(PROVIDER_INFO).forEach(([provider, info]) => {
        const hasKey = !!(cfg.api_keys || {})[provider];
        const isActive = cfg.online_provider === provider && State.get('mode') === 'ONLINE';
        const card = document.createElement('div');
        card.className = 'model-card card cloud-provider-card';
        card.style.cursor = 'pointer';
        card.style.borderColor = isActive ? 'var(--accent)' : 'var(--border)';
        card.innerHTML = `
          <div>
            <div class="cloud-provider-name" style="color:${info.color};">${info.label}</div>
            <div class="cloud-provider-status">
              ${hasKey ? (isActive ? `● Active — ${Utils.escapeHtml(cfg.online_model || '')}` : 'Key saved') : 'No API key set'}
            </div>
          </div>
          <span class="cloud-provider-arrow" aria-hidden="true">›</span>`;
        card.addEventListener('click', () => {
          _cloudProvider = provider;
          _cloudView = hasKey ? 'models' : 'apikey';
          render();
        });
        cloudHost.appendChild(card);
      });
      refreshBtn.disabled = false;
      return;
    }

    const back = document.createElement('button');
    back.className = 'ghost-btn cloud-back';
    back.textContent = '← Providers';
    back.addEventListener('click', () => {
      _cloudView = 'providers';
      render();
    });
    cloudHost.appendChild(back);

    if (_cloudView === 'apikey') {
      const info = PROVIDER_INFO[_cloudProvider];
      const row = document.createElement('div');
      row.className = 'card cloud-key-card';
      row.innerHTML = `
        <div class="cloud-key-title" style="color:${info.color};">${info.label} API Key</div>
        <input type="password" class="cloud-key-input" placeholder="Paste API key…" autocomplete="off">
        <button class="primary-btn cloud-key-save" type="button">Save Key</button>
        <p class="status-text cloud-key-status" aria-live="polite"></p>`;
      cloudHost.appendChild(row);

      row.querySelector('.cloud-key-save').addEventListener('click', async () => {
        const key = row.querySelector('.cloud-key-input').value.trim();
        const status = row.querySelector('.cloud-key-status');
        if (!key) {
          status.textContent = 'Enter a key first.';
          status.style.color = 'var(--red)';
          return;
        }
        try {
          await Api.settings.save({ api_keys: { [_cloudProvider]: key } });
          status.textContent = 'Saved';
          status.style.color = 'var(--green)';
          _cloudView = 'models';
          render();
        } catch {
          status.textContent = 'Save failed';
          status.style.color = 'var(--red)';
        }
      });
      refreshBtn.disabled = false;
      return;
    }

    if (_cloudView === 'models') {
      const host = document.createElement('div');
      host.className = 'cloud-model-list skeleton-list';
      host.innerHTML = '<div class="skeleton-card"></div><div class="skeleton-card"></div><div class="skeleton-card"></div>';
      cloudHost.appendChild(host);

      let models = [];
      try {
        models = (await Api.settings.fetchModels(_cloudProvider)).models || [];
      } catch { /* report an empty list below */ }
      if (renderId !== _cloudRenderId) return;
      host.innerHTML = '';
      host.classList.remove('skeleton-list');
      if (!models.length) {
        host.innerHTML = '<p class="status-text">No models found. Check the API key.</p>';
        refreshBtn.disabled = false;
        return;
      }

      models.forEach(name => {
        const active = cfg.online_provider === _cloudProvider && cfg.online_model === name && State.get('mode') === 'ONLINE';
        const card = document.createElement('div');
        card.className = 'model-card card online-model-card';
        const heading = document.createElement('div');
        heading.className = 'online-model-heading';
        const row = document.createElement('div');
        row.className = `mp-item online-model-select${active ? ' active' : ''}`;
        row.innerHTML = `<span>${Utils.escapeHtml(name)}</span>${active ? '<span>●</span>' : ''}`;
        row.addEventListener('click', async () => {
          try {
            await Api.settings.save({ online_provider: _cloudProvider, online_model: name });
            await Api.post('/api/mode', { mode: 'ONLINE' });
            App._setMode?.('ONLINE');
            render();
          } catch { /* request errors are reported by Api */ }
        });
        const configure = document.createElement('button');
        configure.className = 'ghost-btn configure-model-btn';
        configure.type = 'button';
        configure.textContent = '⚙ Configure';
        configure.setAttribute('aria-expanded', 'false');
        configure.addEventListener('click', (event) => {
          event.stopPropagation();
          _toggleOnlineConfig(card, _cloudProvider, name, configure);
        });
        heading.append(row, configure);
        card.appendChild(heading);
        host.appendChild(card);
      });
      refreshBtn.disabled = false;
    }
  }

  async function _toggleOnlineConfig(card, provider, model, button) {
    const existing = card.querySelector('.online-model-config');
    if (existing) {
      existing.remove();
      button.setAttribute('aria-expanded', 'false');
      return;
    }

    button.disabled = true;
    let config;
    try {
      config = await Api.models.getOnlineConfig(provider, model);
    } catch {
      button.disabled = false;
      return;
    }

    const form = document.createElement('div');
    form.className = 'online-model-config';
    form.innerHTML = `
      <label class="online-model-field">
        <span>System prompt</span>
        <textarea class="online-system-prompt" rows="4"></textarea>
      </label>
      <label class="online-model-field">
        <span class="temperature-label">Temperature <output>0.7</output></span>
        <input class="online-temperature" type="range" min="0" max="1" step="0.05" value="0.7">
      </label>
      <div class="online-config-actions">
        <button class="ghost-btn online-config-cancel" type="button">Cancel</button>
        <button class="primary-btn online-config-save" type="button">Save</button>
      </div>
    `;
    card.appendChild(form);
    button.disabled = false;
    button.setAttribute('aria-expanded', 'true');

    const prompt = form.querySelector('.online-system-prompt');
    const temperature = form.querySelector('.online-temperature');
    const value = form.querySelector('output');
    prompt.value = config.system_prompt || '';
    temperature.value = String(Math.min(1, Math.max(0, Number(config.temperature ?? 0.7))));
    value.value = temperature.value;
    temperature.addEventListener('input', () => { value.value = temperature.value; });
    let maxTokens;
    if (provider === 'anthropic') {
      const label = document.createElement('label');
      label.className = 'online-model-field';
      label.innerHTML = '<span>Maximum output tokens</span>';
      maxTokens = document.createElement('input');
      maxTokens.type = 'number';
      maxTokens.min = '1';
      maxTokens.max = '200000';
      maxTokens.step = '1';
      maxTokens.value = String(config.max_tokens ?? 8192);
      label.appendChild(maxTokens);
      form.insertBefore(label, form.querySelector('.online-config-actions'));
    }
    form.querySelector('.online-config-cancel').addEventListener('click', () => {
      form.remove();
      button.setAttribute('aria-expanded', 'false');
    });
    form.querySelector('.online-config-save').addEventListener('click', async (event) => {
      const saveButton = event.currentTarget;
      saveButton.disabled = true;
      try {
        const values = {
          system_prompt: prompt.value,
          temperature: Number(temperature.value),
        };
        if (maxTokens) values.max_tokens = Number(maxTokens.value);
        await Api.models.saveOnlineConfig(provider, model, values);
        Toast.show('success', 'Model settings saved', `${provider}: ${model}`);
        form.remove();
        button.setAttribute('aria-expanded', 'false');
      } catch {
        saveButton.disabled = false;
      }
    });
  }

  return { init, render, reset, invalidate };
})();
