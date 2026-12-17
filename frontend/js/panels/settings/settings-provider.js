const SettingsProvider = (() => {
  const PROVIDER_INFO = {
    gemini:    { label: 'Google Gemini',      color: '#4285F4', hint: 'AIza…' },
    openai:    { label: 'OpenAI / GPT',       color: '#10a37f', hint: 'sk-…' },
    anthropic: { label: 'Anthropic / Claude', color: '#b5836e', hint: 'sk-ant-…' },
  };

  function render(ctx) {
    const _card = ctx.card;
    const body = _card('Online Provider', 'Gemini, ChatGPT, or Claude for online mode.');

    const providerRow = document.createElement('div');
    providerRow.style.cssText = 'display:flex;gap:6px;margin-bottom:10px;';
    Object.entries(PROVIDER_INFO).forEach(([pid, info]) => {
      const cfg = ctx.getCfg();
      const active = cfg.online_provider === pid;
      const btn = document.createElement('button');
      btn.textContent = info.label;
      btn.style.cssText = `
        height:32px;padding:0 12px;border-radius:8px;font-size:10px;font-weight:700;
        border:1px solid ${info.color};
        background:${active ? info.color : 'transparent'};
        color:${active ? '#fff' : 'var(--text-med)'};
      `;
      btn.addEventListener('click', () => {
        const nextCfg = ctx.getCfg();
        nextCfg.online_provider = pid;
        ctx.setCfg(nextCfg);
        ctx.rerender();
      });
      providerRow.appendChild(btn);
    });
    body.appendChild(providerRow);

    const keyInputs = {};
    Object.entries(PROVIDER_INFO).forEach(([pid, info]) => {
      const cfg = ctx.getCfg();
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;align-items:center;gap:6px;margin-bottom:6px;';
      row.innerHTML = `<span style="font-size:10px;color:var(--text-low);width:190px;">${info.label} key (${info.hint})</span>`;
      const input = document.createElement('input');
      input.type = 'password';
      input.style.flex = '1';
      input.placeholder = (cfg.api_keys || {})[pid]
        ? 'Saved — enter a new key to replace'
        : info.hint;
      keyInputs[pid] = input;
      row.appendChild(input);
      body.appendChild(row);
    });

    const cfg = ctx.getCfg();
    const modelRow = document.createElement('div');
    modelRow.style.cssText = 'margin-top:10px;';
    modelRow.innerHTML = `<span style="font-size:10px;color:var(--text-low);">Online model</span>`;
    const modelInput = document.createElement('input');
    modelInput.type = 'text';
    modelInput.style.width = '100%';
    modelInput.value = cfg.online_model || '';
    modelInput.placeholder = 'e.g. gemini-2.5-flash-lite';
    modelRow.appendChild(modelInput);
    body.appendChild(modelRow);

    const promptBox = document.createElement('textarea');
    promptBox.style.cssText = 'width:100%;height:70px;margin-top:8px;';
    promptBox.value = cfg.online_system_prompt || '';
    body.appendChild(promptBox);

    const status = document.createElement('p');
    status.className = 'status-text';
    status.style.marginTop = '8px';
    body.appendChild(status);

    const saveBtn = document.createElement('button');
    saveBtn.className = 'primary-btn';
    saveBtn.textContent = '✓ Save & Apply';
    saveBtn.style.marginTop = '6px';
    saveBtn.addEventListener('click', async () => {
      const currentCfg = ctx.getCfg();
      const api_keys = {};
      Object.entries(keyInputs).forEach(([pid, input]) => {
        if (input.value.trim()) api_keys[pid] = input.value.trim();
      });
      const payload = {
        api_keys,
        online_provider: currentCfg.online_provider,
        online_model: modelInput.value.trim(),
        online_system_prompt: promptBox.value.trim(),
      };
      try {
        await Api.settings.save(payload);
        ctx.setCfg({
          ...currentCfg,
          ...payload,
          api_keys: { ...(currentCfg.api_keys || {}), ...api_keys },
        });
        status.textContent = '✓ Saved & applied';
        status.style.color = 'var(--green)';
        Toast.show('success', 'Settings saved');
      } catch {
        status.textContent = '⚠ Save failed';
        status.style.color = 'var(--red)';
      }
    });
    body.appendChild(saveBtn);
  }

  return { render };
})();
