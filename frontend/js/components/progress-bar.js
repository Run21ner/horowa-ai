/* components/progress-bar.js — download progress card (bar, speed, ETA, controls) */

const ProgressBar = (() => {

  /**
   * create({ key, label, onPause, onResume, onCancel }) → HTMLElement
   * Exposes .update(downloaded, total, speed, eta) and .setState(state, extra).
   */
  function create({ key, label, onPause, onResume, onCancel }) {
    const card = document.createElement('div');
    card.className = 'download-card';
    card.dataset.key = key;

    let paused = false;

    card.innerHTML = `
      <div class="download-card-top">
        <span class="dl-label">${Utils.escapeHtml(label)}</span>
        <span class="dl-pct">0%</span>
      </div>
      <div class="progress-track"><div class="progress-fill" style="width:0%"></div></div>
      <div class="download-meta">Starting…</div>
      <div class="download-actions">
        <button class="ghost-btn dl-pause-btn">⏸ Pause</button>
        <button class="danger-btn dl-cancel-btn">✕ Cancel</button>
      </div>
    `;

    const fill    = card.querySelector('.progress-fill');
    const pctEl   = card.querySelector('.dl-pct');
    const metaEl  = card.querySelector('.download-meta');
    const pauseBtn  = card.querySelector('.dl-pause-btn');
    const cancelBtn = card.querySelector('.dl-cancel-btn');

    pauseBtn.addEventListener('click', () => {
      paused = !paused;
      pauseBtn.textContent = paused ? '▶ Resume' : '⏸ Pause';
      (paused ? onPause : onResume)?.(key);
    });
    cancelBtn.addEventListener('click', () => onCancel?.(key));

    function update(downloaded, total, speed, eta) {
      const pct = total ? Math.min(1, downloaded / total) : 0;
      fill.style.width = `${(pct * 100).toFixed(0)}%`;
      pctEl.textContent = `${(pct * 100).toFixed(0)}%`;
      metaEl.textContent =
        `${Utils.fmtSize(downloaded)} / ${Utils.fmtSize(total)}  ·  ${Utils.fmtSpeed(speed)}  ·  ETA ${Utils.fmtEta(eta)}`;
    }

    function setState(state, extra) {
      if (state === 'paused') {
        paused = true;
        pauseBtn.textContent = '▶ Resume';
      } else if (state === 'running') {
        paused = false;
        pauseBtn.textContent = '⏸ Pause';
      } else if (state === 'error') {
        metaEl.textContent = `Error: ${String(extra || '').slice(0, 60)}`;
        metaEl.style.color = 'var(--red)';
        fill.classList.add('error');
        pauseBtn.disabled = true;
      } else if (state === 'cancelled') {
        metaEl.textContent = 'Cancelled.';
        metaEl.style.color = 'var(--orange)';
        pauseBtn.disabled = true;
      } else if (state === 'done') {
        fill.style.width = '100%';
        fill.classList.add('done');
        pctEl.textContent = '100%';
        pctEl.style.color = 'var(--green)';
        metaEl.textContent = '✓ Complete — installing…';
        metaEl.style.color = 'var(--green)';
        pauseBtn.disabled = true;
        cancelBtn.disabled = true;
      }
    }

    card.update = update;
    card.setState = setState;
    return card;
  }

  /** Installed row (key/label/path) shown once a download completes. */
  function createInstalledRow(label) {
    const row = document.createElement('div');
    row.className = 'installed-row';
    row.innerHTML = `
      <span class="check">✓</span>
      <span>${Utils.escapeHtml(label)}</span>
      <span class="tag">Installed</span>
    `;
    return row;
  }

  return { create, createInstalledRow };
})();
