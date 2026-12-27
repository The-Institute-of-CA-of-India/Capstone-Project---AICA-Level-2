import { api, query } from '../api.js';
import { h, header, card, table, badge, select, field, stat, dialog, toast, empty, fmtDate } from '../ui.js';
import { session, render } from '../app.js';

const clock = (iso) => new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
const hours = (m) => (m == null ? '—' : `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`);
const far = (d) => (d >= 1000 ? `${(d / 1000).toFixed(1)} km` : `${d} m`);

/** Asks the device where it is. Never throws: a refusal is recorded as the reason. */
const locate = () => new Promise((resolve) => {
  if (!navigator.geolocation || !isSecureContext) return resolve({ why: 'unsupported' });
  navigator.geolocation.getCurrentPosition(
    ({ coords: c }) => resolve({ lat: c.latitude, lng: c.longitude, accuracy: c.accuracy }),
    (e) => resolve({ why: { 1: 'denied', 3: 'timeout' }[e.code] ?? 'unavailable' }),
    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
});

/** The map opens in Google Maps only when someone clicks it; nothing is sent to Google before that. */
const place = (r, side) => {
  const lat = r[side + '_lat'], lng = r[side + '_lng'], name = r[side + '_place'], city = r[side + '_city'], dist = r[side + '_dist'], acc = r[side + '_acc'];
  if (!name) return null;
  return h('div', { class: 'spot' }, badge(name), lat != null && h('a', { href: `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`, target: '_blank', rel: 'noopener noreferrer' }, '📍 Google Maps'), city && h('div', { class: 'city' }, city),
    lat != null && h('div', { class: 'muted small' }, [dist != null && name !== 'At office' && `${far(dist)} from office`, acc != null && `accurate to ${far(acc)}`].filter(Boolean).join(' · ')));
};
const moment = (r, side) => (r[side + '_at'] ? h('div', null, h('b', null, clock(r[side + '_at'])), place(r, side)) : r.current ? h('span', { class: 'muted' }, 'Still checked in') : h('span', { class: 'overdue' }, 'No check-out'));

export function checkCard(me) {
  if (!me.allowed) return null;
  const { open } = me, action = open ? 'check-out' : 'check-in', label = open ? 'Check out' : 'Check in';
  const button = h('button', { class: 'primary big', onclick: async () => {
    button.disabled = true; button.textContent = 'Finding your location…';
    const where = await locate();
    try {
      const r = await api.post('attendance/' + action, where);
      toast(where.why ? `${open ? 'Checked out' : 'Checked in'} without a location: ${r.place.toLowerCase()}.` : `${open ? 'Checked out' : 'Checked in'}. ${r.place}.`, !!where.why);
      render();
    } catch (e) { toast(e.message, true); button.disabled = false; button.textContent = label; }
  } }, label);
  const done = me.today.reduce((sum, r) => sum + (r.minutes ?? 0), 0);
  return card('My attendance', h('div', { class: 'check' }, button, h('div', null,
    h('b', null, open ? `Checked in at ${clock(open.in_at)}` : me.today.length ? 'Checked out' : 'Not checked in yet'), open && place(open, 'in'),
    done > 0 && h('div', { class: 'muted' }, `Completed today: ${hours(done)}`))),
    h('p', { class: 'muted small' }, 'Your location is taken only when you press this button, and is seen by you, the Firm Owner and your in-charge. You are not tracked in between.'));
}

const fixDialog = (r) => dialog('Fill in the check-out', h('div', { class: 'fields' }, field({ n: 'time', l: 'Check-out time (24-hour, HH:MM)', req: true, hint: '18:30' }), field({ n: 'reason', l: 'Reason', req: true })),
  async (data) => { await api.post(`attendance/${r.id}/fix`, data); toast('Check-out filled in.'); render(); }, { intro: `${r.person}, ${fmtDate(r.work_date)}, checked in at ${clock(r.in_at)}.` });

function officeDialog(b) {
  const coords = field({ n: 'coords', l: 'Latitude, longitude', hint: '13.0827, 80.2707', help: 'In Google Maps, right-click the office and click the numbers to copy them. Leave blank to remove.' }, b.lat != null ? `${b.lat}, ${b.lng}` : '');
  const note = h('p', { class: 'muted small', role: 'status' });
  const here = h('button', { type: 'button', onclick: async () => {
    here.disabled = true; note.textContent = 'Finding your location…';
    const w = await locate();
    if (w.why) note.textContent = 'This device did not give its location. Paste it from Google Maps instead.';
    else { coords.querySelector('input').value = `${w.lat.toFixed(6)}, ${w.lng.toFixed(6)}`; note.textContent = `Accurate to ${far(Math.round(w.accuracy))}.` + (w.accuracy > 100 ? ' That is rough: use a phone, or paste it from Google Maps.' : ''); }
    here.disabled = false;
  } }, 'Use my present location');
  dialog(`Office location: ${b.name}`, h('div', null, h('div', { class: 'fields' }, coords, field({ n: 'radius', l: 'Counts as "At office" within (metres)', t: 'number', req: true }, b.radius ?? 150)), here, note),
    async (data) => { await api.put('attendance/office/' + b.id, data); toast('Office location saved.'); render(); });
}

export async function attendanceView({ params }) {
  const d = await api.get('attendance', params), team = d.people.length > 1;
  const control = (label, name, el) => { el.addEventListener('change', () => { location.hash = '#/attendance' + query({ ...params, [name]: el.value }); }); return h('label', null, label, el); };
  const total = d.list.reduce((sum, r) => sum + (r.minutes ?? 0), 0);
  return [
    header('Attendance', 'Office check-in and check-out, with the place shown on Google Maps.', h('a', { class: 'button', href: api.exportUrl('attendance', params) }, 'Export to Excel')),
    checkCard(d.me),
    h('div', { class: 'cards' }, stat('Entries shown', d.list.length), stat('Hours shown', hours(total)), stat('Without check-out', d.list.filter((r) => !r.out_at && !r.current).length, null, true), stat('Away from office', d.list.filter((r) => [r.in_place, r.out_place].includes('Away')).length)),
    d.notYet?.length > 0 && card(`Not checked in today (${d.notYet.length})`, h('p', null, d.notYet.join(', '))),
    card('Attendance register',
      h('div', { class: 'filters' }, control('From', 'from', h('input', { type: 'date', value: d.from })), control('To', 'to', h('input', { type: 'date', value: d.to })), team && control('Employee', 'staff', select('staff', d.people, params.staff, 'All'))),
      table([
        { label: 'Date', class: 'nowrap', cell: (r) => fmtDate(r.work_date) },
        team && { label: 'Employee', cell: (r) => h('div', null, r.person, h('div', { class: 'muted small' }, r.branch)) },
        { label: 'Check in', cell: (r) => moment(r, 'in') },
        { label: 'Check out', cell: (r) => h('div', null, moment(r, 'out'), r.fix_reason && h('div', { class: 'muted small' }, `By ${r.fixer}: ${r.fix_reason}`), r.canFix && h('div', null, h('button', { onclick: () => fixDialog(r) }, 'Fill in'))) },
        { label: 'Hours', class: 'nowrap', cell: (r) => hours(r.minutes) },
      ].filter(Boolean), d.list, { emptyTitle: 'No attendance in these dates', emptyHint: 'Entries appear when staff press Check in.' })),
    d.offices && card('Office locations (Firm Owner)', d.offices.length ? table([
      { label: 'Branch', cell: (b) => b.name },
      { label: 'Location', cell: (b) => (b.lat == null ? h('span', { class: 'muted' }, 'Not set') : h('a', { href: `https://www.google.com/maps/search/?api=1&query=${b.lat},${b.lng}`, target: '_blank', rel: 'noopener noreferrer' }, `📍 ${b.lat}, ${b.lng}`)) },
      { label: 'City', cell: (b) => b.city ?? '—' },
      { label: 'Within', cell: (b) => (b.radius ? `${b.radius} m` : '—') },
      { label: 'Action', cell: (b) => h('button', { onclick: () => officeDialog(b) }, b.lat == null ? 'Set' : 'Change') },
    ], d.offices) : empty('No branches', 'Add one under Masters.')),
  ].filter(Boolean);
}
