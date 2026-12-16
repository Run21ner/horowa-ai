const SettingsSearch = (() => {
  function render(ctx) {
    const body = ctx.card('Web Search', 'Brave Search API — lets the AI retrieve real search results, not just open a browser tab.');

    const row = document.createElement('div');
    row.style.cssText = 'display:flex;align-items:center;gap:6px;';
    row.innerHTML = '<span style="font-size:10px;color:var(--text-low);width:130px;">Brave API key</span>';
    const input = document.createElement('input');
    input.type = 'password';
    input.style.flex = '1';
    input.value = (ctx.getCfg().api_keys || {}).brave_search || '';
    input.placeholder = 'Paste Brave Subscription Token…';
    row.appendChild(input);
    body.appendChild(row);

    const status = document.createElement('p');
    status.className = 'status-text';
    status.style.marginTop = '8px';
    body.appendChild(status);

    const saveBtn = document.createElement('button');
    saveBtn.className = 'primary-btn';
    saveBtn.textContent = '✓ Save';
    saveBtn.style.marginTop = '6px';
    saveBtn.addEventListener('click', async () => {
      const key = input.value.trim();
      if (!key) {
        status.textContent = 'Enter a key first.';
        status.style.color = 'var(--red)';
        return;
      }
      try {
        await Api.settings.save({ api_keys: { brave_search: key } });
        const cfg = ctx.getCfg();
        cfg.api_keys = { ...(cfg.api_keys || {}), brave_search: key };
        ctx.setCfg(cfg);
        status.textContent = '✓ Saved';
        status.style.color = 'var(--green)';
      } catch {
        status.textContent = '⚠ Save failed';
        status.style.color = 'var(--red)';
      }
    });
    body.appendChild(saveBtn);
  }

  return { render };
})();
