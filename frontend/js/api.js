/* api.js — fetch() wrappers for the FastAPI backend REST endpoints */

const Api = (() => {

  const BASE = '';   // same-origin (served by FastAPI/StaticFiles)
  const TOKEN = new URLSearchParams(window.location.search).get('token') || '';

  function authHeaders() {
    return { 'X-Horowa-Token': TOKEN };
  }

  async function _req(method, path, body) {
    const opts = { method, headers: authHeaders() };
    if (body !== undefined) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(BASE + path, opts);
    } catch (e) {
      Toast?.show?.('error', 'Network error', e.message);
      throw e;
    }
    if (!res.ok) {
      const text = await res.text().catch(() => '');
      Toast?.show?.('error', `Request failed (${res.status})`, text.slice(0, 120));
      throw new Error(`${method} ${path} → ${res.status}: ${text}`);
    }
    const ct = res.headers.get('content-type') || '';
    return ct.includes('application/json') ? res.json() : res.text();
  }

  async function _reqQuiet(path) {
    const res = await fetch(BASE + path, { headers: authHeaders() });
    if (!res.ok) throw new Error(`GET ${path} → ${res.status}`);
    return res.json();
  }

  const get    = (path)       => _req('GET', path);
  const post   = (path, body) => _req('POST', path, body ?? {});
  const patch  = (path, body) => _req('PATCH', path, body);
  const del    = (path)       => _req('DELETE', path);

  // ── Chat ────────────────────────────────────────────────

  const chat = {
    send:      (message, chat_id) => post('/api/chat', { message, chat_id }),
    list:      ()          => get('/api/chats'),
    load:      (chatId)    => get(`/api/chats/${chatId}`),
    create:    ()          => post('/api/chats'),
    clearMemory: ()        => post('/api/chat/clear-memory', { chat_id: State.get('currentChatId') }),
    restore:   (chatId)    => post('/api/chat/restore', { chat_id: chatId }),
  };

  const context = {
    get: (chatId) => _reqQuiet(`/api/context?chat_id=${encodeURIComponent(chatId || '')}`),
  };

  // ── Models ──────────────────────────────────────────────

  const models = {
    list:        ()                => get('/api/models'),
    select:      (name)            => post('/api/models/select', { name }),
    delete:      (name)            => del(`/api/models/${encodeURIComponent(name)}`),
    pull:        (name)            => post('/api/models/pull', { name }),
    getConfig:   (name)            => get(`/api/models/${encodeURIComponent(name)}/config`),
    saveConfig:  (name, values)    => post(`/api/models/${encodeURIComponent(name)}/config`, values),
    resetConfig: (name)            => del(`/api/models/${encodeURIComponent(name)}/config`),
    getOnlineConfig: (provider, model) =>
      get(`/api/models/online/${encodeURIComponent(provider)}/${encodeURIComponent(model)}/config`),
    saveOnlineConfig: (provider, model, values) =>
      post(`/api/models/online/${encodeURIComponent(provider)}/${encodeURIComponent(model)}/config`, values),
    registerGguf:(path, name)      => post('/api/models/register-gguf', { path, name }),
  };

  // ── Settings ────────────────────────────────────────────

  const settings = {
    get:            ()          => get('/api/settings'),
    save:           (values)    => post('/api/settings', values),
    fetchModels:    (provider) =>
      get(`/api/settings/models?provider=${encodeURIComponent(provider)}`),
    voskDownload:   ()          => post('/api/settings/vosk-download'),
    ollamaUpdate:   (force = false) =>
      get(`/api/settings/ollama-update${force ? '?force=true' : ''}`),
    installOllamaUpdate: () => post('/api/settings/ollama-update/install'),
    downloadOllamaEngine: () => post('/api/settings/ollama-download'),
    snoozeOllamaUpdate:  () => post('/api/settings/ollama-update/snooze'),
    skipOllamaUpdate: (version) => post('/api/settings/ollama-update/skip', { version }),
  };

  // ── Skills ──────────────────────────────────────────────

  const skills = {
    list:      ()               => get('/api/skills'),
    rescan:    ()                => post('/api/skills/rescan'),
    setEnabled:(fname, enabled) => post(`/api/skills/${encodeURIComponent(fname)}/enable`, { enabled }),
    import:    (path)           => post(`/api/skills/import?path=${encodeURIComponent(path)}`),
  };

  // ── Speech-to-Text ───────────────────────────────────────

  const stt = {
    transcribe:   (audioBase64)     => post('/api/stt/transcribe', { audio_base64: audioBase64 }),
    getSettings:  ()                => get('/api/stt/settings'),
    saveSettings: (values)          => post('/api/stt/settings', values),
    deleteModel:  (name)            => del(`/api/stt/models/${encodeURIComponent(name)}`),
    uploadModel:  (file) => {
      const fd = new FormData();
      fd.append('file', file);
      return fetch(BASE + '/api/stt/upload-model', {
        method: 'POST', headers: authHeaders(), body: fd,
      })
        .then(res => res.json());
    },
  };

  // ── Downloads ───────────────────────────────────────────

  const downloads = {
    list:    ()                          => get('/api/downloads'),
    add:     (job)                       => post('/api/downloads', job),
    pause:   (key)                       => post(`/api/downloads/${encodeURIComponent(key)}/pause`),
    resume:  (key)                       => post(`/api/downloads/${encodeURIComponent(key)}/resume`),
    cancel:  (key)                       => post(`/api/downloads/${encodeURIComponent(key)}/cancel`),
  };

  // ── Health ──────────────────────────────────────────────

  const health = () => get('/api/health');
  const system = { stats: () => get('/api/system') };

  return { get, post, patch, del, authHeaders, chat, context, models, settings, skills, downloads, stt, health, system };
})();