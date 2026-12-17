const ComposerTools = (() => {
  let attachments = [], project = null, webSearch = false;   // project = {id, name}
  let els = {};
  const $ = (id) => document.getElementById(id);

  function init() {
    els = {
      plus: $('plus-btn'), menu: $('plus-menu'), file: $('file-input'),
      chips: $('composer-chips'), tick: $('search-tick'),
    };
    els.plus.addEventListener('click', (e) => {
      e.stopPropagation();
      els.menu.classList.toggle('open');
    });
    document.addEventListener('click', (e) => {
      if (!els.menu.contains(e.target)) {
        els.menu.classList.remove('open');
        $('project-list').classList.remove('open');
      }
    });
    els.menu.addEventListener('click', (e) => {
      const act = e.target.closest('[data-act]')?.dataset.act;
      if (!act) return;
      if (act === 'project') { _toggleProjectList(); return; }
      els.menu.classList.remove('open');
      if (act === 'files') els.file.click();
      else if (act === 'search') { webSearch = !webSearch; _render(); }
    });
    els.file.addEventListener('change', async () => {
      for (const file of els.file.files) await _upload(file);
      els.file.value = '';
    });
    _render();
  }

  async function _upload(file) {
    const form = new FormData();
    form.append('file', file);
    try {
      const response = await fetch('/api/upload', {
        method: 'POST', headers: Api.authHeaders(), body: form,
      });
      if (!response.ok) throw new Error(response.status);
      const data = await response.json();
      attachments.push({ id: data.id, name: data.name });
      _render();
    } catch {
      Toast.show('error', 'Upload failed', file.name);
    }
  }

  async function _toggleProjectList() {
    const box = $('project-list');
    if (box.classList.toggle('open') === false) return;
    let items = [];
    try { items = await Api.get('/api/projects'); } catch {}
    box.replaceChildren();
    if (!items.length) { box.textContent = 'No projects yet'; return; }
    items.forEach(p => {
      const b = document.createElement('button');
      b.type = 'button'; b.textContent = '▣ ' + p.name;
      b.addEventListener('click', (e) => {
        e.stopPropagation();
        project = { id: p.id, name: p.name };
        box.classList.remove('open'); els.menu.classList.remove('open'); _render();
      });
      box.appendChild(b);
    });
  }

  async function setProject(id) {
    project = null;
    if (id) {
      try {
        const p = (await Api.get('/api/projects')).find(x => x.id === id);
        if (p) project = { id: p.id, name: p.name };
      } catch {}
    }
    _render();
  }

  function _chip(label, onRemove) {
    const chip = document.createElement('span');
    chip.className = 'chip';
    const text = document.createElement('span');
    text.textContent = label;
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.textContent = '✕';
    remove.title = `Remove ${label}`;
    remove.addEventListener('click', onRemove);
    chip.append(text, remove);
    return chip;
  }

  function _render() {
    els.tick.textContent = webSearch ? '✓' : '';
    els.chips.replaceChildren();
    if (webSearch) els.chips.appendChild(_chip('🌐 Web search', () => {
      webSearch = false;
      _render();
    }));
    if (project) els.chips.appendChild(_chip('📁 ' + project.name, () => {
      project = null;
      _render();
    }));
    attachments.forEach(attachment => els.chips.appendChild(_chip('📎 ' + attachment.name, () => {
      attachments = attachments.filter(item => item !== attachment);
      _render();
    })));
    window.dispatchEvent(new Event('context-options-changed'));
  }

  const getOptions = () => ({
    web_search: webSearch,
    project_id: project?.id || null,
    attachments: attachments.map(attachment => attachment.id),
  });
  const afterSend = () => { attachments = []; _render(); };
  return { init, getOptions, afterSend, setProject };
})();