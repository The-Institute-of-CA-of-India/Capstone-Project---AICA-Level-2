import { api } from '../api.js';
import { officeReady } from './setup.js';
import { h, header, card, empty, toast } from '../ui.js';
import { session } from '../app.js';

const LATER = {
  sop: ['SOP & Knowledge Base', 'A searchable procedure library with versions, owners and access scope.', 'Keep procedures in your current store until this is built.', '#/dashboard', 'Back to Dashboard'],
  documents: ['Documents', 'Secure file upload linked to clients and assignments.', 'Needs server file storage, encryption and backup arrangements. Do not store client files elsewhere in this app.', '#/dashboard', 'Back to Dashboard'],
};

export const laterView = (key) => () => {
  const [title, what, now, href, label] = LATER[key];
  return [header(title), card(null, empty('Not built yet – planned for a later stage', `${what} ${now}`, h('a', { class: 'button', href }, label)))];
};

export function passwordForm(done) {
  const error = h('div', { class: 'error', role: 'alert', hidden: true });
  const input = (label, name, auto) => h('label', { class: 'field' }, label, h('input', { type: 'password', name, autocomplete: auto, required: true }));
  const form = h('form', null, input('Current password', 'current', 'current-password'), input('New password (12+ characters with a letter, a number and a special character)', 'next', 'new-password'),
    input('Repeat new password', 'again', 'new-password'), error, h('p', null, h('button', { class: 'primary' }, 'Change password')));
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); error.hidden = true;
    const data = Object.fromEntries(new FormData(form));
    try {
      if (data.next !== data.again) throw new Error('The new passwords do not match.');
      await api.post('password', data);
      form.reset(); await done();
    } catch (err) { error.textContent = err.message; error.hidden = false; }
  });
  return form;
}

function computerCard(d) {
  const radio = (value, title) => h('label', { class: 'choice' }, h('input', { type: 'radio', name: 'network', value, checked: d.network === value }), h('span', null, title));
  const form = h('form', { onchange: async (e) => {
    try { const r = await api.post('system/network', { network: e.target.value }); toast(r.restart ? 'Saved. Close CAERPPRO and start it again to use this.' : 'Saved.'); }
    catch (err) { toast(err.message, true); }
  } }, radio('local', 'Only this computer'), radio('office', 'Other computers in the office too'));
  const close = h('button', { onclick: async () => {
    if (!confirm('Close CAERPPRO? Everyone using it will be disconnected, and automatic emails stop until it is started again.')) return;
    try {
      await api.post('system/stop');
      document.getElementById('root').replaceChildren(h('div', { class: 'login' }, h('div', { class: 'card' }, h('h1', null, 'CAERPPRO is closed'), h('p', null, 'You can close this tab. To use it again, double-click CAERPPRO.'))));
    } catch (err) { toast(err.message, true); }
  } }, 'Close CAERPPRO');
  const finish = d.canFinishTesting && h('div', { class: 'good-note' }, h('p', null, h('b', null, 'You are using test data.'), ' When you have finished testing, open your own office. It is empty and uses this same User ID and password.'),
    h('button', { class: 'primary', onclick: async () => {
      if (!confirm('Finish testing? The test data closes and will not be offered again. Your own office opens.')) return;
      try {
        const { network } = await api.post('system/finish-testing');
        if (network === 'office') return officeReady((page) => document.getElementById('root').replaceChildren(h('div', { class: 'login' }, page)), () => null);
        toast('Opening your own office…');
        for (let i = 0; i < 40; i++) { await new Promise((r) => setTimeout(r, 500)); const c = await api.get('config').catch(() => null); if (c && !c.demo) { location.hash = ''; return location.reload(); } }
        toast('Double-click CAERPPRO once more to open your office.', true);
      } catch (err) { toast(err.message, true); }
    } }, 'Finish testing and open my office'));
  return card('This computer', finish,
    h('p', null, 'Address here: ', h('b', null, d.address)),
    d.others.length > 0 && h('div', null, h('p', null, 'On other computers open:'), h('ul', null, d.others.map((a) => h('li', null, a))), h('p', { class: 'muted small' }, 'Certificate to install once on each of them: ', d.certificate)),
    !d.demo && h('div', null, h('p', null, h('b', null, 'Who can use it?')), form),
    h('p', { class: 'muted small' }, 'Program and data folder: ', d.folder),
    d.here ? close : h('p', { class: 'muted small' }, 'CAERPPRO can be closed only on the computer it runs on.'));
}

export async function settingsView() {
  const system = session.me.can.administer && await api.get('system');
  return [
    header('Settings'),
    h('div', { class: 'cols' },
      card('Your account', h('dl', null, [['Name', session.me.name], ['Email', session.me.email], ['Role', session.me.roleLabel]].map(([k, v]) => h('div', null, h('dt', null, k), h('dd', null, v))))),
      card('Change password', passwordForm(async () => toast('Password changed. Other sessions were signed out.')))),
    system && computerCard(system),
    card('Data and security', h('ul', null,
      h('li', null, session.demo ? 'This is test data with fictional records. Your own office is kept separately.' : 'This is the firm database on your own computer.'),
      h('li', null, 'A backup is made at every start and once a day in the backups folder. Keep a copy away from this computer.'),
      h('li', null, 'Do not open this to the internet without HTTPS and a review of your network.'))),
  ].filter(Boolean);
}
