'use strict';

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
