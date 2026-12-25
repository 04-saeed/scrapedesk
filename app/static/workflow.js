'use strict';

function workflowEditor(draft, settings) {
  const steps = draft.workflow;
  const names = { wait: 'Wait for element', wait_page: 'Wait for page load', uncheck: 'Clear checkbox filter',
    fill: 'Enter search text', search: 'Submit search',
    select: 'Select option', check: 'Check filter', click: 'Click button', scroll: 'Scroll to bottom', pause: 'Wait' };
  const list = h('ol', { class: 'workflow-list' });
  const notice = h('p', { role: 'status', class: 'hint' });
  const permit = h('input', { type: 'checkbox' });
  permit.checked = draft.workflow_authorized;
  permit.onchange = () => { draft.workflow_authorized = permit.checked; };
  let version = 0;
  function invalidate() {
    version++;
    notice.textContent = '';
    permit.checked = draft.workflow_authorized = false;
  }
  const add = h('button', { type: 'button', class: 'btn small', text: 'Add browser step', onclick: () => {
    steps.push({ action: 'wait', selector: '', value: '', seconds: 5 });
    invalidate();
    render();
    list.lastChild.querySelector('select').focus();
  } });
  function render() {
    add.disabled = steps.length >= 20;
    permit.disabled = !steps.length;
    list.replaceChildren(...steps.map((step, i) => {
      const tag = 'Step ' + (i + 1);
      function input(key, label, attrs = {}) {
        const node = h('input', { ...attrs, value: step[key], autocomplete: 'off', 'aria-label': tag + ' ' + label });
        node.oninput = () => { step[key] = key === 'seconds' ? Number(node.value) : node.value; invalidate(); };
        return h('label', { class: 'labeled' }, label, node);
      }
      const action = h('select', { 'aria-label': tag + ' action', value: step.action },
        Object.entries(names).map(([value, text]) => h('option', { value, text })));
      action.onchange = () => {
        step.action = action.value;
        step.value = '';
        if (['pause', 'scroll', 'wait_page'].includes(step.action)) step.selector = '';
        invalidate();
        render();
        list.children[i].querySelector('select').focus();
      };
      function move(offset) {
        steps.splice(i + offset, 0, steps.splice(i, 1)[0]);
        invalidate();
        render();
        list.children[i + offset].querySelector('select').focus();
      }
      const test = h('button', { type: 'button', class: 'btn small', text: 'Test through ' + (i + 1),
        onclick: () => busy(test, 'Testing…', async () => {
          if (!permit.checked) throw new Error('Confirm permission for these steps first.');
          const current = version;
          const result = await api('/workflow/test', { method: 'POST', body: { ...settings(), workflow: steps.slice(0, i + 1) } });
          if (version === current) notice.textContent =
            `Completed ${result.completed} steps. HTTP ${result.status}. Detected ${result.matches} repeated items.`;
        }) });
      return h('li', { class: 'workflow-step' },
        h('div', { class: 'grid' },
          h('label', { class: 'labeled' }, tag, action),
          !['pause', 'scroll', 'wait_page'].includes(step.action) && input('selector', 'CSS selector', { class: 'mono', maxlength: 300 }),
          ['fill', 'select'].includes(step.action) && input('value', step.action === 'fill' ? 'Search text' : 'Option value', { maxlength: 300 }),
          step.action !== 'scroll' && input('seconds', step.action === 'pause' ? 'Seconds' : 'Timeout (seconds)', { type: 'number', min: 1, max: 30 })),
        h('div', { class: 'actions' }, test,
          h('button', { type: 'button', class: 'btn small', text: 'Move up', disabled: !i, onclick: () => move(-1) }),
          h('button', { type: 'button', class: 'btn small', text: 'Move down', disabled: i === steps.length - 1, onclick: () => move(1) }),
          h('button', { type: 'button', class: 'btn small danger', text: 'Remove step', onclick: () => {
            steps.splice(i, 1); invalidate(); render(); add.focus();
          } })));
    }));
  }
  render();
  const panel = h('details', { open: !!steps.length }, h('summary', { text: 'Browser workflow' }),
    h('div', { class: 'step-body' },
      h('p', { class: 'hint', text: 'The first page opens before these steps. Extraction follows them. Each test starts over. Use public search values only. Never enter passwords or keys.' }),
      list, h('div', { class: 'actions' }, add),
      h('label', { class: 'check' }, permit, 'I have permission to run these read-only searches and filters.'),
      notice));
  return { panel, invalidate };
}


// A read-only outline of the whole path from the first page to the exported file. The browser steps are only a part of
// it, so the rest (extraction, detail pages, paging, cleaning, export) is shown in the same list. It only reads the draft;
// every stage has a button that takes the person to the setting that changes it.
function workflowMap(draft, controls, workflow) {
  const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
  const actions = { wait: 'wait for an element', wait_page: 'wait for the page', fill: 'enter search text', search: 'submit the search',
    select: 'select an option', check: 'check a filter', uncheck: 'clear a filter', click: 'click a button', scroll: 'scroll down', pause: 'wait' };
  const isFile = () => draft.mode === 'file';
  const isApi = () => draft.mode === 'api';
  const paging = () => {
    if (isFile()) return 'Not used: a data file has no pages.';
    if (draft.next_button_selector) return 'Click the JavaScript Next button.';
    if (draft.load_more_selector) return 'Click Load more until it goes.';
    if (draft.html_page_param) return draft.html_page_step > 1
      ? `Add ${draft.html_page_step} to “${draft.html_page_param}” for each page.` : `Count up “${draft.html_page_param}” for each page.`;
    if (draft.next_selector) return 'Follow the Next link you chose.';
    if (draft.scroll_times) return `Scroll to the bottom ${plural(draft.scroll_times, 'time')}.`;
    if (isApi()) return draft.api_pagination === 'none' ? 'One request only.' : 'Paging by ' + draft.api_pagination.replace('_', ' ') + '.';
    return 'Follow a Next link if the page has one.';
  };
  const detail = () => !isFile() && !isApi() && draft.detail_depth > 0;
  const focus = (key, after) => () => { after?.(); (controls[key] || controls.start_url)?.focus(); };
  const stages = [
    { title: 'Open the page', state: () => (draft.start_url ? 'Ready' : 'Missing'), go: 'Change address', to: focus('start_url'),
      text: () => draft.start_url || 'Enter the page address first.' },
    { title: 'Browser steps', state: () => (draft.workflow.length ? 'Ready' : 'Off'), go: 'Edit steps',
      to: () => { workflow.panel.open = true; workflow.panel.querySelector('button')?.focus(); },
      text: () => (draft.workflow.length
        ? draft.workflow.map(step => actions[step.action] || step.action).join(', then ') + '.'
        : 'None. The page is read as it opens. Add steps to search, filter or click first.') },
    { title: 'Extract listings', go: 'Set items and columns', to: focus(isFile() ? 'file_columns' : 'item_selector'),
      state: () => (isFile() ? (draft.file_id || draft.start_url ? 'Ready' : 'Missing')
        : isApi() ? (draft.api_item_path || draft.api_fields.some(field => field.path) ? 'Ready' : 'Missing')
          : (draft.item_selector && draft.fields.some(field => field.selector) ? 'Ready' : 'Missing')),
      text: () => (isFile() ? 'Read the rows of the data file.'
        : isApi() ? `Read the JSON items and ${plural(draft.api_fields.length, 'column')}.`
          : draft.item_selector ? `Items: ${draft.item_selector}, ${plural(draft.fields.length, 'column')}.`
            : 'Choose the item selector and the columns.') },
    { title: 'Follow detail links', state: () => (detail() ? 'Ready' : 'Off'), go: 'Set detail links', to: focus('detail_link_selector'),
      text: () => (detail() ? `Up to ${plural(draft.detail_depth, 'level')} of detail pages, through ${draft.detail_link_selector || 'a link you still have to choose'}.`
        : 'Off. Turn on deep scraping to open each item’s own page.') },
    { title: 'Extract details', state: () => (detail() && draft.detail_fields.length ? 'Ready' : 'Off'), go: 'Set detail columns', to: focus('detail_link_selector'),
      text: () => (detail() ? `${plural(draft.detail_fields.length, 'detail column')} merged into each listing row.` : 'Off.') },
    { title: 'Go to the next page', state: () => (isFile() ? 'Off' : 'Ready'), go: 'Set paging', to: focus('next_selector'),
      text: () => `${paging()}${isFile() ? '' : ` At most ${plural(draft.max_pages, 'page')}.`}` },
    { title: 'Download a dataset', state: () => (isFile() ? 'Ready' : 'Off'), go: 'Open Data imports', to: () => { location.hash = '#/imports'; },
      text: () => (isFile() ? 'This scraper reads a CSV, Excel, JSON, XML, ZIP or PDF file instead of pages.'
        : 'Off. To read a file instead of a page, upload it under Data imports or choose Data file mode.') },
    { title: 'Transform the data', state: () => 'After the run', go: 'Open Runs', to: () => { location.hash = '#/runs'; },
      text: () => 'Open a run and use Clean to rename, split, merge, filter and sort a copy of its rows. The collected rows stay as they are.' },
    { title: 'Export the results', state: () => 'After the run', go: 'Open Runs', to: () => { location.hash = '#/runs'; },
      text: () => 'Download a run as CSV, Excel, JSON, JSON Lines, XML or SQLite from its page.' },
  ];
  const list = h('ol', { class: 'workflow-map', 'aria-label': 'Workflow map' });
  function refresh() {
    list.replaceChildren(...stages.map((stage, index) => {
      const state = stage.state();
      return h('li', { class: 'map-stage', 'data-state': state.toLowerCase().replaceAll(' ', '-') },
        h('span', { class: 'map-number', text: String(index + 1), 'aria-hidden': 'true' }),
        h('div', { class: 'map-body' }, h('strong', { text: stage.title }), h('span', { class: 'map-state', text: state }),
          h('p', { text: stage.text() })),
        h('button', { type: 'button', class: 'btn small', text: stage.go, title: `${stage.title}: ${stage.go.toLowerCase()}`, onclick: stage.to }));
    }));
  }
  refresh();
  const node = h('section', { class: 'sheet workflow-map-box' }, h('h2', { text: 'Workflow map' }),
    h('p', { class: 'hint', text: 'Everything a run does, in order. It changes as you fill in the settings below.' }), list);
  return { node, refresh };
}
