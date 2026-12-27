// Wording and layout of the automatic emails. Edit the text here.
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

const MESSAGES = {
  birthday: (name, firm) => ({
    subject: `Happy Birthday, ${name}!`, title: 'Happy Birthday!', accent: '#b9812f', closing: 'With warm regards,',
    paragraphs: [
      `On behalf of everyone at ${firm}, we wish you a very happy birthday.`,
      'Your commitment, professionalism and positive spirit make a real difference to our team and to the clients we serve. Thank you for all that you do.',
      'May the year ahead bring you good health, happiness and continued success, both personally and professionally. Have a wonderful day!',
    ] }),
  staff: (name, firm) => ({
    subject: `Welcome to ${firm}, ${name}!`, title: 'Welcome to the team', accent: '#1b7f79', closing: 'With warm regards,',
    paragraphs: [
      `A warm welcome to ${firm}. We are delighted to have you with us.`,
      'You are joining a team that values integrity, accuracy, confidentiality and continuous learning. We are confident that your skills will strengthen our work, and we look forward to supporting your professional growth.',
      'Your office account has been created, and the office will share your sign-in details with you separately. Please feel free to approach any of us as you settle in.',
      'We wish you a rewarding and successful journey with us.',
    ] }),
  client: (name, firm) => ({
    subject: `Welcome to ${firm}`, title: 'Thank you for your trust', accent: '#145886', closing: 'With regards,',
    paragraphs: [
      `Thank you for choosing ${firm}. We are pleased to welcome you and value the confidence you have placed in us.`,
      'We are committed to serving you with professional care, timely communication and strict confidentiality.',
      'To help us serve you well, please share documents and information in good time, and let us know promptly if you receive any notice or communication from a government department.',
      'For any assistance, simply reply to this email and our team will be glad to help. We look forward to a long and successful association.',
    ] }),
};

const DOCUMENTS = {
  quote: (d, firm) => ({ subject: `Quotation ${d.number} from ${firm}`, title: 'Our quotation', facts: [['Quotation no.', d.number], ['Total including GST', d.total], ['Valid until', d.due]],
    paragraphs: ['Thank you for your enquiry. Please find attached our quotation for the professional services you asked about.'], after: ['To accept, simply reply to this email. We will be glad to answer any question about the scope or the fee.'] }),
  invoice: (d, firm) => ({ subject: `Invoice ${d.number} from ${firm}`, title: 'Your invoice', facts: [['Invoice no.', d.number], ['Invoice total', d.total], ['Due date', d.due]],
    paragraphs: ['Please find attached our tax invoice for services rendered.'], after: ['Bank details are given on the invoice. If you deduct TDS, kindly share the details along with your payment. Thank you for your continued trust.'] }),
  receipt: (d, firm) => ({ subject: `Receipt ${d.number} from ${firm}`, title: 'Thank you for your payment', facts: [['Receipt no.', d.number], ['Amount received', d.total], ['Date', d.date]],
    paragraphs: ['We acknowledge your payment with thanks. The receipt is attached for your records.'], after: [] }),
  credit: (d, firm) => ({ subject: `Credit note ${d.number} from ${firm}`, title: 'Your credit note', facts: [['Credit note no.', d.number], ['Amount credited', d.total], ['Date', d.date]],
    paragraphs: ['Please find attached our credit note. It reduces the amount payable on the invoice mentioned in it.'], after: ['Please make the matching adjustment in your books and GST records, where it applies.'] }),
  reminder: (d, firm) => ({ subject: `Payment reminder: invoice ${d.number}`, title: 'A gentle reminder', facts: [['Invoice no.', d.number], ['Balance due', d.total], ['Due date', d.due]],
    paragraphs: ['This is a gentle reminder that the invoice below appears to be unpaid in our records. A copy is attached for your reference.'], after: ['If you have already made the payment, please ignore this message and share the payment details so that we can update our records.'] }),
};

const SERIF = "Georgia,'Times New Roman',serif", SANS = "'Segoe UI',Calibri,Arial,sans-serif";

/** Returns { subject, text, html }. Layout uses tables and inline styles because Outlook and Gmail need them. */
export function compose(kind, name, firm, doc) {
  const m = doc ? { accent: '#145886', closing: 'With regards,', ...DOCUMENTS[kind](doc, firm.name) } : MESSAGES[kind](name, firm.name), greeting = `Dear ${name},`;
  const facts = m.facts ?? [], after = m.after ?? [];
  const paragraph = (p) => `<p style="margin:0 0 16px">${esc(p)}</p>`;
  const contact = [firm.address?.replace(/\s*\n\s*/g, ', '), firm.phone && `Phone: ${firm.phone}`, firm.email && `Email: ${firm.email}`].filter(Boolean);
  const text = [greeting, ...m.paragraphs, facts.map(([k, v]) => `${k}: ${v}`).join('\n'), ...after, `${m.closing}\nTeam ${firm.name}`, contact.join('\n')].filter(Boolean).join('\n\n');
  const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(m.subject)}</title></head>
<body style="margin:0;padding:0;background:#eef2f6">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef2f6"><tr><td align="center" style="padding:28px 12px">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#ffffff;border:1px solid #dbe3ec">
<tr><td style="height:5px;background:${m.accent};font-size:0;line-height:0">&nbsp;</td></tr>
<tr><td style="padding:26px 40px 0;font-family:${SERIF};font-size:18px;color:#0d3452;font-weight:bold">${esc(firm.name)}</td></tr>
<tr><td style="padding:22px 40px 20px;font-family:${SERIF};font-size:30px;line-height:38px;color:${m.accent}">${esc(m.title)}</td></tr>
<tr><td style="padding:0 40px;font-family:${SANS};font-size:16px;line-height:26px;color:#2b3b48">
<p style="margin:0 0 16px">${esc(greeting)}</p>
${m.paragraphs.map(paragraph).join('\n')}
${facts.length ? `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 18px;border-top:1px solid #dbe3ec">${facts.map(([k, v]) => `<tr><td style="padding:9px 0;border-bottom:1px solid #dbe3ec;color:#526473">${esc(k)}</td><td align="right" style="padding:9px 0;border-bottom:1px solid #dbe3ec;font-weight:600">${esc(v)}</td></tr>`).join('')}</table>` : ''}
${after.map(paragraph).join('\n')}
</td></tr>
<tr><td style="padding:8px 40px 32px;font-family:${SANS};font-size:16px;line-height:28px;color:#2b3b48">${esc(m.closing)}<br>
<span style="font-family:${SERIF};font-size:19px;color:#0d3452;font-weight:bold">Team ${esc(firm.name)}</span></td></tr>
${contact.length ? `<tr><td style="padding:16px 40px;background:#f5f8fb;border-top:1px solid #dbe3ec;font-family:${SANS};font-size:13px;line-height:20px;color:#526473">${contact.map(esc).join('<br>')}</td></tr>` : ''}
</table></td></tr></table></body></html>`;
  return { subject: m.subject, text, html };
}
