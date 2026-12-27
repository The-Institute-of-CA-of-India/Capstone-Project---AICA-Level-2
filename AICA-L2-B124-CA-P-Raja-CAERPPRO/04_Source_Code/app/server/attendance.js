// Staff check-in and check-out. The time always comes from the server; the place comes from the person's own device.
import { can, reportableUsers } from './access.js';
import { fail, isDate, istDate, json, now, today } from './util.js';
import { cityAt } from './cities.js';
import { writeXlsx } from './xlsx.js';

const OPEN_HOURS = 16; // after this a forgotten check-out no longer blocks the next check-in
const ROUGH = 500; // metres; a computer without GPS often guesses worse than this
const WHY = { denied: 'Location not allowed', unavailable: 'Location not available', timeout: 'Location took too long', unsupported: 'Location not supported' };

const places = (db) => json(db.meta('office_places'), {});
export const metres = (a, b) => {
  const r = Math.PI / 180, s = Math.sin((b.lat - a.lat) * r / 2) ** 2 + Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lng - a.lng) * r / 2) ** 2;
  return Math.round(2 * 6371000 * Math.asin(Math.sqrt(s)));
};
const number = (v, limit) => typeof v === 'number' && Number.isFinite(v) && Math.abs(v) <= limit;

/** What is stored for one press of the button. Without a usable location the reason is kept instead. */
function spot(db, body) {
  if (!number(body.lat, 90) || !number(body.lng, 180)) return { place: WHY[body.why] ?? WHY.unavailable };
  const here = { lat: body.lat, lng: body.lng }, acc = number(body.accuracy, 1e7) ? Math.round(Math.abs(body.accuracy)) : null;
  const near = Object.entries(places(db)).map(([id, p]) => ({ id: Number(id), radius: p.radius, dist: metres(here, p) })).sort((a, b) => a.dist - b.dist)[0];
  const place = !near ? 'Office not set' : acc !== null && acc > ROUGH ? 'Rough location' : near.dist <= near.radius + Math.min(acc ?? 0, 100) ? 'At office' : 'Away';
  return { ...here, acc, dist: near?.dist ?? null, place };
}
const columns = (prefix, s) => Object.fromEntries(['lat', 'lng', 'acc', 'dist', 'place'].map((k) => [`${prefix}_${k}`, s[k] ?? null]));

const openSince = () => new Date(Date.now() - OPEN_HOURS * 3600e3).toISOString();
const openEntry = (db, u) => db.get('SELECT * FROM attendance WHERE user_id=? AND out_at IS NULL AND in_at>? ORDER BY id DESC',
  u.id, openSince());

export function checkIn(db, u, body) {
  if (!can.write(u)) fail(403, 'Your role does not check in.');
  return db.tx(() => {
    if (openEntry(db, u)) fail(409, 'You are already checked in.');
    const s = spot(db, body), at = now();
    const id = db.insert('attendance', { user_id: u.id, work_date: istDate(at), in_at: at, ...columns('in', s) });
    db.audit(u.id, 'attendance', id, 'checked in', { place: s.place });
    return { id, place: s.place };
  });
}

export function checkOut(db, u, body) {
  return db.tx(() => {
    const entry = openEntry(db, u) ?? fail(409, 'You are not checked in.');
    const s = spot(db, body);
    db.update('attendance', entry.id, { out_at: now(), ...columns('out', s) });
    db.audit(u.id, 'attendance', entry.id, 'checked out', { place: s.place });
    return { id: entry.id, place: s.place };
  });
}

/** For a forgotten check-out. Nobody can fill in their own, except the owner. */
export function fixCheckOut(db, u, id, body) {
  return db.tx(() => {
    const entry = db.get('SELECT * FROM attendance WHERE id=?', id);
    if (!entry || !reportableUsers(db, u).some((x) => x.id === entry.user_id)) fail(404, 'Entry not found.');
    if (!can.assignWork(u) || (entry.user_id === u.id && u.role !== 'owner')) fail(403, 'Ask your in-charge to fill in the check-out.');
    if (entry.out_at) fail(409, 'This entry already has a check-out.');
    const reason = String(body.reason ?? '').trim().slice(0, 300);
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(body.time ?? '')) fail(422, 'Enter the time.', { time: 'Required' });
    if (!reason) fail(422, 'Give the reason.', { reason: 'Required' });
    const at = new Date(`${entry.work_date}T${body.time}:00+05:30`).toISOString();
    if (at <= entry.in_at) fail(422, 'The check-out must be after the check-in.', { time: 'Too early' });
    if (at > now()) fail(422, 'The check-out cannot be in the future.', { time: 'In the future' });
    db.update('attendance', id, { out_at: at, out_place: 'Filled in', fixed_by: u.id, fix_reason: reason });
    db.audit(u.id, 'attendance', id, 'check-out filled in', { time: body.time, reason });
    return { id };
  });
}

const cities = (r) => ({ in_city: cityAt(r.in_lat, r.in_lng), out_city: cityAt(r.out_lat, r.out_lng) });
const minutes = (r) => (r.out_at ? Math.max(0, Math.round((Date.parse(r.out_at) - Date.parse(r.in_at)) / 6e4)) : null);

function rows(db, u, q) {
  const from = isDate(q.from ?? '') ? q.from : today().slice(0, 8) + '01', to = isDate(q.to ?? '') ? q.to : today();
  const people = reportableUsers(db, u), wanted = people.filter((x) => !q.staff || x.id === Number(q.staff));
  const list = db.all(`SELECT a.*, x.name AS person, b.name AS branch, f.name AS fixer FROM attendance a JOIN users x ON x.id=a.user_id JOIN branches b ON b.id=x.branch_id
    LEFT JOIN users f ON f.id=a.fixed_by WHERE a.work_date BETWEEN ? AND ? AND a.user_id IN (${wanted.map((x) => Number(x.id)).join(',') || '0'}) ORDER BY a.in_at DESC`, from, to)
    .map((r) => ({ ...r, ...cities(r), minutes: minutes(r), current: !r.out_at && r.in_at > openSince(), canFix: !r.out_at && can.assignWork(u) && (r.user_id !== u.id || u.role === 'owner') }));
  return { from, to, people, list };
}

const withCity = (r) => (r ? { ...r, ...cities(r) } : null);
export const myStatus = (db, u) => ({ allowed: can.write(u), open: withCity(openEntry(db, u)), today: db.all('SELECT * FROM attendance WHERE user_id=? AND work_date=? ORDER BY id', u.id, today()).map((r) => ({ ...r, ...cities(r), minutes: minutes(r) })) });

export function attendance(db, u, q) {
  const { from, to, people, list } = rows(db, u, q), date = today(), team = people.filter((x) => x.active && x.role !== 'auditor');
  const present = new Set(db.all('SELECT DISTINCT user_id FROM attendance WHERE work_date=?', date).map((r) => r.user_id));
  return {
    me: myStatus(db, u), from, to, list, people: people.map(({ id, name }) => ({ id, name })),
    notYet: team.length > 1 ? team.filter((x) => !present.has(x.id)).map((x) => x.name) : null,
    offices: can.administer(u) ? db.all('SELECT id,name FROM branches WHERE active=1 ORDER BY name').map((b) => ({ ...b, ...places(db)[b.id] })).map((b) => ({ ...b, city: cityAt(b.lat, b.lng) })) : null,
  };
}

export function saveOffice(db, u, id, body) {
  if (!can.administer(u)) fail(403, 'Only the Firm Owner can set the office location.');
  if (!db.get('SELECT 1 FROM branches WHERE id=?', id)) fail(404, 'Branch not found.');
  const all = places(db), text = String(body.coords ?? '').trim();
  if (!text) delete all[id];
  else {
    const m = text.match(/^(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)$/), lat = Number(m?.[1]), lng = Number(m?.[2]), radius = Number(body.radius);
    if (!m || !number(lat, 90) || !number(lng, 180)) fail(422, 'Enter the location as latitude, longitude.', { coords: 'For example 13.0827, 80.2707' });
    if (!(radius >= 20 && radius <= 5000)) fail(422, 'Enter a distance from 20 to 5000 metres.', { radius: '20 to 5000' });
    all[id] = { lat, lng, radius: Math.round(radius) };
  }
  db.setMeta('office_places', JSON.stringify(all));
  db.audit(u.id, 'settings', id, text ? 'office location set' : 'office location removed');
  return { ok: true };
}

export const mapLink = (lat, lng) => `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
const clock = new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Kolkata', hour: '2-digit', minute: '2-digit' });
const time = (iso) => (iso ? clock.format(new Date(iso)) : '');
export function exportAttendance(db, u, q) {
  const { from, to, list } = rows(db, u, q), map = (lat, lng) => (lat == null ? '' : mapLink(lat, lng));
  const cols = [['Date', 13], ['Employee', 24], ['Branch', 18], ['Check in', 10], ['Check-in place', 20], ['Check-in city', 28], ['Check-in map', 44], ['Check out', 10], ['Check-out place', 20], ['Check-out city', 28], ['Check-out map', 44], ['Hours', 9], ['Remarks', 40]];
  return { name: `attendance-${from}-to-${to}`, xlsx: writeXlsx([{ name: 'Attendance', columns: cols.map(([label, width]) => ({ label, width })), rows: list.map((r) => [r.work_date, r.person, r.branch, time(r.in_at), r.in_place, r.in_city ?? '', map(r.in_lat, r.in_lng),
    time(r.out_at), r.out_place ?? '', r.out_city ?? '', map(r.out_lat, r.out_lng), r.minutes == null ? '' : Math.round(r.minutes / 0.6) / 100, r.fix_reason ? `Check-out filled in by ${r.fixer}: ${r.fix_reason}` : '']) }]) };
}
