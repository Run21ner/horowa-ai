/* panels/setup-wizard.js — first-run and repeat setup flow */

const SetupWizard = (() => {
  const STEPS = ['welcome', 'provider', 'api-key', 'model', 'vosk', 'hotword', 'done'];
  const PROVIDERS = ['gemini', 'openai', 'anthropic'];
  const LABELS = {
    gemini: 'Google Gemini',
    openai: 'OpenAI',
    anthropic: 'Anthropic',
  };
  let host;
  let overlay;
  let step = 0;
  let draft = {};
  let status = {};
  let confidences = [];
  let busy = false;
  let recorder = null;
  let mediaStream = null;
  let hotwordSessionActive = false;
  let sampleParts = [];
  let models = [];
  let keyStatus = '';
  let modelStatus = '';
  let downloadProgress = 0;
  let downloadStatus = '';

  function init() {
    host = document.getElementById('setup-wizard-root');
    WS.on('download_progress', _onDownloadProgress);
    WS.on('download_complete', _onDownloadComplete);
    WS.on('download_state', _onDownloadState);
    Api.setup.status().then(result => {
      status = result;
      if (!result.complete) open();
    }).catch(error => Toast.show('error', 'Setup status unavailable', error.message));
  }

  async function open() {
    try {
      const [current, setupStatus] = await Promise.all([
        Api.settings.get(),
        Api.setup.status(),
      ]);
      status = setupStatus;
      draft = {
        provider: PROVIDERS.includes(current.online_provider) ? current.online_provider : 'gemini',
        model: current.online_model || '',
        apiKeys: current.api_keys || {},
        apiKey: '',
        hotwordEnabled: current.hotword_enabled !== false,
      };
      confidences = [];
      step = 0;
      keyStatus = '';
      modelStatus = '';
      downloadStatus = '';
      downloadProgress = 0;
      overlay = document.createElement('div');
      overlay.className = 'setup-overlay';
      overlay.setAttribute('role', 'dialog');
      overlay.setAttribute('aria-modal', 'true');
      overlay.setAttribute('aria-labelledby', 'setup-title');
      overlay.innerHTML = `
        <section class="setup-shell">
          <header class="setup-header">
            <div class="setup-brand"><span class="setup-mark">◈</span> HOROWA AI</div>
            <div class="setup-step-label" id="setup-step-label"></div>
          </header>
          <nav class="setup-dots" aria-label="Setup steps"></nav>
          <main class="setup-content" id="setup-content"></main>
          <footer class="setup-footer">
            <button type="button" class="ghost-btn setup-back">Back</button>
            <div class="setup-footer-right">
              <button type="button" class="ghost-btn setup-skip">Skip</button>
              <button type="button" class="primary-btn setup-next">Continue</button>
            </div>
          </footer>
        </section>`;
      host.replaceChildren(overlay);
      overlay.querySelector('.setup-back').addEventListener('click', back);
      overlay.querySelector('.setup-skip').addEventListener('click', next);
      overlay.querySelector('.setup-next').addEventListener('click', () => {
        if (step === STEPS.length - 1) finish();
        else next();
      });
      overlay.addEventListener('keydown', _onKeyDown);
      _loadSavedModels();
      _render();
      overlay.querySelector('.setup-next').focus();
    } catch (error) {
      Toast.show('error', 'Setup unavailable', error.message);
    }
  }

  function _render() {
    if (!overlay) return;
    const content = overlay.querySelector('#setup-content');
    const title = STEPS[step];
    overlay.querySelector('#setup-step-label').textContent =
      `Step ${step + 1} of ${STEPS.length}`;
    overlay.querySelector('.setup-dots').innerHTML = STEPS.map((name, index) =>
      `<span class="setup-dot${index === step ? ' active' : ''}${index < step ? ' complete' : ''}" aria-label="${name}"></span>`
    ).join('');
    content.innerHTML = _stepMarkup(title);
    const backButton = overlay.querySelector('.setup-back');
    const skipButton = overlay.querySelector('.setup-skip');
    const nextButton = overlay.querySelector('.setup-next');
    backButton.disabled = step === 0 || busy;
    skipButton.hidden = title === 'done';
    skipButton.disabled = busy;
    nextButton.disabled = busy;
    nextButton.textContent = title === 'done' ? 'Finish setup' :
      title === 'welcome' ? 'Get started' : 'Continue';
    _bindStep(title);
  }

  function _stepMarkup(id) {
    if (id === 'welcome') return `
      <div class="setup-eyebrow">PERSONALIZE YOUR ASSISTANT</div>
      <h1 id="setup-title">Welcome to HOROWA AI</h1>
      <p class="setup-lead">A few quick steps will get your assistant ready. You can skip anything and change these choices later in Settings.</p>
      <div class="setup-highlight card">
        <span class="setup-highlight-icon">✦</span>
        <div><strong>Your setup stays on this device.</strong><p>Choose an online provider, select a model, and optionally enable offline speech recognition.</p></div>
      </div>
      <p class="setup-note">API keys are currently stored in your local configuration file in plain text. Only enter a key if you are comfortable with that.</p>`;
    if (id === 'provider') return `
      <div class="setup-eyebrow">ONLINE ASSISTANT</div>
      <h1 id="setup-title">Choose a provider</h1>
      <p class="setup-lead">Select the service you want HOROWA AI to use when online mode is enabled.</p>
      <div class="setup-provider-list">${PROVIDERS.map(provider => {
        const info = SettingsProvider.info(provider) || {};
        return `<button type="button" class="setup-provider${draft.provider === provider ? ' selected' : ''}" data-provider="${provider}" style="--provider-color:${info.color || 'var(--accent)'}">
          <span class="setup-provider-radio"></span><span><strong>${LABELS[provider]}</strong><small>${provider === 'gemini' ? 'Google AI Studio' : provider === 'openai' ? 'GPT and o-series models' : 'Claude models'}</small></span>
        </button>`;
      }).join('')}</div>`;
    if (id === 'api-key') return `
      <div class="setup-eyebrow">ACCOUNT CONNECTION</div>
      <h1 id="setup-title">Connect ${LABELS[draft.provider]}</h1>
      <p class="setup-lead">Paste your API key. Existing saved keys stay unchanged unless you enter a replacement.</p>
      <label class="setup-label" for="setup-api-key">API key</label>
      <div class="setup-key-row">
        <input id="setup-api-key" type="password" autocomplete="off" placeholder="${draft.apiKeys[draft.provider] ? 'Key already saved — enter a replacement if needed' : 'Paste your API key'}">
        <button type="button" class="ghost-btn setup-test-key">Test key</button>
      </div>
      <p class="setup-note">Keys are stored in the local config.json file in plain text. Test key checks available models without saving your new key.</p>
      <p class="setup-status" aria-live="polite">${Utils.escapeHtml(keyStatus)}</p>`;
    if (id === 'model') return `
      <div class="setup-eyebrow">MODEL</div>
      <h1 id="setup-title">Pick your model</h1>
      <p class="setup-lead">Choose from the models available to your account, or enter a model ID manually.</p>
      <div class="setup-model-row">
        <select id="setup-model-options" aria-label="Available models">
          <option value="">${models.length ? 'Select an available model' : 'No model list loaded'}</option>
          ${models.map(model => `<option value="${Utils.escapeHtml(model)}">${Utils.escapeHtml(model)}</option>`).join('')}
        </select>
        <button type="button" class="ghost-btn setup-refresh-models">Refresh</button>
      </div>
      <label class="setup-label" for="setup-model">Model ID</label>
      <input id="setup-model" type="text" value="${Utils.escapeHtml(draft.model)}" placeholder="e.g. gemini-2.5-flash">
      <p class="setup-status" aria-live="polite">${Utils.escapeHtml(modelStatus)}</p>`;
    if (id === 'vosk') return `
      <div class="setup-eyebrow">OPTIONAL · OFFLINE SPEECH</div>
      <h1 id="setup-title">Install Vosk</h1>
      <p class="setup-lead">Vosk enables offline wake-word recognition. You can skip it and use the online speech fallback instead.</p>
      <div class="setup-install-card card">
        <div class="setup-install-icon">${status.vosk_installed ? '✓' : '◉'}</div>
        <div><strong>${status.vosk_installed ? 'Vosk is installed' : 'Offline speech model'}</strong>
          <p>${status.vosk_installed ? 'The model is ready for local recognition.' : 'The download is about 40 MB and can be paused or cancelled in Downloads.'}</p>
        </div>
      </div>
      <div class="setup-progress-track"><div class="setup-progress-fill" style="width:${downloadProgress}%"></div></div>
      <p class="setup-status" aria-live="polite">${Utils.escapeHtml(downloadStatus || (status.vosk_installed ? 'Ready' : ''))}</p>
      ${status.vosk_installed ? '' : '<button type="button" class="primary-btn setup-download-vosk">Download Vosk</button>'}`;
    if (id === 'hotword') return `
      <div class="setup-eyebrow">OPTIONAL · WAKE WORD</div>
      <h1 id="setup-title">Calibrate “Hey Horowa”</h1>
      <p class="setup-lead">Record a few samples so Vosk can tune the recognition confidence threshold for your voice.</p>
      ${!status.vosk_installed
        ? '<div class="setup-warning">Vosk is not installed. Skip this step; calibration requires the Vosk model.</div>'
        : !status.has_mic
          ? '<div class="setup-warning">No microphone was detected. Skip calibration and check microphone permissions in Windows.</div>'
          : `<div class="setup-hotword-card card">
              <div class="setup-hotword-phrase">“Hey Horowa”</div>
              <p>Say the phrase clearly after recording starts. Accepted samples: <strong>${confidences.length}/3</strong></p>
              <button type="button" class="primary-btn setup-record" ${busy || confidences.length >= 3 ? 'disabled' : ''}>${recorder ? 'Recording…' : 'Record sample'}</button>
            </div>
            <p class="setup-status" aria-live="polite">${Utils.escapeHtml(modelStatus || 'Your audio is processed locally and is not saved.')}</p>`}
      <label class="setup-checkbox"><input id="setup-hotword-enabled" type="checkbox" ${draft.hotwordEnabled ? 'checked' : ''}> Enable hotword detection when HOROWA AI starts</label>`;
    return `
      <div class="setup-eyebrow">READY</div>
      <h1 id="setup-title">Setup complete</h1>
      <p class="setup-lead">Your choices are ready. You can revisit this wizard at any time from Settings.</p>
      <div class="setup-summary card">
        <div><span>Provider</span><strong>${LABELS[draft.provider]}</strong></div>
        <div><span>Model</span><strong>${Utils.escapeHtml(draft.model || 'Not selected')}</strong></div>
        <div><span>Vosk</span><strong>${status.vosk_installed ? 'Installed' : 'Skipped'}</strong></div>
        <div><span>Hotword samples</span><strong>${confidences.length ? `${confidences.length} recognized` : 'Skipped'}</strong></div>
      </div>
      <p class="setup-note">Online mode will be enabled only when this provider has a saved API key and a model is selected.</p>`;
  }

  function _bindStep(id) {
    if (id === 'provider') {
      overlay.querySelectorAll('.setup-provider').forEach(button => {
        button.addEventListener('click', () => {
          if (draft.provider !== button.dataset.provider) draft.apiKey = '';
          draft.provider = button.dataset.provider;
          draft.model = '';
          models = [];
          modelStatus = '';
          _loadSavedModels();
          _render();
        });
      });
    } else if (id === 'api-key') {
      const input = overlay.querySelector('#setup-api-key');
      input.value = draft.apiKey || '';
      input.addEventListener('input', () => { draft.apiKey = input.value; });
      overlay.querySelector('.setup-test-key').addEventListener('click', _testKey);
    } else if (id === 'model') {
      const modelInput = overlay.querySelector('#setup-model');
      const selector = overlay.querySelector('#setup-model-options');
      selector.value = models.includes(draft.model) ? draft.model : '';
      modelInput.addEventListener('input', () => { draft.model = modelInput.value.trim(); });
      selector.addEventListener('change', () => {
        if (!selector.value) return;
        modelInput.value = selector.value;
        draft.model = selector.value;
      });
      overlay.querySelector('.setup-refresh-models').addEventListener('click', _loadModels);
    } else if (id === 'vosk') {
      overlay.querySelector('.setup-download-vosk')?.addEventListener('click', _downloadVosk);
    } else if (id === 'hotword') {
      const toggle = overlay.querySelector('#setup-hotword-enabled');
      toggle?.addEventListener('change', () => { draft.hotwordEnabled = toggle.checked; });
      overlay.querySelector('.setup-record')?.addEventListener('click', _recordSample);
    }
  }

  async function _testKey() {
    const input = overlay.querySelector('#setup-api-key');
    const key = input.value.trim();
    if (key) draft.apiKey = key;
    keyStatus = 'Checking provider and retrieving models…';
    _render();
    try {
      const result = await Api.setup.testKey(draft.provider, key);
      models = result.models || [];
      keyStatus = models.length ? `Connected. Found ${models.length} models.` : 'No models were returned. Check the key and try again.';
    } catch (error) {
      keyStatus = error.message || 'Could not test this key.';
    }
    _render();
    if (step === 2) overlay.querySelector('#setup-api-key').value = draft.apiKey || '';
  }

  async function _loadSavedModels() {
    const provider = draft.provider;
    try {
      const result = await Api.settings.fetchModels(provider);
      if (provider !== draft.provider) return;
      models = result.models || [];
    } catch {
      if (provider === draft.provider) models = [];
    }
    if (step === 3) _render();
  }

  async function _loadModels() {
    modelStatus = 'Loading available models…';
    _render();
    try {
      const result = draft.apiKey
        ? await Api.setup.testKey(draft.provider, draft.apiKey)
        : await Api.settings.fetchModels(draft.provider);
      models = result.models || [];
      modelStatus = models.length ? `${models.length} models available.` : 'No models returned; you can enter a model ID manually.';
    } catch (error) {
      modelStatus = error.message || 'Could not load models.';
    }
    _render();
  }

  async function _downloadVosk() {
    const button = overlay.querySelector('.setup-download-vosk');
    button.disabled = true;
    downloadStatus = 'Starting Vosk download…';
    _render();
    try {
      const result = await Api.settings.voskDownload();
      if (result.already_installed) {
        status.vosk_installed = true;
        downloadStatus = 'Vosk is installed.';
      } else if (result.success === false) {
        downloadStatus = result.error || 'Could not start the Vosk download.';
      } else {
        downloadStatus = 'Downloading…';
      }
    } catch (error) {
      downloadStatus = error.message || 'Could not start the download.';
    }
    _render();
  }

  function _onDownloadProgress(data) {
    if (data.key !== 'vosk' || !overlay || step !== 4) return;
    downloadProgress = Math.max(0, Math.min(100, Number(data.pct) || 0));
    const fill = overlay.querySelector('.setup-progress-fill');
    if (fill) fill.style.width = `${downloadProgress}%`;
    const statusLine = overlay.querySelector('.setup-status');
    if (statusLine) statusLine.textContent = data.total
      ? `Downloading Vosk… ${downloadProgress}%`
      : 'Downloading Vosk…';
  }

  function _onDownloadComplete(data) {
    if (data.key !== 'vosk') return;
    status.vosk_installed = true;
    downloadProgress = 100;
    downloadStatus = 'Vosk installed successfully.';
    if (overlay && step === 4) _render();
  }

  function _onDownloadState(data) {
    if (data.key !== 'vosk' || !overlay || step !== 4) return;
    if (data.state === 'error' || data.state === 'cancelled') {
      downloadStatus = data.extra || (data.state === 'cancelled' ? 'Download cancelled.' : 'Download failed.');
      _render();
    }
  }

  async function _recordSample() {
    if (busy || !status.vosk_installed || !status.has_mic) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      modelStatus = 'This browser does not support microphone recording.';
      _render();
      return;
    }
    busy = true;
    modelStatus = 'Requesting microphone access…';
    _render();
    try {
      await Api.setup.hotwordSession(true);
      hotwordSessionActive = true;
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
      sampleParts = [];
      recorder = new MediaRecorder(mediaStream);
      recorder.addEventListener('dataavailable', event => {
        if (event.data.size) sampleParts.push(event.data);
      });
      recorder.addEventListener('stop', _submitSample, { once: true });
      modelStatus = 'Recording for 3 seconds… say “Hey Horowa”.';
      _render();
      recorder.start();
      setTimeout(() => {
        if (recorder?.state === 'recording') recorder.stop();
      }, 3000);
    } catch (error) {
      if (hotwordSessionActive) {
        hotwordSessionActive = false;
        try {
          await Api.setup.hotwordSession(false);
        } catch (resumeError) {
          Toast.show('error', 'Microphone could not resume', resumeError.message);
        }
      }
      busy = false;
      recorder = null;
      mediaStream?.getTracks().forEach(track => track.stop());
      mediaStream = null;
      modelStatus = `Microphone unavailable: ${error.message}`;
      _render();
    }
  }

  async function _submitSample() {
    try {
      const blob = new Blob(sampleParts, { type: recorder.mimeType || 'audio/webm' });
      const wav = await _toWav(blob);
      const result = await Api.setup.hotwordSample(_toBase64(wav));
      if (result.heard) {
        confidences.push(result.confidence);
        modelStatus = `Recognized “Hey Horowa” with ${(result.confidence * 100).toFixed(0)}% confidence.`;
      } else {
        modelStatus = `The phrase was not recognized${result.text ? ` (“${result.text}”)` : ''}. Try again.`;
      }
    } catch (error) {
      modelStatus = error.message || 'Could not analyze the recording.';
    } finally {
      recorder = null;
      mediaStream?.getTracks().forEach(track => track.stop());
      mediaStream = null;
      sampleParts = [];
      if (hotwordSessionActive) {
        hotwordSessionActive = false;
        try {
          await Api.setup.hotwordSession(false);
        } catch (error) {
          Toast.show('error', 'Microphone could not resume', error.message);
        }
      }
      busy = false;
      _render();
    }
  }

  async function _toWav(blob) {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextClass) throw new Error('Audio conversion is not supported in this browser.');
    const context = new AudioContextClass();
    try {
      const decoded = await context.decodeAudioData(await blob.arrayBuffer());
      const source = decoded.getChannelData(0);
      const ratio = decoded.sampleRate / 16000;
      const length = Math.floor(source.length / ratio);
      const pcm = new Int16Array(length);
      for (let i = 0; i < length; i++) {
        const sample = Math.max(-1, Math.min(1, source[Math.floor(i * ratio)]));
        pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
      }
      const wav = new ArrayBuffer(44 + pcm.length * 2);
      const view = new DataView(wav);
      const write = (offset, value) => {
        for (let i = 0; i < value.length; i++) view.setUint8(offset + i, value.charCodeAt(i));
      };
      write(0, 'RIFF');
      view.setUint32(4, 36 + pcm.length * 2, true);
      write(8, 'WAVE');
      write(12, 'fmt ');
      view.setUint32(16, 16, true);
      view.setUint16(20, 1, true);
      view.setUint16(22, 1, true);
      view.setUint32(24, 16000, true);
      view.setUint32(28, 32000, true);
      view.setUint16(32, 2, true);
      view.setUint16(34, 16, true);
      write(36, 'data');
      view.setUint32(40, pcm.length * 2, true);
      for (let i = 0; i < pcm.length; i++) view.setInt16(44 + i * 2, pcm[i], true);
      return new Uint8Array(wav);
    } finally {
      await context.close();
    }
  }

  function _toBase64(bytes) {
    let binary = '';
    const chunkSize = 0x8000;
    for (let offset = 0; offset < bytes.length; offset += chunkSize) {
      binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
    }
    return btoa(binary);
  }

  function back() {
    if (step > 0 && !busy) {
      step--;
      _render();
    }
  }

  function next() {
    if (busy) return;
    if (step < STEPS.length - 1) {
      step = step === 4 && !status.vosk_installed ? 6 : step + 1;
      if (step === 3 && !models.length) _loadModels();
      _render();
    }
  }

  async function finish() {
    if (busy) return;
    busy = true;
    const button = overlay.querySelector('.setup-next');
    button.disabled = true;
    button.textContent = 'Saving…';
    const payload = {
      online_provider: draft.provider,
      online_model: draft.model.trim(),
      hotword_enabled: draft.hotwordEnabled,
    };
    if (draft.apiKey.trim()) payload.api_keys = { [draft.provider]: draft.apiKey.trim() };
    try {
      await Api.settings.save(payload);
      const hasKey = !!draft.apiKey.trim() || !!draft.apiKeys[draft.provider];
      if (hasKey && draft.model.trim()) {
        await Api.post('/api/mode', { mode: 'ONLINE' });
        App._setMode('ONLINE');
      }
      await Api.setup.complete({ hotword_confidences: confidences });
      overlay.remove();
      overlay = null;
      Toast.show('success', 'Setup complete', 'Your preferences have been saved.');
    } catch (error) {
      busy = false;
      button.disabled = false;
      button.textContent = 'Finish setup';
      Toast.show('error', 'Could not finish setup', error.message);
    }
  }

  function _onKeyDown(event) {
    if (!overlay) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      if (step < STEPS.length - 1) next();
      return;
    }
    if (event.key === 'ArrowLeft' && !['INPUT', 'SELECT', 'TEXTAREA'].includes(event.target.tagName)) {
      event.preventDefault();
      back();
    } else if ((event.key === 'ArrowRight' || event.key === 'Enter')
        && !['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(event.target.tagName)) {
      event.preventDefault();
      next();
    }
  }

  return { init, open };
})();
