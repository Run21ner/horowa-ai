const SettingsTimeouts = (() => {
  function render(ctx) {
    const cfg = ctx.getCfg();
    const body = ctx.card(
      'Chat API timeouts',
      'Applies to Ollama, OpenAI, and Anthropic chat requests. Read timeout is the maximum wait between response data.'
    );
    const fields = [
      { key: 'api_connect_timeout', label: 'Connection timeout (seconds)', fallback: 60, max: 3600 },
      { key: 'api_read_timeout', label: 'Read timeout (seconds)', fallback: 3600, max: 86400 },
    ];
    const inputs = {};

    fields.forEach(({ key, label, fallback, max }) => {
      const row = document.createElement('label');
      row.style.cssText = 'display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 0;font-size:11px;color:var(--text-med);';
      row.appendChild(document.createTextNode(label));

      const input = document.createElement('input');
      input.type = 'number';
      input.min = '1';
      input.max = String(max);
      input.step = '1';
      input.required = true;
      input.style.width = '110px';
      input.value = String(cfg[key] ?? fallback);
      inputs[key] = input;
      row.appendChild(input);
      body.appendChild(row);
    });

    const status = document.createElement('p');
    status.className = 'status-text';
    body.appendChild(status);

    const saveBtn = document.createElement('button');
    saveBtn.className = 'primary-btn';
    saveBtn.textContent = 'Save timeouts';
    saveBtn.addEventListener('click', async () => {
      const values = {};
      for (const { key, max } of fields) {
        const value = Number(inputs[key].value);
        if (!Number.isInteger(value) || value < 1 || value > max) {
          status.textContent = `Enter a whole number from 1 to ${max}.`;
          status.style.color = 'var(--red)';
          inputs[key].focus();
          return;
        }
        values[key] = value;
      }

      try {
        await Api.settings.save(values);
        ctx.setCfg({ ...ctx.getCfg(), ...values });
        status.textContent = '✓ Timeouts saved';
        status.style.color = 'var(--green)';
        Toast.show('success', 'Chat timeouts saved');
      } catch {
        status.textContent = '⚠ Save failed';
        status.style.color = 'var(--red)';
      }
    });
    body.appendChild(saveBtn);
  }

  return { render };
})();
