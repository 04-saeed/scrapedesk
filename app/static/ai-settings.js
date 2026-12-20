'use strict';

async function aiSettingsPage(id) {
  const settings = await api('/ai/settings');
  if (id !== pageId) return;
  const stats = settings.usage;
  const label = (text, control) => h('label', { class: 'labeled' }, h('span', { text }), control);
  const providers = { off: 'Local suggestions only', ollama: 'Ollama on this computer', compatible: 'OpenAI-compatible (.env endpoint)',
    gemini: 'Gemini', openai: 'OpenAI API', claude: 'Claude API' };
  const provider = h('select', { value: settings.provider },
    Object.entries(providers).map(([value, text]) => h('option', { value, text })));
  const model = h('input', { value: settings.model, maxlength: 150, placeholder: 'Exact installed or API model ID' });
  const key = h('input', { type: 'password', autocomplete: 'new-password', maxlength: 4096,
    placeholder: settings.has_key ? 'Leave empty to keep current key' : 'Only if required' });
  const amount = (value, max, step) => h('input', { type: 'number', min: 0, max, step, value });
  const limit = amount(settings.limit, 10000, 1);
  limit.required = true;
  const incoming = amount(settings.input_rate, 100000, 'any'), outgoing = amount(settings.output_rate, 100000, 'any');
  const stat = (text, value) => h('div', { class: 'stat' }, h('strong', { text: value }), h('span', { text }));
  const test = h('button', { type: 'button', class: 'btn', text: 'Test saved connection', disabled: !settings.enabled,
    onclick: () => busy(test, 'Testing…', async () => {
      if (!confirm('Send a synthetic example to the saved service? This uses one request and may incur charges.')) return;
      await api('/ai/test?confirmed=true', { method: 'POST' });
      if (id === pageId) { await aiSettingsPage(id); toast('Received a valid selector response.'); }
    }) });
  const save = h('button', { type: 'submit', class: 'btn primary', text: 'Save AI settings' });
  const keyLabel = label('API key', key);
  function update() {
    keyLabel.hidden = ['off', 'ollama'].includes(provider.value);
    model.required = provider.value !== 'off';
    model.disabled = !model.required;
  }
  provider.onchange = () => {
    key.value = '';
    key.placeholder = 'Enter a key if required';
    model.value = '';
    incoming.value = outgoing.value = '';
    update();
  };
  update();
  const form = h('form', { class: 'sheet step-body', oninput: () => { test.disabled = true; },
    onsubmit: event => {
      event.preventDefault();
      busy(save, 'Saving…', async () => {
        const keep = settings.has_key && provider.value === settings.provider;
        const next = await api('/ai/settings', { method: 'PUT', body: {
          provider: provider.value, model: model.value, api_key: key.value || (keep ? '********' : ''),
          limit: Number(limit.value), input_rate: incoming.value === '' ? null : Number(incoming.value),
          output_rate: outgoing.value === '' ? null : Number(outgoing.value) } });
        key.value = '';
        meta.ai_enabled = next.enabled;
        if (id === pageId) { await aiSettingsPage(id); toast('AI settings saved.'); }
      });
    } },
    h('h2', { text: 'Optional provider' }),
    h('p', { class: 'hint', text: 'Local suggestions work without an account. Saving replaces the current provider settings. Keys are encrypted and never shown again. Custom endpoints come from AI_BASE_URL in .env.' }),
    h('div', { class: 'grid' }, label('Provider', provider), label('Model ID', model), keyLabel),
    h('div', { class: 'grid' }, label('Daily request limit', limit),
      label('Input USD per million tokens', incoming), label('Output USD per million tokens', outgoing)),
    h('p', { class: 'hint', text: 'Enter your actual rates for an estimate. Blank rates mean unknown. Failed calls and connection tests use the daily allowance. Zero prevents new provider calls.' }),
    h('div', { class: 'actions' }, save, test));
  view.replaceChildren(h('h1', { text: 'AI settings' }), h('h2', { text: 'Usage · ' + stats.day + ' UTC' }),
    h('div', { class: 'stats' }, stat('Requests / limit', stats.requests + ' / ' + stats.limit),
      stat('Reported input tokens', number(stats.input)), stat('Reported output tokens', number(stats.output)),
      stat('Estimated cost', stats.estimated_usd === null ? 'Unknown' : '$' + stats.estimated_usd.toFixed(6))),
    h('p', { class: 'hint', text: `${stats.hits} cache hits · ${stats.failures} failed requests · ${stats.unmetered} replies without a cost estimate. Usage spans all configured providers today.` }), form);
}
