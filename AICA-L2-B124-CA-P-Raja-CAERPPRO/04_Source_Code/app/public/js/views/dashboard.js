import { api, query } from '../api.js';
import { h, header, card, stat, table, bars, empty, select, fmtDate, fmtTime } from '../ui.js';
import { session } from '../app.js';
import { checkCard } from './attendance.js';
import { latestCard } from './updates.js';
import { lawTag } from './calendar.js';

export async function dashboardView({ params }) {
  const [d, mine, news] = await Promise.all([api.get('dashboard', params), api.get('attendance/me'), api.get('updates/latest')]);
  const link = (extra) => '#/queue' + query({ branch: params.branch, ...extra });
  const apply = (e) => { location.hash = '#/dashboard' + query({ ...params, [e.target.name]: e.target.value }); };
  const date = (name, value) => h('input', { type: 'date', name, value, onchange: apply });
  const branch = select('branch', session.lookups.branches, params.branch, 'All my branches');
  branch.addEventListener('change', apply);
  return [
    header('Dashboard', `Position as on ${fmtDate(d.today)}, limited to work you are permitted to see.`
      + (session.lookups.myBranches.length ? ` You are in-charge of: ${session.lookups.branches.filter((b) => session.lookups.myBranches.includes(b.id)).map((b) => b.name).join(', ')}.` : '')),
    h('div', { class: 'filters' }, h('label', null, 'Branch', branch), h('label', null, 'Completed from', date('from', d.from)), h('label', null, 'Completed to', date('to', d.to))),
    checkCard(mine),
    h('div', { class: 'cards' },
      stat('Open work', d.cards.open, link({ view: 'open' })),
      stat('Overdue', d.cards.overdue, link({ view: 'overdue' }), true),
      stat('Due in 7 days', d.cards.due_soon, link({ view: 'due_soon' })),
      stat('Ready for review', d.cards.ready, link({ status: 'Ready for Review' })),
      stat('Waiting for client', d.cards.waiting, link({ status: 'Waiting for Client' })),
      stat('Completed in range', d.cards.completed, link({ view: 'completed', done_from: d.from, done_to: d.to }))),
    card('Statutory due dates, next 25 days', d.statutory.length
      ? h('div', { class: 'due-strip' }, d.statutory.map((x) => h('a', { class: 'due', href: '#/calendar?month=' + x.date.slice(0, 7) },
        h('b', null, fmtDate(x.date)), lawTag(x.law), h('span', null, x.name))))
      : empty('No dates recorded', 'Add them under Calendar & Deadlines.'),
      h('p', { class: 'muted small' }, 'Compiled from websites; confirm before relying on a date.')),
    latestCard(news),
    h('div', { class: 'cols' },
      card('Next deadlines (open work)', table([
        { label: 'Due', class: 'nowrap', cell: (t) => h('span', { class: t.due_date < d.today ? 'overdue' : '' }, fmtDate(t.due_date)) },
        { label: 'Assignment', cell: (t) => h('a', { href: '#/task/' + t.id }, t.title) },
        { label: 'With', cell: (t) => t.responsible },
      ], d.deadlines, { emptyTitle: 'No open work', emptyHint: 'Upcoming deadlines appear here.' })),
      card('Recent activity', d.activity.length
        ? h('ul', { class: 'list' }, d.activity.map((a) => h('li', null, h('b', null, a.user ?? 'System'), ` · ${a.action} · `, h('a', { href: '#/task/' + a.task_id }, a.title), h('div', { class: 'muted small' }, fmtTime(a.at)))))
        : empty('No activity yet', 'Changes to assignments appear here.'))),
    h('div', { class: 'cols' },
      card('Team workload (open assignments)', d.workload.length ? table([
        { label: 'Employee', cell: (w) => h('a', { href: link({ view: 'open', responsible: w.id }) }, w.name) },
        { label: 'Open', class: 'right', cell: (w) => w.open },
        { label: 'Overdue', class: 'right', cell: (w) => h('span', { class: w.overdue ? 'overdue' : '' }, w.overdue) },
      ], d.workload) : empty('No open work', 'Workload appears here.')),
      card('Open work by category', bars(d.categories, (c) => link({ view: 'open', group: c.id })))),
  ].filter(Boolean);
}
