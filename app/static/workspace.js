'use strict';

async function workspacePage(id, kind) {
  const business = kind === 'business';
  const path = '/workspaces/' + kind;
  const { fields, sources, more } = await api(path + '?limit=100');
  if (id !== pageId) return;
  const title = h('h1', { text: business ? 'Business data' : 'Property data' });
  if (!sources.length) {
    view.replaceChildren(title, emptyState('Collect authorized records in a run first.', 'New scraper', '#/new'));
    return;
  }
  const human = key => key.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase());
  const label = (text, control) => h('label', { class: 'labeled' }, h('span', { text }), control);
  const options = values => values.map(value => h('option', { value, text: value }));
  const blank = text => h('option', { value: '', text });
  const option = r => h('option', { value: r.id, text: `#${r.id} · ${r.name} · ${r.items} rows` });
  const source = h('select', {}, blank('Choose a finished run'), sources.map(option));
  const older = h('button', { class: 'btn', type: 'button', text: 'Load older runs', hidden: !more,
    onclick: () => busy(older, 'Loading…', async () => {
      const page = await api(path + '?limit=100&before=' + sources.at(-1).id);
      if (id !== pageId) return;
      sources.push(...page.sources);
      source.append(...page.sources.map(option));
      older.hidden = !page.more;
    }) });
  const maps = h('div', { class: 'step-body' });
  const selected = new Map();
  const distinct = h('input', { type: 'checkbox', checked: true });
  const permission = h('input', { type: 'checkbox' });
  const preview = h('div', { class: 'step-body', 'aria-live': 'polite' });
  const suppression = h('textarea', { rows: 3, maxlength: 500000, autocomplete: 'off',
    placeholder: 'One public business name, email, phone number or domain per line' });
  const file = h('input', { type: 'file', accept: '.txt,text/plain' });
  let filePending = false, version = 0, payload = null;
  function invalidate() {
    version++;
    payload = null;
    download.disabled = true;
    preview.replaceChildren();
  }
  file.onchange = async () => {
    const current = file.files[0];
    if (!current) return;
    invalidate();
    filePending = true;
    file.disabled = true;
    try {
      if (current.size > 500000) throw new Error('Use a UTF-8 text list under 500 KB.');
      const text = new TextDecoder('utf-8', { fatal: true }).decode(await current.arrayBuffer());
      if (text.includes('\0')) throw new Error('Use a plain text suppression list.');
      suppression.value = text;
      filePending = false;
    } catch (e) {
      toast(e.message + ' Select another list or edit the exclusion box.', 'error');
    } finally {
      file.disabled = false;
      file.value = '';
    }
  };
  suppression.oninput = () => { if (!file.disabled) filePending = false; };
  const aliases = { business_name: ['name', 'company'], zip_code: ['zip', 'postcode', 'postal_code'],
    parcel_id: ['parcel', 'parcel_identifier'], address: ['business_address', 'property_address'],
    phone: ['business_phone'], email: ['business_email'], property_type: ['type'] };
  function addSource() {
    const run = sources.find(r => String(r.id) === source.value);
    if (!run || selected.has(run.id)) return toast('Choose a run that has not been added.', 'error');
    if (selected.size >= 20) return toast('Combine up to 20 runs at once.', 'error');
    const columns = business ? run.columns : run.columns.filter(c => !/phone|email|e.mail|owner|contact|mobile/i.test(c));
    const mapping = new Map();
    const grid = h('div', { class: 'grid' }, fields.map(key => {
      const names = [key, ...(aliases[key] ?? [])];
      const match = columns.find(c => names.includes(c.toLowerCase().replaceAll(' ', '_')));
      const input = h('select', { value: match || '' }, blank('Unmapped'), options(columns));
      mapping.set(key, input);
      return label(human(key), input);
    }));
    const box = h('section', { class: 'clean-rule step-body' },
      h('div', { class: 'toolbar' }, h('h3', { text: `#${run.id} · ${run.name}` }),
        h('button', { class: 'btn', type: 'button', text: 'Remove source', onclick: () => {
          selected.delete(run.id); box.remove(); invalidate();
        } })), grid);
    maps.append(box);
    selected.set(run.id, mapping);
    source.value = '';
    invalidate();
  }
  const filters = new Map();
  const filterBox = h('div', { class: 'grid' }, fields.filter(k => !['business_name', 'social_links', 'assessed_value',
    'parcel_id', 'address'].includes(k)).map(key => {
    const availability = ['email', 'phone', 'website'].includes(key);
    const input = availability ? h('select', {}, blank('Any'), h('option', { value: 'present', text: 'Present' }),
      h('option', { value: 'empty', text: 'Missing' })) : h('input', { maxlength: 300, placeholder: 'Any' });
    filters.set(key, { input, availability });
    return label(human(key) + (availability ? ' availability' : ' filter'), input);
  }));
  function buildRequest() {
    if (!permission.checked) throw new Error('Confirm authorization to use these records first.');
    if (!selected.size) throw new Error('Add a source run first.');
    if (filePending) throw new Error('Check the suppression list before previewing.');
    const body = { authorized: true, sources: [], filters: [], distinct: distinct.checked, suppression: suppression.value };
    for (const [run_id, controls] of selected) {
      const mapping = {};
      for (const [key, input] of controls) if (input.value) mapping[key] = input.value;
      if (!Object.keys(mapping).length) throw new Error(`Map at least one field for run #${run_id}.`);
      body.sources.push({ run_id, mapping });
    }
    for (const [name, { input, availability }] of filters) {
      const value = input.value.trim();
      if (value) body.filters.push({ name, test: availability ? value : 'equals', value });
    }
    return body;
  }
  function display(offset) {
    return busy(show, 'Merging…', async () => {
      invalidate();
      const requestId = version, body = buildRequest();
      const result = await api(path + '?offset=' + offset, { method: 'POST', body });
      if (requestId !== version || id !== pageId) return;
      const c = result.counts;
      const end = offset + result.rows.length;
      preview.replaceChildren(h('h2', { text: `${c.kept} of ${c.read} records kept` }),
        h('p', { class: 'hint', text: `${c.duplicate} duplicates detected · ${c.filtered} filtered out · ${c.empty} empty · ${c.suppressed} suppressed` }),
        dataTable(result.columns, result.rows, []),
        c.kept > 0 && h('div', { class: 'toolbar' },
          h('span', { text: `Records ${offset + 1} to ${end} of ${c.kept}` }),
          offset > 0 && h('button', { type: 'button', class: 'btn', text: 'Previous records', onclick: () => display(offset - 25) }),
          end < c.kept && h('button', { type: 'button', class: 'btn', text: 'Next records', onclick: () => display(end) })));
      payload = body;
      download.disabled = !c.kept;
    });
  }
  const show = h('button', { class: 'btn primary', type: 'button', text: 'Preview records', onclick: () => display(0) });
  const format = h('select', {}, options(['csv', 'xlsx', 'json', 'jsonl', 'xml', 'sqlite']));
  // Business records can also be exported under a CRM's own column names (app/workspace.py CRM_PROFILES).
  const CRM_NOTES = {
    generic: 'Columns: Company, Phone, Email, Website, Street, City, State, Postal code, Country, Industry, Category, Social links, Source URL, Collected at. Map them in your CRM’s import step. Use Excel to keep phone numbers exactly as collected: a CSV file marks a number that starts with + as text, which leaves a leading apostrophe.',
    hubspot: 'Uses HubSpot’s company property names. HubSpot needs a Company name or website to create a company. Industry and category are left out, because HubSpot accepts only its own industry list. HubSpot will offer to create a property for Source URL or skip it. Use Excel to keep phone numbers exactly as collected: a CSV file marks a number that starts with + as text, which leaves a leading apostrophe.',
  };
  const crm = business ? h('select', { 'aria-label': 'Column names' },
    [['', 'ScrapeDesk column names'], ['generic', 'Generic CRM import'], ['hubspot', 'HubSpot companies']]
      .map(([value, text]) => h('option', { value, text }))) : null;
  const crmNote = h('p', { class: 'hint', role: 'status' });
  crm?.addEventListener('change', () => {
    const on = crm.value !== '';
    for (const choice of format.options) choice.disabled = on && !['csv', 'xlsx'].includes(choice.value);
    if (on) format.value = 'xlsx';  // Excel keeps phone numbers exactly as collected; HubSpot and most CRMs import it
    crmNote.textContent = CRM_NOTES[crm.value] ?? '';
  });
  const download = h('button', { class: 'btn', type: 'button', text: 'Export records', disabled: true,
    onclick: () => busy(download, 'Preparing…', async () => {
      if (!payload) throw new Error('Preview the current settings first.');
      const extension = format.value;
      const response = await fetch('/api' + path + '?format=' + extension + (crm?.value ? '&crm=' + crm.value : ''), { method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-ScrapeDesk': '1' }, body: JSON.stringify(payload) });
      if (!response.ok) throw new Error('Export failed. Refresh the preview and check the source runs.');
      const href = URL.createObjectURL(await response.blob());
      h('a', { href, download: kind + '-records.' + extension }).click();
      setTimeout(() => URL.revokeObjectURL(href), 30000);
    }) });
  view.replaceChildren(title, h('section', { class: 'step-body sheet workspace-maps', oninput: invalidate },
    h('h2', { text: 'Combine finished runs' }),
    h('p', { class: 'hint', text: 'Map each source to the same columns. The first matching record wins when deduplicating. Source URLs, timestamps and run IDs stay attached.' }),
    h('div', { class: 'toolbar' }, label('Source run', source), older,
      h('button', { type: 'button', class: 'btn', text: 'Add source', onclick: addSource })),
    maps, h('h2', { text: 'Filters' }), filterBox,
    business && h('details', { class: 'clean-rule' }, h('summary', { text: 'Suppression list' }),
      label('Import UTF-8 text list', file), label('Exclude exact matches', suppression)),
    h('label', { class: 'check' }, distinct, 'Remove duplicates'),
    h('label', { class: 'check' }, permission, business ?
      'I have permission to process these public business records and have excluded private contact details.' :
      'I have permission to process these public property fields and have excluded personal and contact information.')),
    business && h('p', { class: 'hint', text: 'Completeness measures four contact fields. Quality checks six indicators including the name, source and contact syntax. Scores do not verify ownership or deliverability.' }),
    h('div', { class: 'toolbar' }, show, crm && label('Column names', crm), label('Export format', format), download),
    crmNote, preview);
}
