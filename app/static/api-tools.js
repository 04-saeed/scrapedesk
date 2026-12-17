'use strict';
// The parts of the scraper builder that only JSON/API mode uses: the response bar (status, time, size), the
// clickable JSON tree, and the login helper. Plain JavaScript like app.js, which is loaded after this file and
// provides `h` and SAVED_VALUE. Scraped or received text is only ever inserted as text, never as HTML.

const STATUS_WORDS = {
  200: 'OK', 201: 'Created', 204: 'No content', 301: 'Moved', 302: 'Found', 304: 'Not modified', 400: 'Bad request',
  401: 'Not authorized', 403: 'Forbidden', 404: 'Not found', 405: 'Method not allowed', 429: 'Too many requests',
  500: 'Server error', 502: 'Bad gateway', 503: 'Unavailable',
};

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

const formatTime = ms => (ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);

// What the API answered: status, how long it took, how big it was, and the headers that explain limits and paging.
function responseBar(response) {
  if (!response) return h('div');
  const good = response.status >= 200 && response.status < 300;
  const chips = [
    h('span', { class: `chip ${good ? 'good' : 'bad'}`, 'data-chip': 'status',
      text: `HTTP ${response.status} ${STATUS_WORDS[response.status] ?? ''}`.trim() }),
    response.elapsed_ms != null && h('span', { class: 'chip', 'data-chip': 'time', text: `Time ${formatTime(response.elapsed_ms)}` }),
    response.size != null && h('span', { class: 'chip', 'data-chip': 'size', text: `Size ${formatSize(response.size)}` }),
    response.content_type && h('span', { class: 'chip mono', 'data-chip': 'type', text: response.content_type.split(';')[0] }),
  ];
  const headers = Object.entries(response.headers ?? {});
  return h('div', { class: 'response', role: 'status' },
    h('div', { class: 'response-bar' }, ...chips),
    headers.length > 0 && h('details', {}, h('summary', { text: `Response headers (${headers.length})` }),
      h('table', { class: 'mini' }, h('tbody', {}, ...headers.map(([name, value]) =>
        h('tr', {}, h('th', { text: name }), h('td', { class: 'mono', text: value })))))));
}

/* ---------------------------------------------------------------- the JSON tree */

const RESERVED_NAMES = new Set(['source_url', 'scraped_at']);

// A column name from a JSON key: "first-name" -> "first_name".
function columnName(key, taken) {
  let name = key.toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 30) || 'value';
  if (RESERVED_NAMES.has(name)) name += '_value';
  const base = name;
  for (let n = 2; taken.has(name); n += 1) name = `${base}_${n}`;
  return name;
}

// The path of `path` inside the first item of the list at `itemPath`, or null if it is not inside it.
// ("data.items", "data.items[0].name") -> "name"; the item itself -> "".
function pathInItem(itemPath, path, single = false) {
  if (single) return path;  // the whole answer is one item: paths are already relative to it
  const prefix = `${itemPath}[0]`;
  if (path === prefix) return '';
  if (path.startsWith(`${prefix}.`)) return path.slice(prefix.length + 1);
  if (path.startsWith(`${prefix}[`)) return path.slice(prefix.length);
  return null;
}

// A clickable view of the answer (see json_tree in app/engine/api_extract.py). Arrays of objects can be chosen as
// "the items"; anything inside the first item can be added as a column. The page keeps the choices: `state()` says
// what is chosen now, and `refresh()` redraws after the choices changed.
function jsonTreeView(tree, { state, onItems, onField }) {
  const container = h('div', { class: 'json-tree', role: 'tree', 'aria-label': 'The answer, as a tree' });
  const open = new Set(['']);
  let wantFocus = null;

  function openAncestors(path) {
    // every node on the way to `path` is shown open: "a.b[0].c" -> "a", "a.b", "a.b[0]"
    const parts = path.match(/"(?:[^"\\]|\\.)*"|[^.[\]]+|\[\d+\]/g) ?? [];
    let walked = '';
    for (const part of parts) {
      walked = part.startsWith('[') ? walked + part : (walked ? `${walked}.${part}` : part);
      open.add(walked);
    }
  }
  const chosen = state().itemPath;
  if (chosen != null) { openAncestors(chosen); open.add(`${chosen}[0]`); }

  function actionFor(node) {
    const { itemPath, fields } = state();
    if (node.type === 'array' && node.item_list) {
      const isChosen = itemPath === node.path;
      return h('button', { class: `btn small${isChosen ? ' on' : ''}`, type: 'button', 'aria-pressed': String(isChosen),
        'aria-label': `Use ${node.key} as the list of items`, text: isChosen ? '✓ List of items' : 'Use as list of items',
        onclick: () => { onItems(node); } });
    }
    if (node.path === '' && node.type === 'object') {
      const isChosen = itemPath === '';
      return h('button', { class: `btn small${isChosen ? ' on' : ''}`, type: 'button', 'aria-pressed': String(isChosen),
        'aria-label': 'Use the whole answer as one item', text: isChosen ? '✓ One item' : 'Use as one item',
        onclick: () => { onItems(node); } });
    }
    if (itemPath != null) {
      const inside = pathInItem(itemPath, node.path, itemPath === '' && tree.type === 'object');
      if (inside != null && inside !== '') {
        const existing = fields.find(field => field.path === inside);
        return h('button', { class: `btn small${existing ? ' on' : ''}`, type: 'button',
          'aria-label': existing ? `${node.key} is the column ${existing.name}` : `Add ${node.key} as a column`,
          text: existing ? `✓ ${existing.name}` : 'Add as column', disabled: Boolean(existing),
          onclick: () => { onField(node, inside); } });
      }
    }
    return null;
  }

  function nodeRow(node, depth) {
    const hasChildren = (node.children ?? []).length > 0;
    const isOpen = open.has(node.path);
    const toggle = hasChildren
      ? h('button', { class: 'tree-toggle', type: 'button', 'aria-expanded': String(isOpen), 'data-path': node.path,
          'aria-label': `${isOpen ? 'Hide' : 'Show'} ${node.key}`, text: isOpen ? '▾' : '▸',
          onclick: () => { if (open.has(node.path)) open.delete(node.path); else open.add(node.path); wantFocus = node.path; draw(); } })
      : h('span', { class: 'tree-toggle blank', 'aria-hidden': 'true' });
    const summary = node.type === 'object' ? `{ ${node.count} ${node.count === 1 ? 'field' : 'fields'} }`
      : node.type === 'array' ? `[ ${node.count} ${node.count === 1 ? 'item' : 'items'} ]`
        : node.type === 'string' ? `“${node.preview}”` : node.preview ?? 'null';
    const row = h('div', { class: 'tree-row' },
      toggle,
      h('span', { class: 'tree-key mono', dir: 'auto', text: node.key }),
      h('span', { class: `tree-value ${node.type}`, dir: 'auto', text: summary }),
      actionFor(node));
    row.style.paddingLeft = `${depth * 18}px`;  // not a style attribute: the page's security policy forbids those
    const item = h('li', { role: 'treeitem', 'aria-expanded': hasChildren ? String(isOpen) : null, 'data-path': node.path }, row);
    if (hasChildren && isOpen) {
      const list = h('ul', { role: 'group' }, ...node.children.map(child => nodeRow(child, depth + 1)));
      if (node.type === 'array' && node.count > node.children.length) {
        const more = h('li', { class: 'tree-more', text: `… and ${node.count - node.children.length} more with the same shape` });
        more.style.paddingLeft = `${(depth + 1) * 18 + 24}px`;
        list.append(more);
      }
      item.append(list);
    }
    return item;
  }

  function draw() {
    container.replaceChildren(h('ul', { role: 'group' }, nodeRow(tree, 0)),
      tree.cut ? h('p', { class: 'hint', text: 'This answer is large, so only the first part of it is shown here. Paths you type yourself still work on all of it.' }) : '');
    if (wantFocus != null) {
      container.querySelector(`.tree-toggle[data-path="${CSS.escape(wantFocus)}"]`)?.focus();
      wantFocus = null;
    }
  }
  draw();
  return { node: container, refresh: draw, show: path => { openAncestors(path); draw(); } };
}

// The first fields of an item for "use as list of items": its plain values, at most eight.
function starterFields(node, itemPath, single = false, taken = new Set()) {
  const first = single ? node : (node.children ?? [])[0];
  const found = [];
  for (const child of first?.children ?? []) {
    if (child.type === 'object' || child.type === 'array') continue;
    const rel = pathInItem(itemPath, child.path, single);
    if (rel == null || rel === '') continue;
    const name = columnName(child.key, new Set([...taken, ...found.map(field => field.name)]));
    found.push({ name, path: rel });
    if (found.length >= 8) break;
  }
  return found;
}

/* ---------------------------------------------------------------- login helper */

const AUTH_TYPES = [
  ['none', 'No login'],
  ['bearer', 'Bearer token'],
  ['api_key_header', 'API key in a header'],
  ['api_key_query', 'API key in the address (?name=key)'],
  ['basic', 'User name and password (Basic)'],
  ['custom', 'Something else: add the headers below'],
];

// A password box that shows "********" for a value that was saved, empties when clicked, and puts the marker back if
// nothing was typed - the same behaviour as the saved values in the header table. `forget()` is for when the saved
// value no longer belongs to this box (its header was renamed): the box is emptied and asks for the value again.
function secretBox(label, initial, onChange) {
  let saved = initial === SAVED_VALUE;
  const box = h('input', { type: 'password', 'aria-label': label, autocomplete: 'off', value: initial, placeholder: 'value' });
  if (saved) box.title = 'A value is saved. It can’t be shown - type a new one to replace it.';
  box.addEventListener('focus', () => {
    if (saved && box.value === SAVED_VALUE) { box.value = ''; box.placeholder = 'saved - type to replace'; }
  });
  box.addEventListener('blur', () => {
    if (saved && box.value === '') { box.value = SAVED_VALUE; box.placeholder = 'value'; }
  });
  box.addEventListener('input', () => { saved = false; onChange(box.value); });
  box.forget = () => { saved = false; box.value = ''; box.placeholder = 'type the value again'; };
  return box;
}

function encodeBasic(user, password) {
  const bytes = new TextEncoder().encode(`${user}:${password}`);
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

// Fills in the header or the address parameter that a login needs, from plain boxes, so nobody has to remember how
// "Authorization: Bearer ..." is written. The value goes through the same encrypted store as any other header.
// `headers` and `params` are the key/value tables (they have get, set and remove).
function authHelper(draft, headers, params) {
  const box = h('div', { class: 'step-body auth-box' });
  const typed = { user: '', password: '' };

  // Where the current login type keeps its value: [table, name], or null when it keeps none.
  const target = () => {
    switch (draft.api_auth_type) {
      case 'bearer': case 'basic': return [headers, 'Authorization'];
      case 'api_key_header': return draft.api_auth_name ? [headers, draft.api_auth_name] : null;
      case 'api_key_query': return draft.api_auth_name ? [params, draft.api_auth_name] : null;
      default: return null;
    }
  };
  const read = () => { const found = target(); return found ? found[0].get(found[1]) : undefined; };
  const write = value => {
    const found = target();
    if (!found) return;
    if (value) found[0].set(found[1], value); else found[0].remove(found[1]);
  };

  function render() {
    typed.user = ''; typed.password = '';
    const type = draft.api_auth_type;
    const saved = read() === SAVED_VALUE;
    const select = h('select', { 'aria-label': 'How to log in', onchange: () => {
      const previous = target();
      draft.api_auth_type = select.value;
      if (select.value !== 'api_key_header' && select.value !== 'api_key_query') draft.api_auth_name = '';
      if (previous && select.value !== 'custom') previous[0].remove(previous[1]);  // "something else" keeps what is there
      render();
    } }, AUTH_TYPES.map(([value, text]) => h('option', { value, text })));
    select.value = type;
    const parts = [h('label', { class: 'labeled' }, h('span', { text: 'Login' }), select)];

    if (type === 'bearer') {
      parts.push(h('label', { class: 'labeled' }, h('span', { text: 'Token' }),
        secretBox('Bearer token', saved ? SAVED_VALUE : '', value => write(value ? `Bearer ${value}` : '')),
        h('small', { text: 'Sent as “Authorization: Bearer …”. Type only the token, without the word Bearer.' })));
    } else if (type === 'api_key_header' || type === 'api_key_query') {
      const keyBox = secretBox('API key', saved ? SAVED_VALUE : '', value => write(value));
      const nameBox = h('input', { class: 'mono', 'aria-label': 'Name of the key', value: draft.api_auth_name,
        placeholder: type === 'api_key_header' ? 'for example X-Api-Key' : 'for example api_key' });
      nameBox.addEventListener('input', () => {
        const previous = target();
        const carried = previous ? previous[0].get(previous[1]) : '';
        if (previous) previous[0].remove(previous[1]);
        draft.api_auth_name = nameBox.value.trim();
        if (carried === SAVED_VALUE) keyBox.forget();       // the saved value belonged to the old name
        else if (carried) write(carried);
      });
      parts.push(h('div', { class: 'api-grid' },
        h('label', { class: 'labeled' }, h('span', { text: type === 'api_key_header' ? 'Header name' : 'Parameter name' }), nameBox),
        h('label', { class: 'labeled' }, h('span', { text: 'Key' }), keyBox)));
    } else if (type === 'basic') {
      const user = h('input', { 'aria-label': 'User name', autocomplete: 'off', placeholder: saved ? 'saved - type to replace' : 'user name' });
      const sync = () => {
        if (typed.user && typed.password) write(`Basic ${encodeBasic(typed.user, typed.password)}`);
      };
      user.addEventListener('input', () => { typed.user = user.value; sync(); });
      parts.push(h('div', { class: 'api-grid' },
        h('label', { class: 'labeled' }, h('span', { text: 'User name' }), user),
        h('label', { class: 'labeled' }, h('span', { text: 'Password' }),
          secretBox('Password', saved ? SAVED_VALUE : '', value => { typed.password = value; sync(); }))));
      if (saved) parts.push(h('small', { class: 'hint', text: 'A login is saved. To replace it, type both the user name and the password.' }));
    } else if (type === 'custom') {
      parts.push(h('small', { class: 'hint', text: 'Add the headers or parameters your API wants in the tables below.' }));
    }
    box.replaceChildren(...parts);
  }
  render();
  return { node: box, render };
}
