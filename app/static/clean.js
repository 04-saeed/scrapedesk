'use strict';

function cleanPanel(run) {
  const fields = run.config.mode === 'api' ? run.config.api_fields : run.config.fields;
  const sources = [...new Set([...fields, ...(run.config.detail_fields ?? [])].map(c => c.name))];
  const path = `/runs/${run.id}/clean`;
  const label = (text, control) => h('label', { class: 'labeled' }, h('span', { text }), control);
  const input = (value = '', maxlength = 60) => h('input', { value, maxlength });
  const check = () => h('input', { type: 'checkbox' });
  const toggle = (control, text) => h('label', { class: 'check' }, control, text);
  const options = entries => entries.map(v => h('option', { value: v, text: v }));
  const select = entries => h('select', {}, Object.entries(entries).map(([value, text]) => h('option', { value, text })));
  const rules = h('div', { class: 'step-body' });
  const preview = h('div', { class: 'step-body', 'aria-live': 'polite' });
  const search = input('', 300), term = input('', 300), distinct = check(), skip = check();
  const sort = h('select'), filter = h('select');
  const condition = select({ contains: 'Contains', equals: 'Equals', excludes: 'Excludes', present: 'Has value', empty: 'Missing' });
  const direction = select({ asc: 'A to Z', desc: 'Z to A', num: 'Smallest first', reverse: 'Largest first' });
  const format = h('select', {}, options(['csv', 'xlsx', 'json', 'jsonl', 'xml', 'sqlite']));
  const mappings = new Map();
  let version = 0;
  let approved = null;

  function invalidate() {
    version++;
    approved = null;
    save.disabled = true;
    preview.replaceChildren();
  }
  function refresh() {
    const names = Array.from(mappings.values(), read => read().name);
    for (const control of [filter, sort]) {
      const old = control.value;
      control.replaceChildren(h('option', { value: '', text: control === filter ? 'No filter' : 'Original order' }), ...options(names));
      if (names.includes(old)) control.value = old;
    }
    invalidate();
  }
  function add(source, name, open = false, rule = null) {
    const from = h('select', { value: source }, options(sources)), output = input(name);
    const op = select({ keep: 'Keep value', space: 'Tidy spaces', normalize: 'Normalize Unicode and spaces',
      lower: 'Lowercase', upper: 'Uppercase', phone: 'International phone', email: 'Validate email',
      url: 'Normalize HTTP URL', date: 'ISO date (YYYY-MM-DD)', currency: 'Format currency',
      number: 'Convert to number', split: 'Split by separator', merge: 'Merge two columns' });
    const other = h('select', {}, options(sources)), sep = input(' ', 32), region = input('', 2), fill = input('', 250);
    const part = h('input', { type: 'number', min: 1, max: 50, value: 1 });
    if (rule) {
      op.value = rule.operation;
      if (sources.includes(rule.other)) other.value = rule.other;
      sep.value = rule.separator;
      part.value = rule.part;
      region.value = rule.region;
      fill.value = rule.fill;
    }
    const extra = [label('Second column', other), label('Separator', sep), label('Part number', part),
      label('Phone region (optional)', region)];
    const summary = h('summary');
    const remove = h('button', { class: 'btn small', type: 'button', text: 'Remove column', onclick: () => {
      mappings.delete(box); box.remove(); refresh();
    } });
    const box = h('details', { class: 'clean-rule', open }, summary,
      h('div', { class: 'grid' }, label('Source column', from), label('Output name', output),
        label('Transformation', op), extra, label('Fill missing with', fill), remove));
    function describe() {
      summary.textContent = from.value + ' → ' + output.value + ' · ' + op.selectedOptions[0].text;
      extra[0].hidden = op.value !== 'merge';
      extra[1].hidden = !['merge', 'split'].includes(op.value);
      extra[2].hidden = op.value !== 'split';
      extra[3].hidden = op.value !== 'phone';
      refresh();
    }
    mappings.set(box, () => ({ source: from.value, name: output.value.trim(), operation: op.value,
      other: other.value, separator: sep.value, part: Number(part.value), region: region.value, fill: fill.value }));
    box.addEventListener('input', describe);
    rules.append(box);
    describe();
  }
  function recipe() {
    return { columns: Array.from(mappings.values(), read => read()), search: search.value, distinct: distinct.checked,
      skip_empty: skip.checked, sort: sort.value, descending: ['desc', 'reverse'].includes(direction.value),
      numeric: ['num', 'reverse'].includes(direction.value),
      filters: filter.value ? [{ name: filter.value, test: condition.value, value: term.value }] : [] };
  }
  const runPreview = h('button', { type: 'button', class: 'btn primary', text: 'Preview cleaned data',
    onclick: () => busy(runPreview, 'Processing…', async () => {
      invalidate();
      const current = version, body = recipe();
      const data = await api(path, { method: 'POST', body });
      if (current !== version) return;
      const c = data.counts;
      const warnings = Object.entries(data.invalid).map(([key, count]) => key + ' (' + count + ')');
      preview.replaceChildren(
        h('h2', { text: `${c.kept} of ${c.read} rows kept` }),
        h('p', { class: 'hint', text: `${c.empty} empty · ${c.filtered} filtered out · ${c.duplicate} duplicates · Preview of first 25 rows` }),
        warnings.length > 0 && h('p', { role: 'status', text: 'Could not convert these values. Originals kept for ' + warnings.join(', ') }),
        dataTable(data.columns, data.rows, []));
      approved = body;
      save.disabled = !c.kept;
    }) });
  const save = h('button', { type: 'button', class: 'btn', text: 'Download cleaned data', disabled: true,
    onclick: () => busy(save, 'Preparing…', async () => {
      if (!approved) throw new Error('Preview your changes first.');
      const kind = format.value;
      const response = await fetch('/api' + path + '?format=' + kind, { method: 'POST',
        headers: { 'X-ScrapeDesk': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(approved) });
      if (!response.ok) throw new Error('Could not export. Refresh the preview and check available disk space.');
      const href = URL.createObjectURL(await response.blob());
      h('a', { href, download: `clean-run${run.id}.${kind}` }).click();
      setTimeout(() => URL.revokeObjectURL(href), 30000);
    }) });
  const recipePath = path + '/recipe';
  const store = h('button', { type: 'button', class: 'btn', text: 'Save recipe',
    onclick: () => busy(store, 'Saving…', async () => {
      if (!approved) throw new Error('Preview your changes before saving a recipe.');
      if (!confirm('Replace the saved cleaning rules, search, filter and format for this scraper?')) return;
      await api(recipePath + '?format=' + format.value, { method: 'PUT', body: approved });
      toast('Cleaning recipe saved.');
    }) });
  const load = h('button', { type: 'button', class: 'btn', text: 'Load recipe',
    onclick: () => busy(load, 'Loading…', async () => {
      const current = version;
      const saved = await api(recipePath);
      if (current !== version || !load.isConnected || !confirm('Replace the current cleaning controls with the saved recipe?')) return;
      const r = saved.recipe;
      mappings.clear();
      rules.replaceChildren();
      for (const column of r.columns) add(column.source, column.name, false, column);
      search.value = r.search;
      distinct.checked = r.distinct;
      skip.checked = r.skip_empty;
      sort.value = r.sort;
      direction.value = r.numeric ? (r.descending ? 'reverse' : 'num') : (r.descending ? 'desc' : 'asc');
      filter.value = r.filters[0]?.name || '';
      condition.value = r.filters[0]?.test || 'contains';
      term.value = r.filters[0]?.value || '';
      format.value = saved.format;
      invalidate();
      toast('Recipe loaded. Preview the results before downloading.');
    }) });
  const forget = h('button', { type: 'button', class: 'btn danger', text: 'Delete recipe',
    onclick: () => busy(forget, 'Deleting…', async () => {
      if (!confirm('Delete this scraper’s saved recipe? Current rows and controls will stay unchanged.')) return;
      await api(recipePath, { method: 'DELETE' });
      toast('Saved recipe removed.');
    }) });
  const controls = h('div', { class: 'step-body', oninput: invalidate },
    h('div', { class: 'toolbar' }, h('h2', { text: 'Prepare a clean copy' }),
      h('button', { type: 'button', class: 'btn', text: 'Add output column', onclick: () => add(sources[0], '', true) })),
    h('p', { class: 'hint', text: 'Expand a column to rename or transform it. Map one source twice to split it. Source URL and timestamp stay attached. Preview before saving a reusable recipe for this scraper.' }),
    h('div', { class: 'toolbar' }, store, load, forget),
    rules, h('div', { class: 'toolbar' }, toggle(distinct, 'Remove identical rows'), toggle(skip, 'Remove empty rows')),
    h('div', { class: 'grid' }, label('Search cleaned values', search), label('Filter column', filter),
      label('Condition', condition), label('Filter value', term), label('Sort column', sort), label('Order', direction)));
  for (const source of sources) add(source, source);
  return h('section', { class: 'step-body sheet' }, controls,
    h('div', { class: 'toolbar' }, runPreview, label('Clean file format', format), save), preview);
}
