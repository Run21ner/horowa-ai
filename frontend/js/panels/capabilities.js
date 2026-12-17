/* panels/capabilities.js — Skills (SKILL.md) and Tools (.py) management */
const CapabilitiesPanel = (() => {
  let host, tab = 'skills';
  let renderId = 0;

  function init() {
    host = document.getElementById('cap-body');
    document.querySelectorAll('#cap-tabs .mp-tab').forEach(t =>
      t.addEventListener('click', () => {
        tab = t.dataset.cap;
        document.querySelectorAll('#cap-tabs .mp-tab').forEach(x => x.classList.toggle('active', x === t));
        render();
      }));
    WS.on('skill_list_changed', () => { if (State.get('currentPanel') === 'capabilities') render(); });
    render();
  }

  function refresh() { render(); }
  function render() {
    const id = ++renderId;
    tab === 'skills' ? _renderSkills(id) : _renderTools(id);
  }

  // ── helpers ──────────────────────────────────────────────
  function _card(title, subtitle) {
    const c = document.createElement('div');
    c.className = 'settings-card card';
    c.innerHTML = `
      <div style="font-size:13px;font-weight:700;color:var(--accent);">${Utils.escapeHtml(title)}</div>
      ${subtitle ? `<div style="font-size:10px;color:var(--text-low);margin-top:2px;">${Utils.escapeHtml(subtitle)}</div>` : ''}
      <div class="cb" style="margin-top:10px;"></div>`;
    host.appendChild(c);
    return c.querySelector('.cb');
  }

  function _btn(cls, text, fn) {
    const b = document.createElement('button');
    b.className = cls; b.textContent = text; b.addEventListener('click', fn);
    return b;
  }

  function _pick(kind) {
    const api = window.pywebview?.api;
    const fn = kind === 'folder' ? api?.pick_folder : api?.pick_file;
    return fn ? fn() : Promise.resolve(null);   // plain browser: type the path instead
  }

  function _status(body) {
    const p = document.createElement('p');
    p.className = 'status-text'; p.style.marginTop = '6px';
    body.appendChild(p);
    return (msg, color) => { p.textContent = msg; p.style.color = color || 'var(--text-med)'; };
  }

  function _locationRow(body, value, onApply, setStatus) {
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:6px;';
    const input = document.createElement('input');
    input.type = 'text'; input.style.flex = '1'; input.value = value || '';
    row.appendChild(input);
    row.appendChild(_btn('ghost-btn', 'Browse', async () => {
      const p = await _pick('folder'); if (p) input.value = p;
    }));
    row.appendChild(_btn('primary-btn', 'Apply', () => onApply(input.value.trim())));
    body.appendChild(row);
  }

  // ── Skills (SKILL.md) ────────────────────────────────────
  async function _renderSkills(id) {
    host.innerHTML = '';
    let loc = {}, skills = [];
    try { loc = await Api.get('/api/skills/md/location'); } catch {}
    if (id !== renderId) return;
    try { skills = await Api.get('/api/skills/md'); } catch {}
    if (id !== renderId) return;

    const lb = _card('Skills folder', 'Each skill is a subfolder containing a SKILL.md file.');
    const setSt = _status(lb);
    _locationRow(lb, loc.path, async (path) => {
      if (!path) return setSt('Enter a folder path.', 'var(--red)');
      try {
        await Api.post('/api/skills/md/location', { path });
        setSt('✓ Location updated', 'var(--green)');
        _renderSkills();
      } catch { setSt('⚠ Failed', 'var(--red)'); }
    });
    lb.appendChild(_btn('ghost-btn', 'Rescan', async () => {
      try { await Api.post('/api/skills/md/rescan'); _renderSkills(); } catch {}
    }));
    lb.lastChild.style.marginTop = '8px';

    const sb = _card('Installed skills', 'Use with /skill-name, or by mentioning its keywords.');
    if (!skills.length) {
      sb.innerHTML = '<p class="status-text">No skills found. Create <code>my-skill/SKILL.md</code> in the folder above.</p>';
      return;
    }
    skills.forEach(s => {
      const row = document.createElement('div');
      row.style.cssText = 'padding:8px 10px;background:var(--surface-3);border-radius:8px;margin-bottom:6px;';
      row.innerHTML = `
        <div style="font-size:12px;font-weight:700;color:var(--accent);">/${Utils.escapeHtml(s.name)}</div>
        <div style="font-size:10px;color:var(--text-med);margin-top:2px;">${Utils.escapeHtml(s.description || '')}</div>
        ${s.keywords?.length ? `<div style="font-size:9px;color:var(--text-low);margin-top:4px;">keywords: ${Utils.escapeHtml(s.keywords.join(', '))}</div>` : ''}`;
      sb.appendChild(row);
    });
  }

  // ── Tools (.py) ──────────────────────────────────────────
  async function _renderTools(id) {
    host.innerHTML = '';
    let cfg = {}, tools = [];
    try { cfg = await Api.settings.get(); } catch {}
    if (id !== renderId) return;
    try { tools = await Api.skills.list(); } catch {}
    if (id !== renderId) return;

    const lb = _card('Tools folder', 'Python files the AI can call. Write and run tools ask for permission first.');
    const setSt = _status(lb);
    _locationRow(lb, cfg.skills_dir || 'tools', async (path) => {
      if (!path) return setSt('Enter a folder path.', 'var(--red)');
      try {
        await Api.settings.save({ skills_dir: path });
        await Api.skills.rescan();
        setSt('✓ Location updated', 'var(--green)');
        _renderTools();
      } catch { setSt('⚠ Failed', 'var(--red)'); }
    });

    const actions = document.createElement('div');
    actions.style.cssText = 'display:flex;gap:6px;margin-top:8px;';
    actions.appendChild(_btn('ghost-btn', '⊕ Import tool (.py)', async () => {
      let path = await _pick('file');
      if (!path) path = await Modal.prompt('Import tool', 'Full path to a .py tool file');
      if (!path) return;
      try { await Api.skills.import(path); setSt('✓ Imported', 'var(--green)'); _renderTools(); }
      catch { setSt('⚠ Import failed', 'var(--red)'); }
    }));
    actions.appendChild(_btn('ghost-btn', 'Rescan', async () => {
      try { await Api.skills.rescan(); _renderTools(); } catch {}
    }));
    lb.appendChild(actions);

    const tb = _card(`Installed tools (${tools.length})`);
    if (!tools.length) { tb.innerHTML = '<p class="status-text">No tools found.</p>'; return; }

    tools.forEach(t => {
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;align-items:center;gap:10px;padding:8px 10px;background:var(--surface-3);border-radius:8px;margin-bottom:6px;';
      const sw = document.createElement('div');
      sw.className = `switch ${t.enabled ? 'on' : ''}`;
      if (t.error) sw.style.opacity = '0.4';
      sw.addEventListener('click', async () => {
        if (t.error) return;
        const enabled = !sw.classList.contains('on');
        sw.classList.toggle('on');
        try { await Api.skills.setEnabled(t.fname, enabled); } catch { sw.classList.toggle('on'); }
      });
      const info = document.createElement('div');
      info.style.flex = '1';
      info.innerHTML = `
        <div style="font-size:12px;font-weight:700;color:${t.error ? 'var(--red)' : 'var(--accent)'};">
          ${Utils.escapeHtml(t.name)}
          ${t.approval_required ? '<span style="font-size:9px;color:var(--orange);margin-left:6px;">asks permission</span>' : ''}
        </div>
        <div style="font-size:10px;color:var(--text-med);">${Utils.escapeHtml(t.error ? 'Failed to load: ' + t.error : (t.description || ''))}</div>
        <div style="font-size:9px;color:var(--text-low);">${Utils.escapeHtml(t.fname)}</div>`;
      row.appendChild(sw); row.appendChild(info);
      tb.appendChild(row);
    });
  }

  return { init, refresh };
})();