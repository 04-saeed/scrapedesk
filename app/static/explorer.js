'use strict';

function completenessPanel(runId, search, options) {
  const result = h('div', { class: 'table-wrap', 'aria-live': 'polite', hidden: true });
  const check = h('button', { type: 'button', class: 'btn small', text: 'Check column completeness',
    onclick: () => busy(check, 'Checking all matching rows…', async () => {
      const query = new URLSearchParams({ q: search, ...options });
      const data = await api(`/runs/${runId}/completeness?${query}`);
      if (!check.isConnected) return;
      result.hidden = false;
      result.replaceChildren(
        h('p', { class: 'hint', text: `Checked ${number(data.total)} matching rows across all pages. Row selection does not limit this check. Filled values may still be inaccurate.` }),
        h('table', {},
          h('thead', {}, h('tr', {}, ['Column', 'Filled', 'Missing', 'Complete'].map(text => h('th', { scope: 'col', text })))),
          h('tbody', {}, data.columns.map(col => h('tr', {},
            h('th', { scope: 'row', text: col.name }), h('td', { text: number(col.present) }),
            h('td', { text: number(col.missing) }),
            h('td', { text: !data.total ? '–' : col.missing && col.present / data.total >= 0.9995
              ? '>99.9%' : (100 * col.present / data.total).toFixed(1) + '%' }))))));
    }) });
  return h('div', { class: 'sheet' }, check, result);
}

function datasetExplorer(reload) {
  const selected = new Set(), hidden = new Set(), widths = new Map();
  const choice = (label, pairs) => h('select', { 'aria-label': label },
    pairs.map(([value, text]) => h('option', { value, text })));
  const field = choice('Filter column', [['', 'No column filter']]);
  const match = choice('Condition', [['contains', 'Contains'], ['equals', 'Equals'], ['empty', 'Empty'], ['present', 'Present']]);
  const value = h('input', { 'aria-label': 'Filter value', maxlength: 300, placeholder: 'Filter value' });
  const sort = choice('Sort column', [['', 'Collection order']]);
  const direction = choice('Sort direction', [['asc', 'A to Z'], ['desc', 'Z to A']]);
  const numeric = h('input', { type: 'checkbox', 'aria-label': 'Sort numbers by value' });
  const visibility = h('div', { class: 'grid' });
  const count = h('span', { role: 'status' });
  const clear = h('button', { type: 'button', class: 'btn small', text: 'Clear selection', hidden: true });
  const form = h('form', { class: 'step-body', onsubmit: e => {
    e.preventDefault();
    state.options = { field: field.value, match: field.value ? match.value : 'contains',
      value: value.disabled ? '' : value.value, sort: sort.value, direction: direction.value };
    if (sort.value && numeric.checked) state.options.numeric = true;
    refresh();
  } }, h('div', { class: 'grid' }, field, match, value, sort, direction),
    h('label', { class: 'check' }, numeric, 'Sort numbers by value (so 1,512.50 comes after 137.50)'),
    h('div', { class: 'actions' }, h('button', { class: 'btn', type: 'submit', text: 'Apply view' }),
      h('button', { type: 'button', class: 'btn', text: 'Reset view', onclick: () => {
        form.reset(); hidden.clear(); widths.clear(); sync(); state.options = {}; refresh();
      } })),
    h('p', { class: 'hint', text: 'Visible columns and widths affect this table only. Exports use the columns chosen below. Select up to 100 rows across pages. Changing the search or applying a view clears selection.' }),
    visibility);
  function sync() {
    match.disabled = !field.value;
    value.disabled = !field.value || ['empty', 'present'].includes(match.value);
    direction.disabled = numeric.disabled = !sort.value;
  }
  field.onchange = match.onchange = sort.onchange = sync;
  sync();
  const panel = h('div', {}, h('details', { class: 'sheet' }, h('summary', { text: 'Filter, sort and display' }), form),
    h('div', { class: 'actions' }, count, clear));
  const state = { panel, options: {}, selected, format: 'csv', omit: new Set(), refresh, init, table };
  function refresh() {
    selected.clear(); clear.hidden = true; count.textContent = ''; reload();
  }
  function init(columns) {
    if (field.options.length > 1) return;
    for (const name of columns) {
      for (const select of [field, sort]) select.append(h('option', { value: name, text: name }));
      const show = h('input', { type: 'checkbox', 'aria-label': 'Show ' + name });
      show.defaultChecked = true;
      show.onchange = () => {
        if (!show.checked && hidden.size === columns.length - 1) {
          show.checked = true;
          return toast('Keep at least one column visible.', 'error');
        }
        if (show.checked) hidden.delete(name); else hidden.add(name);
        redraw();
      };
      const size = h('input', { type: 'range', min: 120, max: 600, step: 20, 'aria-label': 'Width of ' + name });
      size.defaultValue = '220';
      size.oninput = () => { widths.set(name, Number(size.value)); redraw(); };
      visibility.append(h('div', {}, h('label', { class: 'check' }, show, name), size));
    }
  }
  let redraw = () => {};
  function table(data, fields, update, selectable) {
    const box = h('div', { class: 'table-wrap' });
    const types = new Map(fields.map(f => [f.name, f.type]));
    const keys = data.columns.slice(0, -2);
    function changed() {
      count.textContent = selected.size ? selected.size + ' selected' : '';
      clear.hidden = !selected.size;
      update();
    }
    clear.onclick = () => { selected.clear(); changed(); redraw(); };
    redraw = () => {
      const visible = data.columns.filter(k => !hidden.has(k));
      const width = visible.reduce((sum, name) => sum + (widths.get(name) || 220), selectable ? 180 : 110);
      const grid = h('table', { class: 'explorer-table' },
        h('thead', {}, h('tr', {}, selectable && h('th', { width: 70, text: 'Select' }),
          h('th', { width: 110, text: 'Filled', title: 'Nonblank fields excluding source and collection time' }),
          visible.map(name => h('th', { scope: 'col', width: widths.get(name) || 220, text: name, title: name })))),
        h('tbody', {}, data.rows.map((row, i) => {
          const key = data.ids[i];
          const check = h('input', { type: 'checkbox', 'aria-label': 'Select record ' + key, checked: selected.has(key) });
          check.onchange = () => {
            if (check.checked && selected.size >= 100) {
              check.checked = false;
              return toast('Select at most 100 rows.', 'error');
            }
            if (check.checked) selected.add(key); else selected.delete(key);
            changed();
          };
          const filled = keys.filter(k => String(row[k] ?? '').trim()).length;
          return h('tr', {}, selectable && h('td', {}, check),
            h('td', { text: filled + ' / ' + keys.length }),
            visible.map(k => h('td', { dir: 'auto' }, cell(row[k], types.get(k)))));
        })));
      grid.style.width = width + 'px';
      box.replaceChildren(grid);
    };
    redraw();
    return box;
  }
  return state;
}
