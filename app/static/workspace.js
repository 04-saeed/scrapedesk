'use strict';

async function workspacePage(id, kind) {
  const business = kind === 'business';
  const path = '/workspaces/' + kind;
  const { fields, sources, more } = await api(path + '?limit=100');
  if (id !== pageId) return;
  const title = h('h1', { text: business ? 'Business data' : 'Property data' });
  const heading = business ? [title] : [title, fsboPull(id), cardExtractor(), areaSearch(), listingPanel(sources)];
  if (!sources.length) {
    view.replaceChildren(...heading, emptyState('Collect authorized records in a run first.', 'New scraper', '#/new'));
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
  view.replaceChildren(...heading, h('section', { class: 'step-body sheet workspace-maps', oninput: invalidate },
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

function listingPanel(sources) {
  const label = (text, input) => h('label', { class: 'labeled' }, h('span', { text }), input);
  const option = (value, text) => h('option', { value, text });
  const source = h('select', {}, option('', 'Saved FSBO workbook'),
    sources.filter(run => ['address', 'price', 'home_type'].every(k => run.columns.includes(k)) &&
      (run.columns.includes('zpid') || run.columns.includes('listing_id')))
      .map(run => option(run.id, '#' + run.id + ' � ' + run.name)));
  const search = h('input', { type: 'search', placeholder: 'City, state, ZIP or street', maxlength: 120 });
  const home = h('select', { value: 'Multi Family' }, option('', 'All types'), option('Multi Family', 'Multi Family'));
  const price = value => h('input', { type: 'number', min: 0, max: 1000000000000, value });
  const low = price(150000), high = price(1500000);
  const order = h('select', {}, option('low', 'Lowest price'), option('high', 'Highest price'), option('address', 'Address'));
  const fsbo = h('select', { 'aria-label': 'FSBO status' }, option('', 'All statuses'), ...['Confirmed FSBO', 'Possible FSBO', 'Agent-listed', 'Unknown'].map(v => option(v, v)));
  const exclude = h('input', { type: 'checkbox' });
  const queued = h('input', { type: 'checkbox' });
  source.onchange = () => {
    const selected = sources.find(run => String(run.id) === source.value);
    queued.disabled = Boolean(selected && !selected.columns.includes('zpid'));
    queued.checked = false;
    home.value = selected ? '' : 'Multi Family';
    low.value = selected ? '' : '150000';
    high.value = selected ? '' : '1500000';
    search.value = '';
    clear();
  };
  const consent = h('input', { type: 'checkbox', required: true });
  const results = h('div', { class: 'step-body', 'aria-live': 'polite' });
  const show = h('button', { class: 'btn primary', type: 'submit', text: 'Show listings' });
  let version = 0;
  function clear() {
    version++;
    results.replaceChildren();
  }
  function load(offset) {
    const body = { run_id: Number(source.value) || null, authorized: consent.checked, search: search.value, home: home.value,
      minimum: low.value ? Number(low.value) : null, maximum: high.value ? Number(high.value) : null,
      fsbo: fsbo.value || null, exclude_agents: exclude.checked, queued: queued.checked, order: order.value };
    clear();
    const current = version;
    return busy(show, 'Reading workbook…', async () => {
      const data = await api('/property/listings?offset=' + offset, { method: 'POST', body });
      if (current !== version) return;
      home.replaceChildren(option('', 'All types'), ...Array.from(new Set(['Multi Family', ...data.types])).map(t => option(t, t)));
      home.value = body.home;
      const download = (ext, text) => {
        const button = h('button', { type: 'button', class: 'btn', text, onclick: () => busy(button, 'Preparing…', async () => {
          const response = await fetch('/api/property/listings?format=' + ext, { method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-ScrapeDesk': '1' }, body: JSON.stringify(body) });
          if (!response.ok) throw new Error('Unable to export. Refresh the listings and try again.');
          const blob = await response.blob();
          if (version !== current) return;
          const href = URL.createObjectURL(blob);
          h('a', { href, download: 'property-listings.' + ext }).click();
          setTimeout(() => URL.revokeObjectURL(href), 30000);
        }) });
        return button;
      };
      const end = offset + data.rows.length;
      const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
      results.append(h('h3', { text: data.matched + ' of ' + data.total + ' unique listings' }),
        h('p', { class: 'hint', text: (data.queue_available ? data.queued + ' queued in source' : 'No review queue file') +
          ' · ' + data.duplicates + ' duplicates removed' }));
      if (!data.rows.length) {
        results.append(h('p', { text: 'No listings on this page. Clear filters or refresh the search.' }));
        return;
      }
      const table = dataTable(data.columns, data.rows.map(row => ({ ...row,
        Price: row.Price === '' ? '' : money.format(row.Price) })), []);
      table.querySelector('thead tr').prepend(h('th', { scope: 'col', text: 'Verification' }));
      table.querySelectorAll('tbody tr').forEach((tr, i) => {
        const row = data.rows[i];
        const edit = h('button', { type: 'button', class: 'btn', text: 'Review FSBO', onclick: () => {
          const decision = h('select', {}, option('Unknown', 'Unknown'), option('Confirmed FSBO', 'Confirmed FSBO'),
            option('Agent-listed', 'Agent-listed'), option('Reset', 'Remove manual review'));
          const evidence = h('input', { maxlength: 150, placeholder: 'Public source and record ID' });
          const attest = h('input', { type: 'checkbox' });
          const error = h('p', { role: 'alert' });
          const dialog = h('dialog', { 'aria-label': 'Review listing', oninput: event => event.stopPropagation() });
          const save = h('button', { type: 'button', class: 'btn primary', text: 'Save review', onclick: async () => {
            if (decision.value !== 'Reset' && (!attest.checked || evidence.value.trim().length < 4)) {
              error.textContent = 'Enter a reference and confirm your review.'; return;
            }
            save.disabled = true;
            try {
              await api('/property/review', { method: 'POST', body: { authorized: true, run_id: body.run_id,
                record: row.record, decision: decision.value, source: evidence.value.trim() } });
              dialog.close();
              if (current === version) load(0);
            } catch (e) { error.textContent = e.message; save.disabled = false; }
          } });
          dialog.append(h('h2', { text: row.Address }), h('p', { text: row.Evidence }),
            h('p', { text: 'Confirm FSBO only when a current authorized source explicitly says for sale by owner. Conflicting agent evidence stays Unknown.' }),
            label('Review decision', decision), label('Evidence reference (no personal details)', evidence),
            h('label', { class: 'check' }, attest, 'I checked the source and it supports this decision.'),
            error, save, h('button', { type: 'button', class: 'btn', text: 'Cancel', onclick: () => dialog.close() }));
          dialog.onclose = () => dialog.remove();
          results.append(dialog);
          dialog.showModal();
        } });
        tr.prepend(h('td', {}, edit));
      });
      results.append(table,
        h('div', { class: 'toolbar' },
          offset > 0 && h('button', { type: 'button', class: 'btn', text: 'Previous listings', onclick: () => load(offset - 25) }),
          h('span', { text: (offset + 1) + '–' + end + ' of ' + data.matched }),
          end < data.matched && h('button', { type: 'button', class: 'btn', text: 'Next listings', onclick: () => load(end) }),
          download('xlsx', 'Export Excel'), download('csv', 'Export CSV')));
    });
  }
  return h('form', { class: 'sheet step-body', oninput: clear, onsubmit: event => { event.preventDefault(); load(0); } },
    h('h2', { text: 'Property listings' }),
    h('p', { class: 'hint', text: 'Review saved data without another API call. The local review queue applies only to Zillow IDs.' }),
    label('Listing source', source),
    h('p', { class: 'hint', text: 'For a new source, import or collect a run with address, price, home_type and either listing_id or zpid columns.' }),
    h('div', { class: 'grid' }, label('Location', search), label('Home type', home),
      label('Minimum price ($)', low), label('Maximum price ($)', high), label('Sort listings', order)),
    label('FSBO status', fsbo),
    h('p', { class: 'hint', text: 'Possible means neither agent nor office was reported. Older runs without those checks are Unknown. Confirmation requires manual evidence.' }),
    h('label', { class: 'check' }, exclude, 'Exclude agent-listed properties'),
    h('label', { class: 'check' }, queued, 'Review queue only'),
    h('label', { class: 'check' }, consent, 'I am authorized to review these saved property records.'),
    h('div', { class: 'toolbar' }, show, h('button', { class: 'btn', type: 'button', text: 'Clear filters', onclick: () => {
      search.value = home.value = low.value = high.value = '';
      order.value = 'low';
      fsbo.value = '';
      exclude.checked = false;
      queued.checked = false;
      clear();
    } }), h('a', { class: 'btn', href: '#/imports', text: 'Import a dataset' })), results);
}

function areaSearch() {
  const field = (name, control) => h('label', { class: 'labeled' }, h('span', { text: name }), control);
  const city = h('input', { placeholder: 'Los Angeles', maxlength: 60 });
  const state = h('input', { placeholder: 'CA', maxlength: 2, pattern: '[A-Za-z]{2}' });
  const zip = h('input', { inputmode: 'numeric', pattern: '[0-9]{5}', maxlength: 5, placeholder: 'Five digits' });
  const type = h('select', {}, h('option', { value: '', text: 'All property types' }),
    ['Single Family', 'Condo', 'Townhouse', 'Manufactured', 'Multi-Family', 'Apartment', 'Land']
      .map(text => h('option', { text, value: text })));
  const amount = () => h('input', { type: 'number', min: 0, max: 1000000000000, placeholder: 'Any' });
  const low = amount(), high = amount();
  const pages = h('input', { type: 'number', value: 1, min: 1, max: 20, required: true });
  const key = h('input', { type: 'password', autocomplete: 'off', spellcheck: 'false', maxlength: 256, required: true });
  const run = h('input', { type: 'checkbox' });
  const notice = h('p', { role: 'status', class: 'hint' });
  const submit = h('button', { class: 'btn primary', type: 'submit' });
  function summary() {
    submit.textContent = run.checked ? 'Save and start collection' : 'Save area search';
    notice.textContent = pages.validity.valid ?
      'Up to ' + Number(pages.value) * 100 + ' records · 100 per page. Provider usage applies to each successful request. Retries may add requests.' :
      'Choose 1 to 20 pages.';
  }
  pages.oninput = run.onchange = summary;
  summary();
  async function save() {
    const area = city.value.trim(), region = state.value.trim().toUpperCase();
    if (zip.value ? area || region : !area || !region) throw new Error('Enter either city and state together or a ZIP code alone.');
    if (area.includes(',')) throw new Error('Use one city per search.');
    if (low.value && high.value && +low.value > +high.value) throw new Error('Check the price range.');
    if (!key.value.trim()) throw new Error('Enter your RentCast API key.');
    const params = new URLSearchParams({ status: 'Active', limit: '100', offset: '0' });
    if (zip.value) params.set('zipCode', zip.value);
    else { params.set('city', area); params.set('state', region); }
    if (type.value) params.set('propertyType', type.value);
    if (low.value || high.value) params.set('price', (low.value || '*') + ':' + (high.value || '*'));
    const fields = { listing_id: 'id', address: 'formattedAddress', home_type: 'propertyType', price: 'price',
      city: 'city', state: 'state', zip_code: 'zipCode', listing_type: 'listingType', status: 'status',
      agent_present: '!!listingAgent', office_present: '!!listingOffice', mls_name: 'mlsName', mls_number: 'mlsNumber' };
    const start = run.checked;
    const body = {
      name: 'RentCast · ' + (zip.value || area + ', ' + region) + (type.value ? ' · ' + type.value : ''),
      mode: 'api', start_url: 'https://api.rentcast.io/v1/listings/sale?' + params,
      api_auth_type: 'api_key_header', api_auth_name: 'X-Api-Key', api_headers: { 'X-Api-Key': key.value.trim() },
      api_fields: Object.entries(fields).map(([name, path]) => ({ name, path })),
      api_pagination: 'offset_param', api_page_param: 'offset', api_page_size: 100,
      max_pages: Number(pages.value), max_items: 100 * Number(pages.value), delay: 2
    };
    const saved = await api('/scrapers', { method: 'POST', body });
    key.value = '';
    if (start) {
      try { await startRun(saved.id); }
      catch { throw new Error('Search saved. Check Runs before starting it again from Scrapers.'); }
    } else {
      toast('Area search saved. Start it from Scrapers.');
      location.hash = '#/scrapers';
    }
  }
  return h('details', { class: 'sheet step-body' }, h('summary', { text: 'New area search · RentCast' }),
    h('form', { class: 'step-body', onsubmit: event => { event.preventDefault(); busy(submit, 'Saving…', save); } },
      h('p', { text: 'Active US sale listings, including agent listings. This feed does not verify FSBO status. Enter a case-sensitive city and state or a ZIP code.' }),
      h('div', { class: 'grid' }, field('Search city', city), field('State code', state), field('Search ZIP', zip),
        field('Search property type', type), field('From price ($)', low), field('To price ($)', high),
        field('Page limit', pages), field('RentCast API key', key)),
      h('p', { class: 'hint', text: 'Requires a separate RentCast key. Saved encrypted with this scraper. Reuse the search from Scrapers and review finished runs below.' }),
      notice, h('label', { class: 'check' }, run, 'Start now using my RentCast allowance'), submit));
}

function cardExtractor() {
  const field = (text, input) => h('label', { class: 'labeled' }, h('span', { text }), input);
  const url = h('input', { type: 'url', required: true, maxlength: 2000, placeholder: 'https://example.org/listings?city=…' });
  const mode = h('select', {}, h('option', { value: 'http', text: 'Static HTML' }),
    h('option', { value: 'browser', text: 'Browser (JavaScript)' }),
    h('option', { value: 'snapshot', text: 'Local HTML file' }));
  const file = h('input', { type: 'file', accept: '.html,.htm' });
  const picker = field('Saved page (UTF-8, up to 3 MB)', file);
  const pages = h('input', { type: 'number', min: 1, max: 20, value: 1, required: true });
  const selector = h('input', { maxlength: 200, placeholder: 'Auto-detect' });
  const inputs = {};
  const columns = ['address', 'price', 'home_type', 'listing_label', 'beds', 'baths', 'area', 'detail_url'];
  const mapping = columns.map(name => {
    inputs[name] = h('input', { maxlength: 200, placeholder: 'Automatic' });
    return field(name.replaceAll('_', ' ') + ' CSS', inputs[name]);
  });
  const owner = h('input', { type: 'checkbox' });
  const consent = h('input', { type: 'checkbox', required: true });
  const preview = h('div', { class: 'step-body', 'aria-live': 'polite' });
  const check = h('button', { type: 'submit', class: 'btn primary', text: 'Preview cards' });
  let version = 0;
  function reset() {
    version++;
    preview.replaceChildren();
    picker.hidden = mode.value !== 'snapshot';
    file.required = pages.disabled = !picker.hidden;
  }
  reset();
  async function inspect() {
    reset();
    const current = version;
    const offline = mode.value === 'snapshot';
    const body = { authorized: consent.checked, mode: mode.value, url: url.value,
      pages: offline ? 1 : Number(pages.value), selector: selector.value, owner_only: owner.checked,
      selectors: Object.fromEntries(columns.map(name => [name, inputs[name].value])) };
    if (offline) {
      const selected = file.files[0];
      if (!selected || selected.size > 3000000) throw new Error('Choose a saved HTML file under 3 MB.');
      body.html = await selected.text();
    }
    if (current !== version) return;
    const result = await api('/property/cards', { method: 'POST', body });
    if (current !== version) return;
    const start = h('button', { class: 'btn primary', type: 'button',
      text: offline ? 'Import extracted cards' : 'Start scraping', onclick: () => busy(start, 'Saving…', async () => {
        let settings;
        const name = 'Property cards · ' + new URL(body.url).hostname.slice(0, 70);
        if (offline) {
          const sent = await fetch('/api/files/upload?name=property-cards.json', { method: 'POST',
            headers: { 'Content-Type': 'application/octet-stream', 'X-ScrapeDesk': '1' }, body: JSON.stringify(result.rows) });
          if (!sent.ok) throw new Error('Could not import the extracted rows.');
          settings = { name, mode: 'file', file_id: (await sent.json()).id };
        } else {
          settings = { name, mode: body.mode, start_url: body.url, fields: result.fields,
            item_selector: result.selector, property_cards: body.owner_only ? "owner" : "all", max_pages: body.pages, max_items: 10000,
            restrict_redirects_to_origin: true, obey_robots: true, delay: 2 };
        }
        const saved = await api('/scrapers', { method: 'POST', body: settings });
        await startRun(saved.id);
      }) });
    preview.append(h('h3', { text: result.count + ' matching cards on this page' }),
      result.count ? dataTable(columns, result.rows.slice(0, 5), []) :
        h('p', { text: 'No owner labels matched. Check the listing label CSS. Subsequent pages may still match.' }), start);
  }
  return h('details', { class: 'sheet step-body' }, h('summary', { text: 'Property card extractor' }),
    h('form', { class: 'step-body', oninput: reset, onsubmit: e => { e.preventDefault(); busy(check, 'Reading cards…', inspect); } },
      h('p', { class: 'hint', text: 'Use an authorized filtered page or a saved HTML file. Local files use the original URL only to resolve links. Online runs follow same-site Next links.' }),
      field('Filtered listing URL', url), h('div', { class: 'grid' }, field('Card source', mode), field('Maximum pages', pages)),
      picker, h('details', {}, h('summary', { text: 'Adjust card and field selectors' }),
        field('Card CSS', selector), h('div', { class: 'grid' }, mapping)),
      h('label', { class: 'check' }, owner, 'Only cards with an explicit owner label (FSBO, For sale by owner or Owner posted)'),
      h('label', { class: 'check' }, consent, 'I am authorized to extract and reuse these property cards.'),
      check, preview));
}

function fsboPull(id) {
  const city = h('input', { required: true, placeholder: 'Austin, TX', maxlength: 100 });
  const limit = h('input', { type: 'number', min: 1, max: 500, value: 50, required: true });
  const start = h('button', { class: 'btn primary', text: 'Pull FSBO', type: 'submit' });
  const result = h('div', { 'aria-live': 'polite' });
  async function check(body) {
    if (id !== pageId) return;
    start.disabled = true;
    try {
      const data = await api(body ? '/fsbo/pull' : '/fsbo/status', body ? { method: 'POST', body } : {});
      start.disabled = data.state === 'running';
      result.textContent = data.error || [data.location, data.state, data.row_count + ' read',
        data.dedup_count + ' unique matches'].filter(Boolean).join(' / ');
      if (data.csv_url) result.append(' ', h('a', { href: data.csv_url, text: 'Download cleaned CSV' }));
      if (start.disabled) setTimeout(() => check(), 1500);
    } catch (err) {
      result.textContent = err.message;
      start.disabled = false;
    }
  }
  const form = h('form', { class: 'step-body' },
    h('label', { class: 'labeled' }, 'Location', city),
    h('label', { class: 'labeled' }, 'Max results', limit), start, result);
  form.onsubmit = event => {
    event.preventDefault();
    if (!start.disabled) check({ location: city.value.trim(), max_results: Number(limit.value) });
  };
  const panel = h('details', { class: 'card' }, h('summary', { text: 'FSBO Pull / Apify dataset' }),
    h('p', { text: 'Use an authorized owner-only dataset. Checks the first 500 saved items for matching addresses. No live search or ownership verification. Configure APIFY_DATASET_ID and APIFY_TOKEN in .env.' }), form);
  panel.ontoggle = () => { if (panel.open && !start.disabled) check(); };
  return panel;
}
