import { api, query } from '../api.js';
import { h, header, card, table, badge, empty, select, field, dialog, toast, filterPanel, fmtDate, fmtTime } from '../ui.js';
import { session, render } from '../app.js';

const named = (list) => list.filter((x) => x.active !== 0);
const VIEWS = [{ v: 'open', l: 'Open' }, { v: 'overdue', l: 'Overdue' }, { v: 'due_soon', l: 'Due in 7 days' }, { v: 'completed', l: 'Completed' }];

function filterBar(base, params) {
  const l = session.lookups;
  const go = (name, value) => { location.hash = `#/${base}` + query({ ...params, [name]: value }); };
  const pick = (label, name, options, blank = 'All') => {
    const el = select(name, options, params[name], blank);
    el.addEventListener('change', () => go(name, el.value));
    return h('label', null, label, el);
  };
  const input = (label, name, type) => h('label', null, label, h('input', { type, name, value: params[name] ?? '', onchange: (e) => go(name, e.target.value) }));
  return filterPanel([
    input('Search client or task', 'q', 'search'), pick('Show', 'view', VIEWS, 'Everything'), pick('Status', 'status', l.statuses), pick('Client', 'client', l.clients),
    Object.keys(params).length > 0 && h('a', { class: 'button', href: `#/${base}?view=` }, 'Clear filters'),
  ], [
    pick('Branch', 'branch', l.branches), pick('Category', 'group', l.groups), pick('Service', 'service', l.services),
    pick('Responsible', 'responsible', l.users), pick('Reviewer', 'reviewer', l.reviewers), pick('Priority', 'priority', l.priorities),
    pick('Financial year', 'fy', l.fys), pick('Period', 'period', l.periods.filter((p) => !params.fy || p.fy_id == params.fy)), pick('Tag', 'tag', l.tags),
    input('Due from', 'from', 'date'), input('Due to', 'to', 'date'),
  ], params, ['branch', 'group', 'service', 'responsible', 'reviewer', 'priority', 'fy', 'period', 'tag', 'from', 'to']);
}

export function taskTable(rows, extra = []) {
  const today = session.lookups.today;
  return table([
    ...extra,
    { label: 'Due', class: 'nowrap', cell: (t) => h('span', { class: t.due_date < today && !['Completed', 'Cancelled'].includes(t.status) ? 'overdue' : '' }, fmtDate(t.due_date)) },
    { label: 'Assignment', cell: (t) => h('div', null, h('a', { href: '#/task/' + t.id }, t.title), h('div', { class: 'muted small' }, `${t.client} · ${t.branch}`)) },
    { label: 'Period', class: 'nowrap', cell: (t) => t.period ?? t.fy },
    { label: 'Responsible', cell: (t) => t.responsible },
    { label: 'Reviewer', cell: (t) => t.reviewer },
    { label: 'Priority', cell: (t) => badge(t.priority) },
    { label: 'Status', cell: (t) => badge(t.status) },
  ], rows, { emptyTitle: 'No assignments match', emptyHint: 'Change or clear the filters to see more.' });
}

export async function queueView({ params }) {
  // The queue opens on unfinished work; "Everything" is an explicit choice.
  const effective = 'view' in params || params.status ? params : { ...params, view: 'open' };
  const rows = await api.get('tasks', effective);
  return [
    header('Work Queue', `${rows.length} assignment${rows.length === 1 ? '' : 's'}, earliest due date first.`,
      h('a', { class: 'button', href: api.exportUrl('tasks', effective) }, 'Export CSV')),
    filterBar('queue', effective), card(null, taskTable(rows)),
  ];
}

export async function assignmentsView({ params }) {
  const rows = await api.get('tasks', params);
  const manage = session.me.can.assignWork;
  const chosen = new Set();
  const reassign = h('button', { disabled: true, onclick: () => reassignDialog([...chosen]) }, 'Reassign selected');
  const tick = { label: 'Select', cell: (t) => h('input', { type: 'checkbox', 'aria-label': `Select ${t.title}`, onchange: (e) => {
    e.target.checked ? chosen.add(t.id) : chosen.delete(t.id);
    reassign.disabled = !chosen.size;
    reassign.textContent = chosen.size ? `Reassign ${chosen.size} selected` : 'Reassign selected';
  } }) };
  return [
    header('Assignments', `The full register: ${rows.length} assignment${rows.length === 1 ? '' : 's'} match.`,
      manage && h('button', { class: 'primary', onclick: newAssignment }, 'New assignment'), manage && reassign,
      h('a', { class: 'button', href: api.exportUrl('tasks', params) }, 'Export CSV')),
    filterBar('assignments', params), card(null, taskTable(rows, manage ? [tick] : [])),
  ];
}

function newAssignment() {
  const l = session.lookups;
  const current = l.fys[0];
  const def = (n, lbl, t, opts, extra = {}) => field({ n, l: lbl, t, opts, ...extra }, extra.value);
  const body = h('div', { class: 'fields' },
    field({ n: 'client_ids', l: 'Clients (tick several to create the same work for each) *', t: 'multiref', opts: named(l.clients) }, []),
    def('template_id', 'Template', 'select', named(l.templates), { help: 'Fills the service, checklist, priority and hours.' }),
    def('service_id', 'Service', 'select', named(l.services)),
    def('title', 'Task / deliverable', 'text', null, { help: 'Leave blank to use the template name.' }),
    def('fy_id', 'Financial year', 'select', l.fys, { req: true, value: current?.id }),
    def('period_id', 'Period', 'select', l.periods.filter((p) => p.fy_id === current?.id).map((p) => ({ id: p.id, name: p.name }))),
    def('responsible_id', 'Responsible', 'select', named(l.users), { req: true }),
    def('reviewer_id', 'Reviewer', 'select', named(l.reviewers), { help: 'Leave blank to send it to the branch in-charge.' }),
    def('planned_start', 'Planned start', 'date'),
    def('due_date', 'Due date', 'date', null, { req: true, help: 'Enter the date your firm is working to. Statutory dates are not built in.' }),
    def('priority', 'Priority', 'select', l.priorities),
    def('est_hours', 'Estimated hours', 'number'),
    def('source_id', 'Work source', 'select', named(l.sources)),
    field({ n: 'tags', l: 'Tags', t: 'multiref', opts: named(l.tags) }, []),
    def('checklist', 'Checklist (one per line, used when no template is chosen)', 'textarea'),
    def('notes', 'Notes', 'textarea'));
  const control = (n) => body.querySelector(`[name="${n}"]`);
  control('fy_id').addEventListener('change', (e) => {
    const next = select('period_id', l.periods.filter((p) => p.fy_id == e.target.value), '');
    control('period_id').replaceWith(next);
  });
  control('template_id').addEventListener('change', (e) => {
    const t = l.templates.find((x) => x.id == e.target.value);
    if (!t) return;
    control('service_id').value = t.service_id;
    control('priority').value = t.priority;
    control('est_hours').value = t.est_hours ?? '';
  });
  dialog('New assignment', body, async (data) => {
    const out = await api.post('tasks', data);
    toast(`${out.ids.length} assignment${out.ids.length === 1 ? '' : 's'} created.`);
    out.ids.length === 1 ? (location.hash = '#/task/' + out.ids[0]) : render();
  }, { action: 'Create' });
}

function reassignDialog(ids) {
  const body = h('div', { class: 'fields' },
    field({ n: 'responsible_id', l: 'New responsible employee', t: 'select', opts: named(session.lookups.users), req: true }),
    field({ n: 'reason', l: 'Reason', t: 'text' }));
  dialog(`Reassign ${ids.length} assignment${ids.length === 1 ? '' : 's'}`, body, async (data) => {
    await api.post('tasks/reassign', { ids, ...data });
    toast('Work reassigned.'); render();
  }, { action: 'Reassign', intro: 'All selected items change together, or none do if any one is not allowed.' });
}

const MOVE_LABEL = (from, to) => to === 'In Progress'
  ? ({ 'Not Started': 'Start work', 'Ready for Review': 'Withdraw from review', Completed: 'Reopen', Cancelled: 'Reopen', Approved: 'Reopen', 'Rework Required': 'Start rework' }[from] ?? 'Resume work')
  : { 'Ready for Review': 'Submit for review', Completed: 'Mark completed', Cancelled: 'Cancel assignment', Blocked: 'Mark blocked', 'Waiting for Client': 'Waiting for client' }[to] ?? to;

export function reviewDialog(t, decision) {
  const rework = decision === 'Rework Required';
  dialog(rework ? 'Return for rework' : 'Approve work', h('div', { class: 'fields' }, field({ n: 'comment', l: 'Reviewer comments', t: 'textarea', req: rework })), async (data) => {
    await api.post(`tasks/${t.id}/review`, { decision, ...data });
    toast(rework ? 'Returned for rework.' : 'Approved.'); render();
  }, { action: rework ? 'Return for rework' : 'Approve', intro: t.title });
}

export async function taskView({ id }) {
  const t = await api.get('tasks/' + id);
  const a = t.allowed, l = session.lookups;

  const move = async (to) => {
    const needsNote = ['Waiting for Client', 'Blocked', 'Cancelled'].includes(to) || (to === 'In Progress' && ['Approved', 'Completed', 'Cancelled'].includes(t.status));
    const send = async (data) => { await api.post(`tasks/${id}/status`, { status: to, ...data }); render(); };
    if (needsNote) return dialog(MOVE_LABEL(t.status, to), h('div', { class: 'fields' }, field({ n: 'note', l: 'Reason', t: 'textarea', req: true })), send, { action: 'Confirm' });
    try { await send({}); } catch (e) { toast(e.message, true); }
  };

  const editDialog = () => {
    const f = (n, lbl, type, opts) => field({ n, l: lbl, t: type, opts }, t[n]);
    const full = a.edit;
    dialog('Edit assignment', h('div', { class: 'fields' },
      full && [f('title', 'Task / deliverable', 'text'), f('priority', 'Priority', 'select', l.priorities), f('responsible_id', 'Responsible', 'select', named(l.users)),
        f('reviewer_id', 'Reviewer', 'select', named(l.reviewers)), f('planned_start', 'Planned start', 'date'), f('due_date', 'Due date', 'date'), f('est_hours', 'Estimated hours', 'number'),
        field({ n: 'reason', l: 'Reason for change', t: 'text' })],
      f('blocker', 'Blocker / dependency', 'textarea'), f('notes', 'Notes', 'textarea')),
    async (data) => {
      // Send only what changed, so unchanged locked fields are never touched.
      const changed = Object.fromEntries(Object.entries(data).filter(([k, v]) => k === 'reason' || String(v) !== String(t[k] ?? '')));
      await api.put('tasks/' + id, changed);
      toast('Saved.'); render();
    });
  };

  const timeDialog = () => dialog('Log time', h('div', { class: 'fields' },
    field({ n: 'work_date', l: 'Date', t: 'date', req: true }, l.today), field({ n: 'hours', l: 'Hours', t: 'number', req: true }),
    field({ n: 'note', l: 'What was done', t: 'textarea' })), async (data) => { await api.post(`tasks/${id}/time`, data); render(); }, { action: 'Log time' });

  const item = (c) => h('li', null, h('label', null, h('input', { type: 'checkbox', checked: !!c.done, disabled: !a.work || t.status === 'Ready for Review', onchange: async (e) => {
    try { await api.put('checklist/' + c.id, { done: e.target.checked }); render(); } catch (err) { toast(err.message, true); render(); }
  } }), ' ', c.text));

  const newItem = h('input', { name: 'text', placeholder: 'Add a checklist item', 'aria-label': 'New checklist item' });
  const addForm = h('form', { class: 'actions', onsubmit: async (e) => {
    e.preventDefault();
    try { await api.post(`tasks/${id}/checklist`, { text: newItem.value }); render(); } catch (err) { toast(err.message, true); }
  } }, newItem, h('button', null, 'Add'));

  const info = (label, value) => h('div', null, h('dt', null, label), h('dd', null, value ?? '—'));
  const describe = (d) => d && Object.entries(d).map(([k, v]) => `${k.replace(/_id$/, '').replaceAll('_', ' ')}: ${Array.isArray(v) ? v.map((x) => (k.endsWith('_id') ? l.users.find((u) => u.id === x)?.name ?? x : x ?? '—')).join(' → ') : v}`).join('; ');

  return [
    header(t.title, `${t.client} · ${t.branch}`,
      a.review && [h('button', { class: 'primary', onclick: () => reviewDialog(t, 'Approved') }, 'Approve'), h('button', { onclick: () => reviewDialog(t, 'Rework Required') }, 'Return for rework')],
      a.moves.map((to) => h('button', { class: ['Ready for Review', 'Completed'].includes(to) ? 'primary' : to === 'Cancelled' ? 'danger' : '', onclick: () => move(to) }, MOVE_LABEL(t.status, to))),
      a.note && h('button', { onclick: editDialog }, 'Edit')),
    card(null, h('dl', null,
      info('Status', badge(t.status)), info('Priority', badge(t.priority)), info('Due date', fmtDate(t.due_date)), info('Planned start', fmtDate(t.planned_start)),
      info('Responsible', t.responsible), info('Reviewer', t.reviewer), info('Category', t.category), info('Service', t.service),
      info('Financial year', t.fy), info('Period', t.period), info('Estimated hours', t.est_hours), info('Logged hours', t.actual_hours),
      info('Blocker / dependency', t.blocker), info('Notes', t.notes), info('Times returned', t.rework_count), info('Client', h('a', { href: '#/client/' + t.client_id }, 'Open client')))),
    h('div', { class: 'cols' },
      card('Checklist', t.checklist.length ? h('ul', { class: 'list' }, t.checklist.map(item)) : h('p', { class: 'muted' }, 'No checklist items.'), a.work && t.status !== 'Ready for Review' && addForm,
        h('h3', null, 'Documents and evidence'), h('p', { class: 'muted' }, 'File attachments are planned for a later stage. Keep evidence in your existing document store for now.')),
      card('Time entries', a.work && h('p', null, h('button', { onclick: timeDialog }, 'Log time')),
        table([{ label: 'Date', class: 'nowrap', cell: (e) => fmtDate(e.work_date) }, { label: 'Who', cell: (e) => e.user }, { label: 'Note', cell: (e) => e.note }, { label: 'Hours', class: 'right', cell: (e) => e.hours }],
          t.time, { emptyTitle: 'No time logged', emptyHint: 'Logged hours appear here and in reports.' }))),
    h('div', { class: 'cols' },
      card('Review history', t.reviews.length ? h('ul', { class: 'list' }, t.reviews.map((r) => h('li', null,
        badge(r.decision ?? 'Awaiting review'), ' submitted by ', r.submitter, ' on ', fmtTime(r.submitted_at),
        r.decider && h('div', null, `${r.decider} on ${fmtTime(r.decided_at)}`), r.comment && h('div', { class: 'muted' }, r.comment))))
        : empty('Not submitted yet', 'Review decisions are recorded here.')),
      card('Change history', h('ul', { class: 'list' }, t.history.map((x) => h('li', null, h('b', null, x.user ?? 'System'), ' · ', x.action,
        h('div', { class: 'muted small' }, [fmtTime(x.at), describe(x.detail)].filter(Boolean).join(' · '))))))),
  ];
}
