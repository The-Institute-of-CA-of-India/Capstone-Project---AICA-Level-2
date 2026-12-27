// One definition per record type drives validation, permissions and the on-screen forms.
import { can, clientScope, leadScope, inchargeIds, ROLES } from './access.js';
import { identifierProblems, isGstin, PAN } from './validate.js';
import { hashPassword, checkStrength, endSessions } from './auth.js';
import { fail, isDate, json, today } from './util.js';
import { prepareRegister } from './register.js';
import { queueWelcome } from './mail.js';
import { syncQuote } from './billing.js';
import { STATE_LIST, STATES } from './gst.js';

const f = (n, l, t = 'text', extra = {}) => ({ n, l, t, ...extra });
const active = f('active', 'Active', 'checkbox', { list: true, def: true });
const name = f('name', 'Name', 'text', { req: true, list: true });

export const PRIORITIES = ['Low', 'Normal', 'High', 'Urgent'];
export const RECURRENCE = ['None', 'Monthly', 'Quarterly', 'Half-yearly', 'Annual'];
export const LAWS = ['Income Tax', 'TDS', 'TCS', 'GST', 'PF', 'ESI', 'ROC / MCA', 'Other'];
export const LEAD_STAGES = ['New', 'Contacted', 'Proposal Sent', 'Negotiation', 'Won', 'Lost'];
export const REGISTER_MODES = ['By hand', 'Courier', 'Speed post', 'Post', 'Email', 'WhatsApp', 'Portal', 'Other'];
export const REGISTER_STATUSES = ['Received', 'Under Process', 'Dispatched', 'Acknowledged', 'Returned', 'Closed'];
const ENTITY_TYPES = ['Individual', 'Proprietorship', 'Partnership Firm', 'LLP', 'Private Limited', 'Public Limited', 'HUF', 'Trust / Society', 'AOP / BOI'];
const everyone = () => true;
const adminOnly = (u) => can.administer(u);
const catalogue = (u) => can.editCatalogue(u);
const simple = (label, singular, table, extra = []) => ({ label, singular, table, fields: [name, ...extra, active], read: catalogue, write: catalogue });

export const ENTITIES = {
  clients: {
    label: 'Clients', singular: 'Client', table: 'clients', hidden: true, read: everyone, write: (u) => can.editClients(u),
    fields: [
      f('legal_name', 'Legal name', 'text', { req: true, list: true, section: 'Identity' }),
      f('trade_name', 'Trade name', 'text', { list: true }),
      f('entity_type', 'Entity type', 'select', { req: true, opts: ENTITY_TYPES, list: true }),
      f('pan', 'PAN', 'text', { upper: true, list: true }), f('tan', 'TAN', 'text', { upper: true }),
      f('cin', 'CIN', 'text', { upper: true }), f('llpin', 'LLPIN', 'text', { upper: true }),
      f('gstins', 'GSTINs', 'lines', { upper: true, help: 'One GSTIN per line.' }),
      f('override_reason', 'Reason for non-standard identifier', 'text', { help: 'Only needed to save an identifier that fails the format check. It is recorded in history.' }),
      f('address', 'Address', 'textarea', { section: 'Contact', help: 'Printed on tax invoices.' }), f('state', 'State', 'text', { suggest: 'states' }),
      f('contact_name', 'Contact person'), f('contact_email', 'Contact email', 'email'), f('contact_phone', 'Contact phone'),
      f('branch_id', 'Branch', 'ref', { ref: 'branches', req: true, list: true, section: 'Responsibility' }),
      f('partner_id', 'Relationship partner', 'ref', { ref: 'reviewers' }),
      f('manager_id', 'Primary manager', 'ref', { ref: 'reviewers', list: true }),
      f('staff', 'Assigned staff', 'multiref', { ref: 'users' }),
      f('risk', 'Risk rating', 'select', { req: true, opts: ['Low', 'Medium', 'High'], list: true, def: 'Low', section: 'Engagement' }),
      f('status', 'Client status', 'select', { req: true, opts: ['Prospect', 'Active', 'On Hold', 'Inactive'], list: true, def: 'Active' }),
      f('engagement', 'Engagement status', 'select', { req: true, opts: ['Proposal', 'Signed', 'Renewal Due', 'Closed'], def: 'Signed' }),
      f('onboarded_on', 'Onboarded on', 'date'),
      f('billing_type', 'Billing type', 'select', { opts: ['Fixed fee', 'Retainer', 'Time based', 'Not billable'], billing: true }),
      f('agreed_fee', 'Agreed fee (₹)', 'number', { billing: true }),
      f('tally_ledger', 'Tally ledger name', 'text', { billing: true, help: 'Only if it differs from the legal name.' }),
      f('tags', 'Tags', 'multiref', { ref: 'tags' }),
      f('active', 'Record active', 'checkbox', { def: true }),
    ],
  },
  leads: { label: 'Leads', singular: 'Lead', table: 'leads', hidden: true, read: everyone, write: (u) => can.write(u),
    scope: (u) => ['leads l', leadScope(u), 'l.lead_date DESC, l.id DESC'],
    fields: [f('lead_date', 'Lead date', 'date', { req: true, list: true, def: 'today' }), f('name', 'Prospect (business or person)', 'text', { req: true, list: true }),
      f('contact_name', 'Contact person'), f('phone', 'Phone'), f('email', 'Email', 'email'),
      f('branch_id', 'Branch', 'ref', { ref: 'branches', req: true, list: true }),
      f('generator_id', 'Lead generator', 'ref', { ref: 'generators', req: true, list: true }),
      f('group_id', 'Service needed', 'ref', { ref: 'groups', list: true }),
      f('stage', 'Stage', 'select', { req: true, opts: LEAD_STAGES, list: true, def: 'New' }),
      f('expected_fee', 'Expected fee (₹)', 'number', { list: true }), f('next_follow_up', 'Next follow-up', 'date', { list: true }),
      f('assigned_id', 'Followed up by', 'ref', { ref: 'users', list: true, help: 'Leave blank to send it to the branch in-charge.' }),
      f('notes', 'Notes', 'textarea'), f('active', 'Record active', 'checkbox', { def: true })] },
  register: { label: 'Inward / Outward', singular: 'Register entry', table: 'register', hidden: true, read: everyone, write: (u) => can.write(u),
    fields: [f('direction', 'Type', 'select', { req: true, opts: ['Inward', 'Outward'], def: 'Inward' }), f('date', 'Date', 'date', { req: true, def: 'today' }),
      f('client_id', 'Client', 'ref', { ref: 'allClients', req: true }), f('group_id', 'Service category', 'ref', { ref: 'groups', req: true }),
      f('description', 'Document / description', 'text', { req: true, hint: 'e.g. GST notice, ITR acknowledgement' }), f('ref_no', 'Reference / courier no.', 'text', { hint: 'Optional' }),
      f('mode', 'Mode', 'select', { req: true, opts: REGISTER_MODES, def: 'By hand' }), f('incharge_id', 'Staff in-charge', 'ref', { ref: 'users', req: true }),
      f('sent_by', 'Sent by', 'text', { req: true, people: true, hint: 'Staff or client person' }), f('received_by', 'Received by', 'text', { req: true, people: true, hint: 'Staff or client person' }),
      f('due_date', 'Due date', 'date'), f('status', 'Status', 'select', { req: true, opts: REGISTER_STATUSES, def: 'Received' }),
      f('remarks', 'Remarks', 'text', { hint: 'Optional' }), f('active', 'Record active', 'checkbox', { def: true, help: 'Untick to cancel an entry. Its number is kept.' })] },
  lead_generators: { label: 'Lead generators', singular: 'Lead generator', table: 'lead_generators', read: everyone, write: (u) => can.editClients(u),
    fields: [name, f('type', 'Type', 'select', { req: true, list: true, opts: ['Partner / Employee', 'Existing client', 'Professional contact', 'Website', 'Walk-in', 'Event / Seminar', 'Other'] }),
      f('phone', 'Phone', 'text', { list: true }), f('email', 'Email', 'email'), f('branch_id', 'Branch', 'ref', { ref: 'branches', list: true }), f('notes', 'Notes', 'textarea'), active] },
  compliance: { label: 'Compliance calendar', singular: 'Due date', table: 'compliance', read: everyone, write: catalogue,
    fields: [f('date', 'Due date', 'date', { req: true, list: true }), f('law', 'Law', 'select', { req: true, list: true, opts: LAWS }), name,
      f('applies_to', 'Applies to', 'text', { list: true }), f('checked', 'Verification', 'select', { req: true, list: true, def: 'Firm confirmed', opts: ['Firm confirmed', 'Website source', 'Not verified'] }),
      f('note', 'Note', 'textarea'), f('source', 'Source link'), active] },
  firm: { label: 'Firm', singular: 'Firm', table: 'firm', single: true, read: catalogue, write: adminOnly,
    fields: [{ ...name, section: 'Firm' }, f('registration_no', 'Firm registration no.', 'text', { list: true }), f('gstin', 'GSTIN', 'text', { upper: true, list: true }), f('pan', 'PAN', 'text', { upper: true }),
      f('address', 'Address', 'textarea'), f('state', 'State', 'text', { suggest: 'states' }), f('email', 'Email', 'email', { list: true }), f('phone', 'Phone', 'text', { list: true }), f('website', 'Website'),
      f('bank_account_name', 'Account name', 'text', { section: 'Bank details (printed on invoices)' }), f('bank_name', 'Bank'), f('bank_branch', 'Bank branch'), f('bank_account_no', 'Account number'),
      f('bank_account_type', 'Account type', 'select', { opts: ['Current', 'Savings', 'Overdraft / Cash credit'] }), f('bank_ifsc', 'IFSC', 'text', { upper: true }), f('upi_id', 'UPI ID'),
      f('signatory', 'Signatory name', 'text', { section: 'Quotations and invoices' }), f('signatory_title', 'Signatory title', 'text', { hint: 'e.g. Partner, M. No. 000000' }),
      f('payment_days', 'Payment due in (days)', 'number', { hint: '15' }), f('quote_days', 'Quotation valid for (days)', 'number', { hint: '15' }),
      f('invoice_terms', 'Invoice terms', 'textarea'), f('quote_terms', 'Quotation terms', 'textarea')] },
  branches: { label: 'Branches', singular: 'Branch', table: 'branches', read: catalogue, write: adminOnly,
    fields: [f('code', 'Branch code', 'text', { req: true, list: true, upper: true }), name, f('address', 'Address', 'textarea'), f('state', 'State', 'text', { list: true }),
      f('manager_id', 'In-charge (partner or branch head)', 'ref', { ref: 'incharges', list: true, help: 'This person receives the branch’s work, clients and leads.' }), f('email', 'Email', 'email'), f('phone', 'Phone'), active] },
  employees: { label: 'Employees', singular: 'Employee', table: 'users', read: catalogue, write: adminOnly,
    fields: [f('code', 'Employee code', 'text', { req: true, list: true, upper: true }), name,
      f('email', 'Email (sign-in)', 'email', { req: true, list: true }),
      f('password', 'Temporary password', 'password', { help: 'At least 12 characters. The employee must change it at first sign-in. Leave blank to keep the current one.' }),
      f('branch_id', 'Home branch', 'ref', { ref: 'branches', req: true, list: true }),
      f('branch_access', 'Additional branch access', 'multiref', { ref: 'branches' }),
      f('designation', 'Designation', 'text', { list: true }),
      f('role', 'Role', 'select', { req: true, list: true, opts: Object.entries(ROLES).map(([v, l]) => ({ v, l })) }),
      f('reviewer_id', 'Reports to / reviewer', 'ref', { ref: 'reviewers' }), f('team_id', 'Team', 'ref', { ref: 'teams' }),
      f('birth_date', 'Date of birth', 'date', { help: 'Used for the automatic birthday email.' }), f('join_date', 'Joining date', 'date'), f('exit_date', 'Exit date', 'date'),
      f('skills', 'Skills', 'multiref', { ref: 'skills' }),
      f('service_groups', 'Service permissions', 'multiref', { ref: 'groups', help: 'Leave empty to allow all services.' }), active] },
  service_groups: simple('Service groups', 'Service group', 'service_groups', [f('sac', 'SAC code', 'text', { list: true, help: '4 or 6 digits, printed on invoices.' }), f('tally_ledger', 'Tally income ledger', 'text', { list: true, help: 'Blank uses the group name followed by “Fees”.' })]),
  services: { label: 'Services', singular: 'Service', table: 'services', read: catalogue, write: catalogue,
    fields: [name, f('group_id', 'Service group', 'ref', { ref: 'groups', req: true, list: true }), active] },
  expense_heads: simple('Expense categories', 'Expense category', 'expense_heads', [f('tally_ledger', 'Tally ledger', 'text', { list: true, help: 'Blank uses the category name.' })]),
  financial_years: { ...simple('Financial years', 'Financial year', 'financial_years'),
    fields: [name, f('start_date', 'Starts', 'date', { req: true, list: true }), f('end_date', 'Ends', 'date', { req: true, list: true }), active] },
  periods: { label: 'Periods', singular: 'Period', table: 'periods', read: catalogue, write: catalogue,
    fields: [name, f('fy_id', 'Financial year', 'ref', { ref: 'fys', req: true, list: true }), f('start_date', 'Starts', 'date', { req: true, list: true }), f('end_date', 'Ends', 'date', { req: true, list: true }), active] },
  templates: { label: 'Task templates', singular: 'Task template', table: 'templates', read: catalogue, write: catalogue,
    fields: [name, f('service_id', 'Service', 'ref', { ref: 'services', req: true, list: true }),
      f('recurrence', 'Recurrence', 'select', { req: true, opts: RECURRENCE, list: true, def: 'None', help: 'A label used when you generate work for a period. Tasks are not created automatically.' }),
      f('priority', 'Priority', 'select', { req: true, opts: PRIORITIES, list: true, def: 'Normal' }),
      f('est_hours', 'Estimated hours', 'number', { list: true }), f('checklist', 'Checklist items', 'lines', { help: 'One item per line.' }), active] },
  document_types: simple('Document & checklist types', 'Document type', 'document_types', [f('category', 'Category', 'text', { list: true })]),
  teams: simple('Teams', 'Team', 'teams', [f('branch_id', 'Branch', 'ref', { ref: 'branches', list: true }), f('lead_id', 'Team lead', 'ref', { ref: 'users', list: true })]),
  skills: simple('Skills', 'Skill', 'skills'),
  holidays: { label: 'Holidays', singular: 'Holiday', table: 'holidays', read: catalogue, write: catalogue,
    fields: [f('date', 'Date', 'date', { req: true, list: true }), name, f('branch_id', 'Branch (blank = all)', 'ref', { ref: 'branches', list: true }), active] },
  work_sources: simple('Work sources', 'Work source', 'work_sources'),
  tags: simple('Tags', 'Tag', 'tags'),
  custom_fields: { label: 'Client custom fields', singular: 'Custom field', table: 'custom_fields', read: catalogue, write: adminOnly,
    fields: [name, f('type', 'Type', 'select', { req: true, opts: ['text', 'number', 'date', 'select'], list: true }),
      f('options', 'Choices (for select)', 'lines'), f('required', 'Required', 'checkbox', { list: true }), active] },
};

const JSON_TYPES = ['multiref', 'lines'];
const customFields = (db) => db.all('SELECT * FROM custom_fields WHERE active=1 ORDER BY id').map((c) =>
  f(`cf_${c.id}`, c.name, c.type, { req: !!c.required, opts: c.type === 'select' ? json(c.options) : undefined, custom: true, section: 'Custom fields' }));

export function fieldsFor(db, key, u) {
  const def = ENTITIES[key];
  if (key !== 'clients') return def.fields;
  const base = def.fields.filter((x) => !x.billing || can.bill(u));
  const extra = customFields(db);
  if (extra.length) extra[0] = { ...extra[0], section: 'Custom fields' };
  return [...base.slice(0, -1), ...extra.map((x, i) => (i ? { ...x, section: undefined } : x)), base.at(-1)];
}

function present(row, fields) {
  const out = { id: row.id };
  const custom = json(row.custom, {});
  for (const x of fields) {
    if (x.t === 'password') continue;
    if (x.custom) out[x.n] = custom[x.n] ?? '';
    else if (JSON_TYPES.includes(x.t)) out[x.n] = json(row[x.n]);
    else if (x.t === 'checkbox') out[x.n] = !!row[x.n];
    else out[x.n] = row[x.n];
  }
  return out;
}

function definition(key) {
  return ENTITIES[Object.hasOwn(ENTITIES, key) ? key : ''] ?? fail(404, 'Unknown record type.');
}

/** [table and alias, visibility condition, sort order] */
function scoped(def, key, u) {
  if (key === 'clients') return ['clients c', clientScope(u), 'c.legal_name'];
  if (def.scope) return def.scope(u);
  return [def.table, '1=1', key === 'compliance' ? 'date, id' : 'id'];
}

export function listRecords(db, u, key) {
  const def = definition(key);
  if (!def.read(u)) fail(403, 'You do not have access to these records.');
  const fields = fieldsFor(db, key, u);
  const [from, where, order] = scoped(def, key, u);
  const rows = db.all(`SELECT * FROM ${from} WHERE ${where} ORDER BY ${order}`);
  return rows.map((r) => present(r, fields));
}

function coerce(x, value) {
  if (x.t === 'checkbox') return value ? 1 : 0;
  if (x.t === 'multiref') return [...new Set((Array.isArray(value) ? value : []).map(Number).filter(Number.isInteger))];
  if (x.t === 'lines') {
    const items = (Array.isArray(value) ? value : String(value ?? '').split('\n')).map((s) => String(s).trim()).filter(Boolean);
    return x.upper ? items.map((s) => s.toUpperCase()) : items;
  }
  let s = String(value ?? '').trim();
  if (s === '') return null;
  if (s.length > 2000) fail(422, `${x.l} is too long.`, { [x.n]: 'Too long' });
  if (x.upper) s = s.toUpperCase();
  const bad = (msg) => fail(422, `${x.l}: ${msg}`, { [x.n]: msg });
  if (x.t === 'number' || x.t === 'ref') {
    const n = Number(s);
    if (!Number.isFinite(n) || n < 0) bad('enter a positive number.');
    return n;
  }
  if (x.t === 'date' && !isDate(s)) bad('enter a valid date.');
  if (x.t === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s)) bad('enter a valid email address.');
  if (x.t === 'select' && !x.opts.some((o) => (o.v ?? o) === s)) bad('choose one of the listed values.');
  return s;
}

/** What is wrong with a firm's identifiers and bank details, by field. */
function firmProblems(merged) {
  const bad = {};
  if (merged.gstin && !isGstin(merged.gstin)) bad.gstin = 'This GSTIN is not valid (format or check digit).';
  if (merged.pan && !PAN.test(merged.pan)) bad.pan = 'PAN should look like AAAAA9999A.';
  if (merged.gstin && merged.pan && !bad.gstin && merged.gstin.slice(2, 12) !== merged.pan) bad.pan = 'This PAN is not the one inside the GSTIN.';
  if (merged.bank_ifsc && !/^[A-Z]{4}0[A-Z0-9]{6}$/.test(merged.bank_ifsc)) bad.bank_ifsc = 'IFSC has 11 characters and the fifth is zero.';
  if (merged.bank_account_no && !/^[A-Za-z0-9]{6,20}$/.test(merged.bank_account_no)) bad.bank_account_no = 'Use 6 to 20 digits without spaces.';
  for (const k of ['payment_days', 'quote_days']) if (merged[k] != null && (!Number.isInteger(merged[k]) || merged[k] < 1 || merged[k] > 365)) bad[k] = 'Enter 1 to 365 days.';
  return bad;
}
const SETUP_FIELDS = ['registration_no', 'gstin', 'pan', 'address', 'state', 'email', 'phone', 'website', 'bank_account_name', 'bank_name', 'bank_branch', 'bank_account_no', 'bank_account_type', 'bank_ifsc', 'upi_id', 'signatory', 'signatory_title'];
/** The firm details typed on the first-time page. Blank ones are left out; the firm's email arrives as firm_email. */
export function firmDetails(body) {
  const row = {};
  for (const n of SETUP_FIELDS) {
    const key = n === 'email' ? 'firm_email' : n, value = coerce({ ...ENTITIES.firm.fields.find((x) => x.n === n), n: key }, body[key]);
    if (value !== null) row[n] = value;
  }
  const bad = firmProblems(row);
  if (Object.keys(bad).length) fail(422, Object.values(bad)[0], bad);
  if (row.gstin) row.state ??= STATES[row.gstin.slice(0, 2)];
  return row;
}

/** Create (id null) or update one record, enforcing permissions and field rules. */
export function saveRecord(db, u, key, id, body, { inTransaction = false } = {}) {
  const def = definition(key);
  if (!def.write(u)) fail(403, 'You do not have permission to change these records.');
  const work = () => {
    let existing = null;
    if (id) {
      const [from, where] = scoped(def, key, u);
      const alias = from.split(' ')[1] ?? from;
      existing = db.get(`SELECT ${alias}.* FROM ${from} WHERE ${alias}.id=? AND (${where})`, id);
      if (!existing) fail(404, 'Record not found.');
    } else if (def.single && db.get(`SELECT id FROM ${def.table}`)) fail(409, 'Only one firm record is allowed.');

    const fields = fieldsFor(db, key, u);
    const row = {}, custom = json(existing?.custom, {});
    let password;
    for (const x of fields) {
      const given = Object.hasOwn(body, x.n);
      if (!given && existing) continue;
      const value = coerce(x, given ? body[x.n] : x.def === 'today' ? today() : x.def);
      const empty = value === null || (Array.isArray(value) && !value.length);
      if (x.req && empty) fail(422, `${x.l} is required.`, { [x.n]: 'Required' });
      if (x.t === 'password') password = value;
      else if (x.custom) custom[x.n] = value;
      else row[x.n] = Array.isArray(value) ? JSON.stringify(value) : value;
    }
    const merged = { ...existing, ...row };
    if (merged.start_date && merged.end_date && merged.end_date < merged.start_date) fail(422, 'End date is before start date.', { end_date: 'Before start' });

    if (key === 'clients') {
      const mine = inchargeIds(db, u);
      if (u.role !== 'owner' && (!mine.includes(merged.branch_id) || (existing && !mine.includes(existing.branch_id))))
        fail(403, 'You can only manage clients in branches you are in charge of.');
      row.custom = JSON.stringify(custom);
      const identifiers = ['pan', 'tan', 'cin', 'llpin', 'gstins'];
      if (!existing || identifiers.some((k) => k in row && row[k] !== existing[k])) {
        const problems = identifierProblems({ ...merged, gstins: json(merged.gstins) });
        const reason = String(body.override_reason ?? '').trim();
        if (Object.keys(problems).length && reason.length < 10)
          fail(422, 'Check the identifiers. To save them as entered, give a reason of at least 10 characters.', problems);
      }
    }

    if (key === 'branches' && row.manager_id && !db.get("SELECT 1 FROM users WHERE id=? AND active=1 AND role IN ('owner','partner','branch_manager')", row.manager_id))
      fail(422, 'The in-charge must be an active partner, branch manager or owner.', { manager_id: 'Not eligible' });

    if (key === 'firm') {
      const bad = firmProblems(merged);
      if (Object.keys(bad).length) fail(422, Object.values(bad)[0], bad);
      if (merged.gstin && !merged.state) row.state = STATES[merged.gstin.slice(0, 2)];
    }
    if (key === 'service_groups' && merged.sac && !/^99\d{2}(\d{2})?$/.test(merged.sac)) fail(422, 'SAC must be 4 or 6 digits starting with 99.', { sac: 'Not valid' });

    if (key === 'leads') {
      const incharge = db.get('SELECT manager_id FROM branches WHERE id=?', merged.branch_id)?.manager_id ?? null;
      if (existing && 'assigned_id' in row && row.assigned_id !== existing.assigned_id && !can.assignWork(u)) fail(403, 'Only managers can pass a lead to someone else.');
      if (!merged.assigned_id) row.assigned_id = incharge;
      else if (!existing && !can.assignWork(u) && merged.assigned_id !== u.id && merged.assigned_id !== incharge) fail(403, 'New leads go to you or the branch in-charge.');
      if (!existing) row.created_by = u.id;
      if (!['Won', 'Lost'].includes(merged.stage)) row.closed_on = null;
      else if (!existing || existing.stage !== merged.stage) row.closed_on = today();
    }

    if (key === 'employees') {
      if (merged.birth_date && merged.birth_date >= today()) fail(422, 'Date of birth must be in the past.', { birth_date: 'Not in the past' });
      if (password) { checkStrength(password); row.password_hash = hashPassword(password); row.must_change = 1; }
      else if (!existing) fail(422, 'Set a temporary password.', { password: 'Required' });
      if (id && merged.reviewer_id === id) fail(422, 'An employee cannot review their own work.', { reviewer_id: 'Same person' });
      if (existing?.role === 'owner' && (merged.role !== 'owner' || !merged.active)
        && !db.get("SELECT 1 FROM users WHERE role='owner' AND active=1 AND id<>?", id))
        fail(409, 'At least one active Firm Owner is required.');
    }

    if (key === 'register') prepareRegister(db, u, row, merged, existing);

    let recordId = id;
    try {
      if (id) db.update(def.table, id, row); else recordId = db.insert(def.table, row);
    } catch (e) {
      if (/UNIQUE/.test(e.message)) fail(409, 'A record with the same code, name, email or PAN already exists.');
      if (/FOREIGN KEY/.test(e.message)) fail(422, 'A selected linked record does not exist.');
      throw e;
    }
    if (key === 'employees' && existing && (password || !merged.active || merged.role !== existing.role)) endSessions(db, id);

    const changes = {};
    for (const [k, v] of Object.entries(row)) {
      if (k === 'password_hash') changes.password = 'reset';
      else if (existing && existing[k] !== v && k !== 'must_change') changes[k] = [existing[k], v];
    }
    db.audit(u.id, key, recordId, id ? 'updated' : 'created', id ? changes : undefined);
    // A welcome goes out once: for a new employee, or when a client first becomes Active.
    let mail = null;
    if (key === 'employees' && !existing && merged.active) mail = queueWelcome(db, 'staff', recordId);
    if (key === 'clients' && merged.active && merged.status === 'Active' && existing?.status !== 'Active') mail = queueWelcome(db, 'client', recordId);
    if (key === 'leads') mail = syncQuote(db, recordId, u.id);
    return { id: recordId, mail };
  };
  return inTransaction ? work() : db.tx(work);
}

/** Names needed to fill dropdowns. Holds no contact or identifier data. The register is office-wide, so every client name is included. */
export function lookups(db, u) {
  const pick = (sql) => db.all(sql).map((r) => ({ ...r }));
  const users = pick('SELECT id,name,role,branch_id,branch_access,service_groups,active FROM users ORDER BY name')
    .map((x) => ({ ...x, branch_access: json(x.branch_access), service_groups: json(x.service_groups) }));
  return {
    today: today(),
    users, reviewers: users.filter((x) => ['owner', 'partner', 'branch_manager', 'manager'].includes(x.role)),
    incharges: users.filter((x) => ['owner', 'partner', 'branch_manager'].includes(x.role)),
    myBranches: inchargeIds(db, u), laws: LAWS, leadStages: LEAD_STAGES,
    generators: pick('SELECT id,name,active FROM lead_generators ORDER BY name'),
    branches: pick('SELECT id,name,code,active FROM branches ORDER BY name'),
    groups: pick('SELECT id,name,active FROM service_groups ORDER BY name'),
    services: pick('SELECT id,name,group_id,active FROM services ORDER BY name'),
    fys: pick('SELECT id,name,active FROM financial_years ORDER BY start_date DESC'),
    periods: pick('SELECT id,name,fy_id,active FROM periods ORDER BY start_date'),
    templates: pick('SELECT id,name,service_id,priority,est_hours,recurrence,active FROM templates ORDER BY name'),
    teams: pick('SELECT id,name,active FROM teams ORDER BY name'),
    skills: pick('SELECT id,name,active FROM skills ORDER BY name'),
    tags: pick('SELECT id,name,active FROM tags ORDER BY name'),
    sources: pick('SELECT id,name,active FROM work_sources ORDER BY name'),
    allClients: pick("SELECT id, COALESCE(NULLIF(trade_name,''), legal_name) AS name, active FROM clients ORDER BY name"),
    states: STATE_LIST, registerModes: REGISTER_MODES, registerStatuses: REGISTER_STATUSES,
    clients: pick(`SELECT c.id, COALESCE(NULLIF(c.trade_name,''), c.legal_name) AS name, c.branch_id, c.active FROM clients c WHERE ${clientScope(u)} ORDER BY name`),
  };
}

export function visibleDefinitions(db, u) {
  return Object.fromEntries(Object.entries(ENTITIES).filter(([, d]) => d.read(u)).map(([k, d]) =>
    [k, { label: d.label, singular: d.singular, hidden: !!d.hidden, single: !!d.single, canWrite: d.write(u), fields: fieldsFor(db, k, u) }]));
}
