const SettingsOllama = (() => {
  function render(ctx) {
    const cfg = ctx.getCfg();
    const body = ctx.card('Local AI Engine (Ollama)', 'Portable Ollama runtime for offline models.');
    const status = document.createElement('p');
    status.style.cssText = 'font-size:11px;margin-bottom:8px;';
    body.appendChild(status);

    const dlBtn = document.createElement('button');
    dlBtn.className = 'ghost-btn';
    body.appendChild(dlBtn);

    if (cfg.ollama_installed) {
      status.textContent = '✓ Installed (portable)';
      status.style.color = 'var(--green)';
      dlBtn.textContent = '✓ Installed';
      dlBtn.disabled = true;
    } else {
      status.textContent = '○ Not installed';
      status.style.color = 'var(--orange)';
      dlBtn.textContent = '⬇ Download Ollama Engine';
    }

    dlBtn.addEventListener('click', async () => {
      if (cfg.ollama_installed) return;
      dlBtn.disabled = true;
      dlBtn.textContent = '⬇ In Downloads…';
      try { await Api.post('/api/settings/ollama-download'); } catch {}
    });

    WS.on('download_complete', (data) => {
      if (data.key !== 'ollama_engine') return;
      status.textContent = '✓ Installed (portable)';
      status.style.color = 'var(--green)';
      dlBtn.textContent = '✓ Installed';
    });
  }

  return { render };
})();
