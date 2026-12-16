const SettingsAnimations = (() => {
  const ANIM_KEYS = [
    ['anim_global',        'All animations'],
    ['anim_sphere',        'Sphere animation'],
    ['anim_ripple',        'Sonar ripple rings'],
    ['anim_message_fade',  'Message fade-in'],
    ['anim_button_pulse',  'Button pulse on click'],
    ['anim_thinking_scan', 'Thinking scan line'],
    ['anim_status_flash',  'Status bar flash'],
  ];

  function render(ctx) {
    const body = ctx.card('Animations', 'Toggle visual effects across the app.');
    const anims = { ...(ctx.getCfg().animations || {}) };

    ANIM_KEYS.forEach(([key, label]) => {
      const row = document.createElement('div');
      row.style.cssText = 'display:flex;justify-content:space-between;align-items:center;padding:4px 0;';
      const on = anims[key] !== false;
      row.innerHTML = `<span style="font-size:11px;color:#ddd;">${Utils.escapeHtml(label)}</span>`;
      const sw = document.createElement('div');
      sw.className = `switch ${on ? 'on' : ''}`;
      sw.addEventListener('click', () => {
        anims[key] = !sw.classList.contains('on');
        sw.classList.toggle('on');
      });
      row.appendChild(sw);
      body.appendChild(row);
    });

    const status = document.createElement('p');
    status.className = 'status-text';
    status.style.margin = '8px 0';
    body.appendChild(status);

    const saveBtn = document.createElement('button');
    saveBtn.className = 'primary-btn';
    saveBtn.textContent = '✓ Save';
    saveBtn.addEventListener('click', async () => {
      try {
        await Api.settings.save({ animations: anims });
        const cfg = ctx.getCfg();
        cfg.animations = anims;
        ctx.setCfg(cfg);
        document.body.classList.toggle('no-anim',
          anims.anim_message_fade === false || anims.anim_global === false);
        status.textContent = '✓ Saved';
        status.style.color = 'var(--green)';
      } catch {
        status.textContent = '⚠ Save failed';
        status.style.color = 'var(--red)';
      }
    });
    body.appendChild(saveBtn);
  }

  return { render };
})();
