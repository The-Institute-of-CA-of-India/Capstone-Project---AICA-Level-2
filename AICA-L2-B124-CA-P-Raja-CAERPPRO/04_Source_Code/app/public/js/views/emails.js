import { api } from '../api.js';
import { h, header, card, table, badge, field, readForm, toast, fmtDate, fmtTime, empty } from '../ui.js';
import { render } from '../app.js';

const KINDS = { birthday: 'Staff birthday', staff: 'Staff welcome', client: 'Client welcome', invoice: 'Invoice', receipt: 'Receipt', credit: 'Credit note', reminder: 'Payment reminder' };
const LOG = { ...KINDS, quote: 'Quotation' }, GREETINGS = ['birthday', 'staff', 'client'];
const hours = Array.from({ length: 24 }, (_, i) => ({ v: i, l: `${i % 12 || 12}:00 ${i < 12 ? 'am' : 'pm'}` }));

function settingsForm(d) {
  const error = h('div', { class: 'error', role: 'alert', hidden: true });
  const form = h('form', { novalidate: true },
    h('div', { class: 'fields' },
      field({ n: 'user', l: 'Send from (Gmail address)', t: 'email', req: true }, d.user),
      field({ n: 'password', l: 'Gmail App Password', t: 'password', help: d.hasPassword ? 'Saved. Leave blank to keep it.' : '16 letters from Google, not your normal Gmail password.' }),
      field({ n: 'hour', l: 'Send birthday emails from', t: 'select', opts: hours, help: 'If this computer starts later in the day, they go out then.' }, d.hour),
      h('div', { class: 'field' }, h('span', null, 'Send automatically'), h('div', { class: 'checks' },
        Object.entries(KINDS).map(([k, label]) => h('label', null, h('input', { type: 'checkbox', name: 'on_' + k, checked: d.on[k] }), label))))),
    error, h('button', { class: 'primary' }, 'Save'));
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); error.hidden = true;
    try { await api.put('emails', readForm(form)); toast('Email settings saved.'); render(); }
    catch (err) { error.textContent = err.message; error.hidden = false; }
  });
  return form;
}

export async function emailsView() {
  const d = await api.get('emails');
  const ready = d.user && d.hasPassword;
  const frame = h('iframe', { title: 'Email preview', class: 'mail-preview', src: '/api/emails/preview/birthday' });
  const tabs = h('div', { class: 'actions preview-tabs' }, Object.entries(KINDS).filter(([k]) => GREETINGS.includes(k)).map(([k, label]) => h('button', { type: 'button', onclick: () => { frame.src = '/api/emails/preview/' + k; } }, label)));
  const act = (path, done) => async (e) => {
    const button = e.currentTarget;
    button.disabled = true;
    try { await api.post(path); toast(done); render(); } catch (err) { toast(err.message, true); button.disabled = false; }
  };
  return [
    header('Automatic Emails', `Greetings, invoices, receipts, credit notes and payment reminders, signed “Team ${d.firm}”.`,
      h('button', { onclick: act('emails/test', `Three sample emails were sent to ${d.user}.`), disabled: !ready || d.demo }, 'Send samples to myself')),
    d.demo ? h('p', { class: 'notice' }, 'Emails are switched off in the demo copy.')
      : !ready && h('p', { class: 'notice' }, 'No emails are going out yet. Save the Gmail App Password below to start.'),
    card('Settings', settingsForm(d),
      h('details', null, h('summary', null, 'How to get a Gmail App Password'), h('ol', null,
        h('li', null, 'Sign in to the sending Gmail account and turn on 2-Step Verification under Google Account > Security.'),
        h('li', null, 'Open myaccount.google.com/apppasswords, type a name such as CAERPPRO and press Create.'),
        h('li', null, 'Paste the 16 letters above and press Save. They are kept only on the server computer, in a file other Windows users cannot open.')))),
    h('div', { class: 'cols' },
      card('Upcoming birthdays', table([{ label: 'Name', cell: (x) => x.name }, { label: 'Next birthday', cell: (x) => fmtDate(x.date) }], d.upcoming,
        { emptyTitle: 'No dates of birth yet', emptyHint: 'Add them under Masters > Employees.' }),
        d.missing.length > 0 && h('p', { class: 'muted small' }, `Date of birth missing: ${d.missing.join(', ')}.`)),
      card('Preview', tabs, frame)),
    card('Recent emails', d.log.length ? table([
      { label: 'Added', class: 'nowrap', cell: (m) => fmtDate(m.created_on) }, { label: 'Message', cell: (m) => LOG[m.kind] },
      { label: 'To', cell: (m) => h('div', null, m.name, h('div', { class: 'muted small' }, m.email)) },
      { label: 'Status', cell: (m) => h('div', null, badge(m.status), h('div', { class: 'muted small' }, m.status === 'Sent' ? fmtTime(m.sent_at) : m.error ?? '')) },
      { label: 'Action', cell: (m) => ['Failed', 'Not sent'].includes(m.status) && h('button', { onclick: act(`emails/${m.id}/retry`, 'Queued to send again.') }, 'Try again') },
    ], d.log) : empty('No emails yet', 'Each message is listed here with its result.')),
  ].filter(Boolean);
}
