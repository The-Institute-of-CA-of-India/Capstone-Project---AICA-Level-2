import test from 'node:test';
import assert from 'node:assert/strict';
import { openDb } from '../app/server/db.js';
import { readSheet } from '../app/server/xlsx.js';
import * as at from '../app/server/attendance.js';
import { CITIES, cityAt } from '../app/server/cities.js';
import { today } from '../app/server/util.js';

const bad = (status, fn) => assert.throws(fn, (e) => e.status === status, `expected ${status}`);
function office() {
  const d = openDb(':memory:'), b1 = d.insert('branches', { code: 'A', name: 'A' }), b2 = d.insert('branches', { code: 'B', name: 'B' });
  const add = (code, role, branch = b1) => d.get('SELECT * FROM users WHERE id=?', d.insert('users', { code, name: code, email: code + '@t.example', branch_id: branch, role, password_hash: 'x' }));
  const o = { d, b1, owner: add('own', 'owner'), partner: add('par', 'partner'), staff: add('stf', 'staff'), mate: add('mate', 'staff'), far: add('far', 'staff', b2), auditor: add('aud', 'auditor') };
  d.run('UPDATE branches SET manager_id=? WHERE id=?', o.partner.id, b1);
  at.saveOffice(d, o.owner, b1, { coords: '13.0827, 80.2707', radius: 150 });
  return o;
}
test('attendance: check in, check out and place', () => {
  const { d, owner, staff, auditor, b1 } = office(), near = { lat: 13.0828, lng: 80.2708, accuracy: 12 };
  bad(409, () => at.checkOut(d, staff, near)); bad(403, () => at.checkIn(d, auditor, near));
  assert.equal(at.checkIn(d, staff, near).place, 'At office'); bad(409, () => at.checkIn(d, staff, near));
  assert.equal(at.checkOut(d, staff, { lat: 13.2, lng: 80.2707, accuracy: 20 }).place, 'Away');
  assert.equal(at.checkIn(d, staff, { why: 'denied' }).place, 'Location not allowed'); at.checkOut(d, staff, { lat: '13', lng: null });
  assert.equal(at.checkIn(d, owner, { ...near, accuracy: 4000 }).place, 'Rough location');
  assert.equal(at.checkOut(d, owner, { lat: 999, lng: 80 }).place, 'Location not available');
  bad(403, () => at.saveOffice(d, staff, b1, { coords: '1,1', radius: 100 })); bad(422, () => at.saveOffice(d, owner, b1, { coords: 'here', radius: 100 })); bad(422, () => at.saveOffice(d, owner, b1, { coords: '1,1', radius: 5 }));
  const km = at.metres({ lat: 13, lng: 80 }, { lat: 14, lng: 80 }); assert.ok(km > 111000 && km < 111400);
});
test('attendance: who sees what, forgotten check-out and export', () => {
  const { d, owner, partner, staff, mate, far } = office();
  for (const u of [staff, mate, far, owner]) at.checkIn(d, u, {});
  const seen = (u) => at.attendance(d, u, {}).list.map((r) => r.person).sort().join();
  assert.equal(seen(staff), 'stf'); assert.equal(seen(partner), 'mate,stf'); assert.equal(seen(owner), 'far,mate,own,stf');
  assert.equal(at.attendance(d, staff, { staff: String(mate.id) }).list.length, 0); assert.equal(at.attendance(d, staff, {}).offices, null);
  const old = d.insert('attendance', { user_id: staff.id, work_date: '2026-01-05', in_at: '2026-01-05T04:00:00.000Z' }), other = d.insert('attendance', { user_id: far.id, work_date: '2026-01-05', in_at: '2026-01-05T04:00:00.000Z' });
  const fix = { time: '18:30', reason: 'Forgot' };
  bad(403, () => at.fixCheckOut(d, staff, old, fix)); bad(404, () => at.fixCheckOut(d, partner, other, fix)); bad(422, () => at.fixCheckOut(d, partner, old, { ...fix, time: '09:00' })); bad(422, () => at.fixCheckOut(d, partner, old, { time: '18:30' }));
  at.fixCheckOut(d, partner, old, fix); bad(409, () => at.fixCheckOut(d, partner, old, fix));
  assert.equal(at.attendance(d, partner, { from: '2026-01-01', to: '2026-01-31' }).list[0].minutes, 540);
  d.run('UPDATE attendance SET in_at=? WHERE user_id=? AND work_date=?', new Date(Date.now() - 17 * 3600e3).toISOString(), mate.id, today());
  at.checkIn(d, mate, {});
  assert.deepEqual(at.attendance(d, partner, { staff: String(mate.id) }).list.map((r) => r.current), [true, false]);
  const sheet = readSheet(at.exportAttendance(d, partner, { from: '2026-01-01', to: '2026-01-31' }).xlsx); assert.match(JSON.stringify(sheet), /18:30/); assert.match(JSON.stringify(sheet), /Forgot/);
});

test('attendance: city names', () => {
  assert.equal(cityAt(13.0418, 80.2341), 'Chennai, Tamil Nadu'); assert.equal(cityAt(11.0183, 76.9725), 'Coimbatore, Tamil Nadu'); assert.equal(cityAt(12.9352, 77.6245), 'Bengaluru, Karnataka');
  assert.match(cityAt(12.45, 79.9), /^Near /); assert.equal(cityAt(0, 0), null); assert.equal(cityAt(null, null), null); assert.equal(cityAt(11.93, 79.83), 'Puducherry');
  assert.equal(new Set(CITIES.map((c) => c.name)).size, CITIES.length);
  for (const c of CITIES) { assert.ok(c.lat > 6 && c.lat < 36 && c.lng > 68 && c.lng < 97.5, c.name);
    const peers = CITIES.filter((x) => x.state === c.state && x !== c); assert.ok(!peers.length || Math.min(...peers.map((x) => at.metres(x, c))) < 300000, `${c.name} is far from its state`); }
  const { d, owner, staff } = office(); at.checkIn(d, staff, { lat: 13.0828, lng: 80.2708, accuracy: 10 });
  const seen = at.attendance(d, owner, {}); assert.equal(seen.list[0].in_city, 'Chennai, Tamil Nadu'); assert.equal(seen.list[0].out_city, null); assert.equal(seen.offices.find((o) => o.name === 'A').city, 'Chennai, Tamil Nadu');
  assert.equal(at.myStatus(d, staff).open.in_city, 'Chennai, Tamil Nadu'); assert.match(JSON.stringify(readSheet(at.exportAttendance(d, owner, {}).xlsx)), /Chennai, Tamil Nadu/);
});
