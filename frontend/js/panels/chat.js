/* panels/chat.js — message bubbles, streaming, input box, welcome screen */

const ChatPanel = (() => {

  const SUGGESTED_PROMPTS = [
    ['💡', 'Brainstorm ideas',  'Generate creative ideas for your next project', 'Help me brainstorm ideas for '],
    ['💻', 'Write code',        'Create or debug code',                          'Write code that '],
    ['📄', 'Summarize text',    'Turn long text into concise notes',             'Summarize the following: '],
    ['✨', 'Explain something', 'Get a simple explanation of any topic',         'Explain how '],
  ];

  let els = {};
  let streamRow = null;
  let streamBuf = '';
  let _toolBuf = [];
  let _generationInFlight = false;

  function init() {
    els = {
      welcome:     document.getElementById('welcome-screen'),
      canvas:      document.getElementById('message-canvas'),
      greeting:    document.getElementById('greeting-text'),
      prompts:     document.getElementById('suggested-prompts'),
      recentLabel: document.getElementById('recent-label'),
      recent:      document.getElementById('recent-chats'),
      input:       document.getElementById('chat-input'),
      sendBtn:     document.getElementById('send-btn'),
      stopBtn:     document.getElementById('stop-btn'),
      voiceBtn:    document.getElementById('voice-input-btn'),
      thinking:    document.getElementById('thinking-indicator'),
    };

    _initTaskChecklist();
    els.greeting.textContent = `${Utils.greeting()}.`;
    _renderPrompts();
    _refreshRecent();

    els.sendBtn.addEventListener('click', _submit);
    els.input.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); _submit(); }
    });
    els.input.addEventListener('input', () => {
      els.input.style.height = 'auto';
      els.input.style.height = Math.min(160, els.input.scrollHeight) + 'px';
    });

    const composerWrapper = document.querySelector('.composer-wrapper');
    composerWrapper.addEventListener('wheel', (e) => {
      const ta = els.input;
      const taScrollable = ta.scrollHeight > ta.clientHeight;
      const canvasVisible = els.canvas.getClientRects().length > 0;
      const canvasScrollable = els.canvas.scrollHeight > els.canvas.clientHeight;
      if ((e.target !== ta || !taScrollable) && canvasVisible && canvasScrollable) {
        els.canvas.scrollTop += e.deltaY;
        e.preventDefault();
      }
    }, { passive: false });

    document.querySelectorAll('.quick-action').forEach(btn => {
      btn.addEventListener('click', () => {
        const action = btn.dataset.action;
        if (action === 'new-chat') newChat();
        else if (action === 'voice-mode') App.enterVoiceMode();
        else if (action === 'models') App.showPanel('models');
      });
    });

    WS.on('stream_chunk', (data) => _onStreamChunk(data));
    WS.on('stream_end', (data) => _onStreamEnd(data));
    WS.on('tool_call', (data) => _onToolCall(data));
    WS.on('tasks_updated', _onTasksUpdated);
    WS.on('thinking', (data) => {
      if (data.active) _generationInFlight = true;
      _setThinking(data.active);
      _setProcessing(data.active);
    });

    els.stopBtn.addEventListener('click', () => {
      WS.emit('stop_generation', { chat_id: State.get('currentChatId') });
      _setProcessing(false);
      _setThinking(false);
    });

    els.voiceBtn?.addEventListener('click', _toggleDictation);
  }

  // ── Textbox dictation (mic button) ───────────────────────
  // One-shot: record -> transcribe -> paste into the input box for the
  // user to edit and send themselves. Distinct from voice mode, which
  // auto-sends through process_command.

  let _dictRecorder = null;
  let _dictStream = null;
  let _dictChunks = [];

  async function _toggleDictation() {
    if (_dictRecorder) { _dictRecorder.stop(); return; }

    try {
      _dictStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (e) {
      Toast.show('error', 'Mic error', String(e.message || e).slice(0, 60));
      return;
    }

    _dictChunks = [];
    _dictRecorder = new MediaRecorder(_dictStream);
    _dictRecorder.ondataavailable = (e) => { if (e.data.size) _dictChunks.push(e.data); };
    _dictRecorder.onstop = _onDictationStop;
    _dictRecorder.start();
    els.voiceBtn.classList.add('recording');
    els.voiceBtn.title = 'Stop dictation';
  }

  async function _onDictationStop() {
    _dictStream?.getTracks().forEach(t => t.stop());
    _dictStream = null;
    _dictRecorder = null;
    els.voiceBtn.classList.remove('recording');
    els.voiceBtn.title = 'Voice input';

    if (!_dictChunks.length) return;
    const blob = new Blob(_dictChunks, { type: 'audio/webm' });
    _dictChunks = [];

    const b64 = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result.split(',')[1]);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });

    els.voiceBtn.disabled = true;
    try {
      const res = await Api.stt.transcribe(b64);
      if (res.success && res.text) {
        const sep = els.input.value.trim() ? ' ' : '';
        els.input.value = (els.input.value + sep + res.text).trim();
        els.input.dispatchEvent(new Event('input'));
        els.input.focus();
      } else {
        Toast.show('warning', 'Could not transcribe', res.error || '');
      }
    } catch {
      Toast.show('error', 'Transcription failed');
    }
    els.voiceBtn.disabled = false;
  }

  function _renderPrompts() {
    els.prompts.innerHTML = '';
    SUGGESTED_PROMPTS.forEach(([icon, label, desc, seed]) => {
      const card = document.createElement('div');
      card.className = 'prompt-card';
      card.innerHTML = `
        <div class="prompt-card-icon">${icon}</div>
        <div class="prompt-card-content">
          <div class="prompt-card-label">${Utils.escapeHtml(label)}</div>
          <div class="prompt-card-desc">${Utils.escapeHtml(desc)}</div>
        </div>
      `;
      card.addEventListener('click', () => useSuggestion(seed));
      els.prompts.appendChild(card);
    });
  }

  async function _refreshRecent() {
    let chats = [];
    try { chats = await Api.chat.list(); } catch { return; }
    chats = chats.filter(c => c.messages && c.messages.length).slice(0, 5);
    els.recent.innerHTML = '';
    if (!chats.length) {
      els.recentLabel.style.display = 'none';
      return;
    }
    els.recentLabel.style.display = '';
    chats.forEach(chat => {
      const row = document.createElement('div');
      row.className = 'recent-row';
      row.style.cssText = `
        background: var(--surface-2); border: 1px solid var(--border); border-radius: 12px;
        height: 40px; display: flex; align-items: center; padding: 0 12px;
        margin-bottom: 4px; cursor: pointer; font-size: 11px; color: var(--text-med);
      `;
      row.textContent = `💬  ${Utils.truncate(chat.title || 'New chat', 60)}`;
      row.addEventListener('click', () => openChat(chat.id));
      row.addEventListener('mouseenter', () => row.style.background = 'var(--surface-3)');
      row.addEventListener('mouseleave', () => row.style.background = 'var(--surface-2)');
      els.recent.appendChild(row);
    });
  }

  function useSuggestion(seed) {
    els.input.value = seed;
    els.input.focus();
    els.input.setSelectionRange(seed.length, seed.length);
  }

  function _showMessages() {
    els.welcome.style.display = 'none';
    els.canvas.style.display = 'block';
  }

  function _showWelcome() {
    els.welcome.style.display = '';
    els.canvas.style.display = 'none';
    els.greeting.textContent = `${Utils.greeting()}.`;
    _refreshRecent();
  }

  let _taskChecklistChatId = null;

  function _initTaskChecklist() {
    const wrapper = document.querySelector('.composer-wrapper');
    const composer = wrapper.querySelector('.chat-composer');
    const details = document.createElement('details');
    details.id = 'task-checklist';
    details.className = 'task-checklist';
    details.hidden = true;

    const summary = document.createElement('summary');
    summary.className = 'task-checklist-summary';
    const list = document.createElement('div');
    list.className = 'task-checklist-list';
    details.append(summary, list);
    wrapper.insertBefore(details, composer);
    els.taskChecklist = details;
    els.taskChecklistSummary = summary;
    els.taskChecklistList = list;
  }

  function _clearTaskChecklist() {
    _taskChecklistChatId = null;
    els.taskChecklist.hidden = true;
    els.taskChecklist.open = false;
    els.taskChecklistList.replaceChildren();
  }

  function _onTasksUpdated(data) {
    if (!data || data.chat_id !== State.get('currentChatId')) return;
    const tasks = Array.isArray(data.tasks)
      ? data.tasks.filter(task => task && task.status !== 'deleted')
      : [];
    const chatChanged = _taskChecklistChatId !== data.chat_id;
    _taskChecklistChatId = data.chat_id;
    els.taskChecklist.hidden = tasks.length === 0;
    if (!tasks.length) {
      els.taskChecklistList.replaceChildren();
      return;
    }

    if (chatChanged) els.taskChecklist.open = true;
    const completed = tasks.filter(task => task.status === 'completed').length;
    els.taskChecklistSummary.textContent = `Tasks · ${completed}/${tasks.length} completed`;
    els.taskChecklistList.replaceChildren();
    tasks.forEach(task => {
      const status = ['pending', 'in_progress', 'completed'].includes(task.status)
        ? task.status
        : 'pending';
      const row = document.createElement('div');
      row.className = `task-checklist-item ${status}`;
      const mark = document.createElement('span');
      mark.className = 'task-checklist-mark';
      mark.textContent = status === 'completed' ? '☑' : status === 'in_progress' ? '◐' : '☐';
      const subject = document.createElement('span');
      subject.className = 'task-checklist-subject';
      subject.textContent = task.subject || 'Untitled task';
      row.append(mark, subject);
      els.taskChecklistList.appendChild(row);
    });
  }

  function addMessage(role, text) {
    if (role !== 'system') _showMessages();
    const row = MessageBubble.create({
      role, text,
      onEdit: (t) => useSuggestion(t),
      onRegenerate: () => _regenerate(),
      onSpeak: (t) => { /* TTS handled server-side in voice mode */ },
      onDelete: () => {},
    });
    els.canvas.appendChild(row);
    _scrollBottom();
    return row;
  }

  const VIRTUAL_THRESHOLD = 150;  // above this many messages, window-render
  const WINDOW_SIZE = 60;         // messages kept in DOM around the visible area
  let _allMessages = [];          // full message list when virtualized
  let _virtualized = false;

  function loadMessages(messages) {
    els.canvas.innerHTML = '';
    if (!messages || !messages.length) { _virtualized = false; _showWelcome(); return; }
    _showMessages();

    if (messages.length > VIRTUAL_THRESHOLD) {
      _virtualized = true;
      _allMessages = messages;
      _renderWindow(messages.length - WINDOW_SIZE, messages.length);
      els.canvas.onscroll = Utils.throttle(_onVirtualScroll, 150);
    } else {
      _virtualized = false;
      els.canvas.onscroll = null;
      messages.forEach(m => {
        if (m.role === 'user' || m.role === 'assistant') addMessage(m.role, m.content);
      });
    }
    _scrollBottom();
  }

  function _renderWindow(start, end) {
    els.canvas.innerHTML = '';
    if (start > 0) {
      const hint = document.createElement('div');
      hint.style.cssText = 'text-align:center;padding:8px;font-size:10px;color:var(--text-low);';
      hint.textContent = `Scroll up to load ${start} earlier message${start === 1 ? '' : 's'}…`;
      els.canvas.appendChild(hint);
    }
    _allMessages.slice(Math.max(0, start), end).forEach(m => {
      if (m.role === 'user' || m.role === 'assistant') addMessage(m.role, m.content);
    });
  }

  function _onVirtualScroll() {
    if (!_virtualized || els.canvas.scrollTop > 40) return;
    // Near top: grow the window backwards by another WINDOW_SIZE messages.
    const currentCount = els.canvas.querySelectorAll('.bubble-row').length;
    const newStart = Math.max(0, _allMessages.length - currentCount - WINDOW_SIZE);
    if (newStart === 0 && currentCount >= _allMessages.length) return;
    const prevHeight = els.canvas.scrollHeight;
    _renderWindow(newStart, _allMessages.length);
    els.canvas.scrollTop = els.canvas.scrollHeight - prevHeight;
  }

  function _scrollBottom() {
    requestAnimationFrame(() => { els.canvas.scrollTop = els.canvas.scrollHeight; });
  }

  function _setThinking(active) {
    State.set('thinking', active);
    els.thinking.innerHTML = active ? '<span class="dots">Thinking</span>' : '';
  }

  function _setProcessing(active) {
    document.querySelector('.chat-composer').classList.toggle('processing', active);
    els.sendBtn.style.display = active ? 'none' : '';
    els.voiceBtn.style.display = active ? 'none' : '';
    els.stopBtn.style.display = active ? '' : 'none';
  }

  let _lastUserText = '';

  function _submit() {
    if (_generationInFlight) return;
    const text = els.input.value.trim();
    if (!text) return;
    els.input.value = '';
    els.input.style.height = 'auto';
    _send(text);
  }

  async function _send(text) {
    if (_generationInFlight) return;
    _generationInFlight = true;
    _toolBuf = [];
    _lastUserText = text;
    let chatId = State.get('currentChatId');
    if (!chatId) {
      const data = await Api.chat.create();
      chatId = data.id;
      await Api.chat.restore(chatId);
      State.set('currentChatId', chatId);
      WS.emit('select_chat', { chat_id: chatId });
      SidebarPanel.refreshChats(chatId);
      ContextUsage.refresh();
    }
    addMessage('user', text);
    WS.sendChatMessage(text, chatId, ComposerTools.getOptions());
    ComposerTools.afterSend();
  }

  function _regenerate() {
    if (_generationInFlight) return;
    if (_lastUserText) _send(_lastUserText);
  }

  function _onStreamChunk(data) {
    if (!streamRow) {
      streamRow = addMessage('assistant', '');
      streamRow.setToolCalls(_toolBuf);
      streamBuf = '';
    }
    streamBuf += data.text || '';
    streamRow.updateText(streamBuf);
    streamRow.appendCaret();
    _scrollBottom();
  }

  function _onStreamEnd(data) {
    _generationInFlight = false;
    if (streamRow) {
      streamRow.updateText(data.full_text ?? streamBuf);
      streamRow.removeCaret();
      streamRow.setToolCalls(_toolBuf);
    } else if (data.full_text) {
      const row = addMessage('assistant', data.full_text);
      row.setToolCalls(_toolBuf);
    }
    streamRow = null;
    streamBuf = '';
    _toolBuf = [];
    _scrollBottom();
    SidebarPanel.refreshChats(State.get('currentChatId'));
  }

  function _onToolCall(data) {
    if (data.phase === 'start') {
      const call = {
        name: data.name,
        args: data.args,
        result: null,
        children: [],
        subagent_name: data.subagent_name || null,
      };
      if (data.subagent) {
        const parent = [..._toolBuf].reverse().find(
          tool => tool.name === 'agent' && tool.result === null
        );
        if (parent) parent.children.push(call);
        else _toolBuf.push(call);
      } else {
        _toolBuf.push(call);
      }
    } else {
      let candidates = _toolBuf;
      if (data.subagent) {
        const parent = [..._toolBuf].reverse().find(
          tool => tool.name === 'agent' && tool.result === null
        );
        if (parent) candidates = parent.children;
      }
      const entry = [...candidates].reverse().find(
        tool => tool.name === data.name && tool.result === null
      );
      if (entry) entry.result = data.result ?? '';
    }
    if (streamRow) streamRow.setToolCalls(_toolBuf);
  }

  async function newChat() {
    const data = await Api.chat.create();
    await Api.chat.restore(data.id);
    State.set('currentChatId', data.id);
    _clearTaskChecklist();
    WS.emit('select_chat', { chat_id: data.id });
    els.canvas.innerHTML = '';
    _showWelcome();
    ComposerTools.setProject(null);
    SidebarPanel.refreshChats(data.id);
    ContextUsage.refresh();
    App.showPanel('chat');
    SidebarPanel.setActive('chat');
  }

  async function openChat(chatId) {
    const data = await Api.chat.load(chatId);
    if (!data) return;
    await Api.chat.restore(chatId);
    State.set('currentChatId', chatId);
    _clearTaskChecklist();
    WS.emit('select_chat', { chat_id: chatId });
    loadMessages(data.messages || []);
    ComposerTools.setProject(data.project_id || null);
    SidebarPanel.refreshChats(chatId);
    ContextUsage.refresh();
    App.showPanel('chat');
    SidebarPanel.setActive('chat');
  }

  async function renameChat(chatId, newTitle) {
    await Api.patch(`/api/chats/${chatId}`, { title: newTitle }).catch(() => {});
    SidebarPanel.refreshChats(State.get('currentChatId'));
  }

  async function deleteChat(chatId) {
    const ok = await Modal.confirm('Delete chat?', 'This cannot be undone.');
    if (!ok) return;
    // Backend has no explicit delete route in api_chat.py yet; guard gracefully.
    try { await Api.del(`/api/chats/${chatId}`); } catch { /* not implemented server-side */ }
    if (State.get('currentChatId') === chatId) newChat();
    else SidebarPanel.refreshChats(State.get('currentChatId'));
  }

  return {
    init, addMessage, loadMessages, useSuggestion,
    newChat, openChat, renameChat, deleteChat,
  };
})();