/* panels/voice-mode.js — voice panel: orb, waveform, transcript, controls */

const VoiceModePanel = (() => {

  let els = {};
  let viz = null;
  let isThinking = false;
  let _active = false;
  let _animationsEnabled = true;

  const STATE_LABEL = {
    [Visualizer.IDLE]:      '○  Idle — say "Hey Horowa"',
    [Visualizer.LISTENING]: '●  Listening…',
    [Visualizer.THINKING]:  '◐  Thinking…',
    [Visualizer.SPEAKING]:  '◈  Speaking…',
  };
  const STATE_BADGE = {
    [Visualizer.IDLE]:      ['Say "Hey Horowa" to activate', 'var(--text-med)'],
    [Visualizer.LISTENING]: ['Listening…', 'var(--accent)'],
    [Visualizer.THINKING]:  ['Thinking…', 'var(--orange)'],
    [Visualizer.SPEAKING]:  ['Speaking…', 'var(--green)'],
  };

  function init() {
    els = {
      orbCanvas:   document.getElementById('orb-canvas'),
      waveCanvas:  document.getElementById('wave-canvas'),
      status:      document.getElementById('voice-status'),
      statusBar:   document.getElementById('voice-status-bar'),
      transcript:  document.getElementById('voice-transcript'),
      micPill:     document.getElementById('pill-mic'),
      speakerPill: document.getElementById('pill-speaker'),
      hotwordPill: document.getElementById('pill-hotword'),
    };

    viz = new Visualizer.VoiceVisualizer(els.orbCanvas, els.waveCanvas);

    els.micPill.addEventListener('click', () => { _togglePill('micOn', els.micPill); _toggleRecording(); });
    els.speakerPill.addEventListener('click', () => _togglePill('speakerOn', els.speakerPill));
    els.hotwordPill.addEventListener('click', () => _togglePill('hotwordOn', els.hotwordPill));

    WS.on('amplitude', (data) => setAmplitude(data.active, data.level));
    WS.on('voice_state', (data) => {
      if (data.state === 'LISTENING') _setState(Visualizer.LISTENING);
    });
    WS.on('chat_message_recognized', (data) => {
      addBubble(data.sender === 'USER' ? 'user' : 'ai', data.text);
    });
    WS.on('thinking', (data) => showThinking(data.active));
  }

  function _togglePill(stateKey, el) {
    const on = !State.get(stateKey);
    State.set(stateKey, on);
    el.classList.toggle('active', on);
  }

  // ── Recording (mic pill drives start/stop; silence auto-stops) ──

  let _mediaRecorder = null;
  let _mediaStream = null;
  let _chunks = [];
  let _silenceTimer = null;

  async function _toggleRecording() {
    if (!State.get('micOn')) { _stopRecording(); return; }
    if (_mediaRecorder) return; // already recording

    try {
      _mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      State.set('micOn', false);
      els.micPill.classList.remove('active');
      _setState(Visualizer.IDLE);
      els.statusBar.textContent = `Mic error: ${String(e.message || e).slice(0, 60)}`;
      return;
    }

    _chunks = [];
    _mediaRecorder = new MediaRecorder(_mediaStream);
    _mediaRecorder.ondataavailable = (e) => { if (e.data.size) _chunks.push(e.data); };
    _mediaRecorder.onstop = _onRecordingStop;
    _mediaRecorder.start();
    _setState(Visualizer.LISTENING);

    // Auto-stop after 8s max (server also enforces silence trimming
    // server-side isn't possible pre-decode, so cap client-side).
    _silenceTimer = setTimeout(() => _stopRecording(), 8000);
  }

  function _stopRecording() {
    if (_silenceTimer) { clearTimeout(_silenceTimer); _silenceTimer = null; }
    if (_mediaRecorder && _mediaRecorder.state !== 'inactive') {
      _mediaRecorder.stop();
    }
  }

  async function _onRecordingStop() {
    _mediaStream?.getTracks().forEach(t => t.stop());
    _mediaStream = null;
    _mediaRecorder = null;

    if (!_chunks.length) { _setState(Visualizer.IDLE); return; }
    const blob = new Blob(_chunks, { type: 'audio/webm' });
    _chunks = [];

    const b64 = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result.split(',')[1]);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });

    WS.sendVoiceInput(b64, State.get('currentChatId'));
  }

  function enter() {
    _active = true;
    if (_animationsEnabled) viz.start();
    _setState(Visualizer.IDLE);
  }

  function exit() {
    _active = false;
    viz.stop();
  }

  function setAnimationsEnabled(enabled) {
    _animationsEnabled = Boolean(enabled);
    if (!_active) return;
    if (_animationsEnabled) viz.start();
    else viz.stop();
  }

  function setAmplitude(active, level = 0) {
    viz.setAmplitude(active ? level : 0);
    if (isThinking) return;
    _setState(active ? Visualizer.LISTENING : Visualizer.IDLE);
  }

  function showThinking(thinking) {
    isThinking = thinking;
    _setState(thinking ? Visualizer.THINKING : Visualizer.IDLE);
  }

  function _setState(state) {
    viz.setState(state);
    els.status.textContent = STATE_LABEL[state];
    els.status.style.color = STATE_BADGE[state][1];
    const [text, color] = STATE_BADGE[state];
    els.statusBar.textContent = text;
    els.statusBar.style.color = color;
  }

  function addBubble(role, text) {
    const row = document.createElement('div');
    row.className = 'voice-transcript-row';
    row.style.cssText = `display:flex;flex-direction:column;margin-bottom:8px;
      align-items:${role === 'user' ? 'flex-end' : 'flex-start'};`;
    const label = role === 'user' ? 'You' : 'HOROWA';
    row.innerHTML = `
      <span style="font-size:9px;font-weight:700;color:var(--text-low);margin-bottom:2px;">${label}</span>
      <span style="max-width:340px;padding:8px 10px;border-radius:14px;font-size:12px;color:var(--text-hi);
            background:${role === 'user' ? 'var(--user-bubble)' : 'var(--surface-3)'};">${Utils.escapeHtml(text)}</span>
    `;
    els.transcript.appendChild(row);
    els.transcript.scrollTop = els.transcript.scrollHeight;

    if (role === 'ai') {
      _setState(Visualizer.SPEAKING);
      setTimeout(() => { if (!isThinking) _setState(Visualizer.IDLE); }, 2600);
    }
  }

  return { init, enter, exit, setAnimationsEnabled, setAmplitude, showThinking, addBubble };
})();