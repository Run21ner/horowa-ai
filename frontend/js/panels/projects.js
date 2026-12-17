const ProjectsPanel = (() => {
  let host;

  async function _pickPath() {
    const api = window.pywebview?.api;
    return api?.pick_folder ? api.pick_folder() : Modal.prompt('Project folder', 'Full folder path');
  }

  async function _create() {
    const name = await Modal.prompt('New project', 'Project name');
    if (!name) return;
    const path = await _pickPath();
    if (!path) return;
    try {
      const r = await Api.post('/api/projects', { name, path });
      if (!r.success) Toast.show('error', 'Could not create project', r.error);
    } catch {}
    refresh();
  }

  async function refresh() {
    const showSkeletons = !host.children.length;
    if (showSkeletons) {
      host.classList.add('skeleton-list');
      host.innerHTML = '<div class="skeleton-card"></div><div class="skeleton-card"></div><div class="skeleton-card"></div>';
    }
    let items = [];
    try { items = await Api.get('/api/projects'); } catch {}
    host.innerHTML = '';
    host.classList.remove('skeleton-list');
    if (!items.length) {
      host.innerHTML = '<p class="status-text">No projects yet. Create one and point it at a folder.</p>';
      return;
    }
    items.forEach(p => {
      const card = document.createElement('div');
      card.className = 'settings-card card';
      card.innerHTML = `
        <div style="font-size:13px;font-weight:700;color:var(--accent);">${Utils.escapeHtml(p.name)}</div>
        <div style="font-size:10px;color:var(--text-low);margin:2px 0 10px;">${Utils.escapeHtml(p.path)}</div>
        <div style="display:flex;gap:6px;"></div>`;
      const row = card.lastElementChild;
      const open = document.createElement('button');
      open.className = 'primary-btn';
      open.textContent = 'New chat in project';
      open.addEventListener('click', async () => {
        await ChatPanel.newChat();
        await ComposerTools.setProject(p.id);
      });
      const del = document.createElement('button');
      del.className = 'danger-btn';
      del.textContent = 'Delete';
      del.addEventListener('click', async () => {
        if (!(await Modal.confirm('Delete project?', 'Only the link is removed. Your folder is untouched.'))) return;
        try { await Api.del('/api/projects/' + p.id); } catch {}
        refresh();
      });
      row.append(open, del);
      host.appendChild(card);
    });
  }

  function init() {
    host = document.getElementById('projects-list');
    document.getElementById('new-project-btn').addEventListener('click', _create);
  }

  return { init, refresh };
})();