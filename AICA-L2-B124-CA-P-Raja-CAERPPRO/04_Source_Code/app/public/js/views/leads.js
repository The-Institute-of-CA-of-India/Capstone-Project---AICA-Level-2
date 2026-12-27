import { api, query } from '../api.js';
import { h, header, card, table, badge, select, stat, fmtDate } from '../ui.js';
import { session } from '../app.js';
import { recordDialog, refOptions } from './forms.js';

const nameOf = (ref, id) => refOptions(ref).find((x) => x.id === id)?.name ?? '—';
const money = (n) => (n == null ? '—' : '₹' + Number(n).toLocaleString('en-IN'));

export async function leadsView({ params }) {
  const [rows, defs] = await Promise.all([api.get('m/leads'), api.get('masters')]);
  const def = defs.leads, today = session.lookups.today;
  const go = (name, value) => { location.hash = '#/leads' + query({ ...params, [name]: value }); };
  const pick = (label, name, options) => {
    const el = select(name, options, params[name], 'All');
    el.addEventListener('change', () => go(name, el.value));
    return h('label', null, label, el);
  };
  const open = (l) => !['Won', 'Lost'].includes(l.stage);
  const due = (l) => open(l) && l.next_follow_up && l.next_follow_up <= today;
  const shown = rows.filter((l) => (!params.branch || l.branch_id == params.branch) && (!params.generator || l.generator_id == params.generator)
    && (!params.stage || l.stage === params.stage) && (!params.due || due(l)));
  return [
    header('Leads', `${shown.length} lead${shown.length === 1 ? '' : 's'} within your access.`,
      def.canWrite && h('button', { class: 'primary', onclick: () => recordDialog('leads', def) }, 'New lead'),
      h('a', { class: 'button', href: '#/reports?tab=leads' }, 'Lead report')),
    h('div', { class: 'cards' },
      stat('Open leads', rows.filter(open).length, '#/leads'),
      stat('Follow-up due', rows.filter(due).length, '#/leads?due=1', true),
      stat('Won', rows.filter((l) => l.stage === 'Won').length, '#/leads?stage=Won'),
      stat('Open expected fee', money(rows.filter(open).reduce((n, l) => n + (l.expected_fee ?? 0), 0)))),
    h('div', { class: 'filters' }, pick('Branch', 'branch', session.lookups.branches), pick('Lead generator', 'generator', session.lookups.generators), pick('Stage', 'stage', session.lookups.leadStages),
      Object.keys(params).length > 0 && h('a', { class: 'button', href: '#/leads' }, 'Clear filters')),
    card(null, table([
      { label: 'Date', class: 'nowrap', cell: (l) => fmtDate(l.lead_date) },
      { label: 'Prospect', cell: (l) => h('div', null, h('b', null, l.name), h('div', { class: 'muted small' }, [l.contact_name, l.phone].filter(Boolean).join(' · '))) },
      { label: 'Branch', cell: (l) => nameOf('branches', l.branch_id) },
      { label: 'Generator', cell: (l) => nameOf('generators', l.generator_id) },
      { label: 'Stage', cell: (l) => badge(l.stage) },
      { label: 'Expected fee', class: 'right nowrap', cell: (l) => money(l.expected_fee) },
      { label: 'Follow-up', class: 'nowrap', cell: (l) => h('span', { class: due(l) ? 'overdue' : '' }, open(l) ? fmtDate(l.next_follow_up) : '—') },
      { label: 'With', cell: (l) => nameOf('users', l.assigned_id) },
      { label: 'Action', cell: (l) => def.canWrite && h('button', { onclick: () => recordDialog('leads', def, l), 'aria-label': `Edit ${l.name}` }, 'Edit') },
    ], shown, { emptyTitle: 'No leads found', emptyHint: 'Add one with “New lead”, or clear the filters.' })),
  ];
}
