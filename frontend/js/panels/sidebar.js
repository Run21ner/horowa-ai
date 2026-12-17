/* panels/sidebar.js — nav switching, expand/collapse, chat history list */

const SidebarPanel = (() => {

  let els = {};

  function init() {
    els = {
      root:        document.getElementById('sidebar'),
      appRoot:     document.getElementById('app-root'),
      toggleBtn:   document.getElementById('sidebar-toggle'),
      newChatBtn:  document.getElementById('new-chat-btn'),
      history:     document.getElementById('chat-history'),
      navItems:    document.querySelectorAll('.nav-item'),
    };

    els.toggleBtn.addEventListener('click', toggle);
    els.newChatBtn.addEventListener('click', () => ChatPanel.newChat());

    els.navItems.forEach(btn => {
      btn.addEventListener('click', () => navigate(btn.dataset.panel));
    });

    refreshChats();
    _pollResources();
    setInterval(_pollResources, 3000);
  }

  function toggle() {
    const expanded = !State.get('sidebarExpanded');
    State.set('sidebarExpanded', expanded);
    els.root.classList.toggle('collapsed', !expanded);
    els.appRoot.classList.toggle('sidebar-collapsed', !expanded);
  }

  function navigate(key) {
    if (key === 'voice') {
      App.enterVoiceMode();
      setActive('voice');
      return;
    }
    App.showPanel(key);
    setActive(key);
  }

  function setActive(key) {
    els.navItems.forEach(btn => {
      btn.classList.toggle('active', btn.dataset.panel === key);
    });
  }

  async function refreshChats(activeId) {
    if (activeId !== undefined) State.set('currentChatId', activeId);
    let chats = [];
    try {
      chats = await Api.chat.list();
    } catch { return; }
    State.set('chatList', chats);
    _render(chats);
  }

  async function _pollResources() {
    let stats;
    try { stats = await Api.system.stats(); } catch { return; }
    const labels = document.querySelectorAll('#resource-usage .res-label');
    labels[0].textContent = `CPU: ${stats.cpu.toFixed(1)}%`;
    labels[1].textContent = `RAM: ${stats.ram_used_gb} / ${stats.ram_total_gb} GiB`;
  }

  function _render(chats) {
    els.history.innerHTML = '';
    const activeId = State.get('currentChatId');
    chats.forEach(chat => {
      const row = document.createElement('div');
      const isActive = chat.id === activeId;
      row.style.cssText = `
        display:flex; align-items:center; height:32px; padding:0 8px;
        border-radius:6px; cursor:pointer; margin-bottom:1px;
        background:${isActive ? 'var(--surface-2)' : 'transparent'};
      `;
      const title = chat.title || 'New chat';
      row.innerHTML = `
        <span style="flex:1;font-size:11px;color:${isActive ? 'var(--accent)' : 'var(--text-med)'};
              overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
          ${Utils.escapeHtml(Utils.truncate(title, 26))}
        </span>
        <button class="chat-menu-btn" style="font-size:12px;font-weight:700;color:var(--text-low);width:20px;">⋮</button>
      `;
      row.addEventListener('click', (e) => {
        if (e.target.closest('.chat-menu-btn')) return;
        ChatPanel.openChat(chat.id);
      });
      row.querySelector('.chat-menu-btn').addEventListener('click', (e) => {
        e.stopPropagation();
        _openChatMenu(chat, row);
      });
      row.addEventListener('mouseenter', () => { if (!isActive) row.style.background = 'var(--surface-3)'; });
      row.addEventListener('mouseleave', () => { if (!isActive) row.style.background = 'transparent'; });
      els.history.appendChild(row);
    });
  }

  function _openChatMenu(chat, anchorEl) {
    const menu = document.createElement('div');
    menu.className = 'chat-history-menu';
    menu.style.cssText = `
      position: fixed; background: var(--surface-2); border: 1px solid var(--border);
      border-radius: 8px; padding: 4px; z-index: 1000; min-width: 120px;
      box-shadow: 0 8px 24px rgba(0,0,0,0.4);
    `;
    const rect = anchorEl.getBoundingClientRect();
    menu.style.left = `${rect.left}px`;
    menu.style.top = `${rect.bottom + 4}px`;

    const mkItem = (label, fn) => {
      const b = document.createElement('button');
      b.textContent = label;
      b.style.cssText = 'display:block;width:100%;text-align:left;padding:6px 10px;font-size:11px;color:var(--text-hi);border-radius:4px;';
      b.addEventListener('mouseenter', () => b.style.background = 'var(--border)');
      b.addEventListener('mouseleave', () => b.style.background = 'transparent');
      b.addEventListener('click', () => { menu.remove(); fn(); });
      menu.appendChild(b);
    };

    mkItem('Rename', async () => {
      const newTitle = await Modal.prompt('Rename chat', 'New title', chat.title || '');
      if (newTitle) ChatPanel.renameChat(chat.id, newTitle);
    });
    mkItem('Delete', () => ChatPanel.deleteChat(chat.id));

    document.body.appendChild(menu);
    setTimeout(() => {
      document.addEventListener('click', function close() {
        menu.remove();
        document.removeEventListener('click', close);
      }, { once: true });
    }, 0);
  }

  return { init, toggle, navigate, setActive, refreshChats };
})();
