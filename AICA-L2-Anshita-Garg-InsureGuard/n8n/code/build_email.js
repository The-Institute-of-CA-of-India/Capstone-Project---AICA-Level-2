// n8n Code node "Build email" (mode: Run Once for All Items).
// Input: the rows from "Find due renewals", one per policy and threshold.
// Output: one email per row, plus the fields "Record alert" needs.
// Keep RENEWAL_STEPS in line with apps/web/lib/renewals/compute.ts.
const config = $('Config').first().json;

if (!config.alertTo || !String(config.alertTo).includes('@')) {
  throw new Error('Set alertTo (the address that receives renewal alerts) in the Config node.');
}

const RENEWAL_STEPS = [
  { key: 'info_to_broker', label: 'Information to broker', daysBefore: 90 },
  { key: 'quotes_received', label: 'Quotes received', daysBefore: 45 },
  { key: 'terms_finalised', label: 'Terms finalised', daysBefore: 30 },
  { key: 'approval', label: 'Approval', daysBefore: 21 },
  { key: 'cover_note', label: 'Cover note', daysBefore: 7 },
  { key: 'premium_paid', label: 'Premium paid', daysBefore: 0 },
];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// Dates arrive as 'YYYY-MM-DD' text; handle them as calendar dates (UTC maths, no local time zone).
const toUtc = (iso) => { const [y, m, d] = iso.split('-').map(Number); return Date.UTC(y, m - 1, d); };
const addDays = (iso, days) => new Date(toUtc(iso) + days * 86400000).toISOString().slice(0, 10);
const fmtDate = (iso) => { const [y, m, d] = iso.split('-').map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };
const crore = (rupees) => {
  if (rupees === null || rupees === undefined || rupees === '') return 'not recorded';
  const cr = Number(rupees) / 1e7;
  return `INR ${cr.toLocaleString('en-IN', { minimumFractionDigits: cr >= 1000 ? 0 : 2, maximumFractionDigits: cr >= 1000 ? 0 : 2 })} crore`;
};
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

function buildEmail(row) {
const days = Number(row.days_left);
const expiry = row.period_end;
const today = row.due_date;
const done = new Set(Array.isArray(row.steps_done) ? row.steps_done : []);
const steps = RENEWAL_STEPS.map((s) => {
  const target = addDays(expiry, -s.daysBefore);
  return { ...s, target, done: done.has(s.key), overdue: !done.has(s.key) && target < today };
});
const doneCount = steps.filter((s) => s.done).length;
const overdue = steps.filter((s) => s.overdue);
const next = steps.find((s) => !s.done);

const ACTIONS = {
  120: [
    'Start the renewal: agree the renewal approach (same programme, restructure, or go to market).',
    `Prepare the renewal information pack (exposure values, 5-year claims history, risk improvements). The broker needs it by ${fmtDate(addDays(expiry, -90))}.`,
  ],
  90: [
    'Send the renewal information pack to the broker now (target: 90 days before expiry).',
    `Ask the broker for a quote timetable; quotes are due by ${fmtDate(addDays(expiry, -45))}.`,
  ],
  60: [
    `Chase market quotes; they are due by ${fmtDate(addDays(expiry, -45))}.`,
    'Compare the proposed wording with the expiring one in the InsureGuard AI Analyser (deductibles, sub-limits, exclusions, claim notification period).',
  ],
  30: [
    'Finalise the terms now (target: 30 days before expiry).',
    `Get internal approval by ${fmtDate(addDays(expiry, -21))} and the cover note by ${fmtDate(addDays(expiry, -7))}.`,
    `Pay the premium before cover starts on ${fmtDate(addDays(expiry, 1))}. Under the Insurance Act, s. 64VB, there is no cover until the insurer receives the premium.`,
  ],
};
const actions = next
  ? ACTIONS[days] ?? [`Review the renewal; the policy expires in ${days} days.`]
  : ['All six checklist steps are done. Confirm the renewed policy documents have arrived and record the new term in InsureGuard.'];

const appUrl = String(config.appUrl || '').replace(/\/+$/, '');
const renewalLink = appUrl ? `${appUrl}/renewals#renewal-${row.policy_id}` : null;
const policyLink = appUrl ? `${appUrl}/policies/${row.policy_id}` : null;

const subject = `[InsureGuard] Renewal in ${days} days: ${row.policy_no} (${row.class_name}), expires ${fmtDate(expiry)}`;

const facts = [
  ['Policy', row.policy_no],
  ['Class', row.class_name],
  ['Insured', row.insured_entity],
  ['Lead insurer', row.lead_insurer || 'not recorded'],
  ['Broker', row.broker || 'direct'],
  ['Expiry date', fmtDate(expiry)],
  ['Days left', `${days} (as at ${fmtDate(today)})`],
  ['Current premium', row.latest_premium_fy ? `${crore(row.latest_premium_inr)} (${row.latest_premium_fy})` : 'not recorded'],
  ['Checklist', `${doneCount} of ${steps.length} steps done${next ? `; next: ${next.label}, target ${fmtDate(next.target)}` : '; complete'}`],
];

const text = [
  `Renewal alert: ${days} days to expiry`,
  '',
  ...facts.map(([k, v]) => `${k}: ${v}`),
  '',
  'What to do next:',
  ...actions.map((a, i) => `${i + 1}. ${a}`),
  ...(overdue.length ? ['', `Overdue checklist steps: ${overdue.map((s) => `${s.label} (target ${fmtDate(s.target)})`).join('; ')}`] : []),
  '',
  ...(renewalLink ? [`Renewal checklist: ${renewalLink}`, `Policy details: ${policyLink}`, ''] : []),
  `Automatic ${days}-day alert from InsureGuard. All data is synthetic.`,
].join('\n');

const html = `<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;color:#1f2937;line-height:1.45;max-width:640px">
<h2 style="margin:0 0 4px;color:#0b6e62">Renewal in ${days} days</h2>
<p style="margin:0 0 16px;color:#6b7280">${esc(row.policy_no)} &middot; ${esc(row.class_name)} &middot; expires ${esc(fmtDate(expiry))}</p>
<table cellpadding="6" style="border-collapse:collapse;font-size:14px;margin-bottom:16px">
${facts.map(([k, v]) => `<tr><td style="color:#6b7280;border-bottom:1px solid #e5e7eb;white-space:nowrap">${esc(k)}</td><td style="border-bottom:1px solid #e5e7eb"><strong>${esc(v)}</strong></td></tr>`).join('\n')}
</table>
<h3 style="margin:0 0 6px;font-size:15px">What to do next</h3>
<ol style="margin:0 0 16px;padding-left:20px;font-size:14px">${actions.map((a) => `<li>${esc(a)}</li>`).join('')}</ol>
${overdue.length ? `<p style="padding:8px 12px;background:#fff1f0;border-left:3px solid #ff6b5e;font-size:14px"><strong>Overdue checklist steps:</strong> ${esc(overdue.map((s) => `${s.label} (target ${fmtDate(s.target)})`).join('; '))}</p>` : ''}
${renewalLink ? `<p style="font-size:14px"><a href="${esc(renewalLink)}">Open the renewal checklist</a> &middot; <a href="${esc(policyLink)}">Policy details</a></p>` : ''}
<p style="font-size:12px;color:#9ca3af">Automatic ${days}-day alert from InsureGuard. All data is synthetic.</p>
</body></html>`;

return {
  to: String(config.alertTo).trim(),
  from: String(config.alertFrom || '').trim(),
  subject,
  text,
  html,
  policyId: row.policy_id,
  alertType: row.alert_type,
  dueDate: row.due_date,
};
}

// Skip anything that is not a due-renewal row (for example an empty result).
return $input.all()
  .map((item) => item.json)
  .filter((row) => row && row.policy_id && row.period_end && row.due_date)
  .map((row) => ({ json: buildEmail(row) }));
