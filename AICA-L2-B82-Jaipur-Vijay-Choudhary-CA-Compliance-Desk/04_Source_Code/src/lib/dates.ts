/**
 * Calendar dates are "YYYY-MM-DD" strings. All arithmetic is done in UTC so the
 * server's own timezone can never move a date.
 */
export type IsoDate = string;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const monthName = (month: number) => MONTHS[month - 1];

export function parts(date: IsoDate) {
  const [year, month, day] = date.split("-").map(Number);
  return { year, month, day };
}

/** Month may fall outside 1-12; it rolls into the neighbouring year. */
export function isoDate(year: number, month: number, day: number): IsoDate {
  return new Date(Date.UTC(year, month - 1, day)).toISOString().slice(0, 10);
}

export const daysInMonth = (year: number, month: number) =>
  new Date(Date.UTC(year, month, 0)).getUTCDate();

/** The given day of a month, or the month's last day if it is shorter. */
export function clampedDate(year: number, month: number, day: number): IsoDate {
  const first = parts(isoDate(year, month, 1));
  return isoDate(first.year, first.month, Math.min(day, daysInMonth(first.year, first.month)));
}

export const todayInIndia = (now: Date = new Date()): IsoDate =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(now);

export function addDays(date: IsoDate, days: number): IsoDate {
  const { year, month, day } = parts(date);
  return isoDate(year, month, day + days);
}

export function addMonths(date: IsoDate, months: number): IsoDate {
  const { year, month, day } = parts(date);
  return clampedDate(year, month + months, day);
}

export const startOfMonth = (date: IsoDate): IsoDate => `${date.slice(0, 7)}-01`;

export const daysBetween = (from: IsoDate, to: IsoDate) =>
  Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);

/** 11 Dec 2026 */
export function formatDate(date: IsoDate): string {
  const { year, month, day } = parts(date);
  return `${day} ${monthName(month)} ${year}`;
}

/** Weekends and holidays are pointed out; the due date itself never moves. */
export function dayNote(date: IsoDate, holidays: ReadonlyMap<IsoDate, string>): string | null {
  const weekday = new Date(`${date}T00:00:00Z`).getUTCDay();
  const notes = [
    weekday === 0 ? "Sunday" : weekday === 6 ? "Saturday" : null,
    holidays.has(date) ? `Holiday: ${holidays.get(date)}` : null,
  ].filter(Boolean);
  return notes.length ? notes.join(" · ") : null;
}
