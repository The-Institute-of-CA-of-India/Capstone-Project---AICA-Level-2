// Format checks for Indian identifiers. These confirm shape and check digit only, not registration.
export const PAN = /^[A-Z]{5}[0-9]{4}[A-Z]$/;
export const TAN = /^[A-Z]{4}[0-9]{5}[A-Z]$/;
export const CIN = /^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$/;
export const LLPIN = /^[A-Z]{3}-[0-9]{4}$/;

const CHARS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
export function gstinCheckDigit(first14) {
  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const p = CHARS.indexOf(first14[i]) * (i % 2 ? 2 : 1);
    sum += Math.floor(p / 36) + (p % 36);
  }
  return CHARS[(36 - (sum % 36)) % 36];
}
export const isGstin = (g) => /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(g) && gstinCheckDigit(g.slice(0, 14)) === g[14];

/** Returns { field: message } for identifiers that do not look right. */
export function identifierProblems(c) {
  const out = {};
  if (c.pan && !PAN.test(c.pan)) out.pan = 'PAN should look like AAAAA9999A.';
  if (c.tan && !TAN.test(c.tan)) out.tan = 'TAN should look like AAAA99999A.';
  if (c.cin && !CIN.test(c.cin)) out.cin = 'CIN should be 21 characters, for example U12345TN2020PTC123456.';
  if (c.llpin && !LLPIN.test(c.llpin)) out.llpin = 'LLPIN should look like AAA-9999.';
  for (const g of c.gstins ?? []) {
    if (!isGstin(g)) out.gstins = `${g} is not a valid GSTIN (format or check digit).`;
    else if (c.pan && g.slice(2, 12) !== c.pan) out.gstins = `${g} does not contain the client PAN.`;
  }
  return out;
}
