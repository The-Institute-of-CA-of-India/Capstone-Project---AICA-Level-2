import { api } from '../api.js';
import { h, header, card, table, badge, fmtDate } from '../ui.js';
import { session } from '../app.js';
import { recordDialog, refOptions } from './forms.js';

const FIXED = { statuses: 'Statuses & priorities', roles: 'Roles & permissions' };
const MATRIX = [
  ['Sees', 'Everything', 'Branches they are in-charge of, and own work', 'Branches they are in-charge of, and own work', 'Assigned clients and own work', 'Own work only', 'Own branches'],
  ['Create and reassign work', 'Yes', 'Yes', 'Yes', 'Yes', 'No', 'No'],
  ['Review work', 'Yes', 'As in-charge or reviewer', 'As in-charge or reviewer', 'If reviewer', 'No', 'No'],
  ['Add and edit clients', 'Yes', 'As in-charge', 'As in-charge', 'No', 'No', 'No'],
  ['Services, templates, lists', 'Yes', 'Yes', 'No', 'No', 'No', 'No'],
  ['Inward / Outward register', 'All', 'All', 'All', 'All', 'All entries; edits own', 'View all'],
  ['Automatic emails', 'Yes', 'No', 'No', 'No', 'No', 'No'],
  ['Billing, expenses and Tally export', 'Yes', 'In-charge branches', 'No', 'No', 'No', 'No'],
  ['Staff salaries', 'Yes', 'No', 'No', 'No', 'No', 'No'],
  ['Leads', 'All', 'In-charge branches and own', 'In-charge branches and own', 'Own', 'Own', 'View own branches'],
  ['Employees, branches, custom fields', 'Yes', 'View only', 'No', 'No', 'No', 'No'],
];

export async function mastersView({ params }) {
  const defs = await api.get('masters');
  const keys = Object.keys(defs).filter((k) => !defs[k].hidden);
  const key = params.type in FIXED || keys.includes(params.type) ? params.type : keys.includes('branches') ? 'branches' : keys[0];
  const tabs = h('nav', { class: 'tabs', 'aria-label': 'Master lists' },
    [...keys.map((k) => [k, defs[k].label]), ...Object.entries(FIXED)].map(([k, label]) => h('a', { href: '#/masters?type=' + k, 'aria-current': k === key ? 'page' : null }, label)));

  if (key === 'statuses') return [header('Masters'), tabs, card('Fixed by the workflow', h('p', { class: 'muted' }, 'These drive approval rules and reports, so they are not editable.'),
    h('p', null, session.lookups.statuses.map((s) => [badge(s), ' '])), h('h3', null, 'Priorities'), h('p', null, session.lookups.priorities.map((s) => [badge(s), ' '])))];
  if (key === 'roles') {
    const roles = Object.values(session.lookups.roles);
    return [header('Masters'), tabs, card('What each role can do', h('p', { class: 'muted' }, 'Enforced by the server on every request. Assign roles and branch access under Employees.'),
      table([{ label: 'Permission', cell: (r) => h('b', null, r[0]) }, ...roles.map((label, i) => ({ label, cell: (r) => r[i + 1] }))], MATRIX))];
  }

  const def = defs[key];
  const rows = await api.get('m/' + key);
  const show = (f, row) => {
    const v = row[f.n];
    if (f.t === 'ref') return refOptions(f.ref).find((x) => x.id === v)?.name ?? '—';
    if (f.t === 'checkbox') return f.n === 'active' ? badge(v ? 'Active' : 'Inactive') : v ? 'Yes' : 'No';
    if (f.t === 'date') return fmtDate(v);
    if (f.t === 'select') return f.opts.find((o) => (o.v ?? o) === v)?.l ?? v;
    return Array.isArray(v) ? v.join(', ') : v ?? '—';
  };
  const columns = def.fields.filter((f) => f.list).map((f) => ({ label: f.l, cell: (r) => show(f, r) }));
  if (def.canWrite) columns.push({ label: 'Action', cell: (r) => h('button', { onclick: () => recordDialog(key, def, r), 'aria-label': `Edit ${r.name}` }, 'Edit') });
  return [
    header('Masters', def.canWrite ? 'Records are deactivated, not deleted, so history stays intact.' : 'View only for your role.',
      def.canWrite && !(def.single && rows.length) && h('button', { class: 'primary', onclick: () => recordDialog(key, def) }, `New ${def.singular.toLowerCase()}`)),
    tabs, card(def.label, table(columns, rows, { emptyTitle: `No ${def.label.toLowerCase()} yet`, emptyHint: def.canWrite ? 'Add the first one with the button above.' : 'Ask an administrator to add them.' })),
  ];
}
