// GST arithmetic. Money is held in whole paise so nothing is lost to rounding.
import { fail } from './util.js';

export const STATES = { '01': 'Jammu and Kashmir', '02': 'Himachal Pradesh', '03': 'Punjab', '04': 'Chandigarh', '05': 'Uttarakhand', '06': 'Haryana', '07': 'Delhi', '08': 'Rajasthan', '09': 'Uttar Pradesh',
  10: 'Bihar', 11: 'Sikkim', 12: 'Arunachal Pradesh', 13: 'Nagaland', 14: 'Manipur', 15: 'Mizoram', 16: 'Tripura', 17: 'Meghalaya', 18: 'Assam', 19: 'West Bengal', 20: 'Jharkhand', 21: 'Odisha', 22: 'Chhattisgarh',
  23: 'Madhya Pradesh', 24: 'Gujarat', 26: 'Dadra and Nagar Haveli and Daman and Diu', 27: 'Maharashtra', 29: 'Karnataka', 30: 'Goa', 31: 'Lakshadweep', 32: 'Kerala', 33: 'Tamil Nadu', 34: 'Puducherry',
  35: 'Andaman and Nicobar Islands', 36: 'Telangana', 37: 'Andhra Pradesh', 38: 'Ladakh', 97: 'Other Territory' };
export const STATE_LIST = Object.entries(STATES).map(([id, name]) => ({ id, name })).sort((a, b) => a.name.localeCompare(b.name));
const NO_LEGISLATURE = ['04', '26', '31', '35', '38', '97'];
export const localTax = (code) => (NO_LEGISLATURE.includes(code) ? 'UTGST' : 'SGST');
export const RATES = [0, 5, 18, 40];

const squash = (s) => String(s ?? '').toLowerCase().replace(/&/g, 'and').replace(/[^a-z]/g, '');
export const stateCode = (name) => STATE_LIST.find((s) => squash(s.name) === squash(name))?.id ?? null;

/** Indian financial year of a date: 2026-12-23 gives 26-27. */
export function fyOf(date) {
  const [y, m] = date.split('-').map(Number), start = m >= 4 ? y : y - 1;
  return `${String(start % 100).padStart(2, '0')}-${String((start + 1) % 100).padStart(2, '0')}`;
}

export function toPaise(value, label, name) {
  const n = typeof value === 'string' && value.trim() === '' ? 0 : Number(value ?? 0);
  if (!Number.isFinite(n) || n < 0 || n > 1e9) fail(422, `${label}: enter a positive amount.`, name && { [name]: 'Not valid' });
  return Math.round(n * 100 + 1e-6);
}
export const rupees = (paise) => (paise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** lines: [{ kind, rate, amount }] in paise. Reimbursements carry no tax. The bill is rounded to the nearest rupee. */
export function totals(lines, intraState) {
  const out = { taxable: 0, reimbursement: 0, cgst: 0, sgst: 0, igst: 0 };
  const taxed = lines.map((l) => {
    if (l.kind === 'reimbursement') { out.reimbursement += l.amount; return { ...l, rate: 0, cgst: 0, sgst: 0, igst: 0 }; }
    const half = Math.round((l.amount * l.rate) / 200), igst = intraState ? 0 : Math.round((l.amount * l.rate) / 100);
    const tax = intraState ? { cgst: half, sgst: half, igst: 0 } : { cgst: 0, sgst: 0, igst };
    out.taxable += l.amount; out.cgst += tax.cgst; out.sgst += tax.sgst; out.igst += tax.igst;
    return { ...l, ...tax };
  });
  const exact = out.taxable + out.reimbursement + out.cgst + out.sgst + out.igst, total = Math.round(exact / 100) * 100;
  return { ...out, lines: taxed, round_off: total - exact, total };
}

const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
function say(n) {
  if (n >= 1e7) return `${say(Math.floor(n / 1e7))} Crore ${say(n % 1e7)}`.trim();
  if (n >= 1e5) return `${say(Math.floor(n / 1e5))} Lakh ${say(n % 1e5)}`.trim();
  if (n >= 1000) return `${say(Math.floor(n / 1000))} Thousand ${say(n % 1000)}`.trim();
  if (n >= 100) return `${ONES[Math.floor(n / 100)]} Hundred ${say(n % 100)}`.trim();
  return n < 20 ? ONES[n] : `${TENS[Math.floor(n / 10)]} ${ONES[n % 10]}`.trim();
}
export function inWords(paise) {
  const whole = Math.floor(paise / 100), rest = paise % 100;
  return `Rupees ${say(whole) || 'Zero'}${rest ? ` and ${say(rest)} Paise` : ''} Only`;
}
