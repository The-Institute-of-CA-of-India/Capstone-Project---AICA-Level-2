export class HttpError extends Error {
  constructor(status, message, fields) { super(message); this.status = status; this.fields = fields; }
}
export const fail = (status, message, fields) => { throw new HttpError(status, message, fields); };

const ist = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' });
/** Calendar date in India, as YYYY-MM-DD. */
export const today = () => ist.format(new Date());
export const istDate = (iso) => (iso ? ist.format(new Date(iso)) : null);
export const now = () => new Date().toISOString();
export const addDays = (date, n) => new Date(Date.parse(date + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10);
export const isDate = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(s + 'T00:00:00Z'))
  && new Date(s + 'T00:00:00Z').toISOString().slice(0, 10) === s;
export const json = (s, fallback = []) => { try { return s ? JSON.parse(s) : fallback; } catch { return fallback; } };
