/* state.js — central client-side state (single source of truth for UI) */

const State = (() => {

  const _state = {
    currentPanel: 'chat',
    currentChatId: null,
    chatList: [],

    voiceMode: false,
    micOn: true,
    speakerOn: true,
    hotwordOn: true,

    mode: 'OFFLINE',          // ONLINE | OFFLINE
    thinking: false,

    settings: {
      api_keys: {},
      online_provider: 'gemini',
      online_model: '',
      online_system_prompt: '',
      animations: {},
      skills_dir: 'tools',
      hotword_enabled: true,
    },

    models: {
      list: [],
      active: '',
      running: {},
    },

    downloads: {
      active: {},      // key -> {label, state, downloaded, total, speed}
      installed: [],
    },

    sidebarExpanded: true,
  };

  const _listeners = {};   // event -> Set(fn)

  function on(event, fn) {
    (_listeners[event] ??= new Set()).add(fn);
    return () => _listeners[event]?.delete(fn);
  }

  function emit(event, payload) {
    _listeners[event]?.forEach(fn => {
      try { fn(payload); } catch (e) { console.error(`[state] listener error (${event})`, e); }
    });
  }

  function get(path) {
    return path.split('.').reduce((o, k) => (o == null ? o : o[k]), _state);
  }

  function set(path, value) {
    const keys = path.split('.');
    let obj = _state;
    for (let i = 0; i < keys.length - 1; i++) {
      obj = obj[keys[i]] ??= {};
    }
    obj[keys[keys.length - 1]] = value;
    emit(path, value);
    emit('*', { path, value });
  }

  function all() {
    return _state;
  }

  return { on, emit, get, set, all };
})();
