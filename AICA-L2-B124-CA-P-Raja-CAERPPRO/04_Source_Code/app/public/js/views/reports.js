import { api, query } from '../api.js';
import { h, header, card, table, select, stat, bars, filterPanel, fmtDate } from '../ui.js';
import { session } from '../app.js';
import { taskTable } from './tasks.js';

const tabs = (current) => h('nav', { class: 'tabs', 'aria-label': 'Reports' }, [['', 'Employee performance'], ['leads', 'Lead generation']]
  .map(([v, label]) => h('a', { href: '#/reports' + query({ tab: v }), 'aria-current': v === current ? 'page' : null }, label)));
const money = (n) => '₹' + Number(n).toLocaleString('en-IN');

async function leadReport(params) {
  const r = await api.get('reports/leads', params);
  const l = session.lookups, s = r.summary;
  const go = (name, value) => { location.hash = '#/reports' + query({ ...params, [name]: value }); };
  const pick = (label, name, options) => {
    const el = select(name, options, params[name], 'All');
    el.addEventListener('change', () => go(name, el.value));
    return h('label', null, label, el);
  };
  const date = (label, name) => h('label', null, label, h('input', { type: 'date', value: r[name], onchange: (e) => go(name, e.target.value) }));
  const breakdown = (title, rows) => card(title, table([
    { label: 'Name', cell: (x) => h('b', null, x.name) }, { label: 'Leads', class: 'right', cell: (x) => x.total }, { label: 'Won', class: 'right', cell: (x) => x.won },
    { label: 'Lost', class: 'right', cell: (x) => x.lost }, { label: 'Open', class: 'right', cell: (x) => x.open }, { label: 'Conversion', class: 'right', cell: (x) => x.conversion },
    { label: 'Won fee', class: 'right', cell: (x) => money(x.wonFee) },
  ], rows));
  return [
    header('Reports', 'Lead generation, by lead date.', h('a', { class: 'button', href: api.exportUrl('leads', params) }, 'Export CSV'), h('button', { onclick: () => print() }, 'Print')),
    tabs('leads'),
    h('div', { class: 'filters' }, date('From', 'from'), date('To', 'to'), pick('Branch', 'branch', l.branches), pick('Lead generator', 'generator', l.generators), pick('Stage', 'stage', l.leadStages), pick('Service', 'group', l.groups)),
    h('div', { class: 'cards' }, stat('Leads', s.total), stat('Open', s.open), stat('Won', s.won), stat('Lost', s.lost), stat('Conversion', s.conversion), stat('Expected fee won', money(s.wonFee)), stat('Expected fee open', money(s.openFee))),
    h('p', { class: 'muted' }, 'Conversion is won divided by won plus lost. A percentage is shown only from 5 closed leads. Fees are estimates entered on the lead.'),
    breakdown('By lead generator', r.byGenerator),
    h('div', { class: 'cols' }, card('By stage', bars(r.byStage.map((x) => ({ name: x.name, count: x.total })))), card('By service', bars(r.byService.map((x) => ({ name: x.name, count: x.total }))))),
    breakdown('By branch', r.byBranch),
  ];
}

const PLANNED = ['Client profile', 'Service / category', 'Branch performance', 'Reviewer', 'Deadline and pipeline', 'Capacity', 'Activity / audit'];

export async function reportsView({ params }) {
  if (params.tab === 'leads') return leadReport(params);
  const r = await api.get('reports/employee', params);
  const l = session.lookups, s = r.summary;
  const go = (name, value) => { location.hash = '#/reports' + query({ ...params, [name]: value }); };
  const pick = (label, name, options, value, blank = 'All') => {
    const el = select(name, options, value ?? params[name], blank);
    el.addEventListener('change', () => go(name, el.value));
    return h('label', null, label, el);
  };
  const date = (label, name) => h('label', null, label, h('input', { type: 'date', value: r[name], onchange: (e) => go(name, e.target.value) }));
  const rate = r.onTime.rate === null ? `${r.onTime.met} of ${r.onTime.eligible}` : `${r.onTime.rate}%`;
  const group = (title, rows) => card(title, bars(rows));
  return [
    header('Reports', 'Operational indicators only. They are not a staff appraisal or ranking.',
      h('a', { class: 'button', href: api.exportUrl('employee', params) }, 'Export CSV'), h('button', { onclick: () => print() }, 'Print')),
    tabs(''),
    filterPanel([pick('Employee', 'employee', r.people, r.employee.id, null), date('From', 'from'), date('To', 'to')], [
      pick('Financial year', 'fy', l.fys), pick('Period', 'period', l.periods.filter((p) => !params.fy || p.fy_id == params.fy)),
      pick('Branch', 'branch', l.branches), pick('Client', 'client', l.clients), pick('Reviewer', 'reviewer', l.reviewers),
      pick('Category', 'group', l.groups), pick('Service', 'service', l.services), pick('Status', 'status', l.statuses), pick('Priority', 'priority', l.priorities), pick('Tag', 'tag', l.tags),
    ], params, ['fy', 'period', 'branch', 'client', 'reviewer', 'group', 'service', 'status', 'priority', 'tag']),
    h('p', { class: 'muted' }, `${r.employee.name} · ${r.employee.branch} · ${fmtDate(r.from)} to ${fmtDate(r.to)} · counts only work you are permitted to see.`),
    h('div', { class: 'cards' },
      stat('Clients served', s.clients), stat('Assignments in period', s.assignments), stat('Completed in period', s.completed),
      stat('On-time rate', rate), stat('Overdue now', s.overdue, null, true), stat('Open now', s.open), stat('Awaiting review', s.awaiting_review),
      stat('Returns for rework', s.rework), stat('Hours logged', s.hours), stat('Average days to complete', s.avg_days ?? '—')),
    card('How these are calculated', h('ul', null,
      h('li', null, `On-time rate: completed work finished on or before its due date (${r.onTime.met}) divided by completed work with a due date (${r.onTime.eligible}). A percentage is shown only from ${r.onTime.minSample} items.`),
      h('li', null, 'Assignments in period: completed in the period, or with hours logged in it, or still open today.'),
      h('li', null, 'Hours logged: the employee’s time entries dated within the period.'),
      h('li', null, `Estimated versus actual: ${s.estimated_count} completed item(s) with an estimate, estimated ${s.estimated} h, actual ${s.actual_on_estimated} h.`),
      h('li', null, 'Average days: from work start (or creation) to completion.'))),
    h('div', { class: 'cols' }, group('By status', r.byStatus), group('By category', r.byCategory)),
    h('div', { class: 'cols' }, group('By service', r.byService), group('By client', r.byClient)),
    card('Assignments behind these figures', taskTable(r.tasks)),
    card('Reports planned for a later stage', table([{ label: 'Report', cell: (x) => x }], PLANNED)),
  ];
}
