'use strict';
// ScrapeDesk dashboard. Plain JavaScript, no build step.
// Scraped text is untrusted, so it is only ever inserted as text (never innerHTML).

const view = document.getElementById('view');
let meta = { ai_enabled: false, proxy_configured: false };
let pageId = 0;          // goes up on every navigation so old refresh loops stop
let quickStartUrl = '';  // address typed on the overview page
let quickStartFile = null;  // an uploaded file chosen on the Data imports page

/* ---------------------------------------------------------------- helpers */

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  let value;
  for (const [key, entry] of Object.entries(props)) {
    if (entry === null || entry === undefined || entry === false) continue;
    if (key === 'class') node.className = entry;
    else if (key === 'text') node.textContent = entry;
    else if (key === 'value') value = entry;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), entry);
    else node.setAttribute(key, entry === true ? '' : entry);
  }
  node.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false));
  if (value !== undefined) node.value = value;  // after options exist, so <select> works
  return node;
}

function svg(tag, attributes = {}, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

const FORM_LABELS = {
  start_url: 'Page address', item_selector: 'Item selector', next_selector: '“Next page” selector',
  max_pages: 'Pages to visit', max_items: 'Rows to collect', delay: 'Seconds between requests',
  scroll_times: 'Scroll times', wanted: 'Description', fields: 'Column',
  file_id: 'File', file_columns: 'Columns', file_filters: 'Filters', file_dedupe_keys: 'Duplicate columns',
  file_row_limit: 'Row limit', file_member: 'File inside the ZIP', file_sheet: 'Sheet', file_pages: 'Pages',
  file_delimiter: 'Separator', file_encoding: 'Encoding', file_item_path: 'Where the records are',
};

// What the server sends instead of a saved API key; the key itself never leaves the server.
const SAVED_VALUE = '********';

async function api(path, { method = 'GET', body } = {}) {
  const headers = { 'X-ScrapeDesk': '1' };
  if (body) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch('/api' + path, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new Error('Can’t reach ScrapeDesk. Check that it is still running.');
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  if (typeof data.detail === 'string') throw new Error(data.detail);
  if (Array.isArray(data.detail)) {
    throw new Error(data.detail.map(problem => {
      const place = problem.loc.slice(1).map(part => FORM_LABELS[part] ?? part).join(' ').replaceAll('_', ' ');
      const message = problem.msg.replace(/^Value error, /, '');
      return place ? `${place}: ${message}` : message;
    }).join('\n'));
  }
  throw new Error(`The request failed (${response.status}).`);
}

let toastTimer;
function toast(message, kind = 'info') {
  const box = document.getElementById('toast');
  box.textContent = message;
  box.className = `show ${kind}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.className = ''; }, kind === 'error' ? 8000 : 3000);
}

// Run an action while its button shows what is happening. A problem stays on screen
// under the button until the next try, so it can't be missed.
async function busy(button, label, action) {
  const original = button.textContent;
  const row = button.closest('.address, .ask-ai, .step-body > .actions');
  if (row?.nextElementSibling?.classList.contains('problem')) row.nextElementSibling.remove();
  button.disabled = true;
  button.textContent = label;
  try {
    await action();
  } catch (error) {
    if (row?.isConnected) row.after(h('p', { class: 'notice bad problem', role: 'alert', text: error.message }));
    else toast(error.message, 'error');
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

const STATUS = {
  queued: ['⋯', 'Waiting'], running: ['▸', 'Running'], completed: ['✓', 'Done'],
  failed: ['✕', 'Failed'], blocked: ['!', 'Blocked'], stopped: ['■', 'Stopped'],
  paused: ['Ⅱ', 'Paused'], interrupted: ['!', 'Interrupted'], partial: ['◐', 'Partially completed'],
  waiting_auth: ['Ⅱ', 'Sign-in required'], waiting_verification: ['Ⅱ', 'Manual verification required'],
};
const badge = status => h('span', { class: `badge ${status}` },
  h('i', { 'aria-hidden': 'true', text: STATUS[status]?.[0] ?? '?' }), STATUS[status]?.[1] ?? status);
const isActive = status => status === 'queued' || status === 'running';
const when = iso => iso ? new Date(iso).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' }) : '–';
const LOADS_WITH = { browser: 'Browser', api: 'JSON/API', http: 'Fast', file: 'Data file' };
const SCHEDULES = [[0, 'Only when I press Run'], [15, 'Every 15 minutes'], [60, 'Every hour'],
  [360, 'Every 6 hours'], [1440, 'Every day'], [10080, 'Every week']];
const scheduleName = minutes => SCHEDULES.find(s => s[0] === minutes)?.[1] ?? `Every ${minutes} minutes`;
const number = value => value.toLocaleString('en-US');

function refreshLater(id, delay, action) {
  setTimeout(async () => {
    if (id !== pageId) return;
    try { await action(); } catch (error) { toast(error.message, 'error'); }
  }, delay);
}

// From the Data imports page: open New scraper with this uploaded file already chosen.
function startWithFile(record) {
  quickStartFile = { id: record.id, name: record.name };
  location.hash = '#/new';
}

async function startRun(scraperId) {
  const { run_id: runId } = await api(`/scrapers/${scraperId}/run`, { method: 'POST' });
  location.hash = `#/run/${runId}`;
}

/* ---------------------------------------------------------------- shared tables */

function cell(value, type) {
  if (value === '' || value == null) return h('span', { class: 'empty-cell', text: '–' });
  value = String(value);
  const isAddress = /^https?:\/\//i.test(value);
  const linkProps = { href: value, target: '_blank', rel: 'noopener noreferrer' };
  if (isAddress) {
    try {
      const url = new URL(value);
      if (url.username || url.password) return h('span', { text: 'Address contains credentials' });
      // Loading a thumbnail here would contact the source from the dashboard browser.
      return h('a', { ...linkProps, class: 'clamp', text: type === 'image'
        ? 'Open image · ' + url.host : value.replace(/^https?:\/\/(www\.)?/i, '') });
    } catch { return h('span', { text: 'Invalid address' }); }
  }
  return h('span', { class: 'clamp', text: value, title: value.length > 120 ? value : null });
}

function dataTable(columns, rows, fields) {
  const types = Object.fromEntries(fields.map(f => [f.name, f.type]));
  return h('div', { class: 'table-wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, columns.map(c => h('th', { scope: 'col', text: c })))),
    h('tbody', {}, rows.map(row => h('tr', {}, columns.map(c => h('td', { dir: 'auto' }, cell(row[c], types[c]))))))));
}

function emptyState(text, linkText, href) {
  return h('div', { class: 'sheet empty-state' }, h('p', { text }),
    linkText && h('a', { class: 'btn primary', href, text: linkText }));
}

function runsTable(runs) {
  if (!runs.length) return emptyState('No runs yet. Create a scraper to collect your first rows.', 'New scraper', '#/new');
  return h('div', { class: 'table-wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, ['Run', 'Status', 'Rows', 'Pages', 'Started', 'Started by'].map(t => h('th', { scope: 'col', text: t })))),
    h('tbody', {}, runs.map(run => h('tr', {},
      h('td', { class: 'run-name' }, h('a', { href: `#/run/${run.id}`, text: `${run.config.name} #${run.id}` })),
      h('td', {}, badge(run.status)),
      h('td', { text: number(run.items) }),
      h('td', { text: run.pages || '–' }),
      h('td', { class: 'nowrap', text: when(run.started_at ?? run.created_at) }),
      h('td', { text: run.source === 'schedule' ? 'Schedule' : 'You' }))))));
}

/* ---------------------------------------------------------------- overview */

function activityChart(activity) {
  const days = Array.from({ length: 14 }, (_, i) => {
    const day = new Date();
    day.setHours(0, 0, 0, 0);
    day.setDate(day.getDate() - (13 - i));
    return { day, rows: 0 };
  });
  for (const run of activity) {
    const match = days.find(d => d.day.toDateString() === new Date(run.finished_at).toDateString());
    if (match) match.rows += run.items;
  }
  const label = day => day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
  const peak = Math.max(...days.map(d => d.rows), 1);
  const power = 10 ** Math.floor(Math.log10(peak));
  const top = peak <= 4 ? 4 : [1, 2, 4, 5, 10].map(m => m * power).find(v => v >= peak);

  const box = h('div', { class: 'chart' });
  const tip = h('div', { class: 'tooltip', hidden: true });

  function draw() {
    const width = Math.max(box.clientWidth, 280);
    const height = 190, left = 44, bottom = 22, plot = height - bottom - 8;
    const band = (width - left) / days.length;
    const bar = Math.min(24, band * 0.6);
    const picture = svg('svg', { viewBox: `0 0 ${width} ${height}`, role: 'group', 'aria-label': 'Rows collected per day' });
    for (const tick of [0, top / 2, top]) {
      const y = 8 + plot - (tick / top) * plot;
      picture.append(svg('line', { x1: left, x2: width, y1: y, y2: y, class: tick ? 'gridline' : 'baseline' }),
        svg('text', { x: left - 8, y: y + 4, 'text-anchor': 'end' }, number(tick)));
    }
    days.forEach((entry, i) => {
      const x = left + i * band + (band - bar) / 2;
      const size = (entry.rows / top) * plot;
      const base = 8 + plot, y = base - size, r = Math.min(4, size);
      let shape = null;
      if (entry.rows) {
        shape = svg('path', { class: 'bar', d: `M${x} ${base}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + bar - r}Q${x + bar} ${y} ${x + bar} ${y + r}V${base}Z` });
        picture.append(shape);
      }
      if ((days.length - 1 - i) % (band < 46 ? 3 : 2) === 0) {
        picture.append(svg('text', { x: x + bar / 2, y: height - 6, 'text-anchor': 'middle' }, label(entry.day)));
      }
      const text = `${number(entry.rows)} rows on ${label(entry.day)}`;
      const hit = svg('rect', { class: 'hit', x: left + i * band, y: 8, width: band, height: plot, tabindex: 0, role: 'img', 'aria-label': text });
      const show = () => {
        tip.textContent = text;
        tip.hidden = false;
        tip.style.left = `${Math.min(Math.max(x + bar / 2, 70), width - 70)}px`;
        tip.style.top = `${Math.max(y, 30)}px`;
        shape?.classList.add('active');
      };
      const hide = () => { tip.hidden = true; shape?.classList.remove('active'); };
      hit.addEventListener('pointerenter', show);
      hit.addEventListener('focus', show);
      hit.addEventListener('pointerleave', hide);
      hit.addEventListener('blur', hide);
      picture.append(hit);
    });
    box.replaceChildren(picture, tip);
  }
  new ResizeObserver(draw).observe(box);

  const table = h('details', {}, h('summary', { text: 'Show as a table' }),
    h('div', { class: 'table-wrap' }, h('table', {},
      h('thead', {}, h('tr', {}, h('th', { text: 'Day' }), h('th', { text: 'Rows' }))),
      h('tbody', {}, days.map(d => h('tr', {}, h('td', { text: label(d.day) }), h('td', { text: number(d.rows) })))))));
  return h('div', {}, box, table);
}

async function overviewPage(id) {
  const input = h('input', { type: 'url', class: 'mono', required: true, placeholder: 'https://example.com/products', 'aria-label': 'Page address' });
  const quickStart = h('form', {
    class: 'quick-start', onsubmit: event => {
      event.preventDefault();
      quickStartUrl = input.value.trim();
      location.hash = '#/new';
    },
  },
    h('div', { class: 'address' }, input, h('button', { class: 'btn primary', text: 'Find data' })),
    h('p', { class: 'hint', text: 'Paste the address of a page with a list or a table, and ScrapeDesk will look for the data in it.' }));
  const summary = h('div', { class: 'stack' });

  async function load() {
    const [stats, runs] = await Promise.all([api('/stats'), api('/runs?limit=8')]);
    if (id !== pageId) return;
    const stat = (value, name) => h('div', { class: 'stat' }, h('strong', { text: value }), h('span', { text: name }));
    const counts = stats.by_status;
    const active = (counts.running || 0) + (counts.queued || 0);
    const usage = stats.usage;
    const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 8 });
    const cost = amount => amount === null ? 'Unpriced' : usd.format(amount);
    const fact = (label, value) => h('div', {}, h('dt', { text: label }), h('dd', { text: value }));
    summary.replaceChildren(
      h('div', { class: 'stats' },
        stat(number(stats.scrapers), 'Scrapers'), stat(number(stats.runs), 'Runs'),
        stat(number(stats.items), 'Rows stored'),
        stat(stats.success_rate === null ? '–' : `${stats.success_rate}%`, 'Runs that succeeded')),
      h('section', { class: 'sheet' }, h('h2', { text: 'Rows collected in the last 14 days' }), activityChart(stats.activity),
        h('dl', { class: 'run-facts' }, fact('Queued or running', number(active)),
          fact('Completed', number(counts.completed || 0)), fact('Failed', number(counts.failed || 0)),
          fact('Average duration', stats.average_seconds === null ? '–' : stats.average_seconds + ' s')),
        h('p', { class: 'hint', text: 'Run totals and average duration cover all saved history.' })),
      h('div', { class: 'overview-pair' },
        h('section', { class: 'sheet' }, h('h2', { text: 'Engine usage' }),
          stats.engines.length ? h('table', {},
            h('thead', {}, h('tr', {}, ['Engine', 'Starts', 'Pages'].map(text => h('th', { text })))),
            h('tbody', {}, stats.engines.map(row => h('tr', {}, h('td', { text: row.engine }),
              h('td', { text: number(row.runs) }), h('td', { text: number(row.pages) }))))) :
            h('p', { class: 'hint', text: 'Start a run to see engine usage.' })),
        h('section', { class: 'sheet' }, h('h2', { text: 'Recorded service usage' }),
          h('dl', { class: 'run-facts' }, fact('Proxy downloads', formatSize(usage.proxy_bytes)),
            fact('AI requests', number(usage.ai_requests)),
            fact('API attempts', number(usage.api_attempts)),
            fact('API estimate', cost(usage.api_estimated_usd)),
            fact('Estimated cost', cost(usage.priced_usd))),
          usage.api_unpriced_attempts > 0 && h('p', { class: 'hint', text:
            'API attempts without a rate: ' + number(usage.api_unpriced_attempts) }),
          h('p', { class: 'hint', text: 'Total includes priced AI, proxy and API usage from saved history. API previews and older runs without counters are excluded. Provider bills may differ.' }))),
      h('section', {}, h('h2', { text: 'Recent runs' }), runsTable(runs)));
    if (active) refreshLater(id, 2000, load);
  }

  await load();
  if (id !== pageId) return;
  view.replaceChildren(h('h1', { text: 'Overview' }), quickStart, summary);
}

/* ---------------------------------------------------------------- lists */

async function scrapersPage(id) {
  const scrapers = await api('/scrapers');
  if (id !== pageId) return;

  const remove = async scraper => {
    if (!confirm(`Delete “${scraper.config.name}” and all the data it collected? This can’t be undone.`)) return;
    try {
      await api(`/scrapers/${scraper.id}`, { method: 'DELETE' });
      toast('Scraper deleted');
      await scrapersPage(id);
    } catch (error) { toast(error.message, 'error'); }
  };

  const row = scraper => {
    const run = scraper.last_run;
    const runButton = h('button', { class: 'btn small primary', type: 'button', text: 'Run', onclick: () => busy(runButton, 'Starting…', () => startRun(scraper.id)) });
    return h('tr', {},
      h('td', {}, h('strong', { dir: 'auto', text: scraper.config.name }), h('span', { class: 'sub', dir: 'auto', text: scraper.source_label ?? scraper.config.start_url })),
      h('td', { text: LOADS_WITH[scraper.config.mode] }),
      h('td', { text: scraper.config.schedule_once ? 'Once ' + when(scraper.next_run_at) :
        scraper.config.schedule_minutes ? scheduleName(scraper.config.schedule_minutes) : '–' }),
      h('td', {}, run ? h('a', { href: `#/run/${run.id}` }, badge(run.status), h('span', { class: 'sub', text: `${number(run.items)} rows, ${when(run.created_at)}` })) : 'Never run'),
      h('td', {}, h('div', { class: 'actions' }, runButton,
        h('a', { class: 'btn small', href: `#/edit/${scraper.id}`, text: 'Edit' }),
        h('a', { class: 'btn small', href: `#/copy/${scraper.id}`, text: 'Duplicate' }),
        h('button', { class: 'btn small danger', type: 'button', text: 'Delete', onclick: () => remove(scraper) }))));
  };

  view.replaceChildren(
    h('div', { class: 'page-head' }, h('h1', { text: 'Scrapers' }), h('a', { class: 'btn primary', href: '#/new', text: 'New scraper' })),
    scrapers.length
      ? h('div', { class: 'table-wrap' }, h('table', {},
        h('thead', {}, h('tr', {}, ['Name and page', 'Loads with', 'Repeats', 'Last run', 'Actions'].map(t => h('th', { scope: 'col', text: t })))),
        h('tbody', {}, scrapers.map(row))))
      : emptyState('No scrapers yet.', 'Create your first scraper', '#/new'));
  if (scrapers.some(s => s.last_run && isActive(s.last_run.status))) refreshLater(id, 2000, () => scrapersPage(id));
}

async function runsPage(id) {
  const runs = await api('/runs?limit=200');
  if (id !== pageId) return;
  view.replaceChildren(h('h1', { text: 'Runs' }), runsTable(runs));
  if (runs.some(r => isActive(r.status))) refreshLater(id, 2000, () => runsPage(id));
}

/* ---------------------------------------------------------------- scraper builder */

const newDraft = () => ({
  name: '', start_url: '', mode: 'auto', obey_robots: true, use_proxy: false, scroll_times: 0,
  browser: { visible: false, block_images: true, block_media: true, block_fonts: true, timeout_seconds: 0, concurrency: 2 },
  workflow: [], workflow_authorized: false,
  profile_id: null,
  item_selector: '', fields: [{ name: 'title', selector: '', type: 'text', attribute: '' }],
  next_selector: '', next_button_selector: '', html_page_param: '', html_page_step: 1, load_more_selector: '', max_pages: 5, max_items: 1000, delay: 1,
  max_runtime_seconds: 0, schedule_minutes: 0, key_field: '', detail_link_selector: '', detail_fields: [], detail_depth: 0,
  detail_next_selector: '', detail_origins: '', max_detail_pages: 0,
  api_source: 'response', api_headers: {}, api_params: {}, api_item_path: '', api_usd_per_1000: null,
  api_fields: [{ name: 'title', path: '' }], api_pagination: 'none', api_page_param: 'page',
  api_page_size: 20, api_cursor_path: '', api_page_in: 'query', api_embedded_selector: '',
  api_method: 'GET', api_post_authorized: false, api_body_type: 'none', api_body: '', api_variables: '',
  api_operation: '', api_auth_type: 'none', api_auth_name: '', api_continue_path: '',
  ...fileDefaults(),
});

// Backfill keys a scraper saved before a feature existed won't have. Pydantic
// defaults handle the server side; the builder's own fields need the same.
function backfillDraft(draft) {
  const defaults = newDraft();
  draft.browser = { ...defaults.browser, ...draft.browser };
  for (const key of Object.keys(defaults)) if (draft[key] === undefined) draft[key] = defaults[key];
  return draft;
}

const FIELD_TYPES = [['text', 'Text'], ['link', 'Link address'], ['image', 'Image address'],
  ['email', 'Email address'], ['phone', 'Phone number'], ['attribute', 'HTML attribute']];

// One editable list of columns (listing fields, or detail-page fields). Renaming or
// removing a row re-renders only through onChange, so typing a name never loses focus.
function fieldEditor(list, { labelPrefix, onChange = () => {} } = {}) {
  const container = h('div');
  function fieldRow(field, index) {
    const bind = (key, attributes) => {
      const node = h('input', { ...attributes, value: field[key] });
      node.addEventListener('input', () => {
        field[key] = node.value.trim();
        if (key === 'name') onChange();
      });
      return node;
    };
    const type = h('select', {
      'aria-label': `${labelPrefix} ${index + 1}: read as`, value: field.type,
      onchange: () => { field.type = type.value; render(); },
    }, FIELD_TYPES.map(([value, text]) => h('option', { value, text })));
    return h('div', { class: 'field-row' },
      bind('name', { 'aria-label': `${labelPrefix} ${index + 1}: name` }),
      bind('selector', { class: 'mono', 'aria-label': `${labelPrefix} ${index + 1}: selector`, placeholder: 'empty means the whole item' }),
      type,
      h('button', { class: 'btn small', type: 'button', 'aria-label': `Remove ${field.name || 'column'}`, text: '✕',
        onclick: () => { list.splice(index, 1); render(); } }),
      field.type === 'attribute' && h('div', { class: 'extra' },
        bind('attribute', { class: 'mono', placeholder: 'attribute name, for example data-id', 'aria-label': `${labelPrefix} ${index + 1}: attribute name` })));
  }
  function render() {
    container.replaceChildren(
      list.length ? h('div', { class: 'field-row field-head', 'aria-hidden': 'true' },
        ['Column name', 'Selector inside one item (CSS or XPath)', 'Read as', ''].map(text => h('span', { text }))) : '',
      ...list.map(fieldRow));
    onChange();
  }
  render();
  return {
    node: container, render,
    add: () => { list.push({ name: `column_${list.length + 1}`, selector: '', type: 'text', attribute: '' }); render(); },
  };
}

// A list of {name, path} columns read from JSON with a JMESPath expression -
// the JSON equivalent of fieldEditor above, without a CSS-only "read as" type.
function jsonFieldEditor(list, { labelPrefix, onChange = () => {} } = {}) {
  const container = h('div');
  function row(field, index) {
    const bind = (key, attributes) => {
      const node = h('input', { ...attributes, value: field[key] });
      node.addEventListener('input', () => { field[key] = node.value.trim(); onChange(); });
      return node;
    };
    return h('div', { class: 'field-row json-field-row' },
      bind('name', { 'aria-label': `${labelPrefix} ${index + 1}: name` }),
      bind('path', { class: 'mono', 'aria-label': `${labelPrefix} ${index + 1}: JSON path`,
        placeholder: 'e.g. address.city, tags[0] - empty means the whole item' }),
      h('button', { class: 'btn small', type: 'button', 'aria-label': `Remove ${field.name || 'column'}`, text: '✕',
        onclick: () => { list.splice(index, 1); render(); } }));
  }
  function render() {
    container.replaceChildren(
      list.length ? h('div', { class: 'field-row json-field-row field-head', 'aria-hidden': 'true' },
        ['Column name', 'JSON path', ''].map(text => h('span', { text }))) : '',
      ...list.map(row));
    onChange();
  }
  render();
  return { node: container, render, add: () => { list.push({ name: `value_${list.length + 1}`, path: '' }); render(); } };
}

// A list of name/value pairs - request headers, or query parameters.
// A list of name/value pairs - request headers, or query parameters. Edited as
// a stable internal list (not object keys) so renaming a row never depends on
// a blur/change event: every keystroke syncs straight into `obj`.
function keyValueEditor(obj, { nameLabel, valueLabel, mask = false } = {}) {
  const container = h('div');
  const rows = Object.entries(obj).map(([name, value]) => ({ name, value }));

  function sync() {
    for (const key of Object.keys(obj)) delete obj[key];
    for (const row of rows) if (row.name) obj[row.name] = row.value;
  }
  function row(entry, index) {
    const nameInput = h('input', { value: entry.name, 'aria-label': `${nameLabel} ${index + 1} name`, placeholder: 'name' });
    const valueInput = h('input', {
      value: entry.value, type: mask ? 'password' : 'text', 'aria-label': `${nameLabel} ${index + 1} value`, placeholder: 'value',
    });
    nameInput.addEventListener('input', () => { entry.name = nameInput.value.trim(); sync(); });
    valueInput.addEventListener('input', () => { entry.value = valueInput.value; sync(); });
    if (mask && entry.value === SAVED_VALUE) {
      // The server keeps saved keys hidden and only sends this marker back. Clicking into the box clears it so
      // typing replaces the key; leaving it empty keeps the saved key (the ✕ button removes it).
      valueInput.title = 'A key is saved. It can’t be shown - type a new value to replace it.';
      valueInput.addEventListener('focus', () => {
        if (entry.value === SAVED_VALUE) { valueInput.value = ''; valueInput.placeholder = 'saved - type to replace'; }
      });
      valueInput.addEventListener('blur', () => {
        if (valueInput.value === '') { valueInput.value = SAVED_VALUE; valueInput.placeholder = 'value'; entry.value = SAVED_VALUE; sync(); }
      });
    }
    return h('div', { class: 'field-row key-value-row' }, nameInput, valueInput,
      h('button', { class: 'btn small', type: 'button', 'aria-label': `Remove ${entry.name || 'entry'}`, text: '✕',
        onclick: () => { rows.splice(index, 1); sync(); render(); } }));
  }
  function render() {
    container.replaceChildren(
      rows.length ? h('div', { class: 'field-row key-value-row field-head', 'aria-hidden': 'true' },
        [nameLabel, valueLabel, ''].map(text => h('span', { text }))) : '',
      ...rows.map(row));
  }
  render();
  return {
    node: container, render, add: () => { rows.push({ name: '', value: '' }); render(); },
    // for the login helper, which fills in one entry from its own boxes
    get: name => rows.find(entry => entry.name === name)?.value,
    set: (name, value) => {
      const found = rows.find(entry => entry.name === name);
      if (found) found.value = value; else rows.push({ name, value });
      sync(); render();
    },
    remove: name => {
      const at = rows.findIndex(entry => entry.name === name);
      if (at >= 0) { rows.splice(at, 1); sync(); render(); }
    },
  };
}

// Where saved API keys are protected, in words (the server reports os, file or none).
function secretStoreNote(store) {
  if (store === 'os') return 'Saved values are encrypted; the key is kept in your operating system’s credential store. Once saved they show as ******** and can’t be read back - type a new value to replace one.';
  if (store === 'file') return 'Saved values are encrypted; this computer has no credential store, so the key is kept in the file data/.secret_key - keep the data folder private. Once saved they show as ******** and can’t be read back.';
  return 'Saved values are encrypted before they are stored. Once saved they show as ******** and can’t be read back - type a new value to replace one.';
}

async function builderPage(id, scraperId, duplicate = false, entry = '') {
  const guided = entry === 'guided';
  let verified = null;
  const saved = scraperId ? await api(`/scrapers/${scraperId}`) : null;
  if (id !== pageId) return;
  const draft = backfillDraft(saved ? structuredClone(saved.config) : newDraft());
  if (entry === 'workflow') draft.mode = 'browser';
  if (!saved && !entry && connectorDraft) {
    Object.assign(draft, connectorDraft);
    connectorDraft = null;
    quickStartUrl = '';
  }
  if (duplicate) {
    scraperId = null;
    if (draft.start_url) {  // a scraper that reads an uploaded file has no page address
      const address = new URL(draft.start_url);
      address.search = address.hash = address.username = address.password = '';
      if (draft.profile_id) address.pathname = '/';
      draft.start_url = address.href;
    }
    draft.obey_robots = true;
    draft.api_post_authorized = false;
    draft.api_auth_type = 'none';
    draft.api_auth_name = '';
    draft.api_operation = '';
    draft.name = ('Copy of ' + draft.name).slice(0, 100);
    draft.schedule_minutes = 0;
    draft.schedule_once = null;
    draft.profile_id = null;
    draft.workflow_authorized = false;
    draft.api_headers = {};
    draft.api_params = {};
    draft.api_body = draft.api_variables = '';
  }
  const controls = {};  // inputs that other code needs to update
  let fileBuilder = null;  // the "Data file" parts of the page (app/static/file-tools.js), made once the address box exists
  let apiTree = null;   // the clickable JSON tree, once a request has been sent
  let apiItemChosen = Boolean(scraperId) || draft.api_item_path !== '';  // has the list of items been picked?
  // Saved API keys are only markers on screen: tell the server which scraper they belong to.
  const forThisScraper = path => (scraperId ? `${path}?scraper_id=${scraperId}` : path);

  const input = (key, attributes = {}) => {
    const node = h('input', { ...attributes, value: draft[key] });
    node.addEventListener('input', () => {
      draft[key] = key === 'api_usd_per_1000' && node.value === '' ? null :
        node.type === 'number' ? Number(node.value) : node.value.trim();
    });
    controls[key] = node;
    return node;
  };
  const area = (key, attributes = {}) => {
    const node = h('textarea', { ...attributes, value: draft[key], spellcheck: 'false' });
    node.addEventListener('input', () => { draft[key] = node.value; });
    controls[key] = node;
    return node;
  };
  const checkbox = (key, label, attributes = {}) => {
    const node = h('input', { type: 'checkbox', ...attributes });
    node.checked = draft[key];
    node.addEventListener('change', () => { draft[key] = node.checked; });
    return h('label', { class: 'check' }, node, h('span', { text: label }));
  };
  const labeled = (label, control, hint) => h('label', { class: 'labeled' },
    h('span', { text: label }), control, hint && h('small', { text: hint }));
  const pageSettings = () => ({
    start_url: draft.start_url, mode: draft.mode, obey_robots: draft.obey_robots,
    use_proxy: draft.use_proxy, scroll_times: draft.scroll_times, browser: draft.browser,
    profile_id: draft.mode === 'browser' ? draft.profile_id : null,
    workflow: draft.mode === 'browser' ? draft.workflow : [], workflow_authorized: draft.workflow_authorized,
    api_source: draft.api_source, api_headers: draft.api_headers, api_params: draft.api_params,
    api_embedded_selector: draft.api_embedded_selector, api_method: draft.api_method,
    api_post_authorized: draft.api_post_authorized, api_body_type: draft.api_body_type, api_body: draft.api_body,
    api_variables: draft.api_variables, api_operation: draft.api_operation,
    api_auth_type: draft.api_auth_type, api_auth_name: draft.api_auth_name,
  });

  const suggestions = h('div', { class: 'suggestions', 'aria-live': 'polite' });
  const workflow = workflowEditor(draft, pageSettings);
  const preview = h('div', { class: 'step-body', 'aria-live': 'polite' });
  const keySelect = h('select', { onchange: () => { draft.key_field = keySelect.value; } });

  function renderKeyOptions() {
    const names = draft.mode === 'file' && fileBuilder ? fileBuilder.keptNames() : draft.fields.map(f => f.name).filter(Boolean);
    if (!names.includes(draft.key_field)) draft.key_field = '';
    keySelect.replaceChildren(h('option', { value: '', text: 'Choose automatically' }),
      ...names.map(name => h('option', { value: name, text: name })));
    keySelect.value = draft.key_field;
  }

  const fieldsEditor = fieldEditor(draft.fields, { labelPrefix: 'Column', onChange: renderKeyOptions });
  const detailFieldsEditor = fieldEditor(draft.detail_fields, { labelPrefix: 'Detail column' });

  function renderPreview(rows, count, detailLimit = 0, gaps = {}) {
    const columns = draft.mode === 'api' ? draft.api_fields
      : detailLimit ? [...draft.fields, ...draft.detail_fields] : draft.fields;
    const empty = count ? gaps.empty_columns ?? [] : [];
    const partly = count ? gaps.partly_empty_columns ?? [] : [];
    preview.replaceChildren(
      h('p', {}, h('mark', { class: 'hl', text: `${count} ${count === 1 ? 'item' : 'items'}` }), ' found on the first page.',
        !count && draft.mode === 'api' && ' Check the item path, or the address itself.',
        !count && draft.mode !== 'api' && ' Check the item selector, or try Browser mode if the page is built with JavaScript.'),
      detailLimit > 0 && count > 0 ? h('p', { class: 'hint', text:
        `Detail-page columns are filled in for the first ${Math.min(detailLimit, count)} row(s) only, to keep the test quick.` }) : '',
      empty.length ? h('p', { class: 'hint', role: 'status', text:
        `No value was found for: ${empty.join(', ')}. Compare each column's selector with the visual sample, or look on the item's own page if the value is only there.` }) : '',
      partly.length ? h('p', { class: 'hint', text:
        `Some items have no value for: ${partly.map(c => `${c.name} (${c.empty} of ${c.of})`).join(', ')}. Those cells stay empty.` }) : '',
      count ? dataTable(columns.map(f => f.name), rows.slice(0, 5), columns) : '');
  }

  function choose(suggestion, button) {
    if (suggestion.kind === 'json') {
      draft.api_item_path = suggestion.item_path;
      apiItemChosen = true;
      draft.api_fields.splice(0, draft.api_fields.length, ...structuredClone(suggestion.fields));
      apiItemPathInput.value = draft.api_item_path;
      apiFieldsEditor.render();
      apiTree?.show(suggestion.item_path ? `${suggestion.item_path}[0]` : '[0]');
    } else {
      draft.item_selector = suggestion.item_selector;
      draft.fields.splice(0, draft.fields.length, ...structuredClone(suggestion.fields));
      controls.item_selector.value = draft.item_selector;
      fieldsEditor.render();
    }
    suggestions.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    renderPreview(suggestion.rows, suggestion.count);
  }

  const engineNote = h('p', { class: 'hint', hidden: true });
  const ENGINE_LABELS = { http: 'Fast', browser: 'Browser', api: 'JSON/API extraction', file: 'Data file mode' };
  function showEngineNote(engine) {
    engineNote.hidden = !engine;
    if (engine) engineNote.textContent = `Smart Mode picked ${ENGINE_LABELS[engine.mode] ?? engine.mode}. ${engine.reason}`;
  }

  function showSuggestions(list, engine) {
    if (!list.length) {
      // An engine note (Smart Mode) already explains why nothing was found; don't repeat it.
      const hint = draft.mode === 'api'
        ? 'No list of items found in that JSON. Check the item path, or type the fields yourself below.'
        : 'No repeating list or table found here. Try Browser mode, or type the selectors yourself below.';
      suggestions.replaceChildren(engine ? '' : h('p', { class: 'hint', text: hint }));
      return;
    }
    const titles = { table: 'Table', list: 'Repeating list', ai: 'AI suggestion', json: 'JSON list' };
    const buttons = list.map(suggestion => {
      const button = h('button', { class: 'suggestion', type: 'button', 'aria-pressed': 'false' },
        h('strong', { text: `${titles[suggestion.kind]} with ${suggestion.count} items` }),
        h('small', { text: suggestion.fields.map(f => f.name).join(', ') }),
        h('small', { dir: 'auto', text: `First: ${Object.values(suggestion.rows[0] ?? {})[0] ?? '–'}` }));
      button.addEventListener('click', () => choose(suggestion, button));
      return button;
    });
    suggestions.replaceChildren(...buttons);
    choose(list[0], buttons[0]);
  }

  const findButton = h('button', { class: 'btn primary', type: 'submit', text: 'Find data' });
  const findLabel = () => draft.mode === 'file' ? 'Look at the file' : draft.mode === 'api' ? 'Send request' : 'Find data';
  const advice = h('div', { 'aria-live': 'polite' });
  const findData = (description = '') => {
    if (guided && !description) description = wanted.value.trim();
    if (findButton.disabled) return;
    advice.replaceChildren();
    if (draft.mode === 'file') {
      if (!draft.start_url && !draft.file_id) { controls.start_url.focus(); toast('Choose a file, or enter the address of one.', 'error'); return; }
      busy(findButton, 'Looking…', () => fileBuilder.inspect());
      return;
    }
    if (!draft.start_url) { controls.start_url.focus(); toast('Enter a page address first.', 'error'); return; }
    busy(findButton, 'Looking…', async () => {
      suggestions.replaceChildren();
      preview.replaceChildren();
      apiResponse.replaceChildren();
      const snapshot = JSON.stringify(pageSettings());
      const result = await api(forThisScraper('/detect'), { method: 'POST', body: { ...pageSettings(), wanted: description } });
      if (id !== pageId) return;
      if (snapshot !== JSON.stringify(pageSettings())) throw new Error('Source changed. Analyze the updated source again.');
      if (!draft.name) {
        draft.name = new URL(draft.start_url).hostname.replace(/^www\./, '');
        controls.name.value = draft.name;
      }
      // Smart Mode resolved to a concrete engine - show the radio that is actually in effect.
      if (result.engine?.mode === 'api') {
        draft.api_source = apiSourceSelect.value = result.api_source;
        draft.api_embedded_selector = embeddedInput.value = result.api_embedded_selector;
        draft.detail_depth = 0;
        detailEnabled.checked = false;
        showDetailOptions();
        showApiRequestOptions();
      }
      if (result.engine && ['http', 'browser', 'api'].includes(result.engine.mode)) {
        draft.mode = result.engine.mode;
        controls[`mode_${result.engine.mode}`].checked = true;
        showModeOptions();
      }
      if (result.engine?.mode === 'file') {
        // A data file, or a page that links to data files: carry on in Data file mode with the same address, which
        // shows what is inside (or lists the files to choose from) before anything is saved.
        showEngineNote(result.engine);
        draft.mode = 'file';
        controls.mode_file.checked = true;
        fileBuilder.chooseWebAddress(draft.start_url);
        showModeOptions();
        await fileBuilder.inspect();
        return;
      }
      if (result.load_more_selector && !draft.load_more_selector && !draft.html_page_param && !draft.next_button_selector) {
        draft.load_more_selector = result.load_more_selector;
        controls.load_more_selector.value = result.load_more_selector;
      }
      if (result.next_button_selector && !draft.next_selector && !draft.next_button_selector
          && !draft.scroll_times && !draft.load_more_selector && !draft.html_page_param) {
        controls.next_button_selector.value = draft.next_button_selector = result.next_button_selector;
      }
      if (result.engine?.scroll_times && !draft.scroll_times && !draft.next_button_selector) {
        draft.scroll_times = result.engine.scroll_times;
        controls.scroll_times.value = result.engine.scroll_times;
      }
      showEngineNote(result.engine);
      if (draft.mode === 'api') showApiAnswer(result);
      showSuggestions(result.suggestions, result.engine);
      if (result.advice) {
        const candidate = result.suggestions[0]?.detail_candidate;
        const selector = result.suggestions[0]?.item_selector;
        advice.replaceChildren(h('div', { class: 'sheet' },
          h('h3', { text: 'Suggested steps' }), h('ol', {}, result.advice.map(text => h('li', { text }))),
          candidate && h('button', { type: 'button', class: 'btn', text: 'Use suggested detail link',
            onclick: () => {
              if (draft.item_selector !== selector || draft.mode === 'api')
                return toast('Select the first suggestion again before applying its link.', 'error');
              draft.detail_link_selector = detailLinkInput.value = candidate;
              detailEnabled.checked = true;
              detailEnabled.dispatchEvent(new Event('change'));
              detailLinkInput.focus();
            } })));
      }
    }).then(() => { findButton.textContent = findLabel(); });  // Smart Mode may have changed the engine meanwhile
  };

  const modeChoice = (value, label) => {
    const radio = h('input', { type: 'radio', name: 'mode', value });
    radio.checked = draft.mode === value;
    radio.addEventListener('change', () => { draft.mode = value; showModeOptions(); });
    controls[`mode_${value}`] = radio;
    return h('label', { class: 'check' }, radio, h('span', { text: label }));
  };

  const practice = (label, path, mode, loadMore = '') => h('button', {
    class: 'btn small', type: 'button', text: label, onclick: () => {
      workflow.invalidate();
      Object.assign(draft, { start_url: location.origin + path, mode, load_more_selector: loadMore, next_selector: '', name: `Practice: ${label}` });
      controls.start_url.value = draft.start_url;
      controls.name.value = draft.name;
      controls.load_more_selector.value = loadMore;
      controls.html_page_param.value = draft.html_page_param = '';
      controls.html_page_step.value = draft.html_page_step = 1;
      controls.next_selector.value = '';
      controls.next_button_selector.value = draft.next_button_selector = '';
      controls.scroll_times.value = draft.scroll_times = 0;
      controls[`mode_${mode}`].checked = true;
      showModeOptions();
      findData();
    },
  });

  // The practice open-data portal (app/demo/datafiles.py): the same table in every format, to try the file reader on.
  const practiceFile = (label, path) => h('button', {
    class: 'btn small', type: 'button', text: label, onclick: () => {
      workflow.invalidate();
      draft.mode = 'file';
      draft.name = `Practice: ${label}`;
      controls.name.value = draft.name;
      controls.mode_file.checked = true;
      fileBuilder.chooseWebAddress(location.origin + path);
      showModeOptions();
      findData();
    },
  });

  // API/JSON mode: read fields from a REST/GraphQL answer, a page's JSON-LD or the JSON inside a page, with a
  // JMESPath expression per column instead of a CSS selector.
  const apiItemPathInput = h('input', {
    class: 'mono', value: draft.api_item_path, 'aria-label': 'Item path',
    placeholder: 'e.g. results, data.items - empty means the response is already the list',
  });
  apiItemPathInput.addEventListener('input', () => { draft.api_item_path = apiItemPathInput.value.trim(); apiItemChosen = true; apiTree?.refresh(); });
  const apiFieldsEditor = jsonFieldEditor(draft.api_fields, { labelPrefix: 'API column', onChange: () => apiTree?.refresh() });
  const apiHeadersEditor = keyValueEditor(draft.api_headers, { nameLabel: 'Header', valueLabel: 'Value', mask: true });
  const apiParamsEditor = keyValueEditor(draft.api_params, { nameLabel: 'Parameter', valueLabel: 'Value', mask: true });
  const login = authHelper(draft, apiHeadersEditor, apiParamsEditor);

  // The request itself: method, body, login, and where the JSON is. Sits under the address, because it is
  // part of "what is sent" and the request goes out when the address bar's button is pressed.
  const methodSelect = h('select', { 'aria-label': 'Request method', onchange: () => {
    draft.api_method = methodSelect.value;
    if (draft.api_method === 'GET') {
      Object.assign(draft, { api_body_type: 'none', api_post_authorized: false, api_page_in: 'query' });
      bodyTypeSelect.value = 'none'; consentInput.checked = false; pageInSelect.value = 'query';
    }
    showApiRequestOptions();
  } }, [['GET', 'GET: ask for data'], ['POST', 'POST: send a search or a query']].map(([value, text]) => h('option', { value, text })));
  methodSelect.value = draft.api_method;
  const consent = checkbox('api_post_authorized',
    'I am allowed to send this request, and it only asks the server for data (a search or a query) - it never changes anything.');
  const consentInput = consent.querySelector('input');
  const bodyTypeSelect = h('select', { 'aria-label': 'Kind of body', onchange: () => {
    draft.api_body_type = bodyTypeSelect.value;
    if (bodyTypeSelect.value === 'none') draft.api_page_in = 'query';
    showApiRequestOptions();
  } }, [['none', 'No body'], ['json', 'JSON'], ['form', 'Form fields'], ['graphql', 'GraphQL query (read-only)']]
    .map(([value, text]) => h('option', { value, text })));
  bodyTypeSelect.value = draft.api_body_type;
  const bodyInput = area('api_body', { rows: 7, class: 'mono', 'aria-label': 'Request body' });
  const variablesInput = area('api_variables', { rows: 3, class: 'mono', 'aria-label': 'GraphQL variables',
    placeholder: '{"first": 10}' });
  const operationInput = input('api_operation', { class: 'mono', 'aria-label': 'GraphQL operation name',
    placeholder: 'only if the text holds several queries' });
  const BODY_HINTS = {
    json: ['{"query": "plumber", "page": 1}', 'The body is sent as it is, as JSON.'],
    form: ['query=plumber&page=1', 'Name=value pairs joined with &, sent as a web form.'],
    graphql: ['query Businesses($first: Int) {\n  businesses(first: $first) { edges { node { name } } }\n}',
      'Only read-only queries are sent. Anything that can change data (a mutation) is refused.'],
  };
  const bodyHint = h('small', { class: 'hint' });
  const postBlock = h('div', { class: 'step-body' }, consent,
    labeled('Kind of body', bodyTypeSelect),
    h('div', { class: 'step-body body-editor' }, labeled('Body', bodyInput), bodyHint),
    h('div', { class: 'api-grid graphql-only' },
      labeled('GraphQL variables (a JSON object)', variablesInput), labeled('Operation name', operationInput)));

  const apiSourceSelect = h('select', { 'aria-label': 'Where the JSON is', onchange: () => {
    draft.api_source = apiSourceSelect.value;
    showApiRequestOptions();
  } }, [['response', 'The answer itself is JSON'], ['json_ld', 'A web page: read its JSON-LD data'],
    ['embedded', 'A web page: read the JSON hidden inside a script']].map(([value, text]) => h('option', { value, text })));
  apiSourceSelect.value = draft.api_source;
  const embeddedPicker = h('div', { class: 'step-body' });
  const embeddedInput = input('api_embedded_selector', { class: 'mono', 'aria-label': 'Selector of the script',
    placeholder: 'for example script#__NEXT_DATA__ - leave empty to look for one' });
  const embeddedRow = h('div', { class: 'step-body' },
    labeled('Which script holds the data', embeddedInput, 'A CSS or XPath selector. ScrapeDesk only reads the text of the script; it never runs it.'),
    embeddedPicker);
  function embeddedChoices(blocks) {
    const list = blocks ?? [];
    const picker = h('select', { 'aria-label': 'Scripts that hold data', onchange: () => {
      draft.api_embedded_selector = picker.value;
      embeddedInput.value = picker.value;
      findData();
    } }, h('option', { value: '', text: list.length > 1 ? 'All of them (paths start with [0], [1], …)' : 'The one found' }),
    ...list.map(block => h('option', { value: block.selector, text: block.label })));
    picker.value = draft.api_embedded_selector;
    embeddedPicker.replaceChildren(list.length ? labeled('Scripts found with data in them', picker) : '');
  }

  const apiLoginSlot = h('div');
  const apiRequestPanel = h('div', { class: 'step-body api-request', 'aria-label': 'The request' },
    h('div', { class: 'api-grid' }, labeled('Method', methodSelect), labeled('Where the JSON is', apiSourceSelect)),
    embeddedRow, postBlock, apiLoginSlot);
  apiLoginSlot.append(login.node);

  const apiResponse = h('div', { 'aria-live': 'polite' });
  const apiTreeBox = h('div', { class: 'step-body' });

  const apiPagePair = labeled('Page/cursor parameter name', input('api_page_param', { class: 'mono' }),
    'The query parameter ScrapeDesk sets on each request');
  const apiPageSizePair = labeled('Items per page', input('api_page_size', { type: 'number', min: 1, max: 1000 }),
    'Used to calculate the offset');
  const apiCursorPair = labeled('JSON path to the next cursor', input('api_cursor_path', { class: 'mono', placeholder: 'e.g. next_cursor, meta.next' }),
    'Read from each response - a full URL or a token both work');
  const apiContinuePair = labeled('JSON path that says there is a next page (optional)',
    input('api_continue_path', { class: 'mono', placeholder: 'e.g. has_more, data.pageInfo.hasNextPage' }),
    'Paging stops as soon as this is false, instead of asking for one more empty page');
  const pageInSelect = h('select', { 'aria-label': 'Where the page value goes', onchange: () => { draft.api_page_in = pageInSelect.value; showApiPaginationOptions(); } },
    [['query', 'In the address'], ['body', 'In the request body']].map(([value, text]) => h('option', { value, text })));
  pageInSelect.value = draft.api_page_in;
  const apiPageInPair = labeled('Send the page value', pageInSelect, 'POST requests with a body only');
  function showApiPaginationOptions() {
    const counting = ['page_param', 'offset_param', 'cursor_path'].includes(draft.api_pagination);
    const bodyPossible = draft.api_method === 'POST' && draft.api_body_type !== 'none';
    apiPagePair.hidden = !counting;
    apiPageSizePair.hidden = draft.api_pagination !== 'offset_param';
    apiCursorPair.hidden = draft.api_pagination !== 'cursor_path';
    apiPageInPair.hidden = !(counting && bodyPossible);
    apiContinuePair.hidden = !counting;
    const inBody = counting && bodyPossible && draft.api_page_in === 'body';
    apiPagePair.querySelector('small').textContent = !inBody ? 'The query parameter ScrapeDesk sets on each request'
      : draft.api_body_type === 'graphql' ? 'The name of the GraphQL variable that takes the page value, for example after'
        : draft.api_body_type === 'json' ? 'The field in the JSON body that takes the page value, for example page or paging.cursor'
          : 'The form field that takes the page value';
  }
  function showApiRequestOptions() {
    const post = draft.api_method === 'POST';
    postBlock.hidden = !post;
    postBlock.querySelector('.body-editor').hidden = draft.api_body_type === 'none';
    postBlock.querySelector('.graphql-only').hidden = draft.api_body_type !== 'graphql';
    const hint = BODY_HINTS[draft.api_body_type];
    if (hint) { bodyInput.placeholder = hint[0]; bodyHint.textContent = hint[1]; }
    embeddedRow.hidden = draft.api_source !== 'embedded';
    showApiPaginationOptions();
  }
  const apiPaginationSelect = h('select', {
    value: draft.api_pagination, onchange: () => { draft.api_pagination = apiPaginationSelect.value; showApiPaginationOptions(); },
  }, [['none', 'No pagination - one request only'], ['page_param', 'Increase a page number each request'],
      ['offset_param', 'Increase an offset each request'], ['cursor_path', 'Follow a cursor from the response'],
      ['link_header', 'Follow the “next” link in the Link header']]
    .map(([value, text]) => h('option', { value, text })));

  // What the answer looked like, clicked into a choice of items and columns.
  function showApiAnswer(result) {
    apiResponse.replaceChildren(responseBar(result.response));
    apiTreeBox.replaceChildren();
    apiTree = null;
    if (result.tree) {
      apiTree = jsonTreeView(result.tree, {
        state: () => ({ itemPath: apiItemChosen ? draft.api_item_path : null, fields: draft.api_fields }),
        onItems: useAsItems, onField: addColumnFrom,
      });
      apiTreeBox.replaceChildren(h('h3', { text: 'The answer' }),
        h('p', { class: 'hint', text: 'Choose the list that holds the items, then add the values you want as columns.' }),
        apiTree.node);
    }
    embeddedChoices(result.embedded_blocks);
  }
  function useAsItems(node) {
    draft.api_item_path = node.path;
    apiItemChosen = true;
    apiItemPathInput.value = node.path;
    const onlyTheStarter = draft.api_fields.length === 0
      || (draft.api_fields.length === 1 && draft.api_fields[0].name === 'title' && draft.api_fields[0].path === '');
    if (onlyTheStarter) {
      const found = starterFields(node, node.path, node.type === 'object');
      if (found.length) draft.api_fields.splice(0, draft.api_fields.length, ...found);
    }
    apiFieldsEditor.render();
    apiTree.show(node.type === 'array' ? `${node.path}[0]` : node.path);
  }
  function addColumnFrom(node, path) {
    const taken = new Set(draft.api_fields.map(field => field.name));
    draft.api_fields.push({ name: columnName(path, taken), path });
    apiFieldsEditor.render();
  }

  // Request headers and query parameters (where API keys go). API mode and data files both use them, so the block moves
  // to whichever of the two is showing.
  const keysBlock = h('div', { class: 'step-body' },
    h('div', {}, h('strong', { text: 'Request headers' }), h('small', { class: 'hint', text: ' e.g. Authorization: Bearer your-token' })),
    h('small', { class: 'hint', text: secretStoreNote(meta.secret_store) }),
    apiHeadersEditor.node,
    h('div', {}, h('button', { class: 'btn small', type: 'button', text: 'Add header', onclick: () => apiHeadersEditor.add() })),
    h('div', {}, h('strong', { text: 'Query parameters' }), h('small', { class: 'hint', text: ' e.g. an API key sent as ?api_key=...' })),
    apiParamsEditor.node,
    h('div', {}, h('button', { class: 'btn small', type: 'button', text: 'Add parameter', onclick: () => apiParamsEditor.add() })));
  const apiKeysSlot = h('div');
  apiKeysSlot.append(keysBlock);

  const apiFieldsSection = h('div', { class: 'step-body' },
    apiTreeBox,
    labeled('Item path (JMESPath)', apiItemPathInput, 'Where the list of items is in the JSON'),
    apiFieldsEditor.node,
    h('div', { class: 'actions' },
      h('button', { class: 'btn small', type: 'button', text: 'Add API field', onclick: () => apiFieldsEditor.add() })),
    h('details', {}, h('summary', { text: 'Headers, parameters and pagination' }),
      h('div', { class: 'step-body' },
        apiKeysSlot,
        labeled('Pagination', apiPaginationSelect),
        labeled('USD per 1,000 API requests (optional)',
          input('api_usd_per_1000', { type: 'number', min: 0, max: 1000000, step: 'any' }),
          'Estimate only. Includes retries and redirects. Excludes previews and site rules. Leave blank for unknown rates.'),
        h('div', { class: 'api-grid' }, apiPagePair, apiPageSizePair, apiCursorPair, apiContinuePair, apiPageInPair))));
  showApiRequestOptions();

  // Step 1: the page
  function browserCheck(key, title) {
    const node = h('input', { type: 'checkbox' });
    node.checked = draft.browser[key];
    node.addEventListener('change', () => { draft.browser[key] = node.checked; });
    return h('label', { class: 'check' }, node, h('span', { text: title }));
  }
  function browserNumber(key, min, max) {
    const node = h('input', { type: 'number', min, max, value: draft.browser[key] });
    node.addEventListener('input', () => { draft.browser[key] = Number(node.value); });
    return node;
  }
  const profileSelect = h('select', { 'aria-label': 'Saved browser session' },
    h('option', { value: '', text: 'No saved session' }));
  const profileRow = labeled('Saved browser session', profileSelect, 'Same HTTPS site only. Manage profiles under Browser sessions.');
  profileSelect.onchange = () => { draft.profile_id = profileSelect.value || null; workflow.invalidate(); };
  profileSelect.disabled = true;
  api('/profiles').then(profiles => {
    for (const profile of profiles) {
      profileSelect.append(h('option', { value: profile.id, disabled: profile.status !== 'active',
        text: profile.name + ' · ' + profile.origin + ' · ' + sessionLabels[profile.status] }));
    }
    if (draft.profile_id && !profiles.some(profile => profile.id === draft.profile_id)) {
      profileSelect.append(h('option', { value: draft.profile_id, disabled: true, text: 'Missing profile' }));
    }
    profileSelect.value = draft.profile_id || '';
    profileSelect.disabled = false;
  }).catch(error => toast(error.message, 'error'));
  const browserSettings = h('details', {}, h('summary', { text: 'Browser settings' }),
    h('div', { class: 'grid' },
      labeled('Navigation timeout in seconds', browserNumber('timeout_seconds', 0, 300),
        '0 uses the app limit. A shorter value stops slow page loads sooner.'),
      labeled('Concurrent browser pages', browserNumber('concurrency', 1, 2), 'Choose 1 or 2.'),
      h('div', { class: 'step-body' },
        browserCheck('visible', 'Show the browser window'),
        browserCheck('block_images', 'Skip images'),
        browserCheck('block_media', 'Skip audio and video'),
        browserCheck('block_fonts', 'Skip web fonts'))));
  const urlInput = input('start_url', { type: 'url', class: 'mono', placeholder: 'https://example.com/products', 'aria-label': 'Page address' });
  const addressRow = h('div', { class: 'address' }, urlInput, findButton);
  fileBuilder = makeFileBuilder({
    draft, scraperId, forThisScraper, urlInput, addressRow, findButton, limits: meta.limits,
    refreshKeyOptions: renderKeyOptions, nameBox: value => { controls.name.value = value; },
  });
  const fileStepBox = h('div', { class: 'step-body' }, fileBuilder.sourceNode, fileBuilder.answerNode);
  const scrollLabel = labeled('Scroll to the bottom this many times', input('scroll_times', { type: 'number', min: 0, max: 50 }), 'Browser mode, for endless lists');
  const proxyCheck = checkbox('use_proxy', meta.proxy_configured ? 'Send requests through the proxy' : 'Use a proxy (configure Proxy settings first)', { disabled: !meta.proxy_configured && !draft.use_proxy });
  const pageTitle = h('h2', { text: 'The page' });
  const pageDemos = h('div', { class: 'demo-links' }, 'Practice pages:', practice('Shop', '/demo/shop', 'http'),
    practice('JavaScript shop', '/demo/shop-js', 'browser', '#more'),
    practice('Next button', '/demo/shop-next', 'browser'), practice('Job table', '/demo/jobs', 'http'));
  const fileDemos = h('div', { class: 'demo-links' }, 'Practice data files:', practiceFile('Permits (CSV)', '/demo/data/permits.csv'),
    practiceFile('Permits (Excel)', '/demo/data/permits.xlsx'), practiceFile('Permits (PDF)', '/demo/data/permits.pdf'),
    practiceFile('Open-data portal', '/demo/data'));
  const pageStep = h('form', { class: 'step', novalidate: true, onsubmit: event => { event.preventDefault(); findData(); } },
    h('div', { class: 'step-number', text: '1' }),
    h('div', { class: 'step-body' },
      pageTitle,
      addressRow,
      h('div', { class: 'modes' }, modeChoice('auto', 'Smart: picks Fast, Browser, JSON/API or a data file (recommended)'),
        modeChoice('http', 'Fast: reads the page as the server sends it'), modeChoice('browser', 'Browser: for pages built with JavaScript'),
        modeChoice('api', 'JSON/API: for a REST API or a plain JSON address'),
        modeChoice('file', 'Data file: CSV, Excel, JSON, XML, ZIP or PDF')),
      fileStepBox,
      apiRequestPanel,
      apiResponse,
      browserSettings,
      profileRow,
      workflow.panel,
      pageDemos, fileDemos,
      h('details', {}, h('summary', { text: 'Loading options' }),
        h('div', { class: 'grid' }, scrollLabel,
          h('div', { class: 'step-body' }, checkbox('obey_robots', 'Follow the site’s robots.txt rules'), proxyCheck))),
      engineNote,
      suggestions));

  // Step 2: the data
  const wanted = h('input', { maxlength: 500, placeholder: 'For example: product name, price and link', 'aria-label': 'Describe the data you want' });
  const localButton = h('button', { class: 'btn', type: 'button', text: 'Suggest locally',
    onclick: () => wanted.value.trim() ? findData(wanted.value.trim()) : wanted.focus() });
  const aiButton = h('button', {
    class: 'btn', type: 'button', text: 'Suggest with AI', onclick: () => busy(aiButton, 'Asking…', async () => {
      if (!confirm('Send your description and a simplified page structure to the configured AI service? Remove sensitive details first. API charges may apply.')) return;
      const result = await api(forThisScraper('/ai-suggest'), { method: 'POST', body: { ...pageSettings(), wanted: wanted.value } });
      if (draft.mode === 'auto') {
        draft.mode = result.mode;
        controls[`mode_${draft.mode}`].checked = true;
        showModeOptions();
      }
      advice.replaceChildren();
      showSuggestions(result.suggestions);
    }),
  });
  // Catch the two usual gaps here, with advice, instead of a validation error.
  function ready() {
    if (draft.workflow.length && draft.mode !== 'browser') {
      toast('Switch back to Browser mode to run or remove the saved workflow steps.', 'error');
      return false;
    }
    if (draft.mode === 'file') {
      const problem = fileBuilder.ready();
      if (problem) toast(problem, 'error');
      return !problem;
    }
    if (!draft.start_url) { controls.start_url.focus(); toast('Enter a page address first.', 'error'); return false; }
    if (draft.mode === 'api') {
      if (!draft.api_fields.length) { toast('Add at least one API field first.', 'error'); return false; }
      return true;
    }
    if (!draft.item_selector) { controls.item_selector.focus(); toast('Press “Find data” first, or type an item selector.', 'error'); return false; }
    return true;
  }
  const testButton = h('button', {
    class: 'btn', type: 'button', text: 'Test on first page', onclick: () => ready() && busy(testButton, 'Testing…', async () => {
      const snapshot = JSON.stringify(draft);
      verified = null;
      if (draft.mode === 'file') {
        const tried = await fileBuilder.test();
        if (id === pageId && tried?.count > 0 && snapshot === JSON.stringify(draft)) verified = snapshot;
        return;
      }
      const result = await api(forThisScraper('/preview'), { method: 'POST', body: draft });
      if (id !== pageId) return;
      if (snapshot !== JSON.stringify(draft)) throw new Error('Settings changed. Test again to refresh the preview.');
      if (result.count > 0) verified = snapshot;
      if (result.response) apiResponse.replaceChildren(responseBar(result.response));
      renderPreview(result.rows, result.count, result.detail_preview_limit, result);
    }),
  });

  // Deep scraping: follow each item's own link, and merge fields from that page in.
  const detailLinkInput = h('input', {
    class: 'mono', value: draft.detail_link_selector,
    placeholder: 'selector for the link to the detail page, e.g. h3 a',
  });
  detailLinkInput.addEventListener('input', () => { draft.detail_link_selector = detailLinkInput.value.trim(); });
  const detailEnabled = h('input', { type: 'checkbox' });
  detailEnabled.checked = !!draft.detail_depth;
  const depth = h('select', {}, ...[1, 2, 3].map(n => h('option', { value: n, text: String(n) })));
  depth.value = String(draft.detail_depth || 1);
  const nextDetail = labeled('Link on each detail page', input('detail_next_selector', { class: 'mono' }),
    'Follow the first matching link. Missing fields keep their earlier values.');
  depth.addEventListener('change', () => {
    draft.detail_depth = Number(depth.value);
    showDetailOptions();
  });
  const detailBody = h('div', { class: 'step-body' },
    labeled('Detail-page link selector', detailLinkInput, 'Found inside each item above - often the same selector as its title link'),
    h('div', { class: 'grid' },
      labeled('Detail levels', depth), nextDetail,
      labeled('Detail page limit per run', input('max_detail_pages', { type: 'number', min: 0, max: 100000 }),
        '0 uses only the row, depth and run limits.'),
      labeled('Authorized external origins', input('detail_origins', { placeholder: 'https://catalog.example' }),
        'Leave blank for the original site only. Separate authorized HTTPS origins with commas.')),
    detailFieldsEditor.node,
    h('button', { class: 'btn small', type: 'button', text: 'Add detail column', onclick: () => detailFieldsEditor.add() }));
  function showDetailOptions() {
    detailBody.hidden = !detailEnabled.checked;
    nextDetail.hidden = Number(depth.value) === 1;
  }
  detailEnabled.addEventListener('change', () => {
    draft.detail_depth = detailEnabled.checked ? Number(depth.value) : 0;
    if (detailEnabled.checked && !draft.detail_link_selector) {
      const likelyLink = draft.fields.find(f => f.type === 'link');
      if (likelyLink) { draft.detail_link_selector = likelyLink.selector; detailLinkInput.value = likelyLink.selector; }
    }
    showDetailOptions();
  });
  showDetailOptions();
  const detailSection = h('div', { class: 'step-body' },
    h('label', { class: 'check' }, detailEnabled,
      h('span', { text: 'Also open each item’s own page, to collect fields that aren’t on the listing (phone, email, address, …)' })),
    detailBody);

  const pickColumn = h('button', { class: 'btn', type: 'button', text: 'Pick a column visually',
    onclick: () => busy(pickColumn, 'Loading sample…', async () => {
      if (!draft.start_url) throw new Error('Enter a page address first.');
      if (draft.fields.length >= 40) throw new Error('A listing supports up to 40 columns.');
      const settings = { ...pageSettings(), item_selector: draft.item_selector };
      const result = await api('/pick', { method: 'POST', body: settings });
      if (!pickColumn.isConnected) return;
      if (settings.start_url !== draft.start_url || settings.mode !== draft.mode ||
          settings.item_selector !== draft.item_selector) throw new Error('Source changed. Reload the sample.');
      openColumnPicker(result, draft.fields, field => {
        draft.item_selector = controls.item_selector.value = result.item_selector;
        draft.mode = result.mode;
        controls['mode_' + result.mode].checked = true;
        showModeOptions();
        if (draft.fields.length === 1 && draft.fields[0].name === 'title' && !draft.fields[0].selector
            && !saved && !settings.item_selector) draft.fields.splice(0, 1);
        draft.fields.push(field);
        fieldsEditor.render();
        preview.replaceChildren();
        toast('Column added. Test on first page to preview it.');
      });
    }) });
  const htmlFieldsSection = h('div', { class: 'step-body' },
    labeled('Item selector', input('item_selector', { class: 'mono', placeholder: 'article.product' }), 'Matches each repeated block, such as one product or one table row'),
    fieldsEditor.node,
    h('div', { class: 'actions' },
      h('button', { class: 'btn', type: 'button', text: 'Add column', onclick: () => fieldsEditor.add() }), pickColumn),
    detailSection);

  const dataTitle = h('h2', { text: 'What to collect' });
  const askRow = h('div', { class: 'ask-ai' }, wanted, localButton, meta.ai_enabled && aiButton);
  const askHint = h('p', { class: 'hint', text: 'Local suggestions use the source and your description without contacting an AI provider.' });
  const fileDataBox = h('div', { class: 'step-body' }, fileBuilder.mappingNode);
  const dataStep = h('section', { class: 'step' },
    h('div', { class: 'step-number', text: '2' }),
    h('div', { class: 'step-body' },
      dataTitle,
      askRow,
      askHint,
      advice,
      htmlFieldsSection,
      apiFieldsSection,
      fileDataBox,
      testButton,
      preview, fileBuilder.previewNode));

  // Step 3: how to run
  const loadMore = labeled('“Load more” button selector', input('load_more_selector', { class: 'mono', placeholder: 'button.load-more' }), 'Clicked until it disappears or the page limit is reached');
  const pageParameter = labeled('Page number parameter', input('html_page_param', { class: 'mono', maxlength: 60, placeholder: 'e.g. page' }),
    'For ?page=2 enter page. Starts at 1 unless the address gives a number. Leave blank to follow links.');
  const paramStep = labeled('Page parameter step', input('html_page_step', { type: 'number', min: 1, max: 10000 }),
    '1 for page numbers (page=2, 3). For an offset such as offset=20, 40, enter how many records one page holds.');
  controls.html_page_step.addEventListener('change', () => {
    if (!(draft.html_page_step >= 1)) controls.html_page_step.value = draft.html_page_step = 1;
  });
  const nextButton = labeled('JavaScript Next button', input('next_button_selector', { class: 'mono', placeholder: 'button.next' }),
    'For a button that replaces the results in place. Verify the selector before running.');
  function showModeOptions() {
    const isFile = draft.mode === 'file';
    profileRow.hidden = draft.mode !== 'browser';
    workflow.panel.hidden = draft.mode !== 'browser';
    browserSettings.hidden = !['auto', 'browser'].includes(draft.mode);
    nextButton.hidden = draft.mode !== 'browser';
    pageParameter.hidden = paramStep.hidden = draft.mode === 'api' || isFile;
    loadMore.hidden = draft.mode !== 'browser';
    htmlFieldsSection.hidden = draft.mode === 'api' || isFile;
    pickColumn.hidden = draft.mode === 'api' || isFile;
    apiFieldsSection.hidden = draft.mode !== 'api';
    apiRequestPanel.hidden = draft.mode !== 'api';
    apiResponse.hidden = draft.mode !== 'api';
    findButton.textContent = findLabel();
    // a data file is not crawled: no pages, no waiting between requests, no scrolling, no selectors
    fileStepBox.hidden = !isFile;
    fileDataBox.hidden = !isFile;
    fileBuilder.previewNode.hidden = !isFile;
    preview.hidden = isFile;
    pageDemos.hidden = isFile;
    fileDemos.hidden = !isFile;
    for (const box of [...crawlOnly, nextBox, scrollLabel, proxyCheck]) box.hidden = isFile;
    askRow.hidden = askHint.hidden = isFile;
    advice.hidden = isFile;
    pageTitle.textContent = isFile ? 'The file' : 'The page';
    dataTitle.textContent = isFile ? 'Which columns and rows to keep' : 'What to collect';
    testButton.textContent = isFile ? 'Test on the first rows' : 'Test on first page';
    // the login helper and the request headers and parameters (where a key goes) are shared with API mode
    (isFile ? fileBuilder.loginSlot : apiLoginSlot).append(login.node);
    (isFile ? fileBuilder.keysSlot : apiKeysSlot).append(keysBlock);
    login.render();
    fileBuilder.show(isFile);
    renderKeyOptions();
  }

  const save = (button, andRun) => ready() && busy(button, 'Saving…', async () => {
    if (schedule.value === 'once') {
      const instant = new Date(once.value);
      if (!(instant.getTime() > Date.now())) throw new Error('Choose a future local time.');
      draft.schedule_once = instant.toISOString();
    }
    if (schedule.value === 'custom' && (!custom.value || !custom.checkValidity()))
      throw new Error('Choose a whole interval between 15 and 43200 minutes.');
    // Smart Mode resolves to a concrete engine when "Find data" runs; if it never
    // did (selectors typed by hand), fall back to Fast rather than saving "auto".
    if (draft.mode === 'auto') draft.mode = 'http';
    const scraper = scraperId
      ? await api(`/scrapers/${scraperId}`, { method: 'PUT', body: draft })
      : await api('/scrapers', { method: 'POST', body: draft });
    if (andRun) await startRun(scraper.id);
    else { toast('Scraper saved'); location.hash = '#/scrapers'; }
  });
  const saveRunButton = h('button', { class: 'btn primary', type: 'button', text: 'Save and run', onclick: () => save(saveRunButton, true) });
  const saveButton = h('button', { class: 'btn', type: 'button', text: 'Save', onclick: () => save(saveButton, false) });
  const preset = SCHEDULES.some(([minutes]) => minutes === draft.schedule_minutes);
  const initial = draft.schedule_once ? new Date(draft.schedule_once) : null;
  const once = h('input', { type: 'datetime-local', step: 1, value: initial ?
    new Date(initial.getTime() - initial.getTimezoneOffset() * 60000).toISOString().slice(0, 19) : '' });
  const custom = h('input', { type: 'number', min: 15, max: 43200, step: 1,
    value: preset ? 90 : draft.schedule_minutes, oninput: () => { draft.schedule_minutes = Number(custom.value); } });
  const dateBox = labeled('Run once at', once, 'Local time on this computer');
  const intervalBox = labeled('Interval in minutes', custom, '15 minutes to 30 days');
  const schedule = h('select', { value: initial ? 'once' : preset ? String(draft.schedule_minutes) : 'custom',
    onchange: scheduleChanged }, [...SCHEDULES, ['once', 'Once at a chosen time'], ['custom', 'Custom interval']]
    .map(([value, text]) => h('option', { value, text })));
  function scheduleChanged() {
    dateBox.hidden = schedule.value !== 'once';
    intervalBox.hidden = schedule.value !== 'custom';
    if (dateBox.hidden) draft.schedule_once = null;
    draft.schedule_minutes = !dateBox.hidden ? 0 : Number(intervalBox.hidden ? schedule.value : custom.value);
  }
  scheduleChanged();

  const pagesBox = labeled('Pages to visit, at most', input('max_pages', { type: 'number', min: 1, max: 500 }));
  const rowsBox = labeled('Rows to collect, at most', input('max_items', { type: 'number', min: 1 }));
  const delayBox = labeled('Seconds between requests', input('delay', { type: 'number', min: 0, max: 60, step: 0.5 }), 'Slower is kinder to the site');
  const crawlOnly = [pagesBox, rowsBox, delayBox];  // settings that only mean something when pages are crawled
  const nextBox = labeled('“Next page” selector', input('next_selector', { class: 'mono', placeholder: 'leave empty to find it' }));
  const runStep = h('section', { class: 'step' },
    h('div', { class: 'step-number', text: '3' }),
    h('div', { class: 'step-body' },
      h('h2', { text: 'How to run it' }),
      h('div', { class: 'grid' },
        labeled('Name', input('name', { placeholder: 'My scraper', maxlength: 100 })),
        pagesBox, rowsBox,
        labeled('Time limit in seconds', input('max_runtime_seconds', { type: 'number', min: 0, max: 604800 }),
          '0 means no time limit. Stopping keeps rows already saved.'),
        delayBox,
        labeled('Repeat', schedule, 'Runs only while ScrapeDesk is open'), dateBox, intervalBox,
        labeled('Compare runs by', keySelect, 'The column that identifies one item'),
        nextBox,
        pageParameter, paramStep, loadMore, nextButton),
      h('div', { class: 'actions' }, saveRunButton, saveButton)));

  controls.start_url.addEventListener('input', workflow.invalidate);
  showModeOptions();
  view.replaceChildren(h('h1', { text: scraperId ? 'Edit scraper' : 'New scraper' }), pageStep, dataStep, runStep);
  if ((scraperId || duplicate) && draft.mode === 'file') fileBuilder.inspect().catch(error => toast(error.message, 'error'));
  if (duplicate) pageStep.before(h('p', { class: 'notice', text:
    'Review this copy before use. Schedules, login sessions, permissions, URL parameters, API headers and bodies were cleared. Check the address, proxy choice and workflow values.' }));
  if (entry === 'workflow') {
    view.querySelector('h1').textContent = 'Workflow builder';
    workflow.panel.open = true;
    const map = workflowMap(draft, controls, workflow);
    pageStep.before(map.node);
    // typing, ticking and the buttons that add, remove or move steps all change the draft: look again after each,
    for (const section of [pageStep, dataStep, runStep]) {
      for (const type of ['input', 'change', 'click']) section.addEventListener(type, () => map.refresh());  // bubbles after the control has changed the draft
    }
    controls.start_url.focus({ preventScroll: true });  // the page opens on the map, not scrolled down to the address box
  }
  if (entry === 'visual') {
    view.querySelector('h1').textContent = 'Visual selector';
    pickColumn.textContent = 'Open visual sample';
    pageStep.querySelector('.address').after(pickColumn);
    controls.start_url.focus();
  }

  if (guided) {
    view.querySelector('h1').textContent = 'Guided setup';
    const stages = [pageStep, dataStep, runStep];
    const progress = h('ol', { class: 'guide-progress', 'aria-label': 'Setup progress' },
      ['Source', 'Fields & preview', 'Limits & launch'].map(text => h('li', { text })));
    view.insertBefore(progress, pageStep);
    const action = (text, onclick) => h('button', { type: 'button', class: 'btn', text, onclick });
    const body = section => section.querySelector('.step-body');
    const ask = wanted.parentElement;
    pageStep.querySelector('.modes').before(ask, ask.nextElementSibling);
    body(pageStep).append(h('div', { class: 'actions' },
      h('a', { href: '#/connectors', text: 'Start from an API connector' }),
      action('Choose fields', () => {
        if (draft.mode === 'file') {  // a file may have no address: it is the chosen or uploaded file that counts
          if (!draft.file_id && !draft.start_url) return toast(fileBuilder.ready(), 'error');
          if (!fileBuilder.hasAnswer()) return toast('Press “Look at the file” first, so you can see what is in it.', 'error');
          return showStage(1);
        }
        if (!draft.start_url) return controls.start_url.focus();
        if (findButton.disabled || aiButton.disabled) return toast('Wait for analysis to finish.', 'error');
        showStage(1);
      })));
    const paging = h('div', { class: 'step-body' }, h('h3', { text: 'Pagination' }),
      h('div', { class: 'grid' }, controls.next_selector.closest('label'), pageParameter, paramStep, loadMore, nextButton));
    testButton.before(paging);
    const review = h('p', { class: 'hint', role: 'status' });
    body(dataStep).append(review, h('div', { class: 'actions' },
      action('Back to source', () => showStage(0)),
      action('Review limits', () => {
        if (testButton.disabled || verified !== JSON.stringify(draft)) {
          review.textContent = `Use ${testButton.textContent} and check that your current settings return rows.`;
          testButton.focus();
          return;
        }
        showStage(2);
      })));
    const recap = h('p', { class: 'hint' });
    body(runStep).querySelector('h2').after(recap);
    saveRunButton.before(action('Back to fields', () => showStage(1)));
    body(runStep).append(h('p', { class: 'hint', text: 'Save and run opens the live monitor. When the run finishes, use Clean or download selected rows from Data.' }));
    function showStage(index) {
      paging.hidden = draft.mode === 'api' || draft.mode === 'file';
      if (index === 1 && draft.mode === 'api') apiFieldsSection.querySelector('details').open = true;
      if (index === 2) {
        const names = draft.mode === 'file' ? fileBuilder.keptNames()
          : (draft.mode === 'api' ? draft.api_fields : draft.fields).map(f => f.name);
        recap.textContent = (ENGINE_LABELS[draft.mode] || 'Smart') + ' · ' + names.join(', ');
      }
      review.textContent = '';
      stages.forEach((section, i) => {
        section.hidden = i !== index;
        if (i === index) progress.children[i].setAttribute('aria-current', 'step');
        else progress.children[i].removeAttribute('aria-current');
      });
      const heading = stages[index].querySelector('h2');
      heading.tabIndex = -1;
      heading.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
    showStage(0);
  }
  if (!scraperId && !entry && quickStartUrl) {
    draft.start_url = quickStartUrl;
    controls.start_url.value = quickStartUrl;
    quickStartUrl = '';
    findData();
  }
  if (!scraperId && !entry && quickStartFile) {
    const chosen = quickStartFile;
    quickStartFile = null;
    draft.mode = 'file';
    controls.mode_file.checked = true;
    showModeOptions();
    fileBuilder.chooseUploadedFile(chosen.id, chosen.name).catch(error => toast(error.message, 'error'));
  }
}

/* ---------------------------------------------------------------- one run */

async function runPage(id, runId, initialTab = 'data') {
  let run = await api(`/runs/${runId}`);
  const chooseSession = run.status === 'waiting_verification' && !run.config.profile_id;
  const sessions = chooseSession ? await api('/profiles') : [];
  const profile = h('select', { 'aria-label': 'Verified browser session' },
    h('option', { value: '', text: 'Choose verified session' }),
    sessions.filter(p => p.status === 'active' && p.origin === new URL(run.config.start_url).origin)
      .map(p => h('option', { value: p.id, text: p.name })));
  if (id !== pageId) return;
  const header = h('div', { class: 'step-body' });
  const panel = h('div', { class: 'tab-panel', role: 'tabpanel' });
  const state = { tab: initialTab, search: '', offset: 0, request: 0 };
  const PAGE_SIZE = Number(deskPreference('rows'));

  function renderHeader() {
    const meter = run.meter;
    const rate = meter?.seconds > 0 ? meter.requests / meter.seconds : null;
    const estimate = meter && run.status === 'running' && run.pages >= 2 && run.pages < run.config.max_pages
      ? Math.ceil(meter.seconds * (run.config.max_pages - run.pages) / run.pages) : null;
    const seconds = run.started_at ? Math.max(0, Math.round((new Date(run.finished_at ?? Date.now()) - new Date(run.started_at)) / 1000)) : null;
    const fact = (name, content) => h('div', {}, h('dt', { text: name }), h('dd', {}, content));
    const retry = run.status === 'failed';
    const again = h('button', { class: 'btn', type: 'button', text: retry ? 'Retry' : 'Run again',
      onclick: () => busy(again, 'Starting…', async () => {
        if (!retry) return startRun(run.scraper_id);
        const repeat = run.config.workflow?.length || run.config.api_method === 'POST';
        if (repeat && !confirm('Start over with the current credentials? Confirm you have permission to repeat these actions.')) return;
        const result = await api(`/runs/${runId}/retry?confirmed=${Boolean(repeat)}`, { method: 'POST' });
        location.hash = `#/run/${result.run_id}`;
      }) });
    const waiting = run.status.startsWith('waiting_');
    const resumable = waiting || ['paused', 'interrupted'].includes(run.status);
    const pause = h('button', { class: 'btn', type: 'button', text: resumable ? 'Resume' : 'Pause',
      onclick: () => busy(pause, resumable ? 'Resuming…' : 'Pausing…', async () => {
        if (resumable && !confirm('Resume this run? The site must permit continued access. Browser and detail runs restart from the first page and skip duplicate records. Searches may repeat.')) return;
        const selection = chooseSession && profile.value ? '&profile_id=' + encodeURIComponent(profile.value) : '';
        run = await api(`/runs/${runId}/${resumable ? 'resume?confirmed=true' + selection : 'pause'}`, { method: 'POST' });
        route();
      }) });
    const stop = h('button', {
      class: 'btn danger', type: 'button', text: 'Stop', onclick: () => busy(stop, 'Stopping…', async () => {
        run = await api(`/runs/${runId}/stop`, { method: 'POST' });
        renderHeader();
      }),
    });
    header.replaceChildren(...[
      h('div', { class: 'page-head' },
        h('h1', { dir: 'auto', text: `${run.config.name}, run #${run.id}` }),
        h('div', { class: 'actions' }, waiting && h('a', { class: 'btn', href: '#/sessions', text: 'Browser sessions' }),
          chooseSession && waiting && profile, isActive(run.status) || resumable ? [pause, stop] : again,
          h('a', { class: 'btn', href: `#/edit/${run.scraper_id}`, text: 'Edit scraper' }),
          h('a', { class: 'btn', href: `/api/runs/${runId}/diagnostics`, download: '', text: 'Download diagnostics' }),
          h('a', { class: 'btn', href: `/api/runs/${runId}/configuration`, download: '', text: 'Export rules' }),
          !isActive(run.status) && h('a', { class: 'btn', href: `/api/runs/${runId}/failures`, download: '', text: 'Failed URLs' }),
          run.items > 0 && [['xlsx', 'Download Excel'], ['csv', 'CSV'], ['json', 'JSON']].map(([format, text]) => h('a', {
            class: format === 'xlsx' ? 'btn primary' : 'btn', href: `/api/runs/${runId}/export?format=${format}`,
            download: '', text,
          })))),
      h('dl', { class: 'facts' },
        fact('Status', badge(run.status)), fact('Rows', number(run.items)), run.config.mode !== 'file' && fact('Pages', String(run.pages)),
        fact('Engine', LOADS_WITH[run.config.mode] || run.config.mode),
        meter && meter.origin && fact('Last request origin', meter.origin),
        meter && run.status === 'running' && fact('Stage', meter.stage),
        meter && fact('HTTP successes', number(meter.success)),
        meter?.api_attempts > 0 && fact('API attempts', number(meter.api_attempts)),
        meter?.api_estimated_usd != null && fact('Estimated API cost',
          meter.api_estimated_usd.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 8 })),
        meter && fact('Request failures', number(meter.failed)),
        meter && fact('Duplicate rows', number(meter.duplicates)),
        meter && fact('Received', formatSize(meter.bytes)),
        meter && fact('Requests/sec', rate === null ? '–' : rate.toFixed(2)),
        run.status === 'running' && fact('Time to page limit', estimate === null ? 'Unknown' : '≈ ' + estimate + ' s'),
        run.proxy_usage && fact('Proxy received', number(run.proxy_usage.bytes) + ' bytes'),
        run.proxy_usage && fact('Proxy estimate', run.proxy_usage.estimated_usd == null ? 'Rate unknown' :
          '$' + run.proxy_usage.estimated_usd.toFixed(6)),
        fact('Started', when(run.started_at)), fact('Took', seconds === null ? '–' : `${seconds} s`),
        run.resources && fact('Worker processes', String(run.resources.processes)),
        run.resources && fact('Memory (RSS)', `${(run.resources.rss_bytes / 1048576).toFixed(1)} MiB`),
        run.resources && fact('CPU time', `${run.resources.cpu_seconds} s`),
        run.config.mode === 'file' && !run.config.start_url
          ? fact('File', h('span', { dir: 'auto', text: (run.source_label ?? '').replace(/^Uploaded file: /, '') || 'An uploaded file' }))
          : fact(run.config.mode === 'file' ? 'File' : 'Page', h('a', { href: run.config.start_url, target: '_blank', rel: 'noopener noreferrer', text: 'Open' }))),
      isActive(run.status) && h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Scraping' }),
      run.screenshot_at && h('section', { class: 'sheet browser-view' }, h('h2', { text: 'Browser view' }),
        h('p', { class: 'hint', text: `The page as the browser last saw it, at ${when(run.screenshot_at)}. It stays on this computer and is deleted with the scraper.` }),
        h('img', { src: `/api/runs/${runId}/screenshot?at=${encodeURIComponent(run.screenshot_at)}`, loading: 'lazy',
          alt: 'The page the browser last loaded for this run, as a picture' })),
      run.recent?.length && h('section', { class: 'sheet' }, h('h2', { text: 'Latest rows' }),
        dataTable(Object.keys(run.recent[0]), run.recent, [])),
      run.diagnosis && h('section', { class: 'sheet' }, h('h2', { text: run.diagnosis[0] }),
        h('p', { text: run.diagnosis[1] }), h('p', { text: run.diagnosis[2] })),
      run.message && h('p', { class: `notice ${run.status === 'failed' ? 'bad' : ''}`, text: run.message }),
    ].filter(Boolean));
  }

  const results = h('div', { class: 'tab-panel' });
  const search = h('input', { type: 'search', placeholder: 'Search these rows', 'aria-label': 'Search these rows' });
  const explorer = datasetExplorer(() => {
    state.offset = 0;
    results.replaceChildren(h('p', { role: 'status', text: 'Loading rows…' }));
    renderData().catch(e => {
      // say why where the rows would be, so "Loading rows…" is not left on screen; Reset view undoes the choice
      results.replaceChildren(h('p', { class: 'notice bad', role: 'alert', text: e.message }));
      toast(e.message, 'error');
    });
  });
  explorer.format = deskPreference('format');
  let searchTimer;
  search.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { state.search = search.value; explorer.refresh(); }, 250);
  });

  async function renderData() {
    const request = ++state.request;
    const query = new URLSearchParams({ q: state.search, offset: state.offset, limit: PAGE_SIZE, ...explorer.options });
    let data;
    try {
      data = await api(`/runs/${runId}/items?${query}`);
    } catch (e) {
      if (request !== state.request || id !== pageId) return;  // an older search failing must not cover a newer one
      throw e;
    }
    if (request !== state.request || id !== pageId) return;  // a newer search won
    explorer.init(data.columns);
    if (!data.total) {
      results.replaceChildren(h('div', { class: 'sheet empty-state', text: state.search || explorer.options.field ? 'No rows match your search.' : isActive(run.status) ? 'Waiting for the first rows…' : 'This run collected no rows.' }));
      return;
    }
    const move = step => { state.offset += step; renderData().catch(e => toast(e.message, 'error')); };
    const format = h('select', { 'aria-label': 'Download format' },
      ['csv', 'xlsx', 'json', 'jsonl', 'xml', 'sqlite'].map(value => h('option', { value, text: value.toUpperCase() })));
    format.value = explorer.format;
    const picks = data.columns.map(value => h('input', { type: 'checkbox', value, checked: !explorer.omit.has(value) }));
    const download = h('a', { class: 'btn', download: '', text: 'Download matching rows' });
    const update = () => {
      explorer.format = format.value;
      explorer.omit = new Set(picks.filter(c => !c.checked).map(c => c.value));
      const params = new URLSearchParams({ format: format.value, q: state.search, ...explorer.options });
      explorer.selected.forEach(key => params.append('selected', key));
      download.textContent = explorer.selected.size ? 'Download selected rows (' + explorer.selected.size + ')' : 'Download matching rows';
      picks.filter(c => c.checked).forEach(c => params.append('column', c.value));
      download.hidden = !params.has('column');
      download.href = `/api/runs/${runId}/export?${params}`;
    };
    update();
    results.replaceChildren(
      !isActive(run.status) && h('details', { class: 'sheet', onchange: update },
        h('summary', { text: 'Export matching rows and choose columns' }),
        h('div', { class: 'toolbar' }, format, download),
        h('div', { class: 'grid' }, picks.map(c => h('label', { class: 'check' }, c, c.value))),
        run.status === 'completed' && deliveryPanel(runId, state.search, data.total, picks,
          () => ({ ...explorer.options, selected: [...explorer.selected] }))),
      !isActive(run.status) && completenessPanel(runId, state.search, explorer.options),
      explorer.table(data, run.config.fields, update, !isActive(run.status)),
      h('div', { class: 'toolbar' },
        h('span', { class: 'hint', text: `Rows ${state.offset + 1} to ${state.offset + data.rows.length} of ${number(data.total)}` }),
        data.total > PAGE_SIZE && h('div', { class: 'actions' },
          h('button', { class: 'btn small', type: 'button', text: 'Previous', disabled: state.offset === 0, onclick: () => move(-PAGE_SIZE) }),
          h('button', { class: 'btn small', type: 'button', text: 'Next', disabled: state.offset + PAGE_SIZE >= data.total, onclick: () => move(PAGE_SIZE) }))));
  }

  let comparisonRequest = 0;
  async function renderChanges(baseline = '', selected = [], offset = 0) {
    const request = ++comparisonRequest;
    const query = new URLSearchParams();
    if (baseline) query.set('baseline', baseline);
    selected.forEach(name => query.append('field', name));
    const pageQuery = new URLSearchParams(query);
    if (offset) pageQuery.set('offset', offset);
    const data = await api(`/runs/${runId}/changes` + (pageQuery.size ? '?' + pageQuery : ''));
    if (state.tab !== 'changes' || request !== comparisonRequest) return;
    if (!data.previous_run) {
      panel.replaceChildren(h('div', { class: 'sheet empty-state', text: 'Nothing to compare yet. Changes appear once this scraper has finished successfully twice.' }));
      return;
    }
    const ownFields = [...(run.config.mode === 'api' ? run.config.api_fields : run.config.fields),
      ...(run.config.detail_fields ?? [])];
    const columns = data.columns;
    const history = h('select', { value: data.previous_run, 'aria-label': 'Earlier run',
      onchange: () => renderChanges(history.value).catch(e => toast(e.message, 'error')) },
      data.history.map(r => h('option', { value: r.id, text: `#${r.id} · ${when(r.finished_at)} · ${r.items} rows` })));
    const checks = columns.map(name => h('input', { type: 'checkbox', value: name, checked: selected.includes(name) }));
    const compareButton = h('button', { class: 'btn', type: 'button', text: 'Compare fields',
      onclick: () => busy(compareButton, 'Comparing…', () =>
        renderChanges(history.value, checks.filter(c => c.checked).map(c => c.value))) });
    const section = (title, content) => h('section', {}, h('h2', { text: title }), content);
    const none = h('p', { class: 'hint', text: offset ? 'No further entries in this group.' : 'None.' });
    const largest = Math.max(...Object.values(data.counts));
    const move = (text, next) => h('button', { class: 'btn', type: 'button', text,
      onclick: e => busy(e.currentTarget, 'Comparing…', () => renderChanges(data.previous_run, selected, next)) });
    panel.replaceChildren(
      h('div', { class: 'toolbar' }, h('label', { class: 'labeled' }, 'Earlier run', history),
        h('fieldset', {}, h('legend', { text: 'Watch columns (none selected means all)' }),
          checks.map(c => h('label', { class: 'check' }, c, c.value))), compareButton,
        data.counts.changed > 0 && h('a', { class: 'btn', download: '', text: 'Download changed rows',
          href: `/api/runs/${runId}/changes/export?${query}` })),
      largest > 200 && h('div', { class: 'toolbar' },
        offset > 0 && move('Previous changes', offset - 200),
        h('span', { text: 'Page ' + (offset / 200 + 1) + ' of ' + Math.ceil(largest / 200) + ' · Up to 200 entries per group' }),
        offset + 200 < largest && move('Next changes', offset + 200)),
      h('p', {}, 'Compared with ', h('a', { href: `#/run/${data.previous_run}`, text: `run #${data.previous_run}` }), ` by the column “${data.key_field}”.`),
      section(`Changed (${data.counts.changed})`, data.changed.length ? h('div', { class: 'table-wrap' }, h('table', {},
        h('thead', {}, h('tr', {}, ['Item', 'Column', 'Before', 'Now'].map(t => h('th', { scope: 'col', text: t })))),
        h('tbody', {}, data.changed.flatMap(entry => Object.entries(entry.changes).map(([name, value]) => h('tr', {},
          h('td', { dir: 'auto' }, h('span', { class: 'clamp', text: entry.row[columns[0]] || entry.key })),
          h('td', { text: name }),
          h('td', { dir: 'auto' }, h('del', { text: value.old || '–' })),
          h('td', { dir: 'auto' }, h('ins', { text: value.new || '–' }))))))))
        : none.cloneNode(true)),
      section(`New (${data.counts.added})`, data.added.length ? dataTable(columns, data.added, ownFields) : none.cloneNode(true)),
      section(`Gone (${data.counts.removed})`, data.removed.length ? dataTable(columns, data.removed, ownFields) : none));
  }

  async function renderLog() {
    const { log } = await api(`/runs/${runId}/log`);
    if (state.tab !== 'log') return;
    const existing = panel.querySelector('pre.log');
    const box = existing || h('pre', { class: 'log', tabindex: 0 });
    const follow = !existing || box.scrollHeight - box.clientHeight - box.scrollTop <= 4;
    const content = log || 'The log is empty.';
    if (box.textContent !== content) box.textContent = content;
    if (!existing) panel.replaceChildren(box);
    if (follow) box.scrollTop = box.scrollHeight;
  }

  let cleaning;
  async function renderTab() {
    if (state.tab === 'data') {
      panel.replaceChildren(h('div', { class: 'toolbar' }, search), explorer.panel, results);
      await renderData();
    } else if (state.tab === 'clean') {
      if (isActive(run.status)) {
        panel.replaceChildren(h('p', { class: 'hint', text: 'Pause or finish this run to clean saved records.' }));
      } else {
        cleaning ??= cleanPanel(run);
        panel.replaceChildren(cleaning);
      }
    } else if (state.tab === 'changes') await renderChanges();
    else await renderLog();
  }

  const tabs = h('div', { class: 'tabs', role: 'tablist' },
    [['data', 'Data'], ['clean', 'Clean'], ['changes', 'Changes'], ['log', 'Log']].map(([key, label]) => {
      const button = h('button', { type: 'button', role: 'tab', 'aria-selected': String(key === state.tab), text: label });
      button.addEventListener('click', () => {
        state.tab = key;
        tabs.querySelectorAll('button').forEach(b => b.setAttribute('aria-selected', String(b === button)));
        renderTab().catch(e => toast(e.message, 'error'));
      });
      return button;
    }));

  async function poll() {
    run = await api(`/runs/${runId}`);
    if (id !== pageId) return;
    if (run.status === 'waiting_verification' && !run.config.profile_id && !chooseSession) {
      return runPage(id, runId);
    }
    renderHeader();
    if (state.tab === 'data') await renderData();
    else if (state.tab === 'log' || !isActive(run.status)) await renderTab();
    if (isActive(run.status)) refreshLater(id, 1000, poll);
  }

  renderHeader();
  view.replaceChildren(header, tabs, panel);
  await renderTab();
  if (isActive(run.status)) refreshLater(id, 700, poll);
}

/* ---------------------------------------------------------------- routing */

const ROUTES = [
  [/^#\/workflow$/, 'workflow', id => builderPage(id, null, false, 'workflow')],
  [/^#\/visual$/, 'visual', id => builderPage(id, null, false, 'visual')],
  [/^#\/settings$/, 'settings', generalPage],
  [/^#\/help$/, 'help', helpPage],
  [/^#\/schedules$/, 'schedules', schedulesPage],
  [/^#\/datasets$/, 'datasets', id => indexPage(id, true)],
  [/^#\/logs$/, 'logs', id => indexPage(id, false)],
  [/^#\/logs\/(\d+)$/, 'logs', (id, runId) => runPage(id, runId, 'log')],
  [/^#\/$/, 'overview', overviewPage],
  [/^#\/scrapers$/, 'scrapers', scrapersPage],
  [/^#\/new$/, 'new', builderPage],
  [/^#\/guided$/, 'guided', id => builderPage(id, null, false, 'guided')],
  [/^#\/connectors$/, 'connectors', connectorsPage],
  [/^#\/imports$/, 'imports', importsPage],
  [/^#\/edit\/(\d+)$/, 'scrapers', builderPage],
  [/^#\/copy\/(\d+)$/, 'scrapers', (id, source) => builderPage(id, source, true)],
  [/^#\/runs$/, 'runs', runsPage],
  [/^#\/business$/, 'business', id => workspacePage(id, 'business')],
  [/^#\/property$/, 'property', id => workspacePage(id, 'property')],
  [/^#\/sessions$/, 'sessions', sessionsPage],
  [/^#\/ai$/, 'ai', aiSettingsPage],
  [/^#\/proxy$/, 'proxy', proxySettingsPage],
  [/^#\/run\/(\d+)$/, 'runs', runPage],
];

function route() {
  const id = ++pageId;
  const hash = location.hash || '#/';
  const [pattern, section, page] = ROUTES.find(([p]) => p.test(hash)) ?? ROUTES[0];
  document.querySelectorAll('[data-nav]').forEach(link => {
    if (link.dataset.nav === section) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  });
  window.scrollTo(0, 0);
  const notice = document.getElementById('toast');
  if (notice.classList.contains('error')) notice.className = '';  // it belonged to the last page
  view.replaceChildren(h('p', { class: 'hint', text: 'Loading…' }));
  page(id, pattern.exec(hash)?.[1]).catch(error => {
    if (id === pageId) view.replaceChildren(h('h1', { text: 'Couldn’t open this page' }), h('p', { class: 'notice bad', text: error.message }));
  });
}

window.addEventListener('hashchange', route);
api('/meta').then(data => { meta = data; }).catch(() => {}).finally(route);
