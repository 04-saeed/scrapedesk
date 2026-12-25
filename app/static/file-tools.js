'use strict';
// Data files in the dashboard: choosing a file, seeing what is in it and how it is read, and choosing the columns, names,
// filters and duplicate rules. (The rows that come out are browsed in the dataset explorer, like any other run's.) Plain
// JavaScript like app.js, which is loaded after this file and provides h, api, busy, toast, number, when, cell and
// dataTable. Text that comes from a file is untrusted and is only ever inserted as text, never as HTML.

function fileDefaults() {
  return {
    file_id: '', file_member: '', file_sheet: '', file_encoding: '', file_delimiter: '', file_header: 'auto',
    file_skip_rows: null, file_item_path: '', file_pdf_mode: '', file_pdf_strategy: 'lines', file_pages: '',
    file_ocr: false, file_ocr_language: 'eng', file_columns: [], file_filters: [], file_dedupe: 'exact',
    file_dedupe_keys: [], file_row_limit: 100000,
  };
}

// The tests a filter can make, in the words a person would use (the keys are what the server understands).
const FILTER_TESTS = [
  ['contains', 'contains'], ['not_contains', 'does not contain'], ['equals', 'is'], ['not_equals', 'is not'],
  ['starts_with', 'starts with'], ['ends_with', 'ends with'], ['empty', 'is empty'], ['not_empty', 'is not empty'],
  ['gt', 'is greater than'], ['ge', 'is at least'], ['lt', 'is less than'], ['le', 'is at most'],
];
const FILTER_NEEDS_NO_VALUE = new Set(['empty', 'not_empty']);
const filterWords = op => FILTER_TESTS.find(([key]) => key === op)?.[1] ?? op;
const KIND_WORDS = { text: 'text', number: 'numbers', date: 'dates', empty: 'empty' };
const NUMBER_LOOK = /^[+-]?[$€£]?\s?\d[\d,]*(\.\d+)?%?$/;

const RESERVED_COLUMN_NAMES = new Set(['source_url', 'scraped_at']);

// Rebuilding a box would drop the cursor out of the control the person is using (a keyboard user loses their place). This
// notes which control has the focus, rebuilds, and gives the focus to the same control again.
const controlKey = node => node.getAttribute('aria-label') || node.closest('label')?.querySelector('span')?.textContent ||
  (node.tagName === 'BUTTON' ? node.textContent : '');
function keepFocus(box, rebuild) {
  const active = document.activeElement;
  const inside = active && active !== box && box.contains(active) ? active : null;
  const key = inside ? controlKey(inside) : '';
  let range = null;
  try { range = inside && inside.selectionStart !== null ? [inside.selectionStart, inside.selectionEnd] : null; } catch { range = null; }
  rebuild();
  if (!key) return;
  const again = [...box.querySelectorAll('input, select, textarea, button')].find(node => controlKey(node) === key && !node.disabled);
  if (!again) return;
  again.focus();
  if (range) { try { again.setSelectionRange(...range); } catch { /* a number box has no cursor position */ } }
}

// Fills a box with children, skipping the ones that are not there (`condition && node`). The DOM's own replaceChildren
// would print false, null or undefined as text.
function put(box, ...children) {
  box.replaceChildren(...children.flat().filter(child => child !== null && child !== undefined && child !== false));
}

/* ---------------------------------------------------------------- uploading */

// Sends the file as the body of one request, the way the server counts it while it arrives. Returns the promise of the
// stored file's record, and a way to stop. (fetch can't report progress, so this is an XMLHttpRequest.)
function uploadFile(file, onProgress) {
  const request = new XMLHttpRequest();
  const done = new Promise((resolve, reject) => {
    request.open('POST', `/api/files/upload?name=${encodeURIComponent(file.name)}`);
    request.setRequestHeader('X-ScrapeDesk', '1');
    request.setRequestHeader('Content-Type', file.type || 'application/octet-stream');
    request.upload.addEventListener('progress', event => { if (event.lengthComputable) onProgress(event.loaded, event.total); });
    request.addEventListener('load', () => {
      let data = {};
      try { data = JSON.parse(request.responseText); } catch { /* the answer was not JSON */ }
      if (request.status >= 200 && request.status < 300) resolve(data);
      else reject(new Error(typeof data.detail === 'string' ? data.detail : `The upload failed (error ${request.status}).`));
    });
    request.addEventListener('error', () => reject(new Error('Can’t reach ScrapeDesk. Check that it is still running.')));
    request.addEventListener('abort', () => reject(new Error('The upload was cancelled.')));
    request.send(file);
  });
  return { done, cancel: () => request.abort() };
}

/* ---------------------------------------------------------------- the file builder */

// Everything the "Data file" choice adds to the scraper builder. `ctx` carries what it needs from the builder:
//   draft, scraperId, forThisScraper(path), limits (from /api/meta), refreshKeyOptions(), the shared address box
//   `urlInput` and its row `addressRow`.
function makeFileBuilder(ctx) {
  const { draft, scraperId, forThisScraper, urlInput, addressRow } = ctx;
  const state = {
    answer: null, source: draft.file_id || !draft.start_url ? 'upload' : 'web', files: [], missing: [], showAll: false,
    asked: 0,
  };

  const field = (label, control, hint) => h('label', { class: 'labeled' }, h('span', { text: label }), control,
    hint && h('small', { text: hint }));

  /* ---- where the file comes from ---- */

  const sourceNode = h('div', { class: 'step-body' });
  const answerNode = h('div', { class: 'step-body', 'aria-live': 'polite' });
  const loginSlot = h('div');
  const keysSlot = h('div');
  const loginDetails = h('details', {}, h('summary', { text: 'The file needs a login or a key' }),
    h('div', { class: 'step-body' },
      h('p', { class: 'hint', text: 'Only for files you are allowed to download. The key is encrypted when it is saved and never shown again.' }),
      loginSlot, keysSlot));

  const uploadStatus = h('div', { class: 'upload-status', 'aria-live': 'polite' });
  const fileInput = h('input', {
    type: 'file', 'aria-label': 'Choose a data file from this computer',
    accept: '.csv,.tsv,.tab,.txt,.xlsx,.xlsm,.json,.jsonl,.ndjson,.xml,.zip,.gz,.pdf',
  });
  const dropzone = h('div', { class: 'dropzone' },
    h('p', {}, h('strong', { text: 'Drop a file here' }), ' or choose one from your computer.'), fileInput,
    h('small', { class: 'hint', text: `CSV, Excel, JSON, XML, ZIP, .gz or PDF${ctx.limits?.upload_mb ? `, up to ${ctx.limits.upload_mb} MB` : ''}. The file stays on this computer.` }));
  fileInput.addEventListener('change', () => { if (fileInput.files[0]) startUpload(fileInput.files[0]); });
  for (const name of ['dragenter', 'dragover']) {
    dropzone.addEventListener(name, event => { event.preventDefault(); dropzone.classList.add('over'); });
  }
  for (const name of ['dragleave', 'drop']) {
    dropzone.addEventListener(name, event => { event.preventDefault(); dropzone.classList.remove('over'); });
  }
  dropzone.addEventListener('drop', event => { const file = event.dataTransfer?.files?.[0]; if (file) startUpload(file); });

  const filesNode = h('div');
  const uploadPane = h('div', { class: 'step-body' }, dropzone, uploadStatus, filesNode);

  const sourceRadio = (value, label) => {
    const radio = h('input', { type: 'radio', name: 'file-source', value });
    radio.checked = state.source === value;
    radio.addEventListener('change', () => chooseSource(value));
    return h('label', { class: 'check' }, radio, h('span', { text: label }));
  };
  const webNote = h('p', { class: 'hint', text:
    'Paste the address of the file (or of the page that links to it) in the box above, then press “Look at the file”. ' +
    'ScrapeDesk checks the address the same way it checks web pages, and follows the site’s robots.txt unless you untick it under Loading options.' });

  function chooseSource(value) {
    state.source = value;
    if (value === 'upload') { draft.start_url = ''; urlInput.value = ''; } else { draft.file_id = ''; }
    resetReading();
    state.answer = null;
    answerNode.replaceChildren();
    renderMapping();
    showSource();
  }
  function showSource() {
    const web = state.source === 'web';
    uploadPane.hidden = web;
    webNote.hidden = !web;
    loginDetails.hidden = !web;
    addressRow.hidden = state.visible && !web;  // an uploaded file has no address; it is looked at as soon as it arrives
  }
  sourceNode.replaceChildren(
    h('div', { class: 'modes', role: 'radiogroup', 'aria-label': 'Where the file is' },
      sourceRadio('upload', 'A file on this computer'), sourceRadio('web', 'A file on the web (its address)')),
    uploadPane, webNote, loginDetails);

  // Choices that were made for one file make no sense for another.
  function resetReading() {
    Object.assign(draft, {
      file_member: '', file_sheet: '', file_encoding: '', file_delimiter: '', file_header: 'auto', file_skip_rows: null,
      file_item_path: '', file_pdf_mode: '', file_pdf_strategy: 'lines', file_pages: '', file_ocr: false,
    });
    draft.file_columns.splice(0, draft.file_columns.length);
    draft.file_filters.splice(0, draft.file_filters.length);
    draft.file_dedupe_keys.splice(0, draft.file_dedupe_keys.length);
    state.missing = [];
    state.answer = null;
  }

  async function startUpload(file) {
    const limit = ctx.limits?.upload_mb;
    if (limit && file.size > limit * 1024 * 1024) {
      uploadStatus.replaceChildren(h('p', { class: 'notice bad', role: 'alert', text:
        `${file.name} is ${formatSize(file.size)}, which is over the limit of ${limit} MB. Raise MAX_UPLOAD_MB in the .env file and restart ScrapeDesk, or cut the file down.` }));
      fileInput.value = '';
      return;
    }
    const progress = h('progress', { max: file.size, value: 0, 'aria-label': `Uploading ${file.name}` });
    const cancel = h('button', { class: 'btn small', type: 'button', text: 'Cancel' });
    uploadStatus.replaceChildren(h('span', { text: `Uploading ${file.name} (${formatSize(file.size)})…` }), progress, cancel);
    const upload = uploadFile(file, (sent, total) => { progress.max = total; progress.value = sent; });
    cancel.addEventListener('click', () => upload.cancel());
    try {
      const record = await upload.done;
      resetReading();
      Object.assign(draft, { file_id: record.id, start_url: '' });
      if (!draft.name || draft.name.startsWith('Practice')) draft.name = record.name.replace(/\.[^.]+$/, '');
      ctx.nameBox?.(draft.name);
      uploadStatus.replaceChildren(h('p', { class: 'hint', text: `✓ ${record.name} was uploaded (${formatSize(record.size)}).` }));
      await refreshFiles();
      await inspect();
    } catch (error) {
      uploadStatus.replaceChildren(h('p', { class: 'notice bad', role: 'alert', text: error.message }));
    } finally {
      fileInput.value = '';
    }
  }

  async function refreshFiles() {
    state.files = await api('/files');
    renderFiles();
  }
  function renderFiles() {
    if (!state.files.length) { filesNode.replaceChildren(); return; }
    const use = record => async () => {
      resetReading();
      Object.assign(draft, { file_id: record.id, start_url: '' });
      renderFiles();
      await inspect();
    };
    const remove = async record => {
      if (!confirm(`Delete the uploaded file “${record.name}” from this computer? This can’t be undone.`)) return;
      try {
        await api(`/files/${record.id}`, { method: 'DELETE' });
        if (draft.file_id === record.id) { draft.file_id = ''; state.answer = null; answerNode.replaceChildren(); renderMapping(); }
        toast('File deleted');
        await refreshFiles();
      } catch (error) { toast(error.message, 'error'); }
    };
    // the list starts open for a few files and closed for many, and stays as the person left it
    const list = h('details', { open: (state.filesOpen ?? state.files.length <= 5) || null },
      h('summary', { text: `Files you uploaded before (${state.files.length})` }),
      h('div', { class: 'table-wrap' }, h('table', { class: 'file-table' },
        h('thead', {}, h('tr', {}, ['File', 'Size', 'Uploaded', 'Used by', ''].map(text => h('th', { scope: 'col', text })))),
        h('tbody', {}, state.files.map(record => h('tr', { 'data-file': record.id },
          h('td', { dir: 'auto' }, h('span', { class: 'clamp', text: record.name }),
            draft.file_id === record.id && h('span', { class: 'chip good', text: 'In use here' })),
          h('td', { class: 'nowrap', text: formatSize(record.size) }),
          h('td', { class: 'nowrap', text: when(record.created_at) }),
          h('td', { text: record.used_by.length ? record.used_by.map(s => s.name).join(', ') : '–' }),
          h('td', {}, h('div', { class: 'actions' },
            h('button', { class: 'btn small', type: 'button', text: 'Use this file', disabled: draft.file_id === record.id || null,
              onclick: use(record) }),
            h('button', { class: 'btn small danger', type: 'button', text: 'Delete', disabled: record.used_by.length > 0 || null,
              title: record.used_by.length ? 'A scraper still reads this file.' : null, onclick: () => remove(record) })))))))));
    list.addEventListener('toggle', () => { state.filesOpen = list.open; });
    filesNode.replaceChildren(list);
  }

  /* ---- looking at the file ---- */

  const inspectSettings = () => Object.fromEntries([
    'start_url', 'obey_robots', 'api_headers', 'api_params', 'api_auth_type', 'api_auth_name', 'file_id', 'file_member',
    'file_sheet', 'file_encoding', 'file_delimiter', 'file_header', 'file_skip_rows', 'file_item_path', 'file_pdf_mode',
    'file_pdf_strategy', 'file_pages', 'file_ocr', 'file_ocr_language'].map(key => [key, draft[key]]));

  let reinspectTimer;
  const reinspectSoon = (delay = 0) => {
    clearTimeout(reinspectTimer);
    reinspectTimer = setTimeout(() => inspect().catch(error => toast(error.message, 'error')), delay);
  };

  async function inspect() {
    if (!draft.file_id && !draft.start_url) {
      toast(state.source === 'upload' ? 'Choose a file first.' : 'Enter the address of the file first.', 'error');
      return;
    }
    const ask = ++state.asked;
    const looking = h('div', {}, h('p', { class: 'hint', text: 'Looking at the file…' }),
      h('div', { class: 'progress', role: 'progressbar', 'aria-label': 'Reading the file' }));
    // When a setting was changed the old answer stays where it is (with the cursor in the box being typed in) until the
    // new one arrives; for a different file there is nothing to keep.
    if (state.answer) answerNode.prepend(looking); else answerNode.replaceChildren(looking);
    let answer;
    try {
      answer = await api(forThisScraper('/files/inspect'), { method: 'POST', body: inspectSettings() });
    } catch (error) {
      if (ask === state.asked) { state.answer = null; answerNode.replaceChildren(h('p', { class: 'notice bad', role: 'alert', text: error.message })); renderMapping(); }
      return;
    }
    if (ask !== state.asked) return;  // a newer look is on its way
    state.answer = answer;
    if (answer.ok) {
      syncColumns(answer);
      if (!draft.name) { draft.name = answer.source.name.replace(/\.[^.]+$/, ''); ctx.nameBox?.(draft.name); }
    }
    keepFocus(answerNode, () => renderAnswer(answer));
    renderMapping();
  }

  function renderAnswer(answer) {
    if (!answer.ok) { answerNode.replaceChildren(...problemView(answer)); return; }
    const facts = [answer.kind_label, answer.source.size ? formatSize(answer.source.size) : null,
      answer.estimated_rows != null ? `about ${number(answer.estimated_rows)} rows` : null,
      answer.layout?.pages ? `${answer.layout.pages} page${answer.layout.pages === 1 ? '' : 's'}` : null].filter(Boolean);
    put(answerNode,
      h('div', { class: 'file-found' },
        h('strong', { dir: 'auto', text: answer.source.name }),
        h('div', { class: 'response-bar' }, ...facts.map(text => h('span', { class: 'chip', text })),
          ...(answer.chain ?? []).map(step => h('span', { class: 'chip', text: `unpacked: ${step}` })))),
      answer.warning && h('p', { class: 'notice', role: 'alert', text: answer.warning }),
      ...(answer.notes ?? []).map(note => h('p', { class: 'hint', text: note })),
      readingOptions(answer),
      previewTable(answer));
  }

  // What to do when the file could not be read: every message says what happened, and most offer the next step.
  function problemView(answer) {
    const parts = [];
    const message = answer.error?.message ?? 'The file could not be read.';
    if (answer.page) {
      parts.push(h('p', { class: 'notice', role: 'alert', text: message }));
      parts.push(answer.links?.length
        ? h('div', { class: 'step-body' }, h('strong', { text: 'Data files found on that page. Choose one:' }),
          h('div', { class: 'suggestions' }, answer.links.map(link => {
            const button = h('button', { class: 'suggestion', type: 'button' },
              h('strong', { dir: 'auto', text: link.label || link.url }),
              h('small', { text: `${link.kind ? link.kind.toUpperCase() : 'file'} · ${link.source}` }),
              h('small', { class: 'mono', text: link.url.replace(/^https?:\/\//, '') }));
            button.addEventListener('click', () => {
              chooseWebAddress(link.url);
              inspect().catch(error => toast(error.message, 'error'));
            });
            return button;
          })))
        : h('p', { class: 'hint', text: 'No data files were found on that page. Look for a “Download” or “Export” button on the site, or ask its owner for the data.' }));
      return parts;
    }
    if (answer.needs_member) {
      parts.push(h('p', { class: 'notice', role: 'alert', text: message }));
      parts.push(h('div', { class: 'suggestions' }, (answer.members ?? []).map(member => {
        const button = h('button', { class: 'suggestion', type: 'button', disabled: !member.usable || null },
          h('strong', { dir: 'auto', text: member.name }),
          h('small', { text: member.usable ? `${formatSize(member.size)}${member.noise ? ' · usually not data' : ''}` : member.problem }));
        button.addEventListener('click', () => { draft.file_member = member.name; inspect().catch(error => toast(error.message, 'error')); });
        return button;
      })));
      return parts;
    }
    if (answer.needs_ocr) {
      const ocr = answer.ocr ?? {};
      parts.push(h('p', { class: 'notice', role: 'alert', text: message }));
      if (ocr.available) {
        const language = languageSelect(ocr);
        const read = h('button', { class: 'btn primary', type: 'button', text: 'Read the pictures with OCR', onclick: () => {
          Object.assign(draft, { file_pdf_mode: 'text', file_ocr: true, file_ocr_language: language.value });
          inspect().catch(error => toast(error.message, 'error'));
        } });
        parts.push(h('div', { class: 'actions' }, field('Language of the text', language), read));
        parts.push(h('p', { class: 'hint', text: 'OCR is slower and can make mistakes with small print. Check the preview before you rely on it.' }));
      } else {
        parts.push(h('p', { class: 'hint', text: `${ocr.reason || 'OCR is not available.'} Install Tesseract (free), restart ScrapeDesk, and press “Look at the file” again.` }));
      }
      return parts;
    }
    parts.push(h('p', { class: 'notice bad', role: 'alert', text: message }));
    return parts;
  }

  function chooseWebAddress(url) {
    state.source = 'web';
    resetReading();
    Object.assign(draft, { start_url: url, file_id: '' });
    urlInput.value = url;
    for (const radio of sourceNode.querySelectorAll('input[name="file-source"]')) radio.checked = radio.value === 'web';
    showSource();
  }

  // From the Data imports page: start a new scraper with a file that was uploaded earlier.
  async function chooseUploadedFile(fileId, name) {
    state.source = 'upload';
    resetReading();
    Object.assign(draft, { file_id: fileId, start_url: '' });
    urlInput.value = '';
    for (const radio of sourceNode.querySelectorAll('input[name="file-source"]')) radio.checked = radio.value === 'upload';
    showSource();
    if (name && (!draft.name || draft.name.startsWith('Practice'))) { draft.name = name.replace(/\.[^.]+$/, ''); ctx.nameBox?.(draft.name); }
    await refreshFiles();
    await inspect();
  }

  function languageSelect(ocr) {
    const languages = ocr.languages?.length ? ocr.languages : ['eng'];
    const select = h('select', { 'aria-label': 'Language of the scanned text' }, languages.map(code => h('option', { value: code, text: code })));
    select.value = languages.includes(draft.file_ocr_language) ? draft.file_ocr_language : languages[0];
    return select;
  }

  /* ---- how the file is read ---- */

  function readingOptions(answer) {
    const layout = answer.layout ?? {};
    const controls = [];
    const select = (label, key, choices, { detected = '' } = {}) => {
      const node = h('select', { 'aria-label': label }, choices.map(([value, text]) => h('option', { value, text })));
      node.value = String(draft[key] ?? '');
      node.addEventListener('change', () => { draft[key] = node.value; reinspectSoon(); });
      return field(label, node, detected);
    };
    const text = (label, key, { placeholder = '', hint = '', list = null, number: asNumber = false } = {}) => {
      const node = h('input', { value: draft[key] ?? '', placeholder, list });
      if (asNumber) { node.type = 'number'; node.min = '0'; }
      node.addEventListener('input', () => {
        draft[key] = asNumber ? (node.value === '' ? null : Number(node.value)) : node.value;
        reinspectSoon(700);
      });
      return field(label, node, hint);
    };

    if ((answer.members ?? []).length > 1) {
      const choices = answer.members.filter(member => member.usable).map(member => [member.name, member.name + (member.noise ? ' (usually not data)' : '')]);
      const node = h('select', { 'aria-label': 'File inside the ZIP' }, choices.map(([value, label]) => h('option', { value, text: label })));
      node.value = answer.member;
      node.addEventListener('change', () => { draft.file_member = node.value; reinspectSoon(); });
      controls.push(field('File inside the ZIP', node, 'Which of the files in this archive to read.'));
    }
    if ((answer.sheets ?? []).length > 1) {
      const node = h('select', { 'aria-label': 'Sheet' }, answer.sheets.map(sheet => h('option', { value: sheet.name,
        text: `${sheet.name}${sheet.state !== 'visible' ? ` (${sheet.state})` : ''}${sheet.rows_hint ? ` · about ${number(sheet.rows_hint)} rows` : ''}` })));
      node.value = answer.sheet;
      node.addEventListener('change', () => { draft.file_sheet = node.value; reinspectSoon(); });
      controls.push(field('Sheet', node, 'The workbook has several sheets.'));
    }
    if (answer.kind === 'csv') {
      controls.push(
        text('Text encoding', 'file_encoding', { placeholder: layout.encoding_label ?? 'detected', hint: 'Leave empty to let ScrapeDesk detect it. Use this if letters look wrong.' }),
        select('Separator', 'file_delimiter', [['', `Automatic (${layout.delimiter_name ?? 'detected'})`], [',', 'Comma'], [';', 'Semicolon'],
          ['\t', 'Tab'], ['|', 'Vertical bar'], [' ', 'Space']]));
    }
    if (['csv', 'xlsx', 'pdf'].includes(answer.kind)) {
      controls.push(
        select('First row', 'file_header', [['auto', `Automatic (${layout.header ? 'column names' : 'data'})`], ['yes', 'Holds the column names'], ['no', 'Is data: there are no column names']]));
    }
    if (['csv', 'xlsx'].includes(answer.kind)) {
      controls.push(text('Lines to skip above the table', 'file_skip_rows', { number: true, placeholder: `Automatic (${layout.skip_rows ?? 0})`,
        hint: 'Titles or notes above the table.' }));
    }
    if (['json', 'xml'].includes(answer.kind)) {
      const id = `candidates-${Math.random().toString(36).slice(2, 8)}`;
      const list = h('datalist', { id }, (layout.candidates ?? []).map(candidate => h('option', { value: candidate.path, text: `${candidate.count} records` })));
      controls.push(h('div', { class: 'labeled-with-list' }, text(answer.kind === 'json' ? 'Where the records are (path)' : 'Record element', 'file_item_path',
        { placeholder: layout.item_path || '(the whole file)', list: id, hint: (layout.candidates ?? []).length
          ? `Lists of records found: ${layout.candidates.slice(0, 4).map(c => `${c.path || '(top level)'} (${number(c.count)})`).join(', ')}.` : '' }), list));
    }
    if (answer.kind === 'pdf') {
      const mode = select('Read the PDF as', 'file_pdf_mode', [['', `Automatic (${layout.mode === 'text' ? 'text lines' : 'tables'})`], ['tables', 'Tables'], ['text', 'Text lines']]);
      const strategy = select('Where table cells are', 'file_pdf_strategy', [['lines', 'Between ruled lines'], ['text', 'By how the text lines up']]);
      controls.push(mode, strategy, text('Pages', 'file_pages', { placeholder: 'all pages', hint: 'For example 1-5, 8' }));
      const ocr = answer.ocr ?? {};
      const box = h('input', { type: 'checkbox' });
      box.checked = Boolean(draft.file_ocr);
      box.disabled = !ocr.available;
      box.addEventListener('change', () => {
        draft.file_ocr = box.checked;
        if (box.checked) draft.file_pdf_mode = 'text';
        reinspectSoon();
      });
      controls.push(h('div', { class: 'labeled' }, h('span', { text: 'Scanned pages' }),
        h('label', { class: 'check' }, box, h('span', { text: 'Read pictures of text with OCR' })),
        ocr.available ? languageSelectBound(ocr) : h('small', { text: ocr.reason || 'OCR needs the free program Tesseract.' })));
    }
    if (!controls.length) return '';
    return h('details', { class: 'reading', open: controls.length > 0 ? true : null },
      h('summary', { text: 'How this file is read' }), h('div', { class: 'grid reading-grid' }, controls));
  }

  function languageSelectBound(ocr) {
    const node = languageSelect(ocr);
    node.addEventListener('change', () => { draft.file_ocr_language = node.value; if (draft.file_ocr) reinspectSoon(); });
    return node;
  }

  function previewTable(answer) {
    const rows = answer.rows ?? [];
    const shown = state.showAll ? rows : rows.slice(0, 10);
    const columns = answer.columns ?? [];
    const table = h('div', { class: 'table-wrap' }, h('table', { class: 'preview' },
      h('thead', {}, h('tr', {}, columns.map(column => h('th', { scope: 'col', dir: 'auto' },
        h('span', { text: column.name }), h('small', { class: 'kind', text: KIND_WORDS[column.kind] ?? column.kind }))))),
      h('tbody', {}, shown.map(row => h('tr', {}, columns.map((column, at) => h('td', { dir: 'auto' }, cell(row[at] ?? ''))))))));
    return h('div', { class: 'step-body' },
      h('p', {}, h('mark', { class: 'hl', text: `${columns.length} column${columns.length === 1 ? '' : 's'}` }),
        ` and the first ${shown.length} row${shown.length === 1 ? '' : 's'} of the file:`),
      table,
      rows.length > 10 && h('div', { class: 'actions' }, h('button', { class: 'btn small', type: 'button',
        text: state.showAll ? 'Show fewer rows' : `Show ${rows.length} rows`,
        onclick: () => { state.showAll = !state.showAll; renderAnswer(state.answer); } })));
  }

  /* ---- which columns, which rows ---- */

  const mappingNode = h('div', { class: 'step-body' });
  const previewNode = h('div', { class: 'step-body', 'aria-live': 'polite' });

  const freshName = (name, others) => {
    const taken = new Set(others.map(column => column.name));
    let candidate = RESERVED_COLUMN_NAMES.has(name) ? `${name}_value` : name;
    for (let n = 2; taken.has(candidate); n += 1) candidate = `${name.slice(0, 55)}_${n}`;
    return candidate;
  };

  // The columns the person chose before are kept; columns that are new in the file are added; ones that are gone are
  // remembered so they can be mentioned.
  function syncColumns(answer) {
    const found = answer.columns.map(column => column.name);
    const mine = draft.file_columns;
    if (mine.length && found.some(name => mine.some(column => column.source === name))) {
      state.missing = mine.filter(column => !found.includes(column.source)).map(column => column.source);
      const kept = mine.filter(column => found.includes(column.source));
      for (const name of found) {
        if (!kept.some(column => column.source === name)) kept.push({ source: name, name: freshName(name, kept), include: true });
      }
      mine.splice(0, mine.length, ...kept);
    } else {
      state.missing = [];
      const made = [];
      for (const name of found) made.push({ source: name, name: freshName(name, made), include: true });
      mine.splice(0, mine.length, ...made);
    }
  }

  const keptNames = () => draft.file_columns.filter(column => column.include && column.name).map(column => column.name);

  // Renaming a column renames it wherever a filter or a duplicate rule mentions it.
  function renamed(from, to) {
    for (const filter of draft.file_filters) if (filter.column === from) filter.column = to;
    draft.file_dedupe_keys.forEach((key, at) => { if (key === from) draft.file_dedupe_keys[at] = to; });
  }

  function problems() {
    const kept = draft.file_columns.filter(column => column.include);
    const names = kept.map(column => column.name);
    const found = [];
    if (draft.file_columns.length && !kept.length) found.push('Keep at least one column.');
    if (kept.some(column => !column.name)) found.push('Every column you keep needs a name.');
    const repeated = names.filter((name, at) => name && names.indexOf(name) !== at);
    if (repeated.length) found.push(`Two columns are called “${repeated[0]}”. Give each a different name.`);
    const reserved = names.find(name => RESERVED_COLUMN_NAMES.has(name));
    if (reserved) found.push(`“${reserved}” is added by ScrapeDesk to every row. Choose another name.`);
    if (draft.file_dedupe === 'key' && !draft.file_dedupe_keys.length) found.push('Choose which columns tell a repeated row apart, or change the duplicate rule.');
    for (const filter of draft.file_filters) {
      if (!names.includes(filter.column)) { found.push(`A filter uses the column “${filter.column || '…'}”, which you are not keeping.`); break; }
      if (!FILTER_NEEDS_NO_VALUE.has(filter.op) && filter.value === '') { found.push(`The filter on “${filter.column}” needs a value to compare with.`); break; }
    }
    return found;
  }

  const settled = new WeakMap();  // the last non-empty name of each column, which is what filters and duplicate rules were using

  function renderMapping() { keepFocus(mappingNode, drawMapping); }

  function drawMapping() {
    const answer = state.answer;
    if (!draft.file_columns.length) {
      mappingNode.replaceChildren(h('p', { class: 'hint', text: 'Choose a file in step 1 and look at it. Its columns appear here, and you decide which to keep.' }));
      ctx.refreshKeyOptions();
      return;
    }
    const known = Boolean(answer?.ok);  // the columns are only compared with the file once the file has been looked at
    const examples = new Map((answer?.columns ?? []).map(column => [column.name, column]));
    const warning = h('div', { class: 'mapping-problems', role: 'alert' });
    const showProblems = () => {
      const found = problems();
      warning.replaceChildren(...found.map(text => h('p', { class: 'notice bad', text })));
      ctx.refreshKeyOptions();
    };
    // The lists of column names in the filters and the duplicate rule follow a name as it is typed. They are updated where
    // they are (not rebuilt), so a click on the next control after typing is never lost to a rebuild.
    const live = { filters: [], keys: [] };
    const refreshNames = () => {
      const names = keptNames();
      for (const { select, filter } of live.filters) {
        select.replaceChildren(...names.map(name => h('option', { value: name, text: name })));
        select.value = names.includes(filter.column) ? filter.column : '';
      }
      for (const { column, box, label } of live.keys) {
        label.textContent = column.name;
        box.checked = draft.file_dedupe_keys.includes(column.name);
      }
      showProblems();
    };

    const rows = draft.file_columns.map((column, at) => {
      const info = examples.get(column.source);
      const keep = h('input', { type: 'checkbox', 'aria-label': `Keep ${column.source}` });
      keep.checked = column.include;
      keep.addEventListener('change', () => { column.include = keep.checked; renderMapping(); });
      const name = h('input', { value: column.name, 'aria-label': `Name of the column ${column.source}`, disabled: !column.include || null, dir: 'auto' });
      if (!settled.has(column)) settled.set(column, column.name);
      name.addEventListener('input', () => {
        const before = settled.get(column);
        column.name = name.value.trim();
        if (column.name) { renamed(before, column.name); settled.set(column, column.name); }  // while the box is empty nothing is renamed
        refreshNames();
      });
      name.addEventListener('change', () => { name.value = column.name; });
      const move = (step, label) => h('button', { class: 'btn small', type: 'button', 'aria-label': `Move ${column.source} ${label}`, text: step < 0 ? '↑' : '↓',
        disabled: (step < 0 && at === 0) || (step > 0 && at === draft.file_columns.length - 1) || null,
        onclick: () => { const list = draft.file_columns; [list[at], list[at + step]] = [list[at + step], list[at]]; renderMapping(); } });
      return h('div', { class: `map-row${column.include ? '' : ' off'}` },
        keep,
        h('span', { class: 'mono source', dir: 'auto', text: column.source, title: column.source }),
        name,
        h('span', { class: 'chip', text: info ? (KIND_WORDS[info.kind] ?? info.kind) : known ? 'not in the file' : '' }),
        h('span', { class: 'examples', dir: 'auto', text: (info?.examples ?? []).slice(0, 2).join(' · ') || '–' }),
        h('span', { class: 'move' }, move(-1, 'up'), move(1, 'down')));
    });

    const all = (value) => () => { for (const column of draft.file_columns) column.include = value; renderMapping(); };
    put(mappingNode,
      h('div', { class: 'toolbar' },
        h('strong', { text: `Columns (${draft.file_columns.filter(c => c.include).length} of ${draft.file_columns.length} kept)` }),
        h('div', { class: 'actions' }, h('button', { class: 'btn small', type: 'button', text: 'Keep all', onclick: all(true) }),
          h('button', { class: 'btn small', type: 'button', text: 'Keep none', onclick: all(false) }))),
      state.missing.length > 0 && h('p', { class: 'notice', role: 'alert', text:
        `These columns you chose before are not in the file any more: ${state.missing.join(', ')}.` }),
      h('div', { class: 'map-head', 'aria-hidden': 'true' }, ['Keep', 'Column in the file', 'Name in the results', 'Holds', 'Examples', 'Order'].map(text => h('span', { text }))),
      ...rows,
      filtersView(showProblems, live), duplicatesView(showProblems, live), limitView(), warning);
    showProblems();
  }

  function filtersView(showProblems, live) {
    const names = keptNames();
    const rows = draft.file_filters.map((filter, at) => {
      const column = h('select', { 'aria-label': `Filter ${at + 1}: column` }, names.map(name => h('option', { value: name, text: name })));
      column.value = names.includes(filter.column) ? filter.column : '';
      const test = h('select', { 'aria-label': `Filter ${at + 1}: test` }, FILTER_TESTS.map(([value, text]) => h('option', { value, text })));
      test.value = filter.op;
      const value = h('input', { value: filter.value, 'aria-label': `Filter ${at + 1}: value`, placeholder: 'value', hidden: FILTER_NEEDS_NO_VALUE.has(filter.op) || null, dir: 'auto' });
      live.filters.push({ select: column, filter });
      column.addEventListener('change', () => { filter.column = column.value; showProblems(); });
      test.addEventListener('change', () => { filter.op = test.value; if (FILTER_NEEDS_NO_VALUE.has(filter.op)) filter.value = ''; renderMapping(); });
      value.addEventListener('input', () => { filter.value = value.value; showProblems(); });
      return h('div', { class: 'filter-row' }, column, test, value,
        h('button', { class: 'btn small', type: 'button', 'aria-label': `Remove filter ${at + 1}`, text: '✕',
          onclick: () => { draft.file_filters.splice(at, 1); renderMapping(); } }));
    });
    return h('div', { class: 'step-body' },
      h('strong', { text: 'Keep only rows where…' }),
      draft.file_filters.length === 0 && h('p', { class: 'hint', text: 'No filter: every row is kept.' }),
      ...rows,
      h('div', { class: 'actions' }, h('button', { class: 'btn small', type: 'button', text: 'Add a filter',
        disabled: names.length === 0 || draft.file_filters.length >= 10 || null,
        onclick: () => { draft.file_filters.push({ column: names[0], op: 'contains', value: '' }); renderMapping(); } })),
      draft.file_filters.length > 1 && h('p', { class: 'hint', text: 'A row must pass every filter to be kept.' }));
  }

  function duplicatesView(showProblems, live) {
    const rule = h('select', { 'aria-label': 'What to do with repeated rows' }, [
      ['exact', 'Skip a row that is exactly the same as an earlier one'],
      ['key', 'Skip a row that has the same values as an earlier one in the columns I choose'],
      ['none', 'Keep every row']].map(([value, text]) => h('option', { value, text })));
    rule.value = draft.file_dedupe;
    rule.addEventListener('change', () => { draft.file_dedupe = rule.value; renderMapping(); });
    return h('div', { class: 'step-body' },
      h('strong', { text: 'Repeated rows' }), rule,
      draft.file_dedupe === 'key' && h('div', { class: 'key-choices', role: 'group', 'aria-label': 'Columns that identify a row' },
        draft.file_columns.filter(column => column.include && column.name).map(column => {
          const box = h('input', { type: 'checkbox' });
          box.checked = draft.file_dedupe_keys.includes(column.name);
          box.addEventListener('change', () => {
            const at = draft.file_dedupe_keys.indexOf(column.name);
            if (box.checked && at < 0) draft.file_dedupe_keys.push(column.name);
            if (!box.checked && at >= 0) draft.file_dedupe_keys.splice(at, 1);
            showProblems();
          });
          const label = h('span', { dir: 'auto', text: column.name });
          live.keys.push({ column, box, label });
          return h('label', { class: 'check' }, box, label);
        })));
  }

  function limitView() {
    const box = h('input', { type: 'number', min: 1, max: ctx.limits?.import_rows ?? 50000000, value: draft.file_row_limit, 'aria-label': 'Keep at most this many rows' });
    box.addEventListener('input', () => { draft.file_row_limit = Number(box.value) || 1; });
    return field('Keep at most this many rows', box,
      ctx.limits?.import_rows ? `ScrapeDesk never keeps more than ${number(ctx.limits.import_rows)} rows from one file (MAX_IMPORT_ROWS in the .env file).` : '');
  }

  /* ---- trying it ---- */

  async function test() {
    const found = problems();
    if (found.length) throw new Error(found[0]);
    const result = await api(forThisScraper('/preview'), { method: 'POST', body: draft });
    const columns = keptNames();
    put(previewNode,
      h('p', {}, h('mark', { class: 'hl', text: `${number(result.count)} of the first ${number(result.previewed)} rows` }),
        ' pass your filters and would be kept.',
        result.count === 0 && ' Check the filters, or choose other columns.'),
      result.count > 0 && dataTable(columns, result.rows.slice(0, 5), []));
    return result;
  }

  // A scraper needs a file, and columns that make sense. Says what is missing, or returns ''.
  function ready() {
    if (!draft.file_id && !draft.start_url) return state.source === 'upload' ? 'Choose a file first.' : 'Enter the address of the file first.';
    if (!state.answer && !scraperId) return 'Press “Look at the file” first, so you can see what is in it.';
    return problems()[0] ?? '';
  }

  function show(visible) {
    state.visible = visible;
    showSource();
    if (visible && !state.filesLoaded) { state.filesLoaded = true; refreshFiles().catch(() => {}); }
  }

  renderMapping();
  return {
    sourceNode, answerNode, mappingNode, previewNode, loginSlot, keysSlot, inspect, test, ready, show, keptNames,
    chooseWebAddress, chooseUploadedFile, hasAnswer: () => Boolean(state.answer),
  };
}
