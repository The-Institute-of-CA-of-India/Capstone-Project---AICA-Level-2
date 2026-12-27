import { api, query } from '../api.js';
import { h, header, card, table, badge, select, field, readForm, stat, toast, fmtDate } from '../ui.js';
import { session, render } from '../app.js';
import { recordDialog, refOptions } from './forms.js';

const SHOWN = 300;
const CLOSED = ['Acknowledged', 'Returned', 'Closed'];
const usable = (ref) => refOptions(ref).filter((x) => x.active);

/** The entry form at the top of the page. Sender or receiver starts as the signed-in person, whichever fits. */
function entryForm(def) {
  const me = session.me;
  const start = { direction: 'Inward', date: session.lookups.today, incharge_id: me.id, received_by: me.name, mode: 'By hand', status: 'Received' };
  const controls = def.fields.filter((f) => f.n !== 'active')
    .map((f) => field({ ...f, opts: f.t === 'ref' ? usable(f.ref) : f.opts, help: undefined }, start[f.n]));
  const error = h('div', { class: 'error', role: 'alert', hidden: true });
  const button = h('button', { class: 'primary' }, 'Add entry');
  const form = h('form', { novalidate: true }, h('div', { class: 'fields entry' }, controls), error, button);
  const { direction, sent_by: sent, received_by: received, status } = form.elements;
  direction.addEventListener('change', () => {
    const out = direction.value === 'Outward';
    if (out && received.value === me.name && !sent.value) { sent.value = me.name; received.value = ''; }
    if (!out && sent.value === me.name && !received.value) { received.value = me.name; sent.value = ''; }
    status.value = out ? 'Dispatched' : 'Received';
  });
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    button.disabled = true; error.hidden = true;
    form.querySelectorAll('.err').forEach((x) => (x.textContent = ''));
    try {
      await api.post('m/register', readForm(form));
      toast('Entry added to the register.');
      await render();
    } catch (err) {
      error.textContent = err.message; error.hidden = false;
      for (const [name, message] of Object.entries(err.fields ?? {})) {
        const slot = form.querySelector(`[data-field="${name}"] .err`);
        if (slot) slot.textContent = message;
      }
    } finally { button.disabled = false; }
  });
  return card('New entry', form);
}

function importDialog() {
  const file = h('input', { type: 'file', accept: '.xlsx,.csv', 'aria-label': 'Excel or CSV file' });
  const result = h('div', { role: 'status' });
  const save = h('button', { type: 'button', class: 'primary', disabled: true }, 'Import');
  const close = () => { box.close(); box.remove(); };
  const show = (r) => [
    h('p', null, h('b', null, `${r.ok} ready to import`), ` · ${r.duplicates} already in the register · ${r.errors} with problems`),
    r.rows.length > 0 && h('div', { class: 'import-rows' }, table([
      { label: 'Excel row', cell: (x) => x.number }, { label: 'Client', cell: (x) => x.client || '—' }, { label: 'Description', cell: (x) => x.description || '—' },
      { label: 'Why it is skipped', cell: (x) => h('span', { class: x.state === 'error' ? 'overdue' : 'muted' }, x.note) },
    ], r.rows)),
    r.rows.length < r.errors + r.duplicates && h('p', { class: 'muted small' }, `First ${r.rows.length} shown.`),
  ].filter(Boolean);
  file.addEventListener('change', async () => {
    save.disabled = true; save.textContent = 'Import';
    if (!file.files[0]) return result.replaceChildren();
    result.replaceChildren(h('p', { class: 'muted' }, 'Checking the file…'));
    try {
      const r = await api.upload('import/register', file.files[0]);
      result.replaceChildren(...show(r));
      save.disabled = !r.ok;
      if (r.ok) save.textContent = `Import ${r.ok} ${r.ok === 1 ? 'entry' : 'entries'}`;
    } catch (err) { result.replaceChildren(h('div', { class: 'error' }, err.message)); }
  });
  save.addEventListener('click', async () => {
    save.disabled = true;
    try {
      const r = await api.upload('import/register?save=1', file.files[0]);
      close(); toast(`${r.saved} ${r.saved === 1 ? 'entry' : 'entries'} imported.`); render();
    } catch (err) { result.replaceChildren(h('div', { class: 'error' }, err.message)); }
  });
  const box = h('dialog', { 'aria-label': 'Import entries', onclose: () => box.remove() }, h('div', { class: 'dialog-body' },
    h('h2', null, 'Import entries'),
    h('p', { class: 'muted' }, 'Use the template: it has dropdowns for your clients, service categories and staff. Nothing is saved until you press Import.'),
    h('p', null, h('a', { class: 'button', href: '/api/export/register-template' }, 'Download template')),
    h('p', null, file), result,
    h('div', { class: 'actions' }, save, h('button', { type: 'button', onclick: close }, 'Cancel'))));
  document.body.append(box);
  box.showModal();
}

export async function registerView({ params }) {
  const [rows, defs] = await Promise.all([api.get('register', params), api.get('masters')]);
  const def = defs.register, today = session.lookups.today;
  const go = (name, value) => { location.hash = '#/register' + query({ ...params, [name]: value }); };
  const control = (label, name, el) => { el.addEventListener('change', () => go(name, el.value)); return h('label', null, label, el); };
  const pick = (label, name, options, blank = 'All') => control(label, name, select(name, options, params[name], blank));
  const date = (label, name) => control(label, name, h('input', { type: 'date', value: params[name] ?? '' }));
  const late = (r) => r.active && r.due_date && r.due_date < today && !CLOSED.includes(r.status);
  const people = [...new Set([...usable('users').map((x) => x.name), ...rows.flatMap((r) => [r.sent_by, r.received_by])])].slice(0, 500);

  return [
    header('Inward / Outward Register', 'Documents and correspondence received and sent by the office.',
      def.canWrite && h('button', { onclick: importDialog }, 'Import'),
      h('a', { class: 'button', href: api.exportUrl('register', params) }, 'Export to Excel'),
      h('a', { class: 'button', href: api.exportUrl('register', { ...params, format: 'csv' }) }, 'Export to CSV')),
    h('datalist', { id: 'people' }, people.map((name) => h('option', { value: name }))),
    def.canWrite && entryForm(def),
    h('div', { class: 'cards' },
      stat('Entries shown', rows.length), stat('Overdue', rows.filter(late).length, null, true),
      stat('Inward', rows.filter((r) => r.direction === 'Inward').length), stat('Outward', rows.filter((r) => r.direction === 'Outward').length)),
    card('Register',
      h('div', { class: 'filters' },
        control('Search', 'q', h('input', { type: 'search', value: params.q ?? '', placeholder: 'Number, client, document, person' })),
        pick('Type', 'direction', ['Inward', 'Outward']), date('From', 'from'), date('To', 'to'),
        pick('Client', 'client', refOptions('allClients')), pick('Service category', 'group', refOptions('groups')),
        pick('Staff in-charge', 'staff', refOptions('users')), pick('Status', 'status', session.lookups.registerStatuses),
        pick('Cancelled entries', 'cancelled', [{ v: '1', l: 'Shown' }], 'Hidden'),
        Object.keys(params).length > 0 && h('a', { class: 'button', href: '#/register' }, 'Clear filters')),
      table([
        { label: 'No.', class: 'nowrap', cell: (r) => h('div', null, h('b', null, r.reg_no), h('div', { class: 'muted small' }, fmtDate(r.date))) },
        { label: 'Type', cell: (r) => badge(r.active ? r.direction : 'Cancelled') },
        { label: 'Client', cell: (r) => h('div', null, r.client, h('div', { class: 'muted small' }, r.category)) },
        { label: 'Document', cell: (r) => h('div', null, r.description, h('div', { class: 'muted small' }, [r.mode, r.ref_no, r.remarks].filter(Boolean).join(' · '))) },
        { label: 'Sent by', cell: (r) => r.sent_by }, { label: 'Received by', cell: (r) => r.received_by },
        { label: 'Staff in-charge', cell: (r) => r.incharge },
        { label: 'Due', class: 'nowrap', cell: (r) => h('span', { class: late(r) ? 'overdue' : '' }, fmtDate(r.due_date)) },
        { label: 'Status', cell: (r) => badge(r.status) },
        { label: 'Action', cell: (r) => r.canEdit && h('button', { onclick: () => recordDialog('register', def, r), 'aria-label': `Edit ${r.reg_no}` }, 'Edit') },
      ], rows.slice(0, SHOWN), { emptyTitle: 'No entries found', emptyHint: Object.keys(params).length ? 'Change or clear the filters.' : 'Add the first entry above, or import a file.' }),
      rows.length > SHOWN && h('p', { class: 'muted' }, `Latest ${SHOWN} of ${rows.length} shown. Exports include all of them.`)),
  ].filter(Boolean);
}
