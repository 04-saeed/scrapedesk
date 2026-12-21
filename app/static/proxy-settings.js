'use strict';

async function proxySettingsPage(id) {
  const saved = await api('/proxy/settings');
  if (id !== pageId) return;
  const label = (text, control) => h('label', { class: 'labeled' }, h('span', { text }), control);
  const check = (control, text) => h('label', { class: 'check' }, control, text);
  const input = (value, min, max, step = 1) => h('input', { type: 'number', min, max, value, step, required: step === 1 });
  const mode = h('select', { value: saved.mode }, h('option', { value: 'direct', text: 'Direct connections only' }),
    h('option', { value: 'environment', text: 'Use PROXY_URL from .env' }),
    h('option', { value: 'custom', text: 'Custom public proxy' }),
    h('option', { value: 'dataimpulse', text: 'DataImpulse' }));
  const scheme = h('select', { value: saved.scheme }, h('option', { value: 'https', text: 'HTTPS' }),
    h('option', { value: 'http', text: 'HTTP' }));
  const host = h('input', { maxlength: 253, value: saved.host });
  const port = input(saved.port, 1, 65535);
  const username = h('input', { maxlength: 250, autocomplete: 'off' });
  const password = h('input', { type: 'password', autocomplete: 'new-password', maxlength: 512 });
  const country = h('input', { maxlength: 2, value: saved.country, placeholder: 'Two-letter code' });
  const session = h('input', { maxlength: 32, autocomplete: 'off', placeholder: 'Optional fixed session ID' });
  const timeout = input(saved.timeout, 1, 120), budget = input(saved.budget_mb, 0, 102400);
  const rate = input(saved.usd_per_gb, 0, 100000, 'any');
  const authorized = h('input', { type: 'checkbox' }), insecure = h('input', { type: 'checkbox' });
  const custom = h('div', { class: 'grid' }, label('Proxy protocol', scheme), label('Hostname', host), label('Port', port));
  const region = h('div', { class: 'step-body' },
    h('p', { class: 'hint', text: 'Uses gw.dataimpulse.com on HTTP port 823 with your existing account. Provide the base login without targeting parameters.' }),
    h('div', { class: 'grid' }, label('Authorized country', country), label('Session ID', session)));
  const consent = check(insecure, 'I understand a plain HTTP proxy can expose its login in transit.');
  const credentials = h('div', { class: 'step-body' },
    h('div', { class: 'grid' }, label('Proxy username', username), label('Proxy password', password)),
    saved.has_login && h('p', { class: 'hint', text: 'Enter your credentials again when saving. Blank values remove a custom login.' }),
    saved.has_session && h('p', { class: 'hint', text: 'A fixed session is saved. Re-enter its ID to retain it.' }),
    consent, check(authorized, 'I have permission to use this route and will respect site restrictions and rate limits.'));
  const limits = h('div', { class: 'step-body' },
    h('div', { class: 'grid' }, label('Timeout in seconds', timeout), label('Budget per job in MiB', budget),
      label('USD per GB', rate)),
    h('p', { class: 'hint', text: 'Zero budget uses the normal run limit. Leave price blank for unknown. Download counts are estimates and can differ from billed traffic.' }));
  const test = h('button', { type: 'button', class: 'btn', disabled: !saved.configured, text: 'Test saved proxy',
    onclick: () => busy(test, 'Testing…', async () => {
      if (!confirm('Ask the saved proxy to open a tunnel to example.org on port 443? Provider fees may apply.')) return;
      await api('/proxy/test?confirmed=true', { method: 'POST' });
      if (id === pageId) await proxySettingsPage(id);
    }) });
  const save = h('button', { type: 'submit', class: 'btn primary', text: 'Save proxy settings' });
  function update() {
    custom.hidden = mode.value !== 'custom';
    region.hidden = mode.value !== 'dataimpulse';
    credentials.hidden = custom.hidden && region.hidden;
    limits.hidden = mode.value === 'direct';
    consent.hidden = region.hidden && scheme.value !== 'http';
    for (const section of [custom, region, limits, credentials]) {
      for (const el of section.querySelectorAll('input, select')) el.disabled = section.hidden;
    }
    host.required = !custom.hidden;
    authorized.required = !credentials.hidden;
    username.required = password.required = !region.hidden;
  }
  mode.onchange = () => {
    username.value = password.value = session.value = '';
    authorized.checked = insecure.checked = false;
    if (mode.value === 'custom') { host.value = ''; scheme.value = 'https'; port.value = '443'; }
    update();
  };
  scheme.onchange = update;
  update();
  const form = h('form', { class: 'sheet step-body', oninput: () => { test.disabled = true; }, onsubmit: e => {
    e.preventDefault();
    busy(save, 'Saving…', async () => {
      const body = { mode: mode.value, timeout: Number(timeout.value), budget_mb: Number(budget.value),
        usd_per_gb: rate.value === '' ? null : Number(rate.value) };
      if (!custom.hidden) Object.assign(body, { host: host.value.trim(), port: Number(port.value), scheme: scheme.value });
      if (!region.hidden) Object.assign(body, { session: session.value.trim(), country: country.value.trim() });
      if (!credentials.hidden) Object.assign(body, { username: username.value, password: password.value,
        authorized: authorized.checked, allow_plain_http: insecure.checked });
      const next = await api('/proxy/settings', { method: 'PUT', body });
      password.value = '';
      meta.proxy_configured = next.configured;
      if (id === pageId) { await proxySettingsPage(id); toast('Proxy settings saved.'); }
    });
  } }, label('Connection route', mode), custom, region, credentials, limits,
    h('div', { class: 'actions' }, save, test));
  const health = saved.health;
  view.replaceChildren(h('h1', { text: 'Proxy settings' }),
    h('p', { text: 'Only scrapers with proxy use enabled use this route. Disabling a required proxy stops those jobs until you edit their loading options.' }),
    h('p', { role: 'status', class: health && !health.ok ? 'notice bad' : 'hint', text: health ?
      `${health.message} · ${health.milliseconds} ms · ${when(health.at)}` :
      saved.configured ? 'Configured. No saved health check.' : 'No proxy configured.' }), form);
}
