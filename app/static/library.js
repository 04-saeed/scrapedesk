'use strict';

const deskOptions = { rows: ['50', '25', '100', '200'], format: ['csv', 'xlsx', 'json', 'jsonl', 'xml', 'sqlite'] };

function deskPreference(key) {
  const values = deskOptions[key];
  try {
    const stored = localStorage.getItem('desk.' + key);
    if (values.includes(stored)) return stored;
  } catch { /* Use defaults when storage is unavailable. */ }
  return values[0];
}

async function generalPage() {
  const notice = h('p', { role: 'status' });
  function choice(key, label) {
    const select = h('select', { 'aria-label': label, value: deskPreference(key) },
      deskOptions[key].map(value => h('option', { value, text: value.toUpperCase() })));
    select.onchange = () => {
      try {
        localStorage.setItem('desk.' + key, select.value);
        notice.textContent = 'Saved for the next dataset you open in this browser.';
      } catch {
        select.value = deskPreference(key);
        notice.textContent = 'Your browser blocked local storage. Defaults remain in use.';
      }
    };
    return h('label', { class: 'labeled' }, label, select);
  }
  view.replaceChildren(h('h1', { text: 'General settings' }),
    h('section', { class: 'sheet step-body' }, h('h2', { text: 'Dataset defaults' }),
      h('div', { class: 'grid' }, choice('rows', 'Rows per page'), choice('format', 'Default download format')),
      notice, h('p', { class: 'hint', text: 'These preferences affect the Data tab. Use Theme in the top bar to change appearance.' })),
    scrapedoPanel(),
    h('section', { class: 'sheet' }, h('h2', { text: 'Local installation' }),
      h('p', { text: 'ScrapeDesk ' + meta.version + ' · Credential storage: ' + meta.secret_store })));
}

async function helpPage() {
  const topics = [
    ['First extraction', 'Open Guided setup and choose Shop for local practice. Preview a sample before launching.', 'guided'],
    ['Visual selector', 'Enter an authorized address and choose Open visual sample.', 'visual'],
    ['Browser workflow', 'Add steps for permitted searches or filters and test them before saving.', 'workflow'],
    ['Cleaning and exports', 'Explore a dataset and use Clean to transform a copy. Use Data to download selected rows.', 'datasets'],
    ['Troubleshooting', 'Read the run log locally. Use Download diagnostics for a report without source content.', 'logs'],
  ];
  view.replaceChildren(h('h1', { text: 'Documentation' }),
    h('a', { class: 'btn', href: '/api/user-guide', download: '', text: 'Download user guide' }),
    h('div', { class: 'overview-pair' }, topics.map(([heading, text, path]) =>
      h('section', { class: 'sheet' }, h('h2', {}, h('a', { href: '#/' + path, text: heading })), h('p', { text })))));
}

function libraryTable(headings, rows) {
  return h('div', { class: 'table-wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, headings.map(text => h('th', { text, scope: 'col' })))),
    h('tbody', {}, rows.map(cells => h('tr', {}, cells.map(cell => h('td', {}, cell)))))));
}

async function schedulesPage(id) {
  const saved = await api('/scrapers');
  if (id !== pageId) return;
  const scheduled = saved.filter(s => s.next_run_at).sort((a, b) => Date.parse(a.next_run_at) - Date.parse(b.next_run_at));
  view.replaceChildren(h('h1', { text: 'Schedules' }),
    h('p', { class: 'hint', text: 'Times use your local clock. Keep ScrapeDesk open for scheduled runs.' }),
    scheduled.length ? libraryTable(['Scraper', 'Next run', 'Repeat', 'Settings'], scheduled.map(s => [
      s.config.name, when(s.next_run_at), s.config.schedule_once ? 'Once' : scheduleName(s.config.schedule_minutes),
      h('a', { href: '#/edit/' + s.id, text: 'Edit schedule' })])) :
      emptyState('No upcoming runs. Set Repeat in the scraper editor.', 'View scrapers', '#/scrapers'));
}

async function indexPage(id, datasets) {
  const title = datasets ? 'Datasets' : 'Logs';
  const search = h('input', { type: 'search', maxlength: 100, placeholder: 'Scraper name', 'aria-label': 'Scraper name' });
  const results = h('div', { class: 'stack', 'aria-live': 'polite' });
  const find = h('button', { class: 'btn', text: 'Search', type: 'submit' });
  let version = 0;
  async function load(term, history) {
    const request = ++version;
    const query = new URLSearchParams({ datasets, search: term });
    if (history.length) query.set('before', history.at(-1));
    results.setAttribute('aria-busy', 'true');
    try {
      const { rows, more } = await api('/run-index?' + query);
      if (id !== pageId || version !== request) return;
      const move = (text, next) => h('button', { class: 'btn', type: 'button', text,
        onclick: () => load(term, next).catch(e => toast(e.message, 'error')) });
      results.replaceChildren(rows.length ? libraryTable(['Run', 'Created', 'Status', 'Rows', 'Open'], rows.map(row => [
        '#' + row.id + ' · ' + row.name, when(row.created_at), badge(row.status), number(row.items),
        h('a', { href: (datasets ? '#/run/' : '#/logs/') + row.id, text: datasets ? 'Explore rows' : 'Read log' })
      ])) : h('p', { class: 'sheet', text: term ? 'No matching runs.' : datasets ? 'No saved rows yet.' : 'No runs yet.' }),
      h('div', { class: 'actions' }, history.length > 0 && move('Newer', history.slice(0, -1)),
        more && move('Older', [...history, rows.at(-1).id])));
    } finally {
      if (version === request) results.removeAttribute('aria-busy');
    }
  }
  view.replaceChildren(h('h1', { text: title }),
    h('form', { class: 'address', onsubmit: event => {
      event.preventDefault();
      busy(find, 'Searching…', () => load(search.value.trim(), []));
    } }, search, find), results);
  await load('', []);
}

function scrapedoPanel() {
  const path = '/scrapedo/settings';
  const input = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', maxlength: 512 });
  const state = h('p', { class: 'hint', text: 'Reading local settings…' });
  const report = h('div', { role: 'status' });
  const controls = h('fieldset', { class: 'step-body', disabled: true });
  let configured = false;
  function enable() {
    test.disabled = save.disabled = !input.value.trim();
    refresh.disabled = remove.disabled = !configured;
  }
  input.oninput = () => { enable(); report.replaceChildren(); };
  function button(action, text, primary = false) {
    return h('button', { class: primary ? 'btn primary' : 'btn', type: 'button', text, onclick: () => update(action) });
  }
  const test = button('test', 'Test connection');
  const save = button('save', 'Verify and save token', true);
  const refresh = button('refresh', 'Refresh credits');
  const remove = button('remove', 'Remove saved token');
  async function update(action) {
    if (action === 'remove' && !confirm('Remove the saved Scrape.do token from this installation?')) return;
    controls.disabled = true;
    report.textContent = action ? 'Updating…' : '';
    try {
      const body = { action };
      if (action === 'test' || action === 'save') body.token = input.value.trim();
      const result = await api(path, action ? { method: 'POST', body } : {});
      configured = result.configured;
      state.textContent = configured ? 'Token saved in the encrypted vault.' : 'No token saved.';
      if (action === 'save' || action === 'remove') input.value = '';
      report.replaceChildren();
      const u = result.usage;
      if (u) {
        const label = action === 'test' ? 'Test only · unsaved input' : 'Saved account';
        report.append(h('strong', { text: label + (u.active ? ' · Active' : ' · Inactive') }),
          h('p', { text: u.remaining.toLocaleString() + ' of ' + u.limit.toLocaleString() + ' monthly credits remaining' }),
          h('p', { class: 'hint', text: u.available + ' of ' + u.concurrency + ' concurrent slots available · Checked ' +
            new Date().toLocaleTimeString() }));
      }
    } catch (error) {
      if (!action) state.textContent = 'Local settings unavailable. Reopen General settings to retry.';
      report.textContent = error.message;
    } finally {
      controls.disabled = false;
      enable();
    }
  }
  controls.append(h('label', { class: 'labeled' }, 'Scrape.do API token', input),
    h('div', { class: 'toolbar' }, test, save, refresh, remove));
  update();
  return h('section', { class: 'sheet step-body' }, h('h2', { text: 'Scrape.do' }), state,
    h('p', { class: 'hint', text: 'Account checks only. Testing and saving each query Scrape.do once. No listing requests are sent.' }),
    controls, report);
}
