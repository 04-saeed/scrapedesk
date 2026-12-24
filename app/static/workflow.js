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
