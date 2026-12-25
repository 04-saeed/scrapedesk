'use strict';

function deliveryPanel(runId, q, total, picks, selection) {
  const kind = h('select', {}, h('option', { value: 'webhook', text: 'Webhook' }),
    h('option', { value: 'rest', text: 'REST endpoint' }), h('option', { value: 'sheets', text: 'Google Sheets' }));
  const destination = h('input', { type: 'password', autocomplete: 'off', maxlength: 2048 });
  const token = h('input', { type: 'password', autocomplete: 'off', maxlength: 4096 });
  const caption = h('span');
  const help = h('p', { class: 'hint' });
  const status = h('p', { role: 'status' });
  const test = h('button', { type: 'button', class: 'btn', text: 'Test destination' });
  const send = h('button', { type: 'button', class: 'btn primary', text: 'Review and send' });
  function reset() {
    destination.value = token.value = status.textContent = '';
    caption.textContent = kind.value === 'sheets' ? 'Spreadsheet ID' : 'HTTPS destination';
    help.textContent = kind.value === 'sheets'
      ? 'Requires an OAuth access token. Appends headers and plain values to the first tab starting at A1. Test reads metadata only.'
      : 'Test sends HEAD. Delivery sends POST with ' + (kind.value === 'rest' ? 'a JSON array.' : 'an export event and rows.');
  }
  kind.onchange = reset;
  destination.oninput = () => { token.value = status.textContent = ''; };
  reset();
  function submit(button, action) {
    const columns = picks.filter(c => c.checked).map(c => c.value);
    const target = destination.value.trim();
    const sheets = kind.value === 'sheets';
    const sending = action === 'send';
    const view = selection();
    const count = view.selected.length || total;
    status.textContent = '';
    if (!target || (sheets && !token.value)) {
      status.textContent = 'Enter the destination and any required token.';
      return;
    }
    if (sending && (!columns.length || count > 1000)) {
      status.textContent = 'Select columns and filter to 1–1,000 matching rows.';
      return;
    }
    let recipient;
    try {
      recipient = sheets ? 'Google Sheets · ' + target : new URL(target).origin;
    } catch { status.textContent = 'Enter a valid HTTPS destination.'; return; }
    const summary = sending ? 'Send ' + count + ' rows with columns ' + columns.join(', ') : 'Send a connection test without rows';
    if (!confirm(summary + ' to ' + recipient + '? Any supplied token will be sent. Confirm you have permission.')) return;
    const body = { kind: kind.value, destination: target, token: token.value, action, confirmed: true,
      columns, q, view, expected_rows: count };
    token.value = '';
    const other = sending ? test : send;
    other.disabled = kind.disabled = destination.disabled = true;
    busy(button, 'Contacting…', async () => {
      try {
        const result = await api('/runs/' + runId + '/deliver', { method: 'POST', body });
        status.textContent = 'HTTP ' + result.status + (sending ? ' · Submitted ' + result.submitted + ' rows.' : ' · Connection accepted.');
        if (sending) destination.value = '';
      } finally {
        other.disabled = kind.disabled = destination.disabled = false;
      }
    });
  }
  test.onclick = () => submit(test, 'test');
  send.onclick = () => submit(send, 'send');
  return h('details', {}, h('summary', { text: 'Send to an external service' }),
    h('div', { class: 'step-body' }, h('label', { class: 'labeled' }, 'Service', kind), help,
      h('label', { class: 'labeled' }, caption, destination),
      h('label', { class: 'labeled' }, 'Bearer token', token),
      h('p', { class: 'hint', text: 'One request per confirmation. Re-enter tokens each time. Maximum 1,000 rows and 1 MB. Check recipient rights before sending.' }),
      h('div', { class: 'actions' }, test, send), status));
}
