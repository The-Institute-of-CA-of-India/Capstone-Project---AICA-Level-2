/**
 * Indian financial year: 1 April to 31 March, labelled like "FY2024-25".
 * Matches the database helpers public.fy_label() and public.is_valid_fy().
 */

export type DateInput = Date | string;

/** Calendar date in India, whatever time zone the server or browser runs in. */
const IST_DATE = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" });

/**
 * Calendar year and month (1-12) of a date.
 * A plain "YYYY-MM-DD" date is read as written, so no time-zone shift can move
 * it across 1 April. A timestamp (a Date, or a string with a time, such as a
 * Supabase timestamptz in UTC) is first converted to the calendar date in
 * India: 2026-03-31T19:00:00Z is 1 April 00:30 IST, so FY2026-27.
 */
function yearMonth(date: DateInput): { year: number; month: number } {
  if (typeof date === "string") {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date.trim());
    if (m) return { year: Number(m[1]), month: Number(m[2]) };
    date = new Date(date);
  }
  if (Number.isNaN(date.getTime())) throw new RangeError(`Invalid date: ${String(date)}`);
  const [year, month] = IST_DATE.format(date).split("-").map(Number);
  return { year, month };
}

/** Year the financial year starts in: 2024-05-10 → 2024, 2025-02-01 → 2024. */
export function fyStartYear(date: DateInput): number {
  const { year, month } = yearMonth(date);
  return month >= 4 ? year : year - 1;
}

/** Label for an FY start year: 2024 → "FY2024-25", 2099 → "FY2099-00". */
export function fyLabel(startYear: number): string {
  return `FY${startYear}-${String((startYear + 1) % 100).padStart(2, "0")}`;
}

/** Financial year of a date: fyOf("2024-04-01") → "FY2024-25", fyOf("2025-03-31") → "FY2024-25". */
export function fyOf(date: DateInput): string {
  return fyLabel(fyStartYear(date));
}

/** Start year of a valid label ("FY2024-25" → 2024), or null if malformed or inconsistent. */
export function parseFy(label: string): number | null {
  const m = /^FY(\d{4})-(\d{2})$/.exec(label);
  if (!m) return null;
  const start = Number(m[1]);
  return (start + 1) % 100 === Number(m[2]) ? start : null;
}

/** First and last day of a financial year as ISO dates: 2024 → 2024-04-01 to 2025-03-31. */
export function fyBounds(startYear: number): { start: string; end: string } {
  return { start: `${startYear}-04-01`, end: `${startYear + 1}-03-31` };
}
