import { api } from '../api.js';
import { h, header, card, table, badge, dialog, toast, fmtDate, fmtTime } from '../ui.js';
import { render } from '../app.js';
import { reviewDialog } from './tasks.js';

function ownReviewCard(on) {
  const change = () => dialog(on ? 'Stop approving your own work?' : 'Allow approving your own work?', null, async () => {
    await api.put('reviews/own', { on: !on });
    toast(on ? 'Switched off. A second person must approve your work.' : 'Switched on. You can now approve your own work.');
    render();
  }, { action: on ? 'Switch off' : 'Switch on', intro: on ? 'A second person will have to approve work you prepared or submitted.'
    : 'Work you prepared or submitted will no longer need a second person to check it. This applies to the Firm Owner only, and each such approval is marked in the history.' });
  return card('Approving your own work (Firm Owner)', h('p', null, on ? 'On: you can approve work you prepared or submitted yourself.' : 'Off: work you prepared or submitted must be approved by someone else.'), h('button', { onclick: change }, on ? 'Switch off' : 'Switch on'));
}

export async function reviewView() {
  const { pending, history, ownReview } = await api.get('reviews');
  return [
    header('Review Centre', 'Approval is separate from completion: approved work is then marked completed by the team.'),
    card(`Waiting for review (${pending.length})`, table([
      { label: 'Assignment', cell: (t) => h('div', null, h('a', { href: '#/task/' + t.id }, t.title), h('div', { class: 'muted small' }, t.client)) },
      { label: 'Prepared by', cell: (t) => t.responsible },
      { label: 'Reviewer', cell: (t) => t.reviewer },
      { label: 'Due', class: 'nowrap', cell: (t) => fmtDate(t.due_date) },
      { label: 'Waiting', class: 'nowrap', cell: (t) => `${t.waitingDays} day${t.waitingDays === 1 ? '' : 's'}` },
      { label: 'Decision', cell: (t) => (t.canDecide
        ? h('div', { class: 'actions' }, h('button', { class: 'primary', onclick: () => reviewDialog(t, 'Approved') }, 'Approve'), h('button', { onclick: () => reviewDialog(t, 'Rework Required') }, 'Rework'))
        : h('span', { class: 'muted' }, `Only ${t.reviewer}, the branch in-charge or the owner can approve, and not their own work`)) },
    ], pending, { emptyTitle: 'Nothing is waiting', emptyHint: 'Submitted work appears here.' })),
    ownReview !== null && ownReviewCard(ownReview),
    card('Decision history (latest 100)', table([
      { label: 'Decided', class: 'nowrap', cell: (r) => fmtTime(r.decided_at) },
      { label: 'Assignment', cell: (r) => h('div', null, h('a', { href: '#/task/' + r.task_id }, r.title), h('div', { class: 'muted small' }, r.client)) },
      { label: 'Submitted by', cell: (r) => r.submitter },
      { label: 'Decided by', cell: (r) => r.decider },
      { label: 'Decision', cell: (r) => badge(r.decision) },
      { label: 'Comment', cell: (r) => r.comment },
    ], history, { emptyTitle: 'No decisions yet', emptyHint: 'Approvals and rework decisions are listed here.' })),
  ].filter(Boolean);
}
