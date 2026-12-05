// n8n Code node "Build draft claim" (mode: Run Once for All Items).
// Input: one row per email from "Match policy"; the paired AI extraction comes
// from "Extract incident (AI API)" and the email from "Prepare email".
// Output, per email:
//   ready = true  -> fields for "Save draft claim", and the approval email
//   ready = false -> an email saying what needs a person (no claim is saved)
// Emails already turned into a draft (same Message-ID) are dropped.
//
// notification deadline = date of loss + notification days of the matched policy.
//
// SAFETY: every email goes to Config.reviewTo only. The intimation is a draft
// inside that email; this workflow never writes to an insurer or broker.
const config = $('Config').first().json;
const reviewTo = String(config.reviewTo || '').trim();
if (!reviewTo.includes('@')) {
  throw new Error('Set reviewTo (your address, for draft intimations to approve) in the Config node.');
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const ISO = /^\d{4}-\d{2}-\d{2}$/;
const toUtc = (iso) => { const [y, m, d] = iso.split('-').map(Number); return Date.UTC(y, m - 1, d); };
const validIso = (iso) => typeof iso === 'string' && ISO.test(iso) && new Date(toUtc(iso)).toISOString().slice(0, 10) === iso;
const addDays = (iso, days) => new Date(toUtc(iso) + days * 86400000).toISOString().slice(0, 10);
const daysBetween = (a, b) => Math.round((toUtc(b) - toUtc(a)) / 86400000);
const fmtDate = (iso) => { const [y, m, d] = iso.split('-').map(Number); return `${d} ${MONTHS[m - 1]} ${y}`; };
const todayIst = () => new Date(Date.now() + 330 * 60000).toISOString().slice(0, 10);
const crore = (rupees) => {
  const cr = Number(rupees) / 1e7;
  return `INR ${cr.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} crore`;
};
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const hash = (s) => {
  let h = 5381;
  for (const ch of String(s)) h = ((h * 33) ^ ch.codePointAt(0)) >>> 0;
  return h.toString(16).padStart(8, '0');
};

const today = validIso(String(config.asOf || '').trim()) ? String(config.asOf).trim() : todayIst();
const defaultDays = Number.parseInt(String(config.defaultNotificationDays || '').trim(), 10);
const appUrl = String(config.appUrl || '').replace(/\/+$/, '');
const from = String(config.reviewFrom || reviewTo).trim();

const FIELDS = [
  ['date_of_loss', 'Date of loss'],
  ['location', 'Location'],
  ['cause', 'Cause'],
  ['description', 'Description'],
  ['estimated_loss', 'Estimated loss'],
  ['policy_reference', 'Policy quoted'],
];
const shown = (name, item) => {
  if (!item || item.value === null || item.value === undefined || item.value === '') return 'not stated';
  if (name === 'date_of_loss') return validIso(item.value) ? fmtDate(item.value) : String(item.value);
  if (name === 'estimated_loss') return `${crore(item.value)} (preliminary)`;
  return String(item.value);
};

function build(match, ai, email, index) {
  const problems = [];
  const value = (name) => (ai[name] && ai[name].value !== null && ai[name].value !== undefined && ai[name].value !== '' ? ai[name].value : null);
  const dateOfLoss = validIso(value('date_of_loss')) ? value('date_of_loss') : null;

  if (!value('policy_reference')) problems.push('The email does not quote a policy number, so no policy could be matched.');
  else if (!match.policy_id) problems.push(`No policy in the register has the number ${match.policy_reference}.`);
  if (!dateOfLoss) problems.push('The email does not give a date of loss that can be fixed to one day.');
  if (match.policy_id && dateOfLoss && !match.covers_loss_date) {
    problems.push(`The date of loss ${fmtDate(dateOfLoss)} is outside the policy period (${fmtDate(match.period_start)} to ${fmtDate(match.period_end)}).`);
  }

  let days = match.notification_days === null || match.notification_days === undefined ? null : Number(match.notification_days);
  let basis = match.notification_basis || null;
  if (match.policy_id && days === null) {
    if (defaultDays >= 1 && defaultDays <= 365) {
      days = defaultDays;
      basis = 'DEFAULT from the n8n Config node: no notification period is recorded for this policy; check the wording';
    } else {
      problems.push(`No claim notification period is recorded for ${match.policy_no}. Add it to the policy or set defaultNotificationDays in Config.`);
    }
  }
  for (const [name, label] of FIELDS) {
    if (ai[name] && ai[name].provenance_check === 'not_found') problems.push(`${label}: the AI quote was not found in the email; check it by hand.`);
  }

  const ready = Boolean(match.policy_id && dateOfLoss && match.covers_loss_date && days !== null);
  // Provenance-check failures are warnings when everything else is in place:
  // the draft is still saved, and the approval email lists them.
  const blocking = problems.filter((p) => !p.includes('AI quote was not found'));
  const warnings = [...(ai.warnings || []), ...problems.filter((p) => p.includes('AI quote was not found'))];

  const deadline = ready ? addDays(dateOfLoss, days) : null;
  const daysLeft = deadline ? daysBetween(today, deadline) : null;
  const urgency = deadline === null ? '' : daysLeft < 0 ? `OVERDUE by ${-daysLeft} day${daysLeft === -1 ? '' : 's'}` : daysLeft <= 3 ? `URGENT: ${daysLeft} day${daysLeft === 1 ? '' : 's'} left` : `${daysLeft} days left`;
  const claimNo = ready ? `DRAFT/${match.class_code || 'X'}/${dateOfLoss.replace(/-/g, '')}/${hash(email.message_id)}` : null;

  // Values with their source, in the shape claims.ai_extraction requires.
  const aiExtraction = {};
  for (const [name] of FIELDS) {
    const item = ai[name];
    if (!item || value(name) === null || !String(item.source_text || '').trim()) continue;
    aiExtraction[name] = {
      value: item.value,
      source_clause: item.source_text,
      page: 1,
      provenance_check: item.provenance_check || null,
      ...(item.as_written ? { as_written: item.as_written } : {}),
    };
  }

  const facts = FIELDS.map(([name, label]) => ({ label, value: shown(name, ai[name]), quote: ai[name]?.source_text || '', check: ai[name]?.provenance_check || '' }));
  const emailFacts = [
    ['From', email.sender || 'not given'],
    ['Sent', email.sent_at || 'not given'],
    ['Subject', email.subject || '(no subject)'],
  ];

  if (!ready) {
    const subject = `[InsureGuard] Incident email needs manual review: ${email.subject || '(no subject)'}`;
    const text = [
      'An incident report email could not be turned into a draft claim. Nothing was saved and nothing was sent to any insurer.',
      '',
      'What needs attention:',
      ...blocking.map((p, i) => `${i + 1}. ${p}`),
      '',
      'Incident email:',
      ...emailFacts.map(([k, v]) => `  ${k}: ${v}`),
      '',
      'What the AI read from it (check against the email):',
      ...facts.map((f) => `  ${f.label}: ${f.value}${f.quote ? `  [source: "${f.quote}"]` : ''}`),
      ...(warnings.length ? ['', 'Warnings:', ...warnings.map((w) => `  - ${w}`)] : []),
      '',
      'Next step: open a claim by hand in InsureGuard, or reply to the sender for the missing details.',
      '',
      'Automatic message from the InsureGuard incident intake workflow. All data is synthetic.',
    ].join('\n');
    const html = `<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;color:#1f2937;line-height:1.45;max-width:680px">
<h2 style="margin:0 0 8px;color:#b45309">Incident email needs manual review</h2>
<p style="padding:8px 12px;background:#fff7ed;border-left:3px solid #f59e0b;font-size:14px">Nothing was saved and nothing was sent to any insurer.</p>
<h3 style="font-size:15px;margin:16px 0 6px">What needs attention</h3>
<ol style="font-size:14px;padding-left:20px">${blocking.map((p) => `<li>${esc(p)}</li>`).join('')}</ol>
${factsTable(emailFacts.map(([k, v]) => ({ label: k, value: v })))}
<h3 style="font-size:15px;margin:16px 0 6px">What the AI read (check against the email)</h3>
${factsTable(facts)}
${warnings.length ? `<p style="font-size:13px;color:#92400e"><strong>Warnings:</strong> ${esc(warnings.join(' '))}</p>` : ''}
<p style="font-size:12px;color:#9ca3af">Automatic message from the InsureGuard incident intake workflow. All data is synthetic.</p>
</body></html>`;
    return { ready: false, to: reviewTo, from, subject, text, html, problems: blocking, index };
  }

  const lead = match.lead_insurer || 'the lead insurer';
  const via = match.broker ? ` (through ${match.broker})` : '';
  const estimate = value('estimated_loss');
  const letter = [
    `Subject: Intimation of loss under policy ${match.policy_no}: ${value('cause') || 'loss'} on ${fmtDate(dateOfLoss)}`,
    '',
    `To: The Claims Department, ${lead}${via}`,
    '',
    'Dear Sir or Madam,',
    '',
    `We hereby give notice of a loss under ${match.class_name} policy ${match.policy_no} issued to ${match.insured_entity}.`,
    '',
    `Date of loss: ${fmtDate(dateOfLoss)}`,
    `Location: ${value('location') || 'to be confirmed'}`,
    `Cause: ${value('cause') || 'to be confirmed'}`,
    `Description: ${value('description') || 'to be confirmed'}`,
    `Preliminary estimate of loss: ${estimate !== null ? `${crore(estimate)}, subject to survey and adjustment` : 'not yet available'}`,
    '',
    'Please appoint a surveyor and let us know what information and documents you need. We will preserve the damaged property and take all reasonable steps to minimise the loss.',
    '',
    'This notice is given without prejudice to our rights under the policy.',
    '',
    'Yours faithfully,',
    `Risk Cell, ${match.insured_entity}`,
  ].join('\n');

  const subject = `[InsureGuard] APPROVAL NEEDED: draft intimation ${match.policy_no}, notify insurer by ${fmtDate(deadline)} (${urgency})`;
  const policyLink = appUrl ? `${appUrl}/policies/${match.policy_id}` : null;
  const deadlineLine = `Notify the insurer by ${fmtDate(deadline)} (${urgency}). Date of loss ${fmtDate(dateOfLoss)} + ${days} days; source: ${basis}${match.notification_source_clause ? `, "${match.notification_source_clause}" (page ${match.notification_source_page})` : ''}.`;

  const text = [
    'DRAFT FOR YOUR APPROVAL. Nothing has been sent to the insurer or the broker.',
    'Check every fact against the incident email. If it is right, send the intimation below yourself.',
    '',
    `Draft claim: ${claimNo} (status Draft)`,
    `Policy: ${match.policy_no} (${match.class_name}), ${match.insured_entity}`,
    `Lead insurer: ${lead}${match.broker ? `; broker: ${match.broker}` : ''}`,
    deadlineLine,
    '',
    'What the AI read from the email (with its source):',
    ...facts.map((f) => `  ${f.label}: ${f.value}${f.quote ? `  [source: "${f.quote}"${f.check === 'verified' ? '' : ', NOT FOUND in the email'}]` : ''}`),
    ...(warnings.length ? ['', 'Warnings:', ...warnings.map((w) => `  - ${w}`)] : []),
    '',
    'Incident email:',
    ...emailFacts.map(([k, v]) => `  ${k}: ${v}`),
    '',
    '----- DRAFT INTIMATION (not sent) -----',
    letter,
    '----- END OF DRAFT -----',
    '',
    ...(policyLink ? [`Policy details: ${policyLink}`, ''] : []),
    'Automatic message from the InsureGuard incident intake workflow. AI output must be checked against the original email. All data is synthetic.',
  ].join('\n');

  const html = `<!doctype html><html><body style="font-family:Arial,Helvetica,sans-serif;color:#1f2937;line-height:1.45;max-width:680px">
<p style="padding:10px 12px;background:#fff1f0;border-left:4px solid #ff6b5e;font-size:14px;margin:0 0 12px"><strong>Draft for your approval.</strong> Nothing has been sent to the insurer or the broker. Check every fact against the incident email, then send the intimation yourself.</p>
<h2 style="margin:0 0 4px;color:#0b6e62">Notify ${esc(lead)} by ${esc(fmtDate(deadline))}</h2>
<p style="margin:0 0 16px;font-size:15px"><strong style="color:${daysLeft <= 3 ? '#b91c1c' : '#0b6e62'}">${esc(urgency)}</strong></p>
${factsTable([
    { label: 'Draft claim', value: `${claimNo} (Draft)` },
    { label: 'Policy', value: `${match.policy_no} (${match.class_name})` },
    { label: 'Insured', value: match.insured_entity },
    { label: 'Lead insurer', value: lead },
    { label: 'Broker', value: match.broker || 'direct' },
    { label: 'Deadline basis', value: `${fmtDate(dateOfLoss)} + ${days} days (${basis})` },
    ...(match.notification_source_clause ? [{ label: 'Notification clause', value: match.notification_source_clause, quote: `page ${match.notification_source_page}` }] : []),
  ])}
<h3 style="font-size:15px;margin:16px 0 6px">What the AI read from the email</h3>
${factsTable(facts)}
${warnings.length ? `<p style="font-size:13px;color:#92400e"><strong>Warnings:</strong> ${esc(warnings.join(' '))}</p>` : ''}
<h3 style="font-size:15px;margin:16px 0 6px">Draft intimation (not sent)</h3>
<pre style="white-space:pre-wrap;font-family:inherit;font-size:14px;background:#f9fafb;border:1px dashed #9ca3af;padding:12px">${esc(letter)}</pre>
${factsTable(emailFacts.map(([k, v]) => ({ label: k, value: v })))}
${policyLink ? `<p style="font-size:14px"><a href="${esc(policyLink)}">Policy details</a></p>` : ''}
<p style="font-size:12px;color:#9ca3af">Automatic message from the InsureGuard incident intake workflow. AI output must be checked against the original email. All data is synthetic.</p>
</body></html>`;

  return {
    ready: true,
    index,
    to: reviewTo,
    from,
    subject,
    text,
    html,
    // Fields for "Save draft claim"
    claimNo,
    policyId: match.policy_id,
    dateOfLoss,
    cause: value('cause') || '',
    location: value('location') || '',
    description: value('description') || '',
    estimatedLoss: estimate === null ? '' : String(estimate),
    notificationDays: days,
    notificationBasis: basis,
    notificationDeadline: deadline,
    daysLeft,
    sourceRef: email.message_id,
    aiExtraction: JSON.stringify(aiExtraction),
  };
}

function factsTable(rows) {
  return `<table cellpadding="6" style="border-collapse:collapse;font-size:14px;margin-bottom:12px;width:100%">${rows
    .map((r) => `<tr><td style="color:#6b7280;border-bottom:1px solid #e5e7eb;white-space:nowrap;vertical-align:top">${esc(r.label)}</td><td style="border-bottom:1px solid #e5e7eb"><strong>${esc(r.value)}</strong>${r.quote ? `<br><span style="color:#6b7280;font-size:12px">Source: &ldquo;${esc(r.quote)}&rdquo;${r.check && r.check !== 'verified' ? ' <strong style="color:#b91c1c">(not found in the email)</strong>' : ''}</span>` : ''}</td></tr>`)
    .join('')}</table>`;
}

const out = [];
$input.all().forEach((item, i) => {
  const match = item.json;
  if (match.existing_claim_no) return; // this email was already drafted
  const ai = $('Extract incident (AI API)').itemMatching(i).json;
  const email = $('Prepare email').itemMatching(i).json;
  out.push({ json: build(match, ai, email, i) });
});
return out;
