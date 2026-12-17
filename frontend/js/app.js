/* app.js — app init, router, panel switching, downloads, model mode */

const App = (() => {

  let els = {};
  let voiceModeActive = false;
  let _ollamaUpdateModal = null;
  let _ollamaUpdateModalVersion = null;
  const _downloadCards = {};

  function init() {
    els = {
      panels: {
        chat:     document.getElementById('panel-chat'),
        voice:    document.getElementById('panel-voice'),
        models:   document.getElementById('panel-models'),
        capabilities: document.getElementById('panel-capabilities'),
        projects: document.getElementById('panel-projects'),
        settings: document.getElementById('panel-settings'),
      },
      panelTitle:   document.getElementById('panel-title'),
      modelPicker:  document.querySelector('.model-picker'),
      modelPickerBtn: document.getElementById('model-picker-btn'),
      downloadsBtn: document.getElementById('downloads-btn'),
      downloadsPanel: document.getElementById('downloads-panel'),
      downloadsActive: document.getElementById('downloads-active'),
      downloadsInstalled: document.getElementById('downloads-installed'),
    };

    WS.connect();
    _wireTitleBar();

    ContextUsage.init();
    SidebarPanel.init();
    ChatPanel.init();
    ComposerTools.init();
    ModelsPanel.init();
    SettingsPanel.init();
    Api.settings.get().then(applyAnimationSettings).catch(() => applyAnimationSettings({}));
    CapabilitiesPanel.init();
    PermissionMode.init();
    VoiceModePanel.init();
    ModelPicker.init();
    ProjectsPanel.init();

    els.downloadsBtn.addEventListener('click', toggleDownloads);
    document.addEventListener('click', (e) => {
      if (!els.downloadsPanel.contains(e.target) && e.target !== els.downloadsBtn) {
        els.downloadsPanel.classList.remove('open');
      }
    });

    _wireDownloadEvents();
    WS.on('ollama_update_available', showOllamaUpdate);
    WS.on('ollama_update_state', _handleOllamaUpdateState);
    Api.settings.ollamaUpdate().then(showOllamaUpdate).catch(() => {});
    _loadDownloads();
    _pollMode();
    ContextUsage.refresh();
    WS.on('confirm_request', async (data) => {
      const request = data || {};
      const allowed = await Modal.confirm(
        'Approve action?', `${request.command || ''}\n\n${request.reason || ''}`
      );
      WS.emit('confirm_response', { id: request.id, allowed });
    });

    showPanel('chat');
  }

  // ── Title bar: drag-to-move + window controls (pywebview) ──

  function _wireTitleBar() {
    const bar = document.querySelector('.app-title-bar');
    const [minBtn, maxBtn, closeBtn] = document.querySelectorAll('.window-ctrl');
    if (!bar) return;

    // pywebview injects window.pywebview.api asynchronously — it may
    // not exist yet at DOMContentLoaded. Listen for its ready event
    // and also poll briefly as a fallback (older pywebview versions).
    if (window.pywebview && window.pywebview.api) {
      _bindTitleBar(bar, minBtn, maxBtn, closeBtn);
    } else {
      window.addEventListener('pywebviewready', () => _bindTitleBar(bar, minBtn, maxBtn, closeBtn), { once: true });
      let tries = 0;
      const poll = setInterval(() => {
        tries++;
        if (window.pywebview && window.pywebview.api) {
          clearInterval(poll);
          _bindTitleBar(bar, minBtn, maxBtn, closeBtn);
        } else if (tries > 40) { // ~10s
          clearInterval(poll); // give up silently — running in a plain browser
        }
      }, 250);
    }
  }

  let _titleBarBound = false;

  function _bindTitleBar(bar, minBtn, maxBtn, closeBtn) {
    if (_titleBarBound) return; // guard: pywebviewready + poll can both fire
    _titleBarBound = true;

    let dragging = false, lastX = 0, lastY = 0;
    const stopDrag = () => { dragging = false; };

    bar.addEventListener('mousedown', (e) => {
      if (e.target.closest('.window-ctrl')) return;
      dragging = true; lastX = e.screenX; lastY = e.screenY;
    });
    window.addEventListener('mousemove', (e) => {
      if (!dragging) return;
      const dx = e.screenX - lastX, dy = e.screenY - lastY;
      lastX = e.screenX; lastY = e.screenY;
      window.pywebview.api.move_by(dx, dy);
    });
    // Multiple ways a drag can end without a clean mouseup on `bar`:
    // releasing outside the content area, the window losing focus,
    // or the cursor leaving the document entirely. Any missed case
    // here is what causes "drag flings the window off-screen forever".
    window.addEventListener('mouseup', stopDrag);
    window.addEventListener('blur', stopDrag);
    document.addEventListener('mouseleave', stopDrag);

    bar.addEventListener('dblclick', () => window.pywebview.api.toggle_maximize());

    minBtn?.addEventListener('click', () => window.pywebview.api.minimize());
    maxBtn?.addEventListener('click', () => window.pywebview.api.toggle_maximize());
    closeBtn?.addEventListener('click', () => window.pywebview.api.destroy());
  }

  // ── Panel routing ───────────────────────────────────────

  const TITLES = { projects: 'Projects', chat: 'Chat', models: 'Local Models', capabilities: 'Capabilities', settings: 'Settings', voice: 'Voice Mode' };

  const _panelExitTimers = new WeakMap();

  function _activatePanel(key) {
    Object.entries(els.panels).forEach(([panelKey, panel]) => {
      if (panelKey === key) {
        clearTimeout(_panelExitTimers.get(panel));
        panel.classList.remove('exiting');
        panel.classList.add('active');
        return;
      }
      if (!panel.classList.contains('active')) return;

      panel.classList.remove('active');
      if (document.body.classList.contains('no-anim')
          || document.body.classList.contains('no-anim-panels')) {
        panel.classList.remove('exiting');
        return;
      }

      panel.classList.add('exiting');
      const finish = (event) => {
        if (event && event.target !== panel) return;
        panel.classList.remove('exiting');
        clearTimeout(_panelExitTimers.get(panel));
      };
      panel.addEventListener('animationend', finish, { once: true });
      const speed = Number.parseFloat(getComputedStyle(document.body).getPropertyValue('--anim-speed')) || 1;
      _panelExitTimers.set(panel, setTimeout(finish, 350 * speed + 80));
    });
  }

  function showPanel(key) {
    if (voiceModeActive) exitVoiceMode();
    _activatePanel(key);
    els.panelTitle.textContent = TITLES[key] || '';
    els.modelPicker.style.display = key === 'chat' ? '' : 'none';
    State.set('currentPanel', key);
    if (key === 'capabilities') CapabilitiesPanel.refresh();
    if (key === 'projects') ProjectsPanel.refresh();
  }

  function enterVoiceMode() {
    voiceModeActive = true;
    _activatePanel('voice');
    els.panelTitle.textContent = 'Voice Mode';
    els.modelPicker.style.display = 'none';
    VoiceModePanel.enter();
  }

  function exitVoiceMode() {
    voiceModeActive = false;
    VoiceModePanel.exit();
  }

  // ── Mode styling (ONLINE/OFFLINE) ───────────────────────

  async function _pollMode() {
    try {
      const health = await Api.health();
      _setMode(health.mode || 'OFFLINE');
    } catch { /* ignore */ }
  }

  function _setMode(mode) {
    State.set('mode', mode);
    els.modelPickerBtn.classList.toggle('online', mode === 'ONLINE');
    ContextUsage.refresh();
  }

  // ── Downloads popover ────────────────────────────────────

  function toggleDownloads() {
    els.downloadsPanel.classList.toggle('open');
  }

  async function _loadDownloads() {
    let data;
    try { data = await Api.downloads.list(); } catch { return; }
    (data.active || []).forEach(job => {
      const card = _ensureCard(job.key, job.label);
      card.update(job.downloaded, job.total, job.speed, -1);
      card.setState(job.state);
    });
    _renderInstalled(data.installed || []);
  }

  function _ensureCard(key, label) {
    if (_downloadCards[key]) return _downloadCards[key];
    const emptyHint = els.downloadsActive.querySelector('.empty-hint');
    if (emptyHint) emptyHint.remove();
    const card = ProgressBar.create({
      key, label,
      onPause:  (k) => Api.downloads.pause(k).catch(() => {}),
      onResume: (k) => Api.downloads.resume(k).catch(() => {}),
      onCancel: (k) => Api.downloads.cancel(k).then(() => _removeCard(k)).catch(() => {}),
    });
    els.downloadsActive.appendChild(card);
    _downloadCards[key] = card;
    return card;
  }

  function _removeCard(key) {
    _downloadCards[key]?.remove();
    delete _downloadCards[key];
    if (!Object.keys(_downloadCards).length) {
      els.downloadsActive.innerHTML = '<p class="empty-hint">No active downloads.</p>';
    }
  }

  function _renderInstalled(items) {
    els.downloadsInstalled.innerHTML = '';
    if (!items.length) {
      els.downloadsInstalled.innerHTML = '<p class="empty-hint">Nothing installed yet.</p>';
      return;
    }
    items.slice(0, 20).forEach(item => {
      els.downloadsInstalled.appendChild(ProgressBar.createInstalledRow(item.label));
    });
  }

  function _wireDownloadEvents() {
    WS.on('download_progress', (data) => {
      const card = _ensureCard(data.key, data.key);
      card.update(data.downloaded, data.total, data.speed, data.eta);
    });
    WS.on('download_state', (data) => {
      _downloadCards[data.key]?.setState(data.state, data.extra);
      if (data.key === 'ollama_engine' && _ollamaUpdateModal
          && ['error', 'cancelled'].includes(data.state)) {
        _ollamaUpdateModal.setState(
          'error',
          data.state === 'cancelled' ? 'Ollama download cancelled.' : data.extra || 'Ollama download failed.'
        );
      }
    });
    WS.on('download_complete', (data) => {
      _downloadCards[data.key]?.setState('done');
      setTimeout(() => { _removeCard(data.key); _loadDownloads(); }, 900);
      Toast.show('success', 'Download complete', data.path);
      if (data.key === 'ollama_engine') ModelsPanel.refresh();
      if (data.key === 'ollama_engine' && _ollamaUpdateModal) {
        _ollamaUpdateModal.setState('done', 'Ollama was downloaded. Restart HOROWA AI to start the engine.');
      }
    });
    WS.on('error', (data) => {
      Toast.show('error', 'Something went wrong', data.message);
    });
  }

  function showOllamaUpdate(info, force = false, startImmediately = false) {
    if (!info) return;
    window.dispatchEvent(new CustomEvent('horowa-ollama-update', { detail: info }));
    if (
      (!info.update_available && !info.install_available)
      || info.skipped
      || (info.snoozed && !force)
    ) return;

    const version = info.latest || '';
    if (_ollamaUpdateModal && _ollamaUpdateModalVersion === version) {
      if (startImmediately) _ollamaUpdateModal.start();
      return;
    }
    _ollamaUpdateModal?.close();
    _ollamaUpdateModalVersion = version;
    _ollamaUpdateModal = Modal.ollamaUpdate(info, {
      onUpdate: async ({ setState }) => {
        if (info.install_available) {
          await Api.settings.downloadOllamaEngine();
          setState('downloading', 'Downloading Ollama. You can pause or cancel it in Downloads.');
          return;
        }
        const result = await Api.settings.installOllamaUpdate();
        if (!result.success) throw new Error(result.error || 'Could not start the Ollama update.');
        setState('downloading', 'Downloading the update. You can pause or cancel it in Downloads.');
      },
      onSnooze: async () => {
        await Api.settings.snoozeOllamaUpdate();
        _ollamaUpdateModal = null;
        _ollamaUpdateModalVersion = null;
        window.dispatchEvent(new CustomEvent('horowa-ollama-update', {
          detail: { ...info, snoozed: true },
        }));
      },
      onSkip: async () => {
        await Api.settings.skipOllamaUpdate(version);
        _ollamaUpdateModal = null;
        _ollamaUpdateModalVersion = null;
        window.dispatchEvent(new CustomEvent('horowa-ollama-update', {
          detail: { ...info, skipped: true },
        }));
      },
    });
    if (startImmediately) _ollamaUpdateModal.start();
  }

  function _handleOllamaUpdateState(data) {
    _ollamaUpdateModal?.setState(data.state, data.message || '');
    if (data.state === 'error') {
      Toast.show('error', 'Ollama update failed', data.message || 'The update could not be completed.');
    } else if (data.state === 'done') {
      Toast.show('success', 'Ollama updated', `Version ${data.version} is ready.`);
      ModelsPanel.refresh();
      Api.settings.ollamaUpdate().then(showOllamaUpdate).catch(() => {});
    }
  }

  return {
    init,
    showPanel,
    enterVoiceMode,
    exitVoiceMode,
    showOllamaUpdate,
    _setMode,
  };
})();

document.addEventListener('DOMContentLoaded', () => App.init());