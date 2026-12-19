'use strict';

const sessionLabels = { active: 'Saved', verification: 'Verify manually', expired: 'Sign in again', denied: 'Permission denied', locked: 'Key unavailable' };
let currentLogin = null;

async function sessionsPage(id) {
  const profiles = await api('/profiles');
  if (id !== pageId) return;
  let selected = null;
  const name = h('input', { maxlength: 60, required: true, autocomplete: 'off', placeholder: 'Research portal' });
  const address = h('input', { type: 'url', required: true, autocomplete: 'off', placeholder: 'https://example.org/login' });
  const permit = h('input', { type: 'checkbox', required: true });
  const title = h('h2', { text: 'New session' });
  const label = (text, control) => h('label', { class: 'labeled' }, text, control);
  const launch = h('button', { class: 'btn primary', text: 'Open sign-in window', type: 'submit' });
  const reset = h('button', { class: 'btn', text: 'Cancel edit', type: 'button', hidden: true,
    onclick: () => sessionsPage(id).catch(e => toast(e.message, 'error')) });
  const form = h('form', { class: 'sheet step-body', hidden: !!currentLogin }, title,
    h('div', { class: 'grid' }, label('Profile name', name), label('HTTPS sign-in page', address)),
    h('label', { class: 'check' }, permit, 'I have permission to sign in and collect data from this site.'),
    h('div', { class: 'actions' }, launch, reset));
  form.onsubmit = event => {
    event.preventDefault();
    busy(launch, 'Opening…', async () => {
      const result = await api('/profiles/login', { method: 'POST', body: {
        name: name.value, address: address.value, authorized: permit.checked, profile_id: selected } });
      currentLogin = result.ticket;
      form.hidden = true;
      pending.hidden = false;
      save.focus();
    });
  };
  function finish(keep) {
    const button = keep ? save : cancel;
    busy(button, keep ? 'Saving…' : 'Closing…', async () => {
      const ticket = currentLogin;
      save.disabled = cancel.disabled = true;
      try {
        await api('/profiles/login/' + ticket + (keep ? '/save' : ''), { method: keep ? 'POST' : 'DELETE' });
        toast(keep ? 'Session saved' : 'Sign-in cancelled');
      } catch (error) {
        toast(error.message, 'error');
      } finally {
        currentLogin = null;
        await sessionsPage(id);
      }
    });
  }
  const save = h('button', { class: 'btn primary', type: 'button', text: 'Save session', onclick: () => finish(true) });
  const cancel = h('button', { class: 'btn', type: 'button', text: 'Cancel sign-in', onclick: () => finish(false) });
  const pending = h('div', { class: 'sheet step-body', hidden: !currentLogin },
    h('h2', { text: 'Complete sign-in in the browser window' }),
    h('p', { text: 'Finish any manual verification there. Leave that window open, then save here within ten minutes.' }),
    h('div', { class: 'actions' }, save, cancel));
  function row(profile) {
    const edit = h('button', { class: 'btn small', type: 'button', text: 'Sign in again', disabled: !profile.origin,
      onclick: () => {
        if (currentLogin) { save.focus(); return; }
        selected = profile.id;
        name.value = profile.name;
        address.value = profile.origin;
        permit.checked = false;
        title.textContent = 'Renew ' + profile.name;
        reset.hidden = false;
        address.focus();
      } });
    const remove = h('button', { class: 'btn small danger', type: 'button', text: 'Delete',
      onclick: () => busy(remove, 'Deleting…', async () => {
        if (!confirm('Delete this saved session? Scrapers using it will require another session.')) return;
        await api('/profiles/' + profile.id, { method: 'DELETE' });
        await sessionsPage(id);
      }) });
    return h('tr', {}, h('td', { text: profile.name }), h('td', { text: profile.origin }),
      h('td', { text: sessionLabels[profile.status] }), h('td', {}, h('div', { class: 'actions' }, edit, remove)));
  }
  view.replaceChildren(h('h1', { text: 'Browser sessions' }),
    h('p', { class: 'hint', text: 'Only first-party cookies are saved, encrypted on this computer. Use one HTTPS site per profile. A saved session can expire at the website.' }),
    form, pending, profiles.length ? h('div', { class: 'table-wrap' }, h('table', {},
      h('thead', {}, h('tr', {}, ['Profile', 'Site', 'Status', 'Actions'].map(text => h('th', { scope: 'col', text })))),
      h('tbody', {}, profiles.map(row)))) : h('p', { text: 'No saved sessions.' }));
}
