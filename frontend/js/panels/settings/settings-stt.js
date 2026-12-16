const SettingsSTT = (() => {
  function render(ctx) {
    const body = ctx.card('Speech-to-Text', 'Used by the mic button in the chat textbox.');

    let currentMode = 'local';
    const modeRow = document.createElement('div');
    modeRow.style.cssText = 'display:flex;gap:6px;margin-bottom:8px;';
    body.appendChild(modeRow);

    function renderModeButtons() {
      modeRow.innerHTML = '';
      [['local', 'Local (private)'], ['cloud', 'Cloud']].forEach(([id, label]) => {
        const active = currentMode === id;
        const btn = document.createElement('button');
        btn.textContent = label;
        btn.style.cssText = `
          height:32px;padding:0 12px;border-radius:8px;font-size:10px;font-weight:700;
          border:1px solid var(--accent);
          background:${active ? 'var(--accent)' : 'transparent'};
          color:${active ? '#001014' : 'var(--text-med)'};
        `;
        btn.addEventListener('click', async () => {
          currentMode = id;
          renderModeButtons();
          try {
            await Api.stt.saveSettings({ stt_mode: id });
            Toast.show('success', `Speech-to-text set to ${label}`);
          } catch {}
        });
        modeRow.appendChild(btn);
      });
    }

    const note = document.createElement('p');
    note.style.cssText = 'font-size:10px;color:var(--text-low);margin-bottom:10px;';
    note.textContent = 'Local runs fully offline (Vosk or your own model) — full privacy. ' +
      'Cloud uses Google Speech Recognition, needs internet, and your audio may be used to train their models.';
    body.appendChild(note);

    const modelLabel = document.createElement('div');
    modelLabel.style.cssText = 'font-size:10px;color:var(--text-low);margin-bottom:4px;';
    modelLabel.textContent = 'Local model';
    body.appendChild(modelLabel);

    const modelSelect = document.createElement('select');
    modelSelect.style.cssText = 'width:100%;margin-bottom:8px;';
    body.appendChild(modelSelect);

    const uploadRow = document.createElement('div');
    uploadRow.style.cssText = 'display:flex;gap:6px;';
    const fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = '.zip';
    fileInput.style.flex = '1';
    const uploadBtn = document.createElement('button');
    uploadBtn.className = 'ghost-btn';
    uploadBtn.textContent = '⬆ Upload model (.zip)';
    uploadRow.appendChild(fileInput);
    uploadRow.appendChild(uploadBtn);
    body.appendChild(uploadRow);
    const hint = document.createElement('p');
    hint.style.cssText = 'font-size:9px;color:var(--text-low);margin-top:4px;';
    hint.textContent = 'Any offline STT model in Vosk format (zipped folder with am/, conf/, graph/).';
    body.appendChild(hint);

    const status = document.createElement('p');
    status.className = 'status-text';
    status.style.marginTop = '6px';
    body.appendChild(status);

    let modelPaths = {};   // name -> absolute path, for the select

    async function refresh(selectName) {
      let data;
      try { data = await Api.stt.getSettings(); } catch { return; }
      currentMode = data.stt_mode || 'local';
      renderModeButtons();

      modelPaths = {};
      modelSelect.innerHTML = '<option value="">Default (bundled Vosk model)</option>';
      (data.custom_models || []).forEach(m => {
        modelPaths[m.name] = m.path;
        const opt = document.createElement('option');
        opt.value = m.name;
        opt.textContent = m.name;
        modelSelect.appendChild(opt);
      });

      const currentPath = data.custom_model_path || '';
      const currentName = selectName ?? Object.keys(modelPaths).find(n => modelPaths[n] === currentPath);
      if (currentName) modelSelect.value = currentName;
    }

    modelSelect.addEventListener('change', async () => {
      const name = modelSelect.value;
      const path = name ? modelPaths[name] : '';
      try {
        await Api.stt.saveSettings({ custom_model_path: path });
        status.textContent = '✓ Model selection saved';
        status.style.color = 'var(--green)';
      } catch {
        status.textContent = '⚠ Save failed';
        status.style.color = 'var(--red)';
      }
    });

    uploadBtn.addEventListener('click', async () => {
      const file = fileInput.files[0];
      if (!file) {
        status.textContent = 'Choose a .zip file first.';
        status.style.color = 'var(--orange)';
        return;
      }
      uploadBtn.disabled = true;
      status.textContent = '⟳ Uploading & extracting…';
      status.style.color = 'var(--orange)';
      try {
        const res = await Api.stt.uploadModel(file);
        if (res.success) {
          status.textContent = `✓ ${res.name} installed and selected`;
          status.style.color = 'var(--green)';
          await refresh(res.name);
          await Api.stt.saveSettings({ custom_model_path: res.path });
        } else {
          status.textContent = `⚠ ${res.error || 'Upload failed'}`;
          status.style.color = 'var(--red)';
        }
      } catch {
        status.textContent = '⚠ Upload failed';
        status.style.color = 'var(--red)';
      }
      uploadBtn.disabled = false;
    });

    refresh();
  }

  return { render };
})();
