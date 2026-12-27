import { api, query } from '../api.js';
import { h, header, card, table, badge, select, empty, fmtDate, stat } from '../ui.js';
import { session } from '../app.js';
import { recordDialog, refOptions } from './forms.js';
import { taskTable } from './tasks.js';

const nameOf = (ref, id) => refOptions(ref).find((x) => x.id === id)?.name ?? '—';

export async function clientsView({ params }) {
  const [rows, defs] = await Promise.all([api.get('m/clients'), api.get('masters')]);
  const def = defs.clients;
  const body = h('div');
  const search = h('input', { type: 'search', value: params.q ?? '', placeholder: 'Name, PAN or GSTIN' });
  const branch = select('branch', session.lookups.branches, params.branch, 'All');
  const status = select('status', ['Prospect', 'Active', 'On Hold', 'Inactive'], params.status, 'All');
  const draw = () => {
    const q = search.value.trim().toLowerCase();
    const shown = rows.filter((c) => (!q || [c.legal_name, c.trade_name, c.pan, ...c.gstins].join(' ').toLowerCase().includes(q))
      && (!branch.value || c.branch_id == branch.value) && (!status.value || c.status === status.value));
    body.replaceChildren(table([
      { label: 'Client', cell: (c) => h('div', null, h('a', { href: '#/client/' + c.id }, c.legal_name), h('div', { class: 'muted small' }, c.trade_name ?? '')) },
      { label: 'Type', cell: (c) => c.entity_type },
      { label: 'PAN', class: 'nowrap', cell: (c) => c.pan },
      { label: 'Branch', cell: (c) => nameOf('branches', c.branch_id) },
      { label: 'Manager', cell: (c) => nameOf('reviewers', c.manager_id) },
      { label: 'Risk', cell: (c) => badge(c.risk) },
      { label: 'Status', cell: (c) => badge(c.status) },
    ], shown, { emptyTitle: 'No clients found', emptyHint: rows.length ? 'Change the search or filters.' : 'Clients assigned to you appear here.' }));
  };
  [search, branch, status].forEach((el) => el.addEventListener('input', draw));
  draw();
  return [
    header('Clients', `${rows.length} client${rows.length === 1 ? '' : 's'} within your access.`, def.canWrite && h('button', { class: 'primary', onclick: () => recordDialog('clients', def) }, 'New client')),
    h('div', { class: 'filters' }, h('label', null, 'Search', search), h('label', null, 'Branch', branch), h('label', null, 'Status', status)),
    card(null, body),
  ];
}

export async function clientView({ id }) {
  const [rows, defs, tasks] = await Promise.all([api.get('m/clients'), api.get('masters'), api.get('tasks', { client: id })]);
  const client = rows.find((c) => c.id === id);
  if (!client) return [header('Client not available'), card(null, empty('You do not have access to this client', 'Ask your manager if you need it.'))];
  const def = defs.clients;
  const show = (f) => {
    const v = client[f.n];
    if (f.t === 'ref') return nameOf(f.ref, v);
    if (f.t === 'multiref') return v.map((x) => nameOf(f.ref, x)).join(', ') || '—';
    if (f.t === 'lines') return v.length ? v.map((x) => h('div', null, x)) : '—';
    if (f.t === 'date') return fmtDate(v);
    if (f.t === 'checkbox') return v ? 'Yes' : 'No';
    return v === null || v === '' ? '—' : v;
  };
  const open = tasks.filter((t) => !['Completed', 'Cancelled'].includes(t.status));
  const hours = tasks.reduce((n, t) => n + t.actual_hours, 0);
  return [
    header(client.legal_name, client.trade_name, def.canWrite && h('button', { class: 'primary', onclick: () => recordDialog('clients', def, client) }, 'Edit client')),
    h('div', { class: 'cards' },
      stat('Open assignments', open.length, '#/assignments' + query({ client: id, view: 'open' })),
      stat('Overdue', open.filter((t) => t.due_date < session.lookups.today).length, '#/assignments' + query({ client: id, view: 'overdue' }), true),
      stat('All assignments', tasks.length, '#/assignments' + query({ client: id })),
      stat('Hours logged', Math.round(hours * 100) / 100)),
    card('Client profile', h('dl', null, def.fields.filter((f) => f.n !== 'override_reason' || client.override_reason).map((f) => h('div', null, h('dt', null, f.l), h('dd', null, show(f)))))),
    card('Assignment history', session.me.role === 'staff' && h('p', { class: 'muted' }, 'Only assignments you work on or review are listed.'), taskTable(tasks)),
  ];
}
