'use strict';

// Samples are text and selector metadata only. Never insert a source element.
function openColumnPicker(sample, existing, addField) {
  const dialog = h('dialog', { class: 'picker', 'aria-labelledby': 'picker-heading' });
  const close = () => dialog.close();
  window.addEventListener('hashchange', close);
  dialog.addEventListener('close', () => {
    window.removeEventListener('hashchange', close);
    dialog.remove();
  }, { once: true });
  const grid = h('div', { class: 'picker-grid' });
  const buttons = [];
  const name = h('input', { maxlength: 60, required: true });
  const kind = h('select');
  const syntax = h('select', {}, h('option', { value: 'css', text: 'CSS' }), h('option', { value: 'xpath', text: 'XPath' }));
  const selector = h('input', { class: 'mono', maxlength: 500 });
  const matches = h('p', { role: 'status', class: 'picker-count' });
  const examples = h('ol', { class: 'picker-examples' });
  const save = h('button', { class: 'btn primary', type: 'submit', text: 'Add to columns' });
  const label = (title, node) => h('label', { class: 'labeled' }, h('span', { text: title }), node);
  const types = { text: 'Text', link: 'Link address', image: 'Image address', email: 'Email', phone: 'Phone' };
  let selected;

  function refresh() {
    const rule = selector.value.trim();
    const values = [];
    for (const [button, node] of buttons) {
      const active = node[syntax.value] === rule && Object.hasOwn(node.values, kind.value);
      button.setAttribute('aria-pressed', String(active));
      if (active) values.push(node.values[kind.value]);
    }
    matches.textContent = values.length
      ? `${values.length} of ${sample.cards.length} sample items match`
      : 'Custom selector. Use Test on first page to verify it.';
    examples.replaceChildren(...values.slice(0, 3).map(text => h('li', { text, dir: 'auto' })));
  }

  function choose(node) {
    selected = node;
    kind.replaceChildren(...Object.keys(node.values).map(value => h('option', { value, text: types[value] })));
    selector.value = node[syntax.value];
    if (!name.value) {
      let n = existing.length + 1;
      while (existing.some(field => field.name === 'column_' + n)) n++;
      name.value = 'column_' + n;
    }
    refresh();
  }

  sample.cards.forEach((nodes, i) => {
    const card = h('section', { class: 'picker-card' }, h('h3', { text: 'Item ' + (i + 1) }));
    for (const node of nodes) {
      const button = h('button', { type: 'button', class: 'picker-value', onclick: () => choose(node) },
        h('small', { text: node.label }), h('span', { text: Object.values(node.values)[0], dir: 'auto' }));
      card.append(button);
      buttons.push([button, node]);
    }
    grid.append(card);
  });
  syntax.onchange = () => { selector.value = selected[syntax.value]; refresh(); };
  kind.onchange = refresh;
  selector.oninput = refresh;
  name.oninput = () => name.setCustomValidity('');
  selector.required = true;
  const form = h('form', { class: 'picker-editor' }, matches, examples,
    label('New column name', name), label('Extract as', kind), label('Selector language', syntax),
    label('Field selector', selector), save);
  form.onsubmit = event => {
    event.preventDefault();
    const key = name.value.trim();
    if (!key || ['source_url', 'scraped_at'].includes(key) || existing.some(field => field.name === key)) {
      name.setCustomValidity('Choose a unique, non-reserved column name.');
      name.reportValidity();
      return;
    }
    addField({ name: key, type: kind.value, selector: selector.value.trim(), attribute: '' });
    close();
  };
  dialog.append(h('div', { class: 'page-head' },
    h('h2', { id: 'picker-heading', text: 'Pick a value from the sample' }),
    h('button', { type: 'button', class: 'btn small', text: 'Close', onclick: close })),
    h('p', { class: 'hint', text: 'Select a value to highlight its matches. Samples show up to six items and shorten long values.' }),
    h('div', { class: 'picker-layout' }, grid, form));
  document.body.append(dialog);
  choose(sample.cards[0][0]);
  dialog.showModal();
}
