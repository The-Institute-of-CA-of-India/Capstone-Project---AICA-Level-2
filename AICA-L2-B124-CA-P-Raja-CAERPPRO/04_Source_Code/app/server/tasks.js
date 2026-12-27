// Assignment workflow. Completion by the preparer and approval by the reviewer are separate steps.
import { can, clientScope, taskScope, branchIds, inchargeIds, REVIEWER_ROLES } from './access.js';
import { PRIORITIES } from './masters.js';
import { fail, isDate, json, now, today, addDays, istDate } from './util.js';

export const STATUSES = ['Not Started', 'In Progress', 'Waiting for Client', 'Blocked', 'Ready for Review', 'Rework Required', 'Approved', 'Completed', 'Cancelled'];
export const CLOSED = "('Completed','Cancelled')";
const MOVES = {
  'Not Started': ['In Progress', 'Waiting for Client', 'Blocked', 'Cancelled'],
  'In Progress': ['Waiting for Client', 'Blocked', 'Ready for Review', 'Cancelled'],
  'Waiting for Client': ['In Progress', 'Cancelled'],
  Blocked: ['In Progress', 'Cancelled'],
  'Ready for Review': ['In Progress'],
  'Rework Required': ['In Progress', 'Ready for Review'],
  Approved: ['Completed', 'In Progress'],
  Completed: ['In Progress'],
  Cancelled: ['In Progress'],
};
const REOPEN = ['Approved', 'Completed', 'Cancelled'];

export const FROM = `FROM tasks t
  JOIN clients c ON c.id=t.client_id JOIN branches b ON b.id=t.branch_id
  JOIN services s ON s.id=t.service_id JOIN service_groups g ON g.id=s.group_id
  JOIN users r ON r.id=t.responsible_id JOIN users v ON v.id=t.reviewer_id
  JOIN financial_years y ON y.id=t.fy_id LEFT JOIN periods p ON p.id=t.period_id`;
const COLS = `t.*, COALESCE(NULLIF(c.trade_name,''), c.legal_name) AS client, b.name AS branch, s.name AS service, g.id AS group_id, g.name AS category,
  r.name AS responsible, v.name AS reviewer, y.name AS fy, p.name AS period,
  (SELECT COALESCE(SUM(hours),0) FROM time_entries e WHERE e.task_id=t.id) AS actual_hours`;

/** Shared WHERE builder so screens, dashboard counts and exports always agree. */
export function taskWhere(u, q = {}) {
  const parts = [taskScope(u)], params = [];
  const add = (sql, ...values) => { parts.push(sql); params.push(...values); };
  const map = { branch: 't.branch_id', client: 't.client_id', group: 's.group_id', service: 't.service_id', responsible: 't.responsible_id', reviewer: 't.reviewer_id', fy: 't.fy_id', period: 't.period_id', status: 't.status', priority: 't.priority' };
  for (const [key, col] of Object.entries(map)) if (q[key]) add(`${col}=?`, q[key]);
  if (q.tag) add('EXISTS(SELECT 1 FROM json_each(t.tags) j WHERE j.value=?)', Number(q.tag));
  if (q.from) add('t.due_date>=?', q.from);
  if (q.to) add('t.due_date<=?', q.to);
  if (q.q) { const like = `%${q.q}%`; add('(t.title LIKE ? OR c.legal_name LIKE ? OR c.trade_name LIKE ?)', like, like, like); }
  const open = `t.status NOT IN ${CLOSED}`;
  if (q.view === 'open') add(open);
  if (q.view === 'overdue') add(`${open} AND t.due_date<?`, today());
  if (q.view === 'due_soon') add(`${open} AND t.due_date>=? AND t.due_date<=?`, today(), addDays(today(), 7));
  if (q.view === 'completed') {
    add("t.status='Completed'");
    if (q.done_from) add('t.completed_on>=?', q.done_from);
    if (q.done_to) add('t.completed_on<=?', q.done_to);
  }
  return { where: parts.map((p) => `(${p})`).join(' AND '), params };
}

export function listTasks(db, u, q) {
  const { where, params } = taskWhere(u, q);
  return db.all(`SELECT ${COLS} ${FROM} WHERE ${where} ORDER BY t.due_date, t.id`, ...params);
}

function visible(db, u, id) {
  return db.get(`SELECT ${COLS}, c.manager_id ${FROM} WHERE t.id=? AND ${taskScope(u)}`, id) ?? fail(404, 'Assignment not found, or you do not have access to it.');
}
const isManagerFor = (u) => can.write(u) && can.assignWork(u);
const canWork = (u, t) => can.write(u) && (t.responsible_id === u.id || can.assignWork(u));
/** Off unless the Firm Owner switches it on: lets the owner, and nobody else, approve work they prepared or submitted. */
const ownerMayApproveOwn = (db, u) => u.role === 'owner' && db.meta('owner_self_review') === '1';
export function setOwnReview(db, u, body) {
  if (!can.administer(u)) fail(403, 'Only the Firm Owner can change this.');
  db.setMeta('owner_self_review', body.on === true ? '1' : '0');
  db.audit(u.id, 'settings', null, body.on === true ? 'owner may approve own work' : 'owner may not approve own work');
  return { ok: true };
}
const canReview = (db, u, t) => {
  if (!can.write(u) || t.status !== 'Ready for Review') return false;
  if (ownerMayApproveOwn(db, u)) return true;
  if (t.responsible_id === u.id) return false;
  const open = db.get('SELECT submitted_by FROM reviews WHERE task_id=? AND decided_at IS NULL', t.id);
  return open?.submitted_by !== u.id && (t.reviewer_id === u.id || u.role === 'owner' || inchargeIds(db, u).includes(t.branch_id));
};

function movesFor(u, t) {
  if (!canWork(u, t)) return [];
  return MOVES[t.status].filter((to) => !(REOPEN.includes(t.status) && to === 'In Progress' && !can.assignWork(u)));
}

export function getTask(db, u, id) {
  const t = visible(db, u, id);
  return {
    ...t, tags: json(t.tags),
    checklist: db.all('SELECT * FROM checklist WHERE task_id=? ORDER BY id', id),
    time: db.all('SELECT e.*, x.name AS user FROM time_entries e JOIN users x ON x.id=e.user_id WHERE task_id=? ORDER BY work_date DESC, e.id DESC', id),
    reviews: db.all(`SELECT w.*, a.name AS submitter, z.name AS decider FROM reviews w JOIN users a ON a.id=w.submitted_by
      LEFT JOIN users z ON z.id=w.reviewer_id WHERE task_id=? ORDER BY w.id DESC`, id),
    history: db.all("SELECT a.at, a.action, a.detail, x.name AS user FROM audit a LEFT JOIN users x ON x.id=a.actor_id WHERE entity='task' AND entity_id=? ORDER BY a.id DESC", id)
      .map((h) => ({ ...h, detail: json(h.detail, null) })),
    allowed: {
      moves: movesFor(u, t), review: canReview(db, u, t), edit: isManagerFor(u),
      work: canWork(u, t) && !['Completed', 'Cancelled', 'Approved'].includes(t.status),
      note: canWork(u, t),
    },
  };
}

function checkPeople(db, responsibleId, reviewerId, branchId, serviceId) {
  const load = (id) => db.get('SELECT * FROM users WHERE id=? AND active=1', id);
  const r = load(responsibleId), v = load(reviewerId);
  const bad = (field, msg) => fail(422, msg, { [field]: msg });
  if (!r) bad('responsible_id', 'Choose an active responsible employee.');
  if (!v) bad('reviewer_id', 'Choose an active reviewer.');
  if (r.id === v.id) bad('reviewer_id', 'The reviewer must be a different person from the responsible employee.');
  if (r.role === 'auditor') bad('responsible_id', 'A read-only user cannot be given work.');
  if (!REVIEWER_ROLES.includes(v.role)) bad('reviewer_id', 'The reviewer must be a manager, partner or owner.');
  for (const [person, field] of [[r, 'responsible_id'], [v, 'reviewer_id']])
    if (person.role !== 'owner' && !branchIds(person).includes(branchId)) bad(field, `${person.name} does not have access to the client's branch.`);
  const allowed = json(r.service_groups);
  const group = db.get('SELECT group_id FROM services WHERE id=?', serviceId)?.group_id;
  if (allowed.length && !allowed.includes(group)) bad('responsible_id', `${r.name} is not permitted to work on this service group.`);
}

const text = (v, max = 4000) => String(v ?? '').trim().slice(0, max) || null;
const dateOrNull = (v, field) => (!v ? null : isDate(v) ? v : fail(422, 'Enter a valid date.', { [field]: 'Invalid date' }));
const hours = (v) => (v === '' || v == null ? null : Number(v) >= 0 && Number(v) <= 10000 ? Number(v) : fail(422, 'Estimated hours must be a positive number.', { est_hours: 'Invalid' }));

/** Creates one assignment per selected client (bulk assignment uses the same path). */
export function createTasks(db, u, body) {
  if (!isManagerFor(u)) fail(403, 'Only managers, partners and owners can create assignments.');
  const clientIds = [...new Set((body.client_ids ?? [body.client_id]).map(Number).filter(Boolean))];
  if (!clientIds.length) fail(422, 'Choose at least one client.', { client_ids: 'Required' });
  const tpl = body.template_id ? db.get('SELECT * FROM templates WHERE id=? AND active=1', Number(body.template_id)) : null;
  const serviceId = Number(body.service_id || tpl?.service_id);
  if (!db.get('SELECT 1 FROM services WHERE id=?', serviceId)) fail(422, 'Choose a service.', { service_id: 'Required' });
  const title = text(body.title, 200) ?? tpl?.name ?? fail(422, 'Enter the task or deliverable.', { title: 'Required' });
  const fyId = Number(body.fy_id);
  if (!db.get('SELECT 1 FROM financial_years WHERE id=?', fyId)) fail(422, 'Choose a financial year.', { fy_id: 'Required' });
  const periodId = Number(body.period_id) || null;
  if (periodId && !db.get('SELECT 1 FROM periods WHERE id=? AND fy_id=?', periodId, fyId)) fail(422, 'The period does not belong to that financial year.', { period_id: 'Mismatch' });
  const due = dateOrNull(body.due_date, 'due_date') ?? fail(422, 'Enter a due date.', { due_date: 'Required' });
  const start = dateOrNull(body.planned_start, 'planned_start');
  if (start && start > due) fail(422, 'Planned start is after the due date.', { planned_start: 'After due date' });
  const priority = body.priority || tpl?.priority || 'Normal';
  if (!PRIORITIES.includes(priority)) fail(422, 'Unknown priority.', { priority: 'Invalid' });
  const items = tpl ? json(tpl.checklist) : String(body.checklist ?? '').split('\n').map((s) => s.trim()).filter(Boolean);

  return db.tx(() => ({
    ids: clientIds.map((clientId) => {
      const client = db.get(`SELECT c.* FROM clients c WHERE c.id=? AND c.active=1 AND ${clientScope(u)}`, clientId)
        ?? fail(403, 'One of the selected clients is inactive or outside your access.');
      // With no reviewer chosen, the work goes to the in-charge of the client's branch.
      const reviewerId = Number(body.reviewer_id) || db.get('SELECT manager_id FROM branches WHERE id=?', client.branch_id)?.manager_id;
      checkPeople(db, Number(body.responsible_id), Number(reviewerId), client.branch_id, serviceId);
      const id = db.insert('tasks', {
        client_id: clientId, branch_id: client.branch_id, service_id: serviceId, fy_id: fyId, period_id: periodId, title,
        responsible_id: Number(body.responsible_id), reviewer_id: Number(reviewerId), planned_start: start, due_date: due, priority,
        est_hours: hours(body.est_hours) ?? tpl?.est_hours ?? null, status: 'Not Started', notes: text(body.notes),
        source_id: Number(body.source_id) || null, tags: JSON.stringify((body.tags ?? []).map(Number)), template_id: tpl?.id ?? null,
        created_by: u.id, created_at: now(), updated_at: now(),
      });
      for (const item of items.slice(0, 50)) db.insert('checklist', { task_id: id, text: item.slice(0, 300) });
      db.audit(u.id, 'task', id, 'created', { title, due_date: due });
      return id;
    }),
  }));
}

const EDITABLE = ['title', 'responsible_id', 'reviewer_id', 'due_date', 'planned_start', 'priority', 'est_hours', 'notes', 'blocker'];

function applyEdit(db, u, t, body) {
  if (!canWork(u, t)) fail(403, 'You cannot change this assignment.');
  const row = {};
  for (const key of EDITABLE) {
    if (!Object.hasOwn(body, key)) continue;
    if (!isManagerFor(u) && !['notes', 'blocker'].includes(key)) fail(403, 'Only managers can change assignment details.');
    let value = body[key];
    if (key === 'title') value = text(value, 200) ?? fail(422, 'Enter a title.', { title: 'Required' });
    else if (key === 'responsible_id' || key === 'reviewer_id') value = Number(value);
    else if (key === 'due_date') value = dateOrNull(value, key) ?? fail(422, 'Enter a due date.', { due_date: 'Required' });
    else if (key === 'planned_start') value = dateOrNull(value, key);
    else if (key === 'priority') { if (!PRIORITIES.includes(value)) fail(422, 'Unknown priority.'); }
    else if (key === 'est_hours') value = hours(value);
    else value = text(value);
    if (value !== t[key]) row[key] = value;
  }
  if (!Object.keys(row).length) return;
  const reassigned = 'responsible_id' in row || 'reviewer_id' in row;
  if ((reassigned || 'due_date' in row) && ['Completed', 'Cancelled', 'Approved'].includes(t.status))
    fail(409, 'Reopen the assignment before changing people or dates.');
  if (reassigned) {
    if (t.status === 'Ready for Review') fail(409, 'Decide or withdraw the pending review before reassigning.');
    checkPeople(db, row.responsible_id ?? t.responsible_id, row.reviewer_id ?? t.reviewer_id, t.branch_id, t.service_id);
  }
  const changes = Object.fromEntries(Object.entries(row).map(([k, v]) => [k, [t[k], v]]));
  if (body.reason) changes.reason = text(body.reason, 500);
  db.update('tasks', t.id, { ...row, updated_at: now() });
  db.audit(u.id, 'task', t.id, reassigned ? 'reassigned' : 'updated', changes);
}

export const updateTask = (db, u, id, body) => db.tx(() => { applyEdit(db, u, visible(db, u, id), body); return { id }; });

export function reassignTasks(db, u, body) {
  if (!isManagerFor(u)) fail(403, 'Only managers can reassign work.');
  const ids = (body.ids ?? []).map(Number);
  if (!ids.length || !Number(body.responsible_id)) fail(422, 'Select assignments and the new responsible employee.');
  return db.tx(() => {
    for (const id of ids) applyEdit(db, u, visible(db, u, id), { responsible_id: body.responsible_id, reason: body.reason });
    return { count: ids.length };
  });
}

export function changeStatus(db, u, id, { status, note }) {
  return db.tx(() => {
    const t = visible(db, u, id);
    if (!movesFor(u, t).includes(status)) fail(409, `You cannot move this assignment from ${t.status} to ${status}.`);
    const reason = text(note, 1000);
    const reopening = REOPEN.includes(t.status) && status === 'In Progress';
    if ((reopening || ['Waiting for Client', 'Blocked', 'Cancelled'].includes(status)) && !reason)
      fail(422, reopening ? 'Give a reason for reopening.' : `Say why the work is ${status.toLowerCase()}.`, { note: 'Required' });
    const row = { status, updated_at: now() };
    if (['Waiting for Client', 'Blocked'].includes(status)) row.blocker = reason;
    else if (status === 'In Progress') row.blocker = null;
    if (status === 'In Progress' && !t.started_at) row.started_at = now();
    if (reopening) Object.assign(row, { approved_at: null, completed_at: null, completed_on: null });
    if (status === 'Ready for Review') {
      const pending = db.get('SELECT COUNT(*) n FROM checklist WHERE task_id=? AND done=0', id).n;
      if (pending) fail(409, `Finish the checklist first (${pending} item${pending > 1 ? 's' : ''} open).`);
      row.submitted_at = now();
      db.insert('reviews', { task_id: id, submitted_by: u.id, submitted_at: now(), comment: null });
    }
    if (t.status === 'Ready for Review') db.run("UPDATE reviews SET decided_at=?, decision='Withdrawn' WHERE task_id=? AND decided_at IS NULL", now(), id);
    if (status === 'Completed') Object.assign(row, { completed_at: now(), completed_on: today() });
    db.update('tasks', id, row);
    db.audit(u.id, 'task', id, reopening ? 'reopened' : 'status changed', { status: [t.status, status], ...(reason && { reason }) });
    return { id };
  });
}

export function reviewTask(db, u, id, { decision, comment }) {
  return db.tx(() => {
    const t = visible(db, u, id);
    if (!canReview(db, u, t)) fail(403, 'You are not able to review this assignment.');
    if (!['Approved', 'Rework Required'].includes(decision)) fail(422, 'Choose approve or rework.');
    const own = t.responsible_id === u.id || db.get('SELECT submitted_by FROM reviews WHERE task_id=? AND decided_at IS NULL', id)?.submitted_by === u.id;
    const note = [own && decision === 'Approved' && '(Owner approved own work)', text(comment, 2000)].filter(Boolean).join(' ') || null;
    if (decision === 'Rework Required' && !note) fail(422, 'Explain what needs rework.', { comment: 'Required' });
    db.run('UPDATE reviews SET reviewer_id=?, decided_at=?, decision=?, comment=? WHERE task_id=? AND decided_at IS NULL', u.id, now(), decision, note, id);
    db.update('tasks', id, decision === 'Approved'
      ? { status: decision, approved_at: now(), updated_at: now() }
      : { status: decision, rework_count: t.rework_count + 1, updated_at: now() });
    db.audit(u.id, 'task', id, decision === 'Approved' ? 'approved' : 'returned for rework', { status: [t.status, decision], ...(note && { comment: note }) });
    return { id };
  });
}

export function reviewCentre(db, u) {
  const pending = listTasks(db, u, { status: 'Ready for Review' }).map((t) => ({
    ...t, canDecide: canReview(db, u, t), waitingDays: Math.round((Date.parse(today()) - Date.parse(istDate(t.submitted_at))) / 864e5),
  }));
  const history = db.all(`SELECT w.id, w.task_id, w.submitted_at, w.decided_at, w.decision, w.comment, t.title,
      COALESCE(NULLIF(c.trade_name,''), c.legal_name) AS client, a.name AS submitter, z.name AS decider
    FROM reviews w JOIN tasks t ON t.id=w.task_id JOIN clients c ON c.id=t.client_id JOIN users a ON a.id=w.submitted_by LEFT JOIN users z ON z.id=w.reviewer_id
    WHERE w.decided_at IS NOT NULL AND ${taskScope(u)} ORDER BY w.decided_at DESC LIMIT 100`);
  return { pending, history, ownReview: can.administer(u) ? ownerMayApproveOwn(db, u) : null };
}

function workable(db, u, id) {
  const t = visible(db, u, id);
  if (!canWork(u, t) || ['Completed', 'Cancelled', 'Approved'].includes(t.status)) fail(403, 'This assignment is closed to further work by you.');
  return t;
}

export function addTime(db, u, id, body) {
  return db.tx(() => {
    workable(db, u, id);
    const h = Number(body.hours), date = body.work_date;
    if (!(h > 0 && h <= 24)) fail(422, 'Hours must be more than 0 and at most 24.', { hours: 'Invalid' });
    if (!isDate(date) || date > today()) fail(422, 'Enter a work date that is not in the future.', { work_date: 'Invalid' });
    const day = db.get('SELECT COALESCE(SUM(hours),0) n FROM time_entries WHERE user_id=? AND work_date=?', u.id, date).n;
    if (day + h > 24) fail(422, 'That would exceed 24 hours for the day.', { hours: 'Too many' });
    db.insert('time_entries', { task_id: id, user_id: u.id, work_date: date, hours: h, note: text(body.note, 500), created_at: now() });
    db.audit(u.id, 'task', id, 'time logged', { hours: h, work_date: date });
    return { id };
  });
}

export function addChecklist(db, u, id, body) {
  return db.tx(() => {
    workable(db, u, id);
    const item = text(body.text, 300) ?? fail(422, 'Enter the checklist item.', { text: 'Required' });
    db.insert('checklist', { task_id: id, text: item });
    db.audit(u.id, 'task', id, 'checklist item added', { item });
    return { id };
  });
}

export function toggleChecklist(db, u, itemId, body) {
  return db.tx(() => {
    const item = db.get('SELECT * FROM checklist WHERE id=?', itemId) ?? fail(404, 'Checklist item not found.');
    const t = workable(db, u, item.task_id);
    if (t.status === 'Ready for Review') fail(409, 'The checklist is locked while the work is under review.');
    const done = body.done ? 1 : 0;
    db.update('checklist', itemId, { done, done_by: done ? u.id : null, done_at: done ? now() : null });
    db.audit(u.id, 'task', item.task_id, done ? 'checklist item done' : 'checklist item reopened', { item: item.text });
    return { id: item.task_id };
  });
}
