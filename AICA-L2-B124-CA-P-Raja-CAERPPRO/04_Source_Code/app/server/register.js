// Inward / Outward register: numbering, filters, export and import.
import { can } from './access.js';
import { fail, isDate, now } from './util.js';
import { saveRecord, REGISTER_MODES, REGISTER_STATUSES } from './masters.js';
import { writeXlsx, readSheet, fromSerial } from './xlsx.js';
import { csv } from './reports.js';
import { fyOf } from './gst.js';

const MAX_ROWS = 2000;
const clientName = "COALESCE(NULLIF(c.trade_name,''), c.legal_name)";

export function listRegister(db, u, q = {}) {
  const where = ['1=1'], args = [];
  const add = (sql, ...values) => { where.push(sql); args.push(...values); };
  if (!q.cancelled) add('r.active=1');
  if (q.direction) add('r.direction=?', q.direction);
  if (q.status) add('r.status=?', q.status);
  if (q.client) add('r.client_id=?', Number(q.client));
  if (q.group) add('r.group_id=?', Number(q.group));
  if (q.staff) add('r.incharge_id=?', Number(q.staff));
  if (q.from) add('r.date>=?', q.from);
  if (q.to) add('r.date<=?', q.to);
  if (q.q) {
    const like = '%' + String(q.q).replace(/[\\%_]/g, '\\$&') + '%';
    const names = ['r.reg_no', 'r.description', 'r.ref_no', 'r.sent_by', 'r.received_by', 'r.remarks', 'c.legal_name', 'c.trade_name'];
    add(`(${names.map((n) => `${n} LIKE ? ESCAPE '\\'`).join(' OR ')})`, ...names.map(() => like));
  }
  return db.all(`SELECT r.*, ${clientName} AS client, g.name AS category, s.name AS incharge, m.name AS entered_by
    FROM register r JOIN clients c ON c.id=r.client_id JOIN service_groups g ON g.id=r.group_id
    JOIN users s ON s.id=r.incharge_id JOIN users m ON m.id=r.created_by
    WHERE ${where.join(' AND ')} ORDER BY r.date DESC, r.id DESC`, ...args)
    .map((r) => ({ ...r, active: !!r.active, canEdit: canEdit(u, r) }));
}

export const canEdit = (u, r) => can.write(u) && (can.assignWork(u) || r.created_by === u.id || r.incharge_id === u.id);

/** Fills number and ownership on a register row before it is saved. Called inside the save transaction. */
export function prepareRegister(db, u, row, merged, existing) {
  const fy = fyOf(merged.date);
  if (merged.due_date && merged.due_date < merged.date) fail(422, 'Due date is before the entry date.', { due_date: 'Before entry date' });
  if (existing) {
    if (!canEdit(u, existing)) fail(403, 'Only the person who made this entry, the staff in-charge or a manager can change it.');
    if (merged.direction !== existing.direction || fy !== existing.fy)
      fail(422, `Entry ${existing.reg_no} is already numbered. To change its type or financial year, untick "Record active" and make a new entry.`);
    return;
  }
  const seq = db.get('SELECT COALESCE(MAX(seq),0)+1 AS n FROM register WHERE direction=? AND fy=?', merged.direction, fy).n;
  Object.assign(row, { fy, seq, reg_no: `${merged.direction === 'Inward' ? 'IN' : 'OUT'}/${fy}/${String(seq).padStart(4, '0')}`, created_by: u.id, created_at: now() });
}

const COLUMNS = [
  { label: 'Register No', k: 'reg_no', width: 16 }, { label: 'Type', k: 'direction', width: 11 }, { label: 'Date', k: 'date', width: 13, date: true },
  { label: 'Client', k: 'client', width: 30 }, { label: 'Service Category', k: 'category', width: 26 }, { label: 'Description', k: 'description', width: 40 },
  { label: 'Reference No', k: 'ref_no', width: 20 }, { label: 'Mode', k: 'mode', width: 13 }, { label: 'Staff In-charge', k: 'incharge', width: 22 },
  { label: 'Sent By', k: 'sent_by', width: 22 }, { label: 'Received By', k: 'received_by', width: 22 }, { label: 'Due Date', k: 'due_date', width: 13, date: true },
  { label: 'Status', k: 'status', width: 15 }, { label: 'Remarks', k: 'remarks', width: 34 },
];

export function exportRegister(db, u, q) {
  const { format, ...filters } = q;
  const rows = listRegister(db, u, filters);
  if (format === 'csv') return { csv: csv(COLUMNS.map((c) => [c.label, c.k]), rows), name: 'inward-outward-register' };
  const file = writeXlsx([{ name: 'Register', columns: COLUMNS, rows: rows.map((r) => COLUMNS.map((c) => r[c.k])) }]);
  return { xlsx: file, name: 'inward-outward-register' };
}

export function importTemplate(db) {
  const names = (sql) => db.all(sql).map((r) => r.name);
  const lists = [['Type', ['Inward', 'Outward']], ['Client', names(`SELECT ${clientName} AS name FROM clients c WHERE active=1 ORDER BY name`)],
    ['Service Category', names('SELECT name FROM service_groups WHERE active=1 ORDER BY name')], ['Staff In-charge', names('SELECT name FROM users WHERE active=1 ORDER BY name')],
    ['Mode', REGISTER_MODES], ['Status', REGISTER_STATUSES]];
  const range = (label) => {
    const i = lists.findIndex(([l]) => l === label);
    return i < 0 || !lists[i][1].length ? undefined : `Lists!$${'ABCDEF'[i]}$2:$${'ABCDEF'[i]}$${lists[i][1].length + 1}`;
  };
  const longest = Math.max(...lists.map(([, v]) => v.length));
  return { name: 'register-import-template', xlsx: writeXlsx([
    { name: 'Register', columns: COLUMNS.slice(1).map((c) => ({ ...c, list: range(c.label) })), rows: [] },
    { name: 'Lists', columns: lists.map(([label]) => ({ label, width: 28 })), rows: Array.from({ length: longest }, (_, r) => lists.map(([, v]) => v[r] ?? '')) },
  ]) };
}

const norm = (s) => String(s ?? '').trim().replace(/\s+/g, ' ').toLowerCase();
function readDate(v) {
  if (v === '' || v == null) return '';
  if (typeof v === 'number') return v > 20000 && v < 80000 ? fromSerial(v) : 'bad';
  const s = String(v).trim(), m = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/);
  const iso = m ? `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}` : s.slice(0, 10);
  return isDate(iso) ? iso : 'bad';
}

/** Checks every row; with commit it also saves the good ones. Nothing is guessed: unknown names are reported. */
export function importRegister(db, u, buffer, commit) {
  if (!can.write(u)) fail(403, 'Your role can only view the register.');
  const sheet = readSheet(buffer).filter((r) => r.cells.some((c) => norm(c)));
  const heads = (sheet.shift()?.cells ?? []).map(norm);
  const at = Object.fromEntries(COLUMNS.map((c) => [c.k, heads.indexOf(norm(c.label))]));
  const missing = ['direction', 'date', 'client', 'category', 'description', 'incharge', 'sent_by', 'received_by'].filter((k) => at[k] < 0);
  if (missing.length) fail(422, `These columns are missing from the first row: ${missing.map((k) => COLUMNS.find((c) => c.k === k).label).join(', ')}. Use the import template.`);
  if (!sheet.length) fail(422, 'The file has headings but no entries.');
  if (sheet.length > MAX_ROWS) fail(422, `Import at most ${MAX_ROWS} entries at a time.`);

  const index = (rows, ...keys) => {
    const map = new Map();
    for (const r of rows) for (const k of new Set(keys.map((x) => norm(r[x])).filter(Boolean))) map.set(k, [...(map.get(k) ?? []), r.id]);
    return map;
  };
  const clients = index(db.all('SELECT id,legal_name,trade_name,pan FROM clients WHERE active=1'), 'legal_name', 'trade_name', 'pan');
  const groups = index(db.all('SELECT id,name FROM service_groups WHERE active=1'), 'name');
  const staff = index(db.all('SELECT id,name,code FROM users WHERE active=1'), 'name', 'code');
  const print = (r) => JSON.stringify([r.direction, r.date, r.client_id, norm(r.description), norm(r.ref_no), norm(r.sent_by), norm(r.received_by)]);
  const seen = new Set(db.all('SELECT * FROM register WHERE active=1').map(print));

  const results = [], good = [];
  for (const { number, cells } of sheet) {
    const get = (k) => (at[k] < 0 ? '' : cells[at[k]] ?? ''), text = (k) => String(get(k)).trim(), problems = [];
    const find = (map, k, label) => {
      const hit = map.get(norm(get(k)));
      if (!text(k)) problems.push(`${label} is blank`);
      else if (!hit) problems.push(`${label} "${text(k)}" is not in the software`);
      else if (hit.length > 1) problems.push(`${label} "${text(k)}" matches more than one record`);
      return hit?.[0];
    };
    const choice = (k, options, fallback) => {
      if (!text(k)) return fallback;
      const hit = options.find((o) => norm(o) === norm(get(k)));
      if (!hit) problems.push(`${COLUMNS.find((c) => c.k === k).label} "${text(k)}" is not one of: ${options.join(', ')}`);
      return hit;
    };
    const direction = choice('direction', ['Inward', 'Outward']);
    if (!text('direction')) problems.push('Type is blank');
    const date = readDate(get('date')), due = readDate(get('due_date'));
    if (!date) problems.push('Date is blank'); else if (date === 'bad') problems.push('Date is not valid (use dd-mm-yyyy)');
    if (due === 'bad') problems.push('Due Date is not valid (use dd-mm-yyyy)');
    else if (due && date && date !== 'bad' && due < date) problems.push('Due Date is before Date');
    const row = { direction, date, client_id: find(clients, 'client', 'Client'), group_id: find(groups, 'category', 'Service Category'), incharge_id: find(staff, 'incharge', 'Staff In-charge'),
      description: text('description'), ref_no: text('ref_no'), sent_by: text('sent_by'), received_by: text('received_by'), remarks: text('remarks'), due_date: due,
      mode: choice('mode', REGISTER_MODES, 'By hand'), status: choice('status', REGISTER_STATUSES, direction === 'Outward' ? 'Dispatched' : 'Received') };
    for (const [k, label] of [['description', 'Description'], ['sent_by', 'Sent By'], ['received_by', 'Received By']]) if (!row[k]) problems.push(`${label} is blank`);
    for (const k of ['description', 'ref_no', 'sent_by', 'received_by', 'remarks']) if (row[k].length > 2000) problems.push('Text is too long');
    const result = { number, client: text('client'), description: row.description.slice(0, 80) };
    if (problems.length) results.push({ ...result, state: 'error', note: problems.join('; ') });
    else if (seen.has(print(row))) results.push({ ...result, state: 'duplicate', note: 'Already in the register' });
    else { seen.add(print(row)); good.push(row); results.push({ ...result, state: 'ok', note: '' }); }
  }
  if (commit) db.tx(() => {
    for (const row of good) saveRecord(db, u, 'register', null, row, { inTransaction: true });
    db.audit(u.id, 'register', null, 'imported', { entries: good.length });
  });
  const count = (state) => results.filter((r) => r.state === state).length;
  return { ok: count('ok'), errors: count('error'), duplicates: count('duplicate'), saved: commit ? good.length : 0, rows: results.filter((r) => r.state !== 'ok').slice(0, 200) };
}
