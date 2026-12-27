// Numbering of quotations, invoices, receipts, credit notes and expense vouchers.
// The firm sets the pattern and the next number once, so numbers can carry on from its earlier books.
import { can } from './access.js';
import { fyOf } from './gst.js';
import { fail, json, today } from './util.js';

const KINDS = {
  quote: ['quotes', 'QT/{FY}/{NO}', 'Quotation'], invoice: ['invoices', 'INV/{FY}/{NO}', 'Invoice'], receipt: ['receipts', 'RCT/{FY}/{NO}', 'Receipt'],
  credit: ['credit_notes', 'CN/{FY}/{NO}', 'Credit note'], expense: ['expenses', 'EXP/{FY}/{NO}', 'Expense voucher'],
};
const settings = (db, kind) => ({ pattern: KINDS[kind][1], digits: 4, next: 0, fy: '', ...json(db.meta('series_' + kind), {}) });
/** Without the year in the pattern, numbers run on for ever; with it, they restart each April. */
const yearly = (pattern) => /\{(FY|YEAR)\}/.test(pattern);
const write = (s, fy, no) => s.pattern.replace('{FY}', fy).replace('{YEAR}', `20${fy}`).replace('{NO}', String(no).padStart(s.digits, '0'));
const highest = (db, kind, s, fy) => (yearly(s.pattern) ? db.get(`SELECT MAX(seq) AS n FROM ${KINDS[kind][0]} WHERE fy=?`, fy) : db.get(`SELECT MAX(seq) AS n FROM ${KINDS[kind][0]}`)).n ?? 0;

export function nextNumber(db, kind, date) {
  const s = settings(db, kind), fy = fyOf(date), start = !yearly(s.pattern) || s.fy === fy ? s.next : 0;
  const seq = Math.max(highest(db, kind, s, fy) + 1, start);
  return { fy, seq, number: write(s, fy, seq) };
}

export const seriesList = (db) => Object.entries(KINDS).map(([kind, [, , label]]) => {
  const s = settings(db, kind), n = nextNumber(db, kind, today());
  return { kind, label, pattern: s.pattern, digits: s.digits, next: n.seq, sample: n.number };
});

export function saveSeries(db, u, kind, body) {
  if (!can.administer(u)) fail(403, 'Only the Firm Owner can change numbering.');
  if (!Object.hasOwn(KINDS, kind)) fail(404, 'Not found.');
  const pattern = String(body.pattern ?? '').trim(), digits = Number(body.digits), next = Number(body.next), fy = fyOf(today());
  if ((pattern.match(/\{NO\}/g) ?? []).length !== 1 || !/^[A-Za-z0-9/-]*$/.test(pattern.replace(/\{(NO|FY|YEAR)\}/g, '')) || (pattern.match(/\{(FY|YEAR)\}/g) ?? []).length > 1)
    fail(422, 'Use letters, digits, / and - with {NO} once, and {FY} or {YEAR} if wanted.', { pattern: 'Not valid' });
  if (!Number.isInteger(digits) || digits < 1 || digits > 6) fail(422, 'Digits must be 1 to 6.', { digits: 'Not valid' });
  if (!Number.isInteger(next) || next < 1 || next > 999999) fail(422, 'Enter the next number.', { next: 'Not valid' });
  const s = { pattern, digits, next, fy }, used = highest(db, kind, s, fy);
  if (next <= used) fail(422, `Number ${used} is already used in this series. Enter ${used + 1} or more.`, { next: 'Already used' });
  const sample = write(s, fy, next);
  if (['invoice', 'credit'].includes(kind) && write(s, fy, Math.max(next, 10 ** digits - 1)).length > 16) fail(422, `"${sample}" can grow past 16 characters, the limit under the GST rules. Shorten the pattern.`, { pattern: 'Too long' });
  db.setMeta('series_' + kind, JSON.stringify(s));
  db.audit(u.id, 'numbering', null, 'changed', { kind, pattern, next });
  return { ok: true, sample };
}
