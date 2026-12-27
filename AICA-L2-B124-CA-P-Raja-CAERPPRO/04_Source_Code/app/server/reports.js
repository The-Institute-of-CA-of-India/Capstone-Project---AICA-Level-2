import { reportableUsers, leadScope } from './access.js';
import { listTasks, taskWhere, FROM, CLOSED } from './tasks.js';
import { fail, today, addDays, istDate, isDate, json } from './util.js';

/** Start of the Indian financial year containing the date. */
const fyStart = (d) => `${Number(d.slice(0, 4)) - (d.slice(5) < '04-01' ? 1 : 0)}-04-01`;
const range = (q) => ({ from: isDate(q.from) ? q.from : fyStart(today()), to: isDate(q.to) ? q.to : today() });
const round = (n) => Math.round(n * 100) / 100;
const MIN_SAMPLE = 5;

export function onTime(completed) {
  const eligible = completed.filter((t) => t.due_date);
  const met = eligible.filter((t) => t.completed_on <= t.due_date).length;
  return { met, eligible: eligible.length, rate: eligible.length >= MIN_SAMPLE ? Math.round((100 * met) / eligible.length) : null, minSample: MIN_SAMPLE };
}
const tally = (rows, key) => Object.entries(rows.reduce((a, r) => ((a[r[key]] = (a[r[key]] ?? 0) + 1), a), {}))
  .map(([name, count]) => ({ name, count })).sort((a, b) => b.count - a.count);

export function dashboard(db, u, q) {
  const { from, to } = range(q);
  const base = q.branch ? { branch: q.branch } : {};
  const count = (extra) => listTasks(db, u, { ...base, ...extra });
  const open = count({ view: 'open' });
  const { where, params } = taskWhere(u, base);
  const statutory = db.all('SELECT date, law, name, applies_to, checked FROM compliance WHERE active=1 AND date BETWEEN ? AND ? ORDER BY date, id', today(), addDays(today(), 25));
  const activity = db.all(`SELECT a.at, a.action, t.id AS task_id, t.title, COALESCE(NULLIF(c.trade_name,''), c.legal_name) AS client, x.name AS user
    FROM audit a JOIN tasks t ON a.entity='task' AND t.id=a.entity_id JOIN clients c ON c.id=t.client_id JOIN services s ON s.id=t.service_id
    LEFT JOIN users x ON x.id=a.actor_id WHERE ${where} ORDER BY a.at DESC, a.id DESC LIMIT 8`, ...params);
  const load = {};
  for (const t of open) {
    const row = (load[t.responsible_id] ??= { id: t.responsible_id, name: t.responsible, open: 0, overdue: 0 });
    row.open++; if (t.due_date < today()) row.overdue++;
  }
  const categories = {};
  for (const t of open) (categories[t.group_id] ??= { id: t.group_id, name: t.category, count: 0 }).count++;
  return {
    from, to, today: today(),
    cards: {
      open: open.length,
      overdue: open.filter((t) => t.due_date < today()).length,
      due_soon: open.filter((t) => t.due_date >= today() && t.due_date <= addDays(today(), 7)).length,
      ready: open.filter((t) => t.status === 'Ready for Review').length,
      waiting: open.filter((t) => t.status === 'Waiting for Client').length,
      completed: count({ view: 'completed', done_from: from, done_to: to }).length,
    },
    workload: Object.values(load).sort((a, b) => b.open - a.open),
    categories: Object.values(categories).sort((a, b) => b.count - a.count),
    deadlines: open.slice(0, 10),
    activity, statutory,
  };
}

/** Performance indicators for one employee, limited to what the viewer is allowed to see. */
export function employeeReport(db, u, q) {
  const people = reportableUsers(db, u);
  const id = Number(q.employee) || u.id;
  const emp = people.find((e) => e.id === id) ?? fail(403, 'You cannot view this employee’s report.');
  const { from, to } = range(q);
  const filters = { ...q, responsible: id, from: undefined, to: undefined, view: undefined };
  const all = listTasks(db, u, filters);
  const { where, params } = taskWhere(u, { ...q, responsible: undefined, from: undefined, to: undefined, view: undefined });
  const time = db.all(`SELECT e.task_id, e.hours ${FROM} JOIN time_entries e ON e.task_id=t.id
    WHERE e.user_id=? AND e.work_date BETWEEN ? AND ? AND ${where}`, id, from, to, ...params);
  const logged = new Set(time.map((e) => e.task_id));
  const open = all.filter((t) => !['Completed', 'Cancelled'].includes(t.status));
  const completed = all.filter((t) => t.status === 'Completed' && t.completed_on >= from && t.completed_on <= to);
  // Work in scope for the period: finished in it, has hours logged in it, or still open now.
  const work = all.filter((t) => completed.includes(t) || logged.has(t.id) || open.includes(t));
  const days = completed.map((t) => (Date.parse(t.completed_on) - Date.parse(istDate(t.started_at ?? t.created_at))) / 864e5);
  const estimated = completed.filter((t) => t.est_hours != null);
  const branch = db.get('SELECT name FROM branches WHERE id=?', emp.branch_id)?.name;
  return {
    employee: { id, name: emp.name, branch }, from, to,
    people: people.map((e) => ({ id: e.id, name: e.name })),
    summary: {
      clients: new Set(work.map((t) => t.client_id)).size,
      assignments: work.length, completed: completed.length,
      overdue: open.filter((t) => t.due_date < today()).length,
      open: open.length,
      awaiting_review: open.filter((t) => t.status === 'Ready for Review').length,
      rework: work.reduce((n, t) => n + t.rework_count, 0),
      hours: round(time.reduce((n, e) => n + e.hours, 0)),
      estimated: round(estimated.reduce((n, t) => n + t.est_hours, 0)),
      actual_on_estimated: round(estimated.reduce((n, t) => n + t.actual_hours, 0)),
      estimated_count: estimated.length,
      avg_days: days.length ? round(days.reduce((a, b) => a + b, 0) / days.length) : null,
    },
    onTime: onTime(completed),
    byStatus: tally(work, 'status'), byCategory: tally(work, 'category'), byService: tally(work, 'service'), byClient: tally(work, 'client'),
    tasks: work,
  };
}

const cell = (v) => {
  let s = String(v ?? '');
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s; // stop spreadsheets treating text as a formula
  return `"${s.replaceAll('"', '""')}"`;
};
/** Statutory dates for one month, with the firm's own open deadlines alongside. */
export function calendar(db, u, q) {
  const month = /^\d{4}-(0[1-9]|1[0-2])$/.test(q.month) ? q.month : today().slice(0, 7);
  const [y, m] = month.split('-').map(Number);
  const first = `${month}-01`, last = `${month}-${new Date(Date.UTC(y, m, 0)).getUTCDate()}`;
  return {
    month, first, last, today: today(),
    items: db.all(`SELECT * FROM compliance WHERE active=1 AND date BETWEEN ? AND ? ${q.law ? 'AND law=?' : ''} ORDER BY date, law, id`, ...[first, last, ...(q.law ? [q.law] : [])]),
    tasks: listTasks(db, u, { view: 'open', from: first, to: last }),
  };
}

export function leadReport(db, u, q) {
  const { from, to } = range(q);
  const parts = [leadScope(u), 'l.active=1', 'l.lead_date BETWEEN ? AND ?'], params = [from, to];
  for (const [key, column] of Object.entries({ branch: 'l.branch_id', generator: 'l.generator_id', stage: 'l.stage', group: 'l.group_id' }))
    if (q[key]) { parts.push(`${column}=?`); params.push(q[key]); }
  const leads = db.all(`SELECT l.*, b.name AS branch, g.name AS generator, s.name AS category, a.name AS assigned FROM leads l
    JOIN branches b ON b.id=l.branch_id JOIN lead_generators g ON g.id=l.generator_id LEFT JOIN service_groups s ON s.id=l.group_id
    LEFT JOIN users a ON a.id=l.assigned_id WHERE ${parts.join(' AND ')} ORDER BY l.lead_date DESC, l.id DESC`, ...params);
  const summarise = (rows) => {
    const won = rows.filter((r) => r.stage === 'Won'), lost = rows.filter((r) => r.stage === 'Lost').length;
    const closed = won.length + lost;
    const fees = (list) => list.reduce((n, r) => n + (r.expected_fee ?? 0), 0);
    return { total: rows.length, won: won.length, lost, open: rows.length - closed,
      conversion: closed >= MIN_SAMPLE ? `${Math.round((100 * won.length) / closed)}%` : `${won.length} of ${closed}`,
      wonFee: fees(won), openFee: fees(rows.filter((r) => !['Won', 'Lost'].includes(r.stage))) };
  };
  const by = (key) => Object.entries(Object.groupBy(leads, (r) => r[key] ?? 'Not stated'))
    .map(([name, rows]) => ({ name, ...summarise(rows) })).sort((a, b) => b.total - a.total);
  return { from, to, summary: summarise(leads), byGenerator: by('generator'), byBranch: by('branch'), byStage: by('stage'), byService: by('category'), leads };
}

export const csv = (columns, rows) => '\uFEFF' + [columns.map(([h]) => cell(h)), ...rows.map((r) => columns.map(([, k]) => cell(r[k])))].map((l) => l.join(',')).join('\r\n');
export const leadsCsv = (rows) => csv([['Lead date', 'lead_date'], ['Prospect', 'name'], ['Contact', 'contact_name'], ['Phone', 'phone'], ['Email', 'email'], ['Branch', 'branch'], ['Lead generator', 'generator'],
  ['Service', 'category'], ['Stage', 'stage'], ['Expected fee', 'expected_fee'], ['Next follow-up', 'next_follow_up'], ['Followed up by', 'assigned'], ['Closed on', 'closed_on']], rows);

export function tasksCsv(rows) {
  const columns = [['Client', 'client'], ['Branch', 'branch'], ['Category', 'category'], ['Service', 'service'], ['Task', 'title'], ['Financial year', 'fy'], ['Period', 'period'],
    ['Responsible', 'responsible'], ['Reviewer', 'reviewer'], ['Due date', 'due_date'], ['Priority', 'priority'], ['Status', 'status'], ['Completed on', 'completed_on'],
    ['Estimated hours', 'est_hours'], ['Logged hours', 'actual_hours'], ['Times returned', 'rework_count']];
  return csv(columns, rows);
}
