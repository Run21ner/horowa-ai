function applyAnimationSettings(cfg = {}) {
  const saved = cfg.animations || {};
  const systemDefault = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const enabled = (key, fallback = systemDefault) =>
    typeof saved[key] === 'boolean' ? saved[key] : fallback;
  const settings = {
    anim_global: enabled('anim_global'),
    anim_panels: enabled('anim_panels'),
    anim_chat: enabled('anim_chat', enabled('anim_message_fade')),
    anim_buttons: enabled('anim_buttons'),
    anim_lists: enabled('anim_lists'),
    anim_modals: enabled('anim_modals'),
    anim_voice: enabled('anim_voice'),
    anim_shimmer: enabled('anim_shimmer'),
    anim_speed: ['slow', 'normal', 'fast'].includes(saved.anim_speed) ? saved.anim_speed : 'normal',
  };
  const body = document.body;
  body.classList.toggle('no-anim', !settings.anim_global);
  [
    ['panels', settings.anim_panels],
    ['chat', settings.anim_chat],
    ['buttons', settings.anim_buttons],
    ['lists', settings.anim_lists],
    ['modals', settings.anim_modals],
    ['voice', settings.anim_voice],
    ['shimmer', settings.anim_shimmer],
  ].forEach(([category, on]) => body.classList.toggle(`no-anim-${category}`, !on));
  body.style.setProperty('--anim-speed', { slow: '1.5', normal: '1', fast: '0.7' }[settings.anim_speed]);
  body.classList.add('animations-ready');

  if (typeof VoiceModePanel !== 'undefined') {
    VoiceModePanel.setAnimationsEnabled(settings.anim_global && settings.anim_voice);
  }
  if (!settings.anim_global || !settings.anim_panels) {
    document.querySelectorAll('.panel.exiting').forEach(panel => panel.classList.remove('exiting'));
  }
  return settings;
}

const SettingsAnimations = (() => {
  const CATEGORIES = [
    ['Panels', [['anim_panels', 'Panel transitions']]],
    ['Chat messages', [['anim_chat', 'Messages, typing, and composer']]],
    ['Buttons & hover', [['anim_buttons', 'Button, switch, and tab motion']]],
    ['Cards & lists', [['anim_lists', 'Sidebar, cards, and menu motion']]],
    ['Modals & toasts', [['anim_modals', 'Dialog and notification motion']]],
    ['Voice orb', [['anim_voice', 'Orb and transcript motion']]],
    ['Loading shimmer', [['anim_shimmer', 'Loading placeholders']]],
  ];

  function _defaultSettings() {
    const enabled = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    return {
      anim_global: enabled,
      anim_panels: enabled,
      anim_chat: enabled,
      anim_buttons: enabled,
      anim_lists: enabled,
      anim_modals: enabled,
      anim_voice: enabled,
      anim_shimmer: enabled,
      anim_speed: 'normal',
    };
  }

  function _effectiveSettings(saved) {
    const defaults = _defaultSettings();
    const effective = { ...defaults };
    Object.keys(defaults).forEach(key => {
      if (saved[key] !== undefined && saved[key] !== null) effective[key] = saved[key];
    });
    if (typeof saved.anim_chat !== 'boolean' && typeof saved.anim_message_fade === 'boolean') {
      effective.anim_chat = saved.anim_message_fade;
    }
    Object.keys(effective).forEach(key => {
      if (key !== 'anim_speed' && typeof effective[key] !== 'boolean') {
        effective[key] = _defaultSettings()[key];
      }
    });
    if (!['slow', 'normal', 'fast'].includes(effective.anim_speed)) effective.anim_speed = 'normal';
    return effective;
  }

  function render(ctx) {
    const body = ctx.card('Animations', 'Toggle visual effects across the app.');
    const anims = _effectiveSettings(ctx.getCfg().animations || {});

    function addSwitch(parent, key, label) {
      const row = document.createElement('div');
      row.className = 'animation-setting-row';
      const text = document.createElement('span');
      text.textContent = label;
      const sw = document.createElement('button');
      sw.type = 'button';
      sw.className = `switch ${anims[key] ? 'on' : ''}`;
      sw.setAttribute('role', 'switch');
      sw.setAttribute('aria-checked', String(Boolean(anims[key])));
      sw.setAttribute('aria-label', label);
      sw.addEventListener('click', () => {
        anims[key] = !anims[key];
        sw.classList.toggle('on', anims[key]);
        sw.setAttribute('aria-checked', String(anims[key]));
        applyAnimationSettings({ animations: anims });
      });
      row.append(text, sw);
      parent.appendChild(row);
    }

    addSwitch(body, 'anim_global', 'All animations');
    CATEGORIES.forEach(([title, entries]) => {
      const group = document.createElement('section');
      group.className = 'animation-setting-group';
      const heading = document.createElement('h4');
      heading.textContent = title;
      group.appendChild(heading);
      entries.forEach(([key, label]) => addSwitch(group, key, label));
      body.appendChild(group);
    });

    const speedRow = document.createElement('label');
    speedRow.className = 'animation-setting-row animation-speed-row';
    speedRow.innerHTML = '<span>Speed</span>';
    const speed = document.createElement('select');
    speed.setAttribute('aria-label', 'Animation speed');
    speed.innerHTML = '<option value="slow">Slow</option><option value="normal">Normal</option><option value="fast">Fast</option>';
    speed.value = anims.anim_speed;
    speed.addEventListener('change', () => {
      anims.anim_speed = speed.value;
      applyAnimationSettings({ animations: anims });
    });
    speedRow.appendChild(speed);
    body.appendChild(speedRow);
    applyAnimationSettings({ animations: anims });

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
