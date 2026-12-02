// Pure helpers (no chrome.* APIs) so they can be unit-tested in Node.

export const MONTHS = ['April', 'May', 'June', 'July', 'August', 'September',
  'October', 'November', 'December', 'January', 'February', 'March'];
export const QUARTER_LABELS = ['Apr - Jun', 'Jul - Sep', 'Oct - Dec', 'Jan - Mar'];
export const GSTIN_RE = /\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b/;

export const fyStartYear = (fy) => parseInt(fy.slice(0, 4), 10);
export const monthYear = (fy, idx) => (idx <= 8 ? fyStartYear(fy) : fyStartYear(fy) + 1);
export const monthNumber = (idx) => ((idx + 3) % 12) + 1;       // 0 (Apr) -> 4 ... 9 (Jan) -> 1
export const quarterOf = (idx) => Math.floor(idx / 3);
export const periodKey = (fy, idx) => `${fy}|${idx}`;
export const periodLabel = (fy, idx) => `${MONTHS[idx]} ${monthYear(fy, idx)}`;

export const sanitize = (s) =>
  String(s || '').replace(/[\\/:*?"<>|\x00-\x1f]+/g, '_').replace(/\s+/g, ' ').trim().replace(/[. ]+$/, '');

/** Everything the extension can download. `file` is the file-name prefix. */
export const KINDS = {
  '1': { label: 'GSTR-1', file: 'GSTR1' },
  '2A': { label: 'GSTR-2A', file: 'GSTR2A' },
  '2B': { label: 'GSTR-2B', file: 'GSTR2B' },
  '3B': { label: 'GSTR-3B', file: 'GSTR3B' },
  CL: { label: 'Credit Ledger', file: 'CreditLedger' },
  CASH: { label: 'Cash Ledger', file: 'CashLedger' },
};
export const KIND_ORDER = ['1', '2A', '2B', '3B', 'CL', 'CASH'];
export const kindLabel = (k) => (KINDS[k] ? KINDS[k].label : `GSTR-${k}`);
export const isLedger = (k) => k === 'CL' || k === 'CASH';

export function fileName(kind, client, fy, idx, ext) {
  const mm = String(monthNumber(idx)).padStart(2, '0');
  const prefix = KINDS[kind] ? KINDS[kind].file : `GSTR${kind}`;
  return `${prefix}_${client.gstin}_${mm}${monthYear(fy, idx)}.${ext}`;
}

/** Ledger date range as dd/mm/yyyy: the month, or the whole quarter for a quarterly client. */
export function ledgerRange(fy, idx, quarterly) {
  const d2 = (n) => String(n).padStart(2, '0');
  const endY = monthYear(fy, idx), endM = monthNumber(idx);
  const first = quarterly ? quarterOf(idx) * 3 : idx;
  const startY = monthYear(fy, first), startM = monthNumber(first);
  const lastDay = new Date(endY, endM, 0).getDate();
  return { from: `01/${d2(startM)}/${startY}`, to: `${d2(lastDay)}/${d2(endM)}/${endY}` };
}

/** A client/period counts as "already downloaded" when every wanted return has a saved file. */
export function isDone(clientStatus, fy, idx, kinds) {
  const p = clientStatus && clientStatus[periodKey(fy, idx)];
  return !!p && kinds.length > 0 && kinds.every((k) => p[k] && p[k].file);
}

/** FY string + month index for the last completed calendar month. */
export function defaultPeriod(now = new Date()) {
  let m = now.getMonth() + 1;
  let y = now.getFullYear();
  m -= 1;
  if (m === 0) { m = 12; y -= 1; }
  const startYear = m >= 4 ? y : y - 1;
  return {
    fy: `${startYear}-${String((startYear + 1) % 100).padStart(2, '0')}`,
    idx: (m + 8) % 12,
  };
}

export const tpl = (str, vars) =>
  String(str).replace(/\{(\w+)\}/g, (_, k) => (k in vars ? vars[k] : `{${k}}`));

export function parseCsv(text) {
  const rows = [];
  let row = [], cur = '', q = false;
  const endRow = () => { row.push(cur); cur = ''; if (row.some((x) => x.trim() !== '')) rows.push(row); row = []; };
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"') { if (text[i + 1] === '"') { cur += '"'; i++; } else q = false; }
      else cur += ch;
    } else if (ch === '"') q = true;
    else if (ch === ',') { row.push(cur); cur = ''; }
    else if (ch === '\n' || ch === '\r') { if (ch === '\r' && text[i + 1] === '\n') i++; endRow(); }
    else cur += ch;
  }
  endRow();
  return rows;
}

const ALIASES = {
  name: ['name', 'clientname', 'client', 'tradename', 'legalname'],
  gstin: ['gstin', 'gstno', 'gstnumber'],
  username: ['username', 'gstusername', 'userid', 'gstuserid', 'loginid', 'user'],
  password: ['password', 'gstpassword', 'pass', 'pwd'],
  email: ['email', 'clientemail', 'emailid', 'mailid', 'to'],
  cc: ['cc', 'ccemail', 'ccemailoptional'],
  folder: ['folder', 'foldername', 'foldernameoptional'],
  frequency: ['frequency', 'freq', 'qm', 'mq', 'monthlyquarterly', 'quarterlymonthly', 'returnfrequency', 'qrmp', 'filingfrequency'],
  savepath: ['savepath', 'path', 'pathtosave', 'savelocation', 'folderpath', 'downloadpath'],
  active: ['active', 'activeyn', 'run', 'runyn', 'include'],
};
const keyOf = (h) => String(h ?? '').toLowerCase().replace(/[^a-z]/g, '');
// Loose header matching for the two newer columns (any header containing these words)
const FUZZY = { frequency: (k) => /frequency|quarterly|monthly/.test(k), savepath: (k) => /path/.test(k) };

/** 'Q' for quarterly clients, otherwise 'M' (blank = monthly). */
export const normFreq = (v) => (/^\s*(q|qtr|quarter|quarterly|qrmp)\b/i.test(String(v || '')) ? 'Q' : 'M');
/** Quarter-end months are June, September, December, March (index 2, 5, 8, 11 from April). */
export const isQuarterEnd = (idx) => idx % 3 === 2;
/** The months from the requested list that this client needs. */
export const periodsFor = (client, idxList) => (client.frequency === 'Q' ? idxList.filter(isQuarterEnd) : idxList);

/** Turn the Excel "save path" into folder segments inside the browser's Downloads folder.
 *  Chrome extensions can only write inside Downloads, so a full path is accepted only when it points into Downloads. */
export function resolveSavePath(raw) {
  const t = String(raw || '').trim().replace(/^["']|["']$/g, '');
  if (!t) return { segments: null };
  let parts = t.split(/[\\/]+/).filter(Boolean);
  const isAbs = /^[a-zA-Z]:/.test(t) || /^[\\/]/.test(t) || /^~/.test(t);
  if (isAbs) {
    const k = parts.findIndex((x) => x.toLowerCase() === 'downloads');
    if (k < 0) return { error: `save path "${t}" is outside the Downloads folder — Chrome extensions can only save inside Downloads (use a sub-folder such as "Clients\\ABC Traders", or make a Windows junction inside Downloads that points to that folder)` };
    parts = parts.slice(k + 1);
  }
  const segments = parts.map(sanitize).filter((x) => x && x !== '.' && x !== '..');
  if (!segments.length) return { error: `save path "${t}" has no sub-folder inside Downloads — add a folder name after Downloads` };
  return { segments };
}

const SAMPLE_GSTIN = '24ABCDE1234F1Z5';

/** rows = array of arrays, from Excel or CSV. The header row is found automatically (it need not be row 1),
 *  headers are matched loosely, and the result explains what was skipped and why. */
export function analyzeRows(rows) {
  const info = { rows: 0, headerRow: 0, columns: [], noGstin: 0, sample: 0, missingCols: [] };
  rows = rows.map((r) => r || []);
  let h = rows.slice(0, 25).findIndex((r) => r.some((x) => ALIASES.gstin.includes(keyOf(x))));
  if (h < 0) { info.missingCols = ['GSTIN']; return { clients: [], info }; }
  info.headerRow = h + 1;
  const head = rows[h].map(keyOf);
  const idxOf = (f) => {
    let i = head.findIndex((x) => ALIASES[f].includes(x));
    if (i < 0 && FUZZY[f]) i = head.findIndex((x) => x && FUZZY[f](x));
    return i;
  };
  const ix = Object.fromEntries(Object.keys(ALIASES).map((f) => [f, idxOf(f)]));
  info.columns = Object.keys(ix).filter((f) => ix[f] >= 0);
  info.missingCols = ['username', 'password'].filter((f) => ix[f] < 0);
  const get = (r, f) => (ix[f] < 0 ? '' : String(r[ix[f]] ?? '').trim());
  const clients = [];
  for (const r of rows.slice(h + 1)) {
    if (!r.some((x) => String(x ?? '').trim() !== '')) continue;
    info.rows++;
    const gstin = get(r, 'gstin').toUpperCase().replace(/\s+/g, '');
    if (!gstin) { info.noGstin++; continue; }
    if (gstin === SAMPLE_GSTIN) { info.sample++; continue; }          // the template's example row
    const username = get(r, 'username');
    clients.push({
      id: gstin, name: (get(r, 'name').replace(/\s*\(delete this row\)/i, '').trim()) || username || gstin, gstin,
      username, password: String(r[ix.password] ?? '').trim(),
      email: get(r, 'email'), cc: get(r, 'cc'), folder: get(r, 'folder'),
      frequency: normFreq(get(r, 'frequency')), savePath: get(r, 'savepath'),
      active: !/^(n|no|0|false|inactive|skip)$/i.test(get(r, 'active')),
    });
  }
  return { clients, info };
}

export const clientsFromRows = (rows) => analyzeRows(rows).clients;

export const clientsFromCsv = (text) => clientsFromRows(parseCsv(text.replace(/^\uFEFF/, '')));

export const extMime = (ext) => ({
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  xls: 'application/vnd.ms-excel',
  json: 'application/json',
  pdf: 'application/pdf',
  zip: 'application/zip',
}[ext] || 'application/octet-stream');

/** Sniff bytes so an HTML error page is never saved/emailed as a return. */
export function sniffExt(bytes) {
  if (!bytes || bytes.length < 50) return null;
  if (bytes[0] === 0x50 && bytes[1] === 0x4b) return 'xlsx';            // "PK" zip container
  if (bytes[0] === 0xd0 && bytes[1] === 0xcf) return 'xls';
  if (bytes[0] === 0x25 && bytes[1] === 0x50 && bytes[2] === 0x44 && bytes[3] === 0x46) return 'pdf';   // "%PDF"
  const head = String.fromCharCode(...bytes.subarray(0, 20)).trimStart();
  if (head.startsWith('{') || head.startsWith('[')) return 'json';
  return null;
}
