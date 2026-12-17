/* websocket.js — socketio connection, reconnect, event routing */

const WS = (() => {

  let socket = null;
  const _handlers = {};   // event -> Set(fn)

  function connect() {
    if (socket) return socket;

    socket = io({
      path: '/socket.io',
      auth: { token: new URLSearchParams(window.location.search).get('token') || '' },
      transports: ['websocket', 'polling'],
      reconnection: true,
      reconnectionDelay: 500,
      reconnectionDelayMax: 5000,
    });

    socket.on('connect', () => {
      console.log('[WS] connected');
      Toast?.hideBanner?.('disconnected');
    });

    socket.on('disconnect', () => {
      console.log('[WS] disconnected');
      Toast?.showBanner?.('disconnected', 'Reconnecting…');
    });

    socket.on('connect_error', (err) => {
      console.warn('[WS] connect_error', err.message);
    });

    // ── Route every known server → client event to local handlers ──
    const EVENTS = [
      'stream_chunk', 'stream_end', 'context_usage', 'thinking',
      'chat_message_recognized', 'amplitude', 'voice_state', 'confirm_request', 'tool_call',
      'tasks_updated',
      'download_progress', 'download_state', 'download_complete',
      'ollama_update_available', 'ollama_update_state',
      'hotword_progress', 'hotword_trained',
      'skill_list_changed', 'error',
    ];
    EVENTS.forEach(evt => {
      socket.on(evt, (data) => _dispatch(evt, data));
    });

    return socket;
  }

  function _dispatch(event, data) {
    _handlers[event]?.forEach(fn => {
      try { fn(data); } catch (e) { console.error(`[WS] handler error (${event})`, e); }
    });
  }

  function on(event, fn) {
    (_handlers[event] ??= new Set()).add(fn);
    return () => _handlers[event]?.delete(fn);
  }

  function emit(event, data) {
    if (!socket) connect();
    socket.emit(event, data);
  }

  function sendChatMessage(text, chatId, options) {
    emit('chat_message', { text, chat_id: chatId, options });
  }

  function sendVoiceInput(audioBase64, chatId) {
    emit('voice_input', { audio_base64: audioBase64, chat_id: chatId });
  }

  return { connect, on, emit, sendChatMessage, sendVoiceInput };
})();
