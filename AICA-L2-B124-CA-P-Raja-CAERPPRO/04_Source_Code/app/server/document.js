// The printed look of quotations, tax invoices and receipts (A4).
import { STATES, inWords, localTax, rupees } from './gst.js';

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const lines = (s) => esc(s).replace(/\r?\n/g, '<br>');
export const dmy = (d) => (d ? d.split('-').reverse().join('-') : '');
const row = (label, value) => (value ? `<tr><td class="l">${esc(label)}</td><td>${esc(value)}</td></tr>` : '');

const CSS = `@page{size:A4;margin:14mm 14mm 16mm}*{box-sizing:border-box}body{margin:0;font:10.5pt/1.45 'Segoe UI','Nirmala UI',Calibri,Arial,sans-serif;color:#1c2a35}
h1,h2{font-family:Georgia,'Times New Roman',serif;margin:0;font-weight:bold}h1{font-size:19pt;color:#0d3452}h2{font-size:15pt;color:#145886}
table{width:100%;border-collapse:collapse}td,th{vertical-align:top;text-align:left}.head td{padding-bottom:10px}.logo{width:90px}.logo img{max-width:78px;max-height:70px}
.right{text-align:right!important}.nowrap{white-space:nowrap}.muted{color:#55656f;font-size:9.5pt}.title{border-top:2.5px solid #145886;border-bottom:1px solid #c9d5df;padding:8px 0;display:flex;justify-content:space-between;align-items:center}
.parties{margin:12px 0}.parties>tbody>tr>td{width:50%;padding-right:18px}.meta td{padding:1.5px 0}.meta .l{color:#55656f;width:42%}
.items{margin-top:6px}.items th{background:#145886;color:#fff;font-weight:600;font-size:9.5pt;padding:6px 7px;-webkit-print-color-adjust:exact;print-color-adjust:exact}.items td{padding:7px;border-bottom:1px solid #dbe3ea}.items tr{break-inside:avoid}
.sum{width:52%;margin:8px 0 0 auto;break-inside:avoid}.sum td{padding:3px 7px}.sum .total td{border-top:2px solid #145886;font-weight:bold;font-size:12pt;padding-top:6px}
.words{margin:10px 0;padding:7px 10px;background:#f0f5f9;-webkit-print-color-adjust:exact;print-color-adjust:exact}.foot{margin-top:16px;break-inside:avoid}.foot>tbody>tr>td{width:55%;padding-right:18px}
.sign{text-align:right!important;padding-top:4px}.sign div{height:52px}.stamp{color:#a32920;border:2px solid #a32920;padding:2px 12px;font-weight:bold;letter-spacing:.08em}`;

function page(title, firm, stamp, body, sign = true) {
  const contact = [firm.phone && `Phone: ${firm.phone}`, firm.email && `Email: ${firm.email}`, firm.website].filter(Boolean).join('  |  ');
  const ids = [firm.gstin && `GSTIN: ${firm.gstin}`, firm.pan && `PAN: ${firm.pan}`, firm.registration_no && `Firm Reg. No.: ${firm.registration_no}`].filter(Boolean).join('  |  ');
  return `<!doctype html><html lang="en-IN"><head><meta charset="utf-8"><title>${esc(title)}</title><style>${CSS}</style></head><body>
<table class="head"><tr>${firm.logo ? `<td class="logo"><img alt="" src="data:image/jpeg;base64,${esc(firm.logo)}"></td>` : ''}
<td><h1>${esc(firm.name)}</h1><div>${lines(firm.address)}</div><div class="muted">${esc(contact)}</div><div class="muted">${esc(ids)}</div></td></tr></table>
<div class="title"><h2>${esc(title)}</h2>${stamp ? `<span class="stamp">${esc(stamp)}</span>` : ''}</div>
${body}
${sign ? `<table class="foot"><tr><td></td><td class="sign">For <b>${esc(firm.name)}</b><div></div>${esc(firm.signatory || 'Authorised Signatory')}${firm.signatory_title ? `<br><span class="muted">${esc(firm.signatory_title)}</span>` : ''}</td></tr></table>` : ''}
</body></html>`;
}

const TITLES = (intra, pos) => (intra ? ['CGST', localTax(pos)] : ['IGST']);
export function creditHtml(n, firm, client) {
  const intra = !n.igst, taxes = intra ? [n.cgst, n.sgst] : [n.igst];
  return page('Credit Note', firm, n.status === 'Cancelled' ? 'CANCELLED' : '', `
<table class="parties"><tr><td><span class="muted">To</span><br><b>${esc(client.legal_name)}</b>${client.address ? `<br>${lines(client.address)}` : ''}${client.state ? `<br>${esc(client.state)}` : ''}<br>GSTIN: ${esc(n.client_gstin || 'Unregistered')}</td>
<td><table class="meta">${row('Credit note no.', n.note_no)}${row('Date', dmy(n.date))}${row('Against invoice', n.invoice_no)}${row('Invoice date', dmy(n.invoice_date))}${row('Place of supply', `${STATES[n.pos_code] ?? ''} (${n.pos_code})`)}${row('Reason', n.reason)}</table></td></tr></table>
<table class="items"><thead><tr><th>#</th><th>Description</th><th>SAC</th><th class="right">GST</th><th class="right">Value credited (₹)</th></tr></thead><tbody>
${n.lines.map((l, i) => `<tr><td>${i + 1}</td><td>${lines(l.description)}</td><td>${esc(l.sac)}</td><td class="right">${l.rate}%</td><td class="right nowrap">${rupees(l.amount)}</td></tr>`).join('')}</tbody></table>
<table class="sum"><tr><td>Taxable value</td><td class="right">${rupees(n.taxable)}</td></tr>${TITLES(intra, n.pos_code).map((t, i) => `<tr><td>${t}</td><td class="right">${rupees(taxes[i])}</td></tr>`).join('')}
${n.reimbursement ? `<tr><td>Reimbursements</td><td class="right">${rupees(n.reimbursement)}</td></tr>` : ''}${n.round_off ? `<tr><td>Round off</td><td class="right">${rupees(n.round_off)}</td></tr>` : ''}<tr class="total"><td>Total credited</td><td class="right">₹ ${rupees(n.total)}</td></tr></table>
<div class="words">${esc(inWords(n.total))}</div>${n.notes ? `<p>${lines(n.notes)}</p>` : ''}`);
}

export function advanceHtml(r, firm, client) {
  const t = r.advance_tax, intra = !t.igst, taxes = intra ? [t.cgst, t.sgst] : [t.igst];
  return page('Receipt Voucher', firm, r.status === 'Cancelled' ? 'CANCELLED' : 'ADVANCE', `
<table class="parties"><tr><td><span class="muted">Received with thanks from</span><br><b>${esc(client.legal_name)}</b>${client.address ? `<br>${lines(client.address)}` : ''}<br>GSTIN: ${esc((client.gstins ? JSON.parse(client.gstins)[0] : '') || 'Unregistered')}</td>
<td><table class="meta">${row('Receipt no.', r.receipt_no)}${row('Date', dmy(r.date))}${row('Mode', r.mode)}${row('Reference', r.reference)}${row('Place of supply', `${STATES[r.pos_code] ?? ''} (${r.pos_code})`)}${row('Tax on reverse charge', 'No')}</table></td></tr></table>
<table class="items"><thead><tr><th>Advance for</th><th class="right">Value (₹)</th><th class="right">GST</th>${TITLES(intra, r.pos_code).map((x) => `<th class="right">${x} (₹)</th>`).join('')}<th class="right">Advance (₹)</th></tr></thead><tbody>
<tr><td>${esc(r.purpose || 'Professional services')}</td><td class="right">${rupees(t.taxable)}</td><td class="right">${t.rate}%</td>${taxes.map((x) => `<td class="right">${rupees(x)}</td>`).join('')}<td class="right">${rupees(r.advance)}</td></tr></tbody></table>
<table class="sum">${r.tds ? `<tr><td>TDS deducted by you</td><td class="right">${rupees(r.tds)}</td></tr>` : ''}<tr class="total"><td>Amount received</td><td class="right">₹ ${rupees(r.amount)}</td></tr></table>
<div class="words">${esc(inWords(r.amount))}</div><p>This advance includes GST and will be set off against your invoice.</p>`);
}

export function payslipHtml(s, firm) {
  const cut = [['Provident fund', s.pf], ['ESI', s.esi], ['Professional tax', s.pt], ['Income tax (TDS)', s.tds], ['Advance recovered', s.advance]].filter(([, n]) => n), month = new Date(s.month + '-01T00:00:00Z').toLocaleDateString('en-IN', { month: 'long', year: 'numeric', timeZone: 'UTC' });
  return page('Payslip', { ...firm, gstin: '' }, '', `
<table class="parties"><tr><td><span class="muted">Employee</span><br><b>${esc(s.name)}</b>${s.code ? `<br>Code: ${esc(s.code)}` : ''}</td><td><table class="meta">${row('Month', month)}${row('Paid on', dmy(s.paid_on))}${row('Mode', s.mode)}${row('Reference', s.reference)}</table></td></tr></table>
<table class="items"><thead><tr><th>Particulars</th><th class="right">Amount (₹)</th></tr></thead><tbody><tr><td>Gross salary</td><td class="right">${rupees(s.gross)}</td></tr>${cut.map(([l, n]) => `<tr><td>Less: ${l}</td><td class="right">${rupees(n)}</td></tr>`).join('')}</tbody></table>
<table class="sum"><tr class="total"><td>Net pay</td><td class="right">₹ ${rupees(s.net)}</td></tr></table><div class="words">${esc(inWords(s.net))}</div>
${s.employer_pf || s.employer_esi ? `<p class="muted">Paid by the employer in addition: ${[s.employer_pf && `PF ₹ ${rupees(s.employer_pf)}`, s.employer_esi && `ESI ₹ ${rupees(s.employer_esi)}`].filter(Boolean).join(', ')}.</p>` : ''}`);
}

function bank(firm) {
  if (!firm.bank_account_no && !firm.upi_id) return '';
  return `<b>Bank details for payment</b><table class="meta">${row('Account name', firm.bank_account_name || firm.name)}${row('Bank', [firm.bank_name, firm.bank_branch].filter(Boolean).join(', '))}${row('Account no.', firm.bank_account_no)}${row('Account type', firm.bank_account_type)}${row('IFSC', firm.bank_ifsc)}${row('UPI ID', firm.upi_id)}</table>`;
}

export function quoteHtml(q, firm) {
  const gst = q.lines.reduce((n, l) => n + l.cgst + l.sgst + l.igst, 0);
  return page('Quotation', firm, q.status === 'Draft' ? 'DRAFT' : '', `
<table class="parties"><tr><td><span class="muted">To</span><br><b>${esc(q.name)}</b>${q.contact_name ? `<br>Attn: ${esc(q.contact_name)}` : ''}${q.address ? `<br>${lines(q.address)}` : ''}</td>
<td><table class="meta">${row('Quotation no.', q.quote_no)}${row('Date', dmy(q.date))}${row('Valid until', dmy(q.valid_until))}</table></td></tr></table>
<p>Thank you for your enquiry. We are pleased to submit our professional fee quotation for the following services.</p>
<table class="items"><thead><tr><th>#</th><th>Service</th><th class="nowrap">SAC</th><th class="right">GST</th><th class="right">Fee (₹)</th></tr></thead><tbody>
${q.lines.map((l, i) => `<tr><td>${i + 1}</td><td>${lines(l.description)}</td><td>${esc(l.sac)}</td><td class="right">${l.rate}%</td><td class="right nowrap">${rupees(l.amount)}</td></tr>`).join('')}</tbody></table>
<table class="sum"><tr><td>Professional fee</td><td class="right">${rupees(q.taxable)}</td></tr><tr><td>GST</td><td class="right">${rupees(gst)}</td></tr>
${q.round_off ? `<tr><td>Round off</td><td class="right">${rupees(q.round_off)}</td></tr>` : ''}<tr class="total"><td>Total</td><td class="right">₹ ${rupees(q.total)}</td></tr></table>
<div class="words">${esc(inWords(q.total))}</div>
${firm.quote_terms ? `<p><b>Terms</b><br>${lines(firm.quote_terms)}</p>` : ''}
<p>To accept, please reply to our email or contact our office.</p>`);
}

export function invoiceHtml(v, firm, client) {
  const intra = v.cgst > 0 || v.pos_code === firm.gstin?.slice(0, 2), sgst = localTax(v.pos_code);
  const fees = v.lines.filter((l) => l.kind !== 'reimbursement'), extra = v.lines.filter((l) => l.kind === 'reimbursement');
  const stamp = v.status === 'Draft' ? 'DRAFT' : v.status === 'Cancelled' ? 'CANCELLED' : '';
  const span = intra ? 7 : 6;
  return page('Tax Invoice', firm, stamp, `
<table class="parties"><tr><td><span class="muted">Bill to</span><br><b>${esc(client.legal_name)}</b>${client.trade_name && client.trade_name !== client.legal_name ? `<br>${esc(client.trade_name)}` : ''}
${client.address ? `<br>${lines(client.address)}` : ''}${client.state ? `<br>${esc(client.state)}` : ''}<br>GSTIN: ${esc(v.client_gstin || 'Unregistered')}${client.pan ? `<br>PAN: ${esc(client.pan)}` : ''}</td>
<td><table class="meta">${row('Invoice no.', v.invoice_no || 'Given when finalised')}${row('Invoice date', dmy(v.date))}${row('Due date', dmy(v.due_date))}${row('Place of supply', `${STATES[v.pos_code] ?? ''} (${v.pos_code})`)}${row('Tax on reverse charge', 'No')}</table></td></tr></table>
<table class="items"><thead><tr><th>#</th><th>Description of service</th><th>SAC</th><th class="right">Taxable (₹)</th>${intra ? `<th class="right">CGST (₹)</th><th class="right">${sgst} (₹)</th>` : '<th class="right">IGST (₹)</th>'}<th class="right">Amount (₹)</th></tr></thead><tbody>
${fees.map((l, i) => { const tax = (amount, rate) => `<td class="right nowrap">${rupees(amount)}<br><span class="muted">${rate}%</span></td>`;
    return `<tr><td>${i + 1}</td><td>${lines(l.description)}</td><td>${esc(l.sac)}</td><td class="right nowrap">${rupees(l.amount)}</td>${intra ? tax(l.cgst, l.rate / 2) + tax(l.sgst, l.rate / 2) : tax(l.igst, l.rate)}<td class="right nowrap">${rupees(l.amount + l.cgst + l.sgst + l.igst)}</td></tr>`; }).join('')}
${extra.length ? `<tr><td colspan="${span}"><b>Reimbursement of expenses paid on your behalf (pure agent, no GST)</b></td></tr>${extra.map((l) => `<tr><td></td><td colspan="${span - 2}">${lines(l.description)}</td><td class="right nowrap">${rupees(l.amount)}</td></tr>`).join('')}` : ''}</tbody></table>
<table class="sum"><tr><td>Taxable value</td><td class="right">${rupees(v.taxable)}</td></tr>
${intra ? `<tr><td>CGST</td><td class="right">${rupees(v.cgst)}</td></tr><tr><td>${sgst}</td><td class="right">${rupees(v.sgst)}</td></tr>` : `<tr><td>IGST</td><td class="right">${rupees(v.igst)}</td></tr>`}
${v.reimbursement ? `<tr><td>Reimbursements</td><td class="right">${rupees(v.reimbursement)}</td></tr>` : ''}${v.round_off ? `<tr><td>Round off</td><td class="right">${rupees(v.round_off)}</td></tr>` : ''}
<tr class="total"><td>Invoice total</td><td class="right">₹ ${rupees(v.total)}</td></tr>
${v.advance ? `<tr><td>Less: advance received</td><td class="right">${rupees(v.advance)}</td></tr><tr><td><b>Balance due</b></td><td class="right"><b>₹ ${rupees(v.total - v.advance)}</b></td></tr>` : ''}</table>
<div class="words">${esc(inWords(v.total))}</div>
${v.notes ? `<p>${lines(v.notes)}</p>` : ''}<table class="foot"><tr><td>${bank(firm)}</td><td>${firm.invoice_terms ? `<b>Terms</b><br>${lines(firm.invoice_terms)}` : ''}</td></tr></table>`);
}

export function receiptHtml(r, firm, client) {
  const tds = r.allocations.some((a) => a.tds);
  return page('Receipt', firm, r.status === 'Cancelled' ? 'CANCELLED' : '', `
<table class="parties"><tr><td><span class="muted">Received with thanks from</span><br><b>${esc(client.legal_name)}</b>${client.address ? `<br>${lines(client.address)}` : ''}</td>
<td><table class="meta">${row('Receipt no.', r.receipt_no)}${row('Date', dmy(r.date))}${row('Mode', r.mode)}${row('Reference', r.reference)}</table></td></tr></table>
<table class="items"><thead><tr><th>Against invoice</th><th>Invoice date</th><th class="right">Invoice total (₹)</th>${tds ? '<th class="right">TDS deducted (₹)</th>' : ''}<th class="right">Received (₹)</th></tr></thead><tbody>
${r.allocations.map((a) => `<tr><td>${esc(a.invoice_no)}</td><td>${dmy(a.invoice_date)}</td><td class="right">${rupees(a.invoice_total)}</td>${tds ? `<td class="right">${rupees(a.tds)}</td>` : ''}<td class="right">${rupees(a.amount)}</td></tr>`).join('')}</tbody></table>
<table class="sum">${tds ? `<tr><td>TDS deducted by you</td><td class="right">${rupees(r.tds)}</td></tr>` : ''}<tr class="total"><td>Amount received</td><td class="right">₹ ${rupees(r.amount)}</td></tr></table>
<div class="words">${esc(inWords(r.amount))}</div>${tds ? '<p class="muted">TDS is credited subject to it appearing in our Form 26AS / AIS.</p>' : ''}`);
}
