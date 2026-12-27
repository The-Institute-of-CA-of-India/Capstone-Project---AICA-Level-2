// Tally import files: one for masters (ledgers), one for transactions (sales and receipts).
// Every ledger name comes from settings, so the files suit any Tally company. Nothing is sent to Tally directly.
import { can } from './access.js';
import { STATES, rupees, stateCode } from './gst.js';
import { fail, json, now } from './util.js';

const DEFAULTS = { company: '', debtors: 'Sundry Debtors', income_group: 'Sales Accounts', cgst: 'Output CGST', sgst: 'Output SGST', igst: 'Output IGST', tds: 'TDS Receivable',
  round_off: 'Round Off', reimbursement: 'Reimbursement of Expenses', bank: 'Bank Account', cash: 'Cash', sales_type: 'Sales', receipt_type: 'Receipt',
  credit_type: 'Credit Note', journal_type: 'Journal', payment_type: 'Payment', input_cgst: 'Input CGST', input_sgst: 'Input SGST', input_igst: 'Input IGST', tds_payable: 'TDS Payable',
  salary: 'Salaries', employer: 'Employer Contribution to PF and ESI', pf_payable: 'PF Payable', esi_payable: 'ESI Payable', pt_payable: 'Professional Tax Payable', salary_tds: 'TDS on Salary Payable', staff_advance: 'Staff Advances' };

export const tallySettings = (db) => ({ ...DEFAULTS, ...json(db.meta('tally'), {}) });
export function saveTallySettings(db, u, body) {
  if (!can.administer(u)) fail(403, 'Only the Firm Owner can change Tally names.');
  const out = {};
  for (const k of Object.keys(DEFAULTS)) {
    out[k] = String(body[k] ?? '').trim().slice(0, 100);
    if (!out[k] && k !== 'company') fail(422, 'Only the company name may be blank.', { [k]: 'Required' });
  }
  db.setMeta('tally', JSON.stringify(out));
  db.audit(u.id, 'tally settings', null, 'updated');
  return { ok: true };
}

// Pure ASCII output: other letters become character references, so Tally reads them whatever its file setting.
const x = (s) => String(s ?? '').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' })[c])
  .replace(/[^\x00-\x7f]/gu, (c) => `&#${c.codePointAt(0)};`);
const tag = (name, value) => (value === '' || value == null ? '' : `<${name}>${x(value)}</${name}>`);
const amount = (paise) => (paise / 100).toFixed(2);
const envelope = (report, company, messages) => `<ENVELOPE>\r\n<HEADER><TALLYREQUEST>Import Data</TALLYREQUEST></HEADER>\r\n<BODY><IMPORTDATA>\r\n<REQUESTDESC><REPORTNAME>${report}</REPORTNAME>`
  + `${company ? `<STATICVARIABLES><SVCURRENTCOMPANY>${x(company)}</SVCURRENTCOMPANY></STATICVARIABLES>` : ''}</REQUESTDESC>\r\n<REQUESTDATA>\r\n`
  + messages.map((m) => `<TALLYMESSAGE xmlns:UDF="TallyUDF">${m}</TALLYMESSAGE>\r\n`).join('') + '</REQUESTDATA>\r\n</IMPORTDATA></BODY>\r\n</ENVELOPE>\r\n';

const ledger = (name, parent, extra = '') => `<LEDGER NAME="${x(name)}" ACTION="Create"><NAME.LIST><NAME>${x(name)}</NAME></NAME.LIST>${tag('PARENT', parent)}${extra}</LEDGER>`;
/** Tally convention: debits are negative and "deemed positive". */
const post = (name, paise, debit, bills = '') => `<ALLLEDGERENTRIES.LIST>${tag('LEDGERNAME', name)}<ISDEEMEDPOSITIVE>${debit ? 'Yes' : 'No'}</ISDEEMEDPOSITIVE><AMOUNT>${amount(debit ? -paise : paise)}</AMOUNT>${bills}</ALLLEDGERENTRIES.LIST>`;
const bill = (ref, type, paise, debit) => `<BILLALLOCATIONS.LIST>${tag('NAME', ref)}<BILLTYPE>${type}</BILLTYPE><AMOUNT>${amount(debit ? -paise : paise)}</AMOUNT></BILLALLOCATIONS.LIST>`;

function salesVoucher(v, t, office) {
  const party = v.party, credits = new Map(), add = (name, paise) => paise && credits.set(name, (credits.get(name) ?? 0) + paise);
  for (const l of v.lines) add(l.kind === 'reimbursement' ? t.reimbursement : v.incomeLedger(l.group_id), l.amount);
  add(t.cgst, v.cgst); add(t.sgst, v.sgst); add(t.igst, v.igst);
  const d = v.date.replaceAll('-', '');
  return `<VOUCHER REMOTEID="caerppro-${office}-inv-${v.id}" VCHTYPE="${x(t.sales_type)}" ACTION="Create" OBJVIEW="Accounting Voucher View"><DATE>${d}</DATE><EFFECTIVEDATE>${d}</EFFECTIVEDATE>`
    + tag('VOUCHERTYPENAME', t.sales_type) + tag('VOUCHERNUMBER', v.invoice_no) + tag('REFERENCE', v.invoice_no) + `<REFERENCEDATE>${d}</REFERENCEDATE>`
    + tag('PARTYLEDGERNAME', party) + tag('PARTYNAME', party) + '<PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW><ISINVOICE>No</ISINVOICE><COUNTRYOFRESIDENCE>India</COUNTRYOFRESIDENCE>'
    + tag('STATENAME', v.clientState) + tag('PLACEOFSUPPLY', STATES[v.pos_code]) + tag('GSTREGISTRATIONTYPE', v.client_gstin ? 'Regular' : 'Unregistered/Consumer') + tag('PARTYGSTIN', v.client_gstin)
    + tag('NARRATION', `${v.invoice_no}: ${v.lines.map((l) => l.description.replace(/\s+/g, ' ')).join('; ')}`.slice(0, 1000))
    + post(party, v.total, true, bill(v.invoice_no, 'New Ref', v.total, true)) + [...credits].map(([name, paise]) => post(name, paise, false)).join('')
    + (v.round_off ? post(t.round_off, Math.abs(v.round_off), v.round_off < 0) : '') + '</VOUCHER>';
}

function receiptVoucher(r, t, office) {
  const d = r.date.replaceAll('-', ''), money = r.mode === 'Cash' ? t.cash : t.bank;
  return `<VOUCHER REMOTEID="caerppro-${office}-rct-${r.id}" VCHTYPE="${x(t.receipt_type)}" ACTION="Create" OBJVIEW="Accounting Voucher View"><DATE>${d}</DATE><EFFECTIVEDATE>${d}</EFFECTIVEDATE>`
    + tag('VOUCHERTYPENAME', t.receipt_type) + tag('VOUCHERNUMBER', r.receipt_no) + tag('REFERENCE', r.reference) + tag('PARTYLEDGERNAME', r.party) + '<PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW>'
    + tag('NARRATION', `${r.receipt_no} by ${r.mode}${r.reference ? ` ref ${r.reference}` : ''} ${r.advance ? 'advance' : `against ${r.allocations.map((a) => a.invoice_no).join(', ')}`}${r.tds ? `; TDS Rs. ${rupees(r.tds)}` : ''}`)
    + post(r.party, r.amount + r.tds, false, r.advance ? bill(r.receipt_no, 'Advance', r.advance, false) : r.allocations.map((a) => bill(a.invoice_no, 'Agst Ref', a.amount + a.tds, false)).join(''))
    + (r.amount ? post(money, r.amount, true) : '') + (r.tds ? post(t.tds, r.tds, true) : '') + '</VOUCHER>';
}

const open = (t, office, key, type, date, number, extra = '') => { const d = date.replaceAll('-', '');
  return `<VOUCHER REMOTEID="caerppro-${office}-${key}" VCHTYPE="${x(type)}" ACTION="Create" OBJVIEW="Accounting Voucher View"><DATE>${d}</DATE><EFFECTIVEDATE>${d}</EFFECTIVEDATE>${tag('VOUCHERTYPENAME', type)}${tag('VOUCHERNUMBER', number)}${extra}<PERSISTEDVIEW>Accounting Voucher View</PERSISTEDVIEW>`; };

function creditVoucher(n, t, office) {
  const debits = new Map(), add = (name, paise) => paise && debits.set(name, (debits.get(name) ?? 0) + paise);
  for (const l of n.lines) add(l.kind === 'reimbursement' ? t.reimbursement : n.incomeLedger(l.group_id), l.amount);
  add(t.cgst, n.cgst); add(t.sgst, n.sgst); add(t.igst, n.igst);
  return open(t, office, `cn-${n.id}`, t.credit_type, n.date, n.note_no, tag('REFERENCE', n.invoice_no) + `<REFERENCEDATE>${n.invoice_date.replaceAll('-', '')}</REFERENCEDATE>` + tag('PARTYLEDGERNAME', n.party) + tag('PARTYNAME', n.party) + '<ISINVOICE>No</ISINVOICE>'
    + tag('STATENAME', n.clientState) + tag('PLACEOFSUPPLY', STATES[n.pos_code]) + tag('GSTREGISTRATIONTYPE', n.client_gstin ? 'Regular' : 'Unregistered/Consumer') + tag('PARTYGSTIN', n.client_gstin)) + tag('NARRATION', `${n.note_no} against ${n.invoice_no}: ${n.reason}`)
    + post(n.party, n.total, false, bill(n.invoice_no, 'Agst Ref', n.total, false)) + [...debits].map(([name, paise]) => post(name, paise, true)).join('') + (n.round_off ? post(t.round_off, Math.abs(n.round_off), n.round_off > 0) : '') + '</VOUCHER>';
}

/** Moves an advance onto an invoice: same client on both sides, only the bill references change. */
const adjustVoucher = (a, t, office) => open(t, office, `adv-${a.id}`, t.journal_type, a.date, `ADV-${a.id}`, tag('PARTYLEDGERNAME', a.party)) + tag('NARRATION', `Advance ${a.receipt_no} set off against ${a.invoice_no}`)
  + post(a.party, a.amount, true, bill(a.receipt_no, 'Agst Ref', a.amount, true)) + post(a.party, a.amount, false, bill(a.invoice_no, 'Agst Ref', a.amount, false)) + '</VOUCHER>';

const split = (rows, debit) => rows.filter(([, paise]) => paise).map(([name, paise]) => post(name, paise, debit)).join('');
const expenseVoucher = (e, t, office) => open(t, office, `exp-${e.id}`, t.payment_type, e.date, e.voucher_no) + tag('NARRATION', `${e.voucher_no}: ${e.paid_to}${e.description ? `, ${e.description.replace(/\s+/g, ' ')}` : ''}${e.reference ? `, ref ${e.reference}` : ''}`)
  + split([[e.ledger, e.amount], [t.input_cgst, e.cgst], [t.input_sgst, e.sgst], [t.input_igst, e.igst]], true) + split([[t.tds_payable, e.tds], [e.mode === 'Cash' ? t.cash : t.bank, e.paid]], false) + '</VOUCHER>';
const salaryVoucher = (s, t, office) => open(t, office, `sal-${s.id}`, t.payment_type, s.paid_on, `SAL/${s.month}/${s.id}`) + tag('NARRATION', `Salary ${s.month}, ${s.name}`)
  + split([[t.salary, s.gross], [t.employer, s.employer_pf + s.employer_esi]], true)
  + split([[t.pf_payable, s.pf + s.employer_pf], [t.esi_payable, s.esi + s.employer_esi], [t.pt_payable, s.pt], [t.salary_tds, s.tds], [t.staff_advance, s.advance], [s.mode === 'Cash' ? t.cash : t.bank, s.net]], false) + '</VOUCHER>';

/** invoices and receipts are finalised documents already limited to what the user may see. */
export function buildTally(db, u, { invoices, receipts, credits = [], uses = [], expenses = [], salaries = [] }) {
  if (![invoices, receipts, credits, uses, expenses, salaries].some((r) => r.length)) fail(422, 'There is nothing to export for these choices.');
  const t = tallySettings(db);
  let office = db.meta('office_id');
  if (!office) { office = Date.now().toString(36); db.setMeta('office_id', office); }
  const groups = new Map(db.all('SELECT * FROM service_groups').map((g) => [g.id, g]));
  const incomeLedger = (id) => groups.get(id)?.tally_ledger || `${groups.get(id)?.name ?? 'Professional'} Fees`;

  const clients = new Map(), owners = new Map();
  for (const d of [...invoices, ...receipts, ...credits, ...uses]) {
    if (clients.has(d.client_id)) continue;
    const c = db.get('SELECT * FROM clients WHERE id=?', d.client_id), party = c.tally_ledger || c.legal_name, key = party.toLowerCase();
    if (owners.has(key)) fail(422, `Two clients would share the Tally ledger "${party}". Open one of them under Clients and give it a different Tally ledger name.`);
    owners.set(key, c.id);
    clients.set(c.id, { ...c, party, gstin: json(c.gstins)[0] ?? '' });
  }
  const state = (c, gstin) => STATES[(gstin || c.gstin)?.slice(0, 2)] ?? STATES[stateCode(c.state)] ?? '';
  const sales = invoices.map((v) => { const c = clients.get(v.client_id); return { ...v, party: c.party, clientState: state(c, v.client_gstin), incomeLedger }; });
  const money = receipts.map((r) => ({ ...r, party: clients.get(r.client_id).party }));

  const partyOf = (r) => clients.get(r.client_id).party, heads = new Map(db.all('SELECT * FROM expense_heads').map((x) => [x.id, x.tally_ledger || x.name]));
  const notes = credits.map((n) => ({ ...n, party: partyOf(n), clientState: state(clients.get(n.client_id), n.client_gstin), incomeLedger })), adjusted = uses.map((a) => ({ ...a, party: partyOf(a) })), spent = expenses.map((e) => ({ ...e, ledger: heads.get(e.head_id) }));
  const any = (rows, ...keys) => rows.some((r) => keys.some((k) => r[k]));
  const used = new Set([...sales, ...notes].flatMap((v) => v.lines.filter((l) => l.kind !== 'reimbursement').map((l) => incomeLedger(l.group_id))));
  const duty = (name, head) => ledger(name, 'Duties & Taxes', `<TAXTYPE>GST</TAXTYPE><GSTDUTYHEAD>${x(head)}</GSTDUTYHEAD>`);
  const masters = [
    ...[...used].map((name) => ledger(name, t.income_group, '<ISBILLWISEON>No</ISBILLWISEON><AFFECTSSTOCK>No</AFFECTSSTOCK>')),
    duty(t.cgst, 'CGST'), duty(t.sgst, 'SGST/UTGST'), duty(t.igst, 'IGST'), ledger(t.round_off, 'Indirect Expenses'),
    ledger(t.reimbursement, 'Current Liabilities'), ledger(t.tds, 'Loans & Advances (Asset)'), ledger(t.bank, 'Bank Accounts'), ...(t.cash === 'Cash' ? [] : [ledger(t.cash, 'Cash-in-Hand')]),
    ...[...new Set(spent.map((e) => e.ledger))].filter((l) => l !== t.reimbursement).map((l) => ledger(l, 'Indirect Expenses')),
    ...(any(spent, 'cgst') ? [duty(t.input_cgst, 'CGST'), duty(t.input_sgst, 'SGST/UTGST')] : []), ...(any(spent, 'igst') ? [duty(t.input_igst, 'IGST')] : []), ...(any(spent, 'tds') ? [ledger(t.tds_payable, 'Duties & Taxes')] : []),
    ...(salaries.length ? [ledger(t.salary, 'Indirect Expenses')] : []), ...(any(salaries, 'employer_pf', 'employer_esi') ? [ledger(t.employer, 'Indirect Expenses')] : []),
    ...[['pf_payable', 'pf', 'employer_pf'], ['esi_payable', 'esi', 'employer_esi'], ['pt_payable', 'pt'], ['salary_tds', 'tds']].filter(([, ...k]) => any(salaries, ...k)).map(([name]) => ledger(t[name], 'Duties & Taxes')),
    ...(any(salaries, 'advance') ? [ledger(t.staff_advance, 'Loans & Advances (Asset)')] : []),
    ...[...clients.values()].map((c) => ledger(c.party, t.debtors, `<ISBILLWISEON>Yes</ISBILLWISEON>${c.address ? `<ADDRESS.LIST TYPE="String">${c.address.split(/\r?\n/).filter(Boolean).map((a) => tag('ADDRESS', a)).join('')}</ADDRESS.LIST>` : ''}`
      + `<COUNTRYOFRESIDENCE>India</COUNTRYOFRESIDENCE>${tag('LEDSTATENAME', state(c))}${tag('INCOMETAXNUMBER', c.pan)}${tag('GSTREGISTRATIONTYPE', c.gstin ? 'Regular' : 'Unregistered/Consumer')}${tag('PARTYGSTIN', c.gstin)}${tag('EMAIL', c.contact_email)}`)),
  ];
  const counts = { invoices: invoices.length, receipts: receipts.length, credits: credits.length, adjustments: uses.length, expenses: expenses.length, salaries: salaries.length };
  db.tx(() => {
    for (const v of invoices) db.update('invoices', v.id, { tally_at: now() });
    for (const [table, rows] of Object.entries({ receipts, credit_notes: credits, advance_uses: uses, expenses, salaries })) for (const r of rows) db.update(table, r.id, { tally_at: now() });
    db.audit(u.id, 'tally', null, 'exported', counts);
  });
  return { masters: envelope('All Masters', t.company, masters), vouchers: envelope('Vouchers', t.company, [...sales.map((v) => salesVoucher(v, t, office)), ...money.map((r) => receiptVoucher(r, t, office)), ...notes.map((n) => creditVoucher(n, t, office)), ...adjusted.map((a) => adjustVoucher(a, t, office)),
      ...spent.map((e) => expenseVoucher(e, t, office)), ...salaries.map((s) => salaryVoucher(s, t, office))]), ...counts };
}
