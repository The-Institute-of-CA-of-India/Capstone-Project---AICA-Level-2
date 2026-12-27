// Run from the source folder:  node --test tests/
// Uses an in-memory database and a pretend mail sender. No real email is sent.
import test from 'node:test';
import assert from 'node:assert/strict';
import { writeFileSync } from 'node:fs';
import { openDb } from '../app/server/db.js';
import { createApp } from '../app/server/app.js';
import { createMailer, birthdayIn } from '../app/server/mail.js';
import { hashPassword } from '../app/server/auth.js';
import { seedCatalogue } from '../app/server/catalogue.js';
import { readSheet, writeXlsx } from '../app/server/xlsx.js';
import { today, addDays } from '../app/server/util.js';

const PASSWORD = 'test-pass-12345';
async function office() {
  const db = openDb(':memory:'), sent = [], hash = hashPassword(PASSWORD);
  seedCatalogue(db);
  db.insert('firm', { name: 'Test & Co', address: 'Line 1\nLine 2', phone: '12345' });
  const branch = db.insert('branches', { code: 'HO', name: 'Head Office' });
  const add = (code, name, role) => db.insert('users', { code, name, email: `${code}@test.example`, branch_id: branch, role, password_hash: hash });
  const ids = { owner: add('own', 'Olive Owner', 'owner'), staff: add('stf', 'Sam Staff', 'staff'), other: add('oth', 'Omar Other', 'staff'), auditor: add('aud', 'Ada Auditor', 'auditor') };
  db.update('branches', branch, { manager_id: ids.owner });
  const client = db.insert('clients', { legal_name: 'Alpha <Traders> & Sons', entity_type: 'LLP', branch_id: branch, risk: 'Low', status: 'Active', engagement: 'Signed' });
  let failure = null, hasPassword = false;
  const mailer = createMailer(db, {
    secrets: { exists: () => hasPassword, save: async () => { hasPassword = true; }, read: async () => 'x', clear: () => { hasPassword = false; } },
    send: async (m) => { if (failure) throw failure; sent.push(m); },
  });
  const server = createApp(db, { mailer });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}/api/`;
  const login = async (code) => {
    const head = { 'x-requested-with': 'ca-office' };
    const res = await fetch(base + 'login', { method: 'POST', headers: head, body: JSON.stringify({ email: `${code}@test.example`, password: PASSWORD }) });
    head.cookie = res.headers.get('set-cookie').split(';')[0];
    return async (method, path, body) => {
      const r = await fetch(base + path, { method, headers: head, body: body && (Buffer.isBuffer(body) ? body : JSON.stringify(body)) });
      const raw = Buffer.from(await r.arrayBuffer());
      return { status: r.status, raw, headers: r.headers, data: /json/.test(r.headers.get('content-type')) ? JSON.parse(raw) : null };
    };
  };
  return { db, sent, ids, client, branch, mailer, login, setFailure: (e) => { failure = e; }, setPassword: () => { hasPassword = true; }, close: () => { server.close(); server.closeAllConnections(); db.close(); } };
}
const entry = (o, extra) => ({ direction: 'Inward', date: '2026-12-23', client_id: o.client, group_id: 1, incharge_id: o.ids.staff, description: 'GST notice', mode: 'Courier', status: 'Received', sent_by: 'Client person', received_by: 'Sam Staff', ...extra });

test('register: numbering, permissions, filters, cancelling', async (t) => {
  const o = await office(); t.after(o.close);
  const [owner, staff, other, auditor] = await Promise.all(['own', 'stf', 'oth', 'aud'].map(o.login));
  const first = await staff('POST', 'm/register', entry(o));
  assert.equal(first.status, 200, JSON.stringify(first.data));
  await staff('POST', 'm/register', entry(o, { date: '2027-03-31' }));
  await staff('POST', 'm/register', entry(o, { date: '2027-04-01' }));
  await staff('POST', 'm/register', entry(o, { direction: 'Outward', due_date: '2026-12-30' }));
  const rows = (await other('GET', 'register')).data;
  assert.deepEqual(rows.map((r) => r.reg_no).sort(), ['IN/26-27/0001', 'IN/26-27/0002', 'IN/27-28/0001', 'OUT/26-27/0001']);
  assert.equal(rows[0].client, 'Alpha <Traders> & Sons');
  const id = first.data.id;
  assert.equal((await other('PUT', `m/register/${id}`, { remarks: 'x' })).status, 403);
  assert.equal((await auditor('POST', 'm/register', entry(o))).status, 403);
  assert.equal((await auditor('GET', 'register')).data.length, 4);
  assert.equal((await staff('PUT', `m/register/${id}`, { direction: 'Outward' })).status, 422);
  assert.equal((await staff('POST', 'm/register', entry(o, { sent_by: '' }))).status, 422);
  assert.equal((await staff('POST', 'm/register', entry(o, { due_date: '2026-12-01' }))).status, 422);
  assert.equal((await staff('POST', 'm/register', entry(o, { client_id: 999 }))).status, 422);
  assert.equal((await owner('PUT', `m/register/${id}`, { active: false })).status, 200);
  assert.equal((await staff('GET', 'register')).data.length, 3);
  assert.equal((await staff('GET', 'register?cancelled=1')).data.length, 4);
  assert.equal((await staff('GET', 'register?direction=Outward&q=notice')).data.length, 1);
  assert.equal((await staff('GET', 'register?q=%25')).data.length, 0);
});

test('register: export, import, duplicates and bad rows', async (t) => {
  const o = await office(); t.after(o.close);
  const [staff, auditor] = await Promise.all(['stf', 'aud'].map(o.login));
  await staff('POST', 'm/register', entry(o, { due_date: '2026-12-31', remarks: '=1+1 தமிழ்' }));
  const file = await staff('GET', 'export/register');
  assert.match(file.headers.get('content-disposition'), /inward-outward-register\.xlsx/);
  if (process.env.KEEP_XLSX) { writeFileSync(process.env.KEEP_XLSX + '/export.xlsx', file.raw); writeFileSync(process.env.KEEP_XLSX + '/template.xlsx', (await staff('GET', 'export/register-template')).raw); }
  const again = (await staff('POST', 'import/register?save=1', file.raw)).data;
  assert.deepEqual([again.ok, again.duplicates, again.errors, again.saved], [0, 1, 0, 0]);
  const csv = (await staff('GET', 'export/register?format=csv')).raw;
  assert.equal((await staff('POST', 'import/register', csv)).data.duplicates, 1);
  const head = 'Type,Date,Client,Service Category,Description,Staff In-charge,Sent By,Received By,Due Date,Status\r\n';
  const good = 'outward,05/01/2027,alpha <traders> & sons,GST,"Reply, signed",STF,Sam Staff,"Mr ""K""",,\r\n';
  const bad = 'Inward,31-02-2027,Nobody Ltd,GST,X,Sam Staff,A,B,,Lost\r\n';
  const check = (await staff('POST', 'import/register', Buffer.from(head + good + good + bad))).data;
  assert.deepEqual([check.ok, check.duplicates, check.errors, check.saved], [1, 1, 1, 0]);
  assert.match(check.rows.find((r) => r.state === 'error').note, /Nobody Ltd.*Date is not valid|Date is not valid.*Nobody Ltd/);
  assert.equal((await staff('GET', 'register')).data.length, 1, 'checking saves nothing');
  assert.equal((await staff('POST', 'import/register?save=1', Buffer.from(head + good + bad))).data.saved, 1);
  const added = (await staff('GET', 'register?direction=Outward')).data[0];
  assert.deepEqual([added.date, added.status, added.description, added.received_by, added.reg_no], ['2027-01-05', 'Dispatched', 'Reply, signed', 'Mr "K"', 'OUT/26-27/0001']);
  assert.equal((await auditor('POST', 'import/register?save=1', Buffer.from(head + good))).status, 403);
  assert.equal((await staff('POST', 'import/register', Buffer.from('PK\x03\x04 broken'))).status, 422);
  assert.equal((await staff('POST', 'import/register', Buffer.from('A,B\r\n1,2'))).status, 422);
  const wide = writeXlsx([{ name: 'S', columns: Array.from({ length: 30 }, (_, i) => ({ label: 'H' + i })), rows: [Array.from({ length: 30 }, (_, i) => i)] }]);
  assert.equal(readSheet(wide)[1].cells[29], 29);
});

test('emails: welcome once, birthdays once, never from demo or to leavers', async (t) => {
  const o = await office(); t.after(o.close);
  const [owner, staff] = await Promise.all(['own', 'stf'].map(o.login));
  assert.equal((await staff('GET', 'emails')).status, 403);
  assert.equal((await owner('PUT', 'emails', { user: 'office@test.example', hour: 9, password: 'my usual password 99', on_birthday: true })).status, 422);
  const on = { user: 'office@test.example', hour: 9, on_birthday: true, on_staff: true, on_client: true };
  assert.equal((await owner('PUT', 'emails', { ...on, password: 'abcd efgh ijkl mnop' })).status, 200);
  assert.ok(!JSON.stringify([(await owner('GET', 'emails')).data, o.db.all('SELECT * FROM audit'), o.db.all('SELECT * FROM meta')]).includes('abcdefgh'), 'password is never shown or logged');

  const born = '1990' + today().slice(4);
  const person = { code: 'new', name: 'Nila New', email: 'nila@test.example', password: PASSWORD, branch_id: o.branch, role: 'staff', birth_date: born.endsWith('02-29') ? '1992-02-29' : born };
  const made = await owner('POST', 'm/employees', person);
  assert.match(made.data.mail, /nila@test\.example/);
  await owner('PUT', `m/employees/${made.data.id}`, { designation: 'Senior' });
  const firm = { legal_name: 'Beta LLP', entity_type: 'LLP', branch_id: o.branch, contact_name: 'Mr Beta', contact_email: 'beta@test.example' };
  const prospect = await owner('POST', 'm/clients', { ...firm, status: 'Prospect' });
  assert.equal(prospect.data.mail, null);
  assert.ok((await owner('PUT', `m/clients/${prospect.data.id}`, { status: 'Active' })).data.mail);
  await owner('PUT', `m/clients/${prospect.data.id}`, { status: 'On Hold' });
  assert.equal((await owner('PUT', `m/clients/${prospect.data.id}`, { status: 'Active' })).data.mail, null);
  assert.equal((await owner('PUT', `m/clients/${o.client}`, { contact_email: 'old@test.example' })).data.mail, null, 'existing clients are not welcomed on edit');

  await o.mailer.run({ hour: 8 });
  assert.deepEqual(o.sent.map((m) => m.to), ['nila@test.example', 'beta@test.example']);
  await o.mailer.run({ hour: 9 }); await o.mailer.run({ hour: 10 });
  assert.equal(o.sent.length, 3);
  assert.equal(o.sent[2].subject, 'Happy Birthday, Nila New!');
  assert.match(o.sent[2].html, /Team Test &amp; Co/); assert.match(o.sent[1].text, /With regards,\nTeam Test & Co/);

  o.db.update('users', o.ids.other, { birth_date: person.birth_date, exit_date: addDays(today(), -1) });
  o.db.update('users', o.ids.auditor, { birth_date: person.birth_date, active: 0 });
  await o.mailer.run({ hour: 12 });
  assert.equal(o.sent.length, 3, 'leavers get nothing');
  o.db.setMeta('demo', '1');
  o.db.update('users', o.ids.staff, { birth_date: person.birth_date });
  await o.mailer.run({ hour: 12 });
  assert.equal(o.sent.length, 3, 'demo sends nothing');
});

test('emails: failures retry, lapse and do not repeat when unsure', async (t) => {
  const o = await office(); t.after(o.close);
  const owner = await o.login('own');
  o.db.setMeta('mail_user', 'office@test.example'); o.setPassword();
  o.db.update('users', o.ids.staff, { birth_date: '1990-06-10' });
  o.setFailure(new Error('offline'));
  await o.mailer.run({ day: '2027-06-10', hour: 9 });
  let m = o.db.get('SELECT * FROM mail_log');
  assert.deepEqual([m.status, m.attempts, m.error], ['Queued', 1, 'offline']);
  o.db.update('mail_log', m.id, { next_try: null });
  await o.mailer.run({ day: '2027-06-11', hour: 9 });
  assert.equal(o.db.get('SELECT * FROM mail_log').status, 'Not sent');
  o.setFailure(Object.assign(new Error('timeout.'), { uncertain: true }));
  o.db.run("INSERT INTO mail_log(ref,kind,name,email,status,created_on) VALUES('staff:9','staff','N','n@test.example','Queued',?)", today());
  await o.mailer.run({ hour: 0 });
  m = o.db.get("SELECT * FROM mail_log WHERE ref='staff:9'");
  assert.equal(m.status, 'Failed');
  o.setFailure(null);
  assert.equal((await owner('POST', `emails/${m.id}/retry`)).status, 200);
  await o.mailer.run({ hour: 0 });
  assert.equal(o.sent.length, 1);
  assert.equal(birthdayIn('2000-02-29', 2027), '2027-02-28'); assert.equal(birthdayIn('2000-02-29', 2028), '2028-02-29');
});

test('previews cannot run scripts and are for the owner only', async (t) => {
  const o = await office(); t.after(o.close);
  const [owner, staff] = await Promise.all(['own', 'stf'].map(o.login));
  const p = await owner('GET', 'emails/preview/client');
  assert.match(p.headers.get('content-security-policy'), /default-src 'none'.*sandbox/);
  assert.equal((await staff('GET', 'emails/preview/client')).status, 403);
  assert.equal((await owner('GET', 'emails/preview/nope')).status, 404);
});
