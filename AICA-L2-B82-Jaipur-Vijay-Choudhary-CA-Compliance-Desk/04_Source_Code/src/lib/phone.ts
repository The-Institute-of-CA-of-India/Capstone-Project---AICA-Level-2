/**
 * Indian mobile number in the form WhatsApp links need: 91 followed by ten
 * digits. Returns null if it cannot be one.
 */
export function normalisePhone(input: string): string | null {
  let digits = input.replace(/\D/g, "").replace(/^00/, "");
  if (digits.length === 11 && digits.startsWith("0")) digits = digits.slice(1);
  if (digits.length === 10) digits = `91${digits}`;
  return /^91[6-9]\d{9}$/.test(digits) ? digits : null;
}
