const SettingsOllama = (() => {
  function render(ctx) {
    const body = ctx.card('Local AI Engine (Ollama)', 'Portable Ollama runtime for offline models.');
    const status = document.createElement('p');
    status.style.cssText = 'font-size:11px;margin-bottom:8px;';
    body.appendChild(status);

    const downloadButton = document.createElement('button');
    downloadButton.className = 'ghost-btn';
    downloadButton.disabled = true;
    downloadButton.textContent = 'Checking Ollama…';
    body.appendChild(downloadButton);

    const updateRow = document.createElement('div');
    updateRow.style.cssText = 'display:none;align-items:center;gap:8px;margin:8px 0;';
    const badge = document.createElement('span');
    badge.style.cssText = 'flex:1;font-size:10px;font-weight:700;color:var(--green);';
    const updateButton = document.createElement('button');
    updateButton.className = 'primary-btn';
    updateButton.textContent = 'Update now';
    updateRow.append(badge, updateButton);
    body.appendChild(updateRow);

    const checkButton = document.createElement('button');
    checkButton.className = 'ghost-btn';
    checkButton.textContent = 'Check for updates';
    checkButton.style.marginLeft = '6px';
    body.appendChild(checkButton);
    status.textContent = 'Checking engine status…';
    status.style.color = 'var(--text-med)';

    let updateInfo = null;

    function renderInfo(info) {
      if (!info) return;
      updateInfo = info;
      const external = Boolean(info.managed_externally);
      if (external) {
        status.textContent = `Ollama ${info.installed || ''} is managed externally.`;
        status.style.color = 'var(--text-med)';
        downloadButton.style.display = info.portable_installed ? 'none' : '';
        downloadButton.disabled = Boolean(info.portable_installed);
        downloadButton.textContent = '⬇ Download Portable Ollama Engine';
      } else if (info.installed) {
        status.textContent = `✓ Portable Ollama ${info.installed}`;
        status.style.color = 'var(--green)';
        downloadButton.style.display = 'none';
      } else if (info.portable_installed) {
        status.textContent = '✓ Portable Ollama is installed; its version could not be detected.';
        status.style.color = 'var(--green)';
        downloadButton.style.display = 'none';
      } else {
        status.textContent = '○ Portable Ollama is not installed.';
        status.style.color = 'var(--orange)';
        downloadButton.style.display = '';
        downloadButton.disabled = false;
        downloadButton.textContent = '⬇ Download Ollama Engine';
      }

      const available = Boolean(info.update_available && !info.skipped);
      updateRow.style.display = available ? 'flex' : 'none';
      badge.textContent = external
        ? `Ollama ${info.latest} available · managed externally`
        : `Ollama ${info.latest} available`;
      updateButton.style.display = external ? 'none' : '';
      updateButton.disabled = false;
    }

    downloadButton.addEventListener('click', async () => {
      downloadButton.disabled = true;
      downloadButton.textContent = '⬇ In Downloads…';
      try {
        await Api.post('/api/settings/ollama-download');
      } catch {
        downloadButton.disabled = false;
        downloadButton.textContent = '⬇ Download Ollama Engine';
      }
    });

    updateButton.addEventListener('click', () => {
      if (updateInfo) App.showOllamaUpdate(updateInfo, true, true);
    });

    checkButton.addEventListener('click', async () => {
      checkButton.disabled = true;
      checkButton.textContent = 'Checking…';
      try {
        const info = await Api.settings.ollamaUpdate(true);
        renderInfo(info);
        if ((info.update_available || info.install_available) && !info.skipped) {
          App.showOllamaUpdate(info, true);
        } else if (info.managed_externally) {
          Toast.show('info', 'Ollama is managed externally');
        } else if (info.update_available && info.skipped) {
          Toast.show('info', `Ollama ${info.latest} was skipped`);
        } else if (info.installed && info.latest) {
          Toast.show('success', 'Ollama is up to date');
        } else {
          Toast.show('info', 'Ollama update check complete', 'No installed version could be detected.');
        }
      } catch {
        status.textContent = 'Could not check for Ollama updates.';
        status.style.color = 'var(--orange)';
      } finally {
        checkButton.disabled = false;
        checkButton.textContent = 'Check for updates';
      }
    });

    WS.on('ollama_update_available', renderInfo);
    WS.on('ollama_update_state', (data) => {
      if (data.state === 'done') {
        Api.settings.ollamaUpdate().then(renderInfo).catch(() => {});
      }
    });
    WS.on('download_complete', (data) => {
      if (data.key === 'ollama_engine') {
        Api.settings.ollamaUpdate().then(renderInfo).catch(() => {});
      }
    });
    WS.on('download_state', (data) => {
      if (data.key !== 'ollama_engine' || !['error', 'cancelled'].includes(data.state)) return;
      downloadButton.disabled = false;
      downloadButton.textContent = '⬇ Download Ollama Engine';
      status.textContent = data.state === 'cancelled'
        ? 'Ollama download cancelled.'
        : `Ollama download failed: ${data.extra || 'Unknown error'}`;
      status.style.color = 'var(--orange)';
    });
    window.addEventListener('horowa-ollama-update', (event) => renderInfo(event.detail));

    Api.settings.ollamaUpdate().then(renderInfo).catch(() => {
      if (ctx.getCfg().ollama_installed) {
        status.textContent = '✓ Installed (portable); update status is unavailable.';
        status.style.color = 'var(--green)';
        downloadButton.style.display = 'none';
      } else {
        status.textContent = '○ Not installed';
        status.style.color = 'var(--orange)';
        downloadButton.style.display = '';
        downloadButton.disabled = false;
        downloadButton.textContent = '⬇ Download Ollama Engine';
      }
    });
  }

  return { render };
})();
