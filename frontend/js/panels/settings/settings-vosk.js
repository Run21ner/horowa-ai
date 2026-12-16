const SettingsVosk = (() => {
  function render(ctx) {
    const body = ctx.card('Vosk Speech Engine', 'Offline wake-word recognition.');
    const status = document.createElement('p');
    status.style.cssText = 'font-size:11px;margin-bottom:8px;';
    status.textContent = 'Checking…';
    body.appendChild(status);

    const progTrack = document.createElement('div');
    progTrack.className = 'progress-track';
    progTrack.innerHTML = '<div class="progress-fill" style="width:0%"></div>';
    body.appendChild(progTrack);
    const fill = progTrack.querySelector('.progress-fill');

    const dlBtn = document.createElement('button');
    dlBtn.className = 'ghost-btn';
    dlBtn.textContent = '⬇ Download Vosk (~40 MB)';
    dlBtn.style.marginTop = '6px';
    body.appendChild(dlBtn);

    (async () => {
      try {
        const s = await Api.settings.get();
        if (s.vosk_installed) {
          status.textContent = '✓ Installed — offline recognition active';
          status.style.color = 'var(--green)';
          fill.style.width = '100%';
          fill.classList.add('done');
          dlBtn.textContent = '✓ Installed';
          dlBtn.disabled = true;
        } else {
          status.textContent = '○ Not installed — using Google SR (needs internet)';
          status.style.color = 'var(--orange)';
        }
      } catch {}
    })();

    dlBtn.addEventListener('click', async () => {
      dlBtn.disabled = true;
      dlBtn.textContent = '⬇ In Downloads…';
      try { await Api.settings.voskDownload(); } catch {}
    });

    const unsub = WS.on('download_progress', (data) => {
      if (data.key !== 'vosk') return;
      fill.style.width = `${data.pct || 0}%`;
    });
    WS.on('download_complete', (data) => {
      if (data.key !== 'vosk') return;
      status.textContent = '✓ Installed — offline recognition active';
      status.style.color = 'var(--green)';
      fill.classList.add('done');
      dlBtn.textContent = '✓ Installed';
    });
  }

  return { render };
})();
