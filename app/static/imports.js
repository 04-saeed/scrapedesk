'use strict';
// Data imports: the data files that were uploaded for Data file scrapers, and the scrapers that read data files. Plain
// JavaScript like app.js, which is loaded after this file and provides h, api, toast, when, number, badge, startRun, meta,
// pageId and startWithFile; uploadFile comes from file-tools.js and formatSize from api-tools.js. A file's name
// is untrusted and is only ever inserted as text.

async function importsPage(id) {
  const [files, scrapers] = await Promise.all([api('/files'), api('/scrapers')]);
  if (id !== pageId) return;
  const readers = scrapers.filter(scraper => scraper.config.mode === 'file');
  const status = h('div', { class: 'upload-status', 'aria-live': 'polite' });
  const fileInput = h('input', {
    type: 'file', 'aria-label': 'Upload a data file',
    accept: '.csv,.tsv,.tab,.txt,.xlsx,.xlsm,.json,.jsonl,.ndjson,.xml,.zip,.gz,.pdf',
  });

  async function send(file) {
    const limit = meta.limits?.upload_mb;
    if (limit && file.size > limit * 1024 * 1024) {
      status.replaceChildren(h('p', { class: 'notice bad', role: 'alert', text:
        `${file.name} is ${formatSize(file.size)}, which is over the limit of ${limit} MB. Raise MAX_UPLOAD_MB in the .env file and restart ScrapeDesk, or cut the file down.` }));
      fileInput.value = '';
      return;
    }
    const progress = h('progress', { max: file.size, value: 0, 'aria-label': `Uploading ${file.name}` });
    const cancel = h('button', { class: 'btn small', type: 'button', text: 'Cancel' });
    status.replaceChildren(h('span', { text: `Uploading ${file.name} (${formatSize(file.size)})…` }), progress, cancel);
    const upload = uploadFile(file, (sent, total) => { progress.max = total; progress.value = sent; });
    cancel.addEventListener('click', () => upload.cancel());
    try {
      const record = await upload.done;
      toast(`${record.name} was uploaded`);
      if (id === pageId) await importsPage(id);
    } catch (error) {
      status.replaceChildren(h('p', { class: 'notice bad', role: 'alert', text: error.message }));
      fileInput.value = '';
    }
  }
  fileInput.addEventListener('change', () => { if (fileInput.files[0]) send(fileInput.files[0]); });
  const dropzone = h('div', { class: 'dropzone' },
    h('p', {}, h('strong', { text: 'Drop a file here' }), ' or choose one from your computer.'), fileInput,
    h('small', { class: 'hint', text: `CSV, Excel, JSON, XML, ZIP, .gz or PDF${meta.limits?.upload_mb ? `, up to ${meta.limits.upload_mb} MB` : ''}. The file stays on this computer, in the data folder.` }));
  for (const name of ['dragenter', 'dragover']) {
    dropzone.addEventListener(name, event => { event.preventDefault(); dropzone.classList.add('over'); });
  }
  for (const name of ['dragleave', 'drop']) {
    dropzone.addEventListener(name, event => { event.preventDefault(); dropzone.classList.remove('over'); });
  }
  dropzone.addEventListener('drop', event => { const file = event.dataTransfer?.files?.[0]; if (file) send(file); });

  const remove = async record => {
    if (!confirm(`Delete the uploaded file “${record.name}” from this computer? This can’t be undone.`)) return;
    try {
      await api(`/files/${record.id}`, { method: 'DELETE' });
      toast('File deleted');
      if (id === pageId) await importsPage(id);
    } catch (error) { toast(error.message, 'error'); }
  };

  const fileRow = record => h('tr', { 'data-file': record.id },
    h('td', { dir: 'auto' }, h('span', { class: 'clamp', text: record.name })),
    h('td', { class: 'nowrap', text: formatSize(record.size) }),
    h('td', { class: 'nowrap', text: when(record.created_at) }),
    h('td', {}, record.used_by.length
      ? record.used_by.flatMap((scraper, at) => [at > 0 && ', ', h('a', { href: `#/edit/${scraper.id}`, dir: 'auto', text: scraper.name })])
      : '–'),
    h('td', {}, h('div', { class: 'actions' },
      h('button', { class: 'btn small primary', type: 'button', text: 'New scraper from this file', onclick: () => startWithFile(record) }),
      h('button', { class: 'btn small danger', type: 'button', text: 'Delete', disabled: record.used_by.length > 0 || null,
        title: record.used_by.length ? 'A scraper still reads this file.' : null, onclick: () => remove(record) }))));

  const readerRow = scraper => {
    const run = scraper.last_run;
    const runButton = h('button', { class: 'btn small primary', type: 'button', text: 'Run', onclick: () => busy(runButton, 'Starting…', () => startRun(scraper.id)) });
    return h('tr', {},
      h('td', {}, h('strong', { dir: 'auto', text: scraper.config.name }),
        h('span', { class: 'sub', dir: 'auto', text: scraper.source_label ?? scraper.config.start_url ?? '' })),
      h('td', {}, run ? h('a', { href: `#/run/${run.id}` }, badge(run.status), h('span', { class: 'sub', text: `${number(run.items)} rows, ${when(run.created_at)}` })) : 'Never run'),
      h('td', {}, h('div', { class: 'actions' }, runButton, h('a', { class: 'btn small', href: `#/edit/${scraper.id}`, text: 'Edit' }))));
  };

  view.replaceChildren(
    h('div', { class: 'page-head' }, h('h1', { text: 'Data imports' }), h('a', { class: 'btn primary', href: '#/new', text: 'New scraper' })),
    h('p', { class: 'hint', text: 'Read a CSV, Excel, JSON, XML, ZIP or PDF file instead of a web page. Upload a file here, then start a scraper from it. To read a file from a web address, choose Data file in New scraper.' }),
    h('section', { class: 'sheet' }, h('h2', { text: 'Upload a file' }), dropzone, status),
    h('section', { class: 'sheet' }, h('h2', { text: `Uploaded files (${files.length})` }),
      files.length
        ? h('div', { class: 'table-wrap' }, h('table', { class: 'file-table' },
          h('thead', {}, h('tr', {}, ['File', 'Size', 'Uploaded', 'Used by', 'Actions'].map(text => h('th', { scope: 'col', text })))),
          h('tbody', {}, files.map(fileRow))))
        : h('p', { class: 'hint', text: 'No files uploaded yet.' })),
    h('section', { class: 'sheet' }, h('h2', { text: `Scrapers that read a data file (${readers.length})` }),
      readers.length
        ? h('div', { class: 'table-wrap' }, h('table', {},
          h('thead', {}, h('tr', {}, ['Name and file', 'Last run', 'Actions'].map(text => h('th', { scope: 'col', text })))),
          h('tbody', {}, readers.map(readerRow))))
        : h('p', { class: 'hint', text: 'None yet. Upload a file above and choose New scraper from this file.' })));
}
