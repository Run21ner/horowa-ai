const PermissionMode = (() => {
  const MODES = [
    ['auto', '◐ Auto', 'Asks only for dangerous actions'],
    ['ask_all', '✋ Ask every time', 'You approve every tool call'],
    ['allow_all', '⚡ Allow all', 'Never asks'],
  ];
  let btn, idx = 0;

  function _render() {
    btn.textContent = MODES[idx][1];
    btn.title = MODES[idx][2] + ' (click to switch)';
    btn.style.color = MODES[idx][0] === 'allow_all' ? 'var(--red)' : '';
  }

  async function init() {
    btn = document.getElementById('perm-mode-btn');
    try {
      const response = await Api.get('/api/permissions');
      idx = Math.max(0, MODES.findIndex(mode => mode[0] === response.mode));
    } catch {}
    _render();

    btn.addEventListener('click', async () => {
      const previous = idx;
      idx = (idx + 1) % MODES.length;
      if (MODES[idx][0] === 'allow_all' &&
          !(await Modal.confirm('Allow all tool calls?', 'The AI will run tools without asking.'))) {
        idx = previous;
        return;
      }
      _render();
      try {
        await Api.post('/api/permissions', { mode: MODES[idx][0] });
      } catch {
        idx = previous;
        _render();
      }
    });
  }

  return { init };
})();