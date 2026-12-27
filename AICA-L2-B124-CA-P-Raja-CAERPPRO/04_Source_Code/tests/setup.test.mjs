// First-time setup, in a temporary folder with made-up details.
import test from 'node:test';
import assert from 'node:assert/strict';
import { cpSync, existsSync, mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { request } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const home = mkdtempSync(join(tmpdir(), 'caerppro-setup-test-'));
process.env.CA_HOME = home; mkdirSync(join(home, 'data'));
const FOLDER = join(home, 'Test_Data'); execFileSync(process.execPath, [join(import.meta.dirname, '..', 'make-testdata.mjs'), FOLDER]);
const { openDb } = await import('../app/server/db.js'), { createApp } = await import('../app/server/app.js'), { createFirm, createSetup, hasUsers } = await import('../app/server/setup.js'), { bringOldData } = await import('../app/server/olddata.js'), auth = await import('../app/server/auth.js'), { LIVE_DB, APP_ID } = await import('../app/server/config.js');
const { gstinCheckDigit } = await import('../app/server/validate.js');
test.after(() => rmSync(home, { recursive: true, force: true }));

const PASSWORD = 'test-pass-12345', good = { start: 'real', firm: 'Test & Co', branch: 'Chennai', name: 'Olive Owner', email: 'Olive@Test.example', password: PASSWORD, again: PASSWORD, network: 'local' };
const GSTIN = '33AAAFT0000T1Z' + gstinCheckDigit('33AAAFT0000T1Z'), details = { address: '1 Test Street\nChennai', phone: '00000 00000', firm_email: 'office@test.example', registration_no: '000000T', gstin: GSTIN.toLowerCase(), website: '  ', bank_name: 'Test Bank', bank_account_no: '000000000001', bank_account_type: 'Current', bank_ifsc: 'test0000001' };
async function open(app) {
  await new Promise((r) => app.listen(0, '127.0.0.1', r));
  const { port } = app.address();
  const call = (method, path, body, headers = {}) => new Promise((resolve, reject) => {
    const req = request({ port, host: '127.0.0.1', method, path: '/api/' + path, headers: { host: `localhost:${port}`, 'x-requested-with': 'ca-office', ...headers } }, (res) => { let s = ''; res.on('data', (d) => { s += d; }); res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, data: JSON.parse(s || 'null') })); });
    req.on('error', reject); req.end(body && JSON.stringify(body));
  });
  return { call, close: () => { app.close(); app.closeAllConnections?.(); } };
}

test('setup: the page creates the owner, who can then sign in', async () => {
  let done = null, shortcuts = 0;
  const s = await open(createApp(null, { setup: createSetup((r) => { done = r; }, { shortcut: () => { shortcuts++; } }) }));
  const config = await s.call('GET', 'config'); assert.deepEqual(config.data.setup.testData, true); assert.ok(config.data.setup.states.includes('Tamil Nadu')); assert.equal(config.headers['x-app'], APP_ID);
  assert.equal((await s.call('GET', 'me')).status, 404); assert.equal((await s.call('POST', 'login', {})).status, 404);
  assert.equal((await s.call('GET', 'config', null, { host: 'evil.example' })).status, 403, 'another site cannot reach the setup');
  assert.equal((await s.call('POST', 'setup', good, { 'x-requested-with': '' })).status, 403);
  for (const [change, field] of [[{ firm: ' ' }, 'firm'], [{ email: 'nobody' }, 'email'], [{ password: 'short1', again: 'short1' }, 'password'], [{ password: 'nospecial12345', again: 'nospecial12345' }, 'password'], [{ again: 'other-pass-12345' }, 'again'], [{ gstin: '33AAAAA0000A1Z0' }, 'gstin'], [{ pan: 'ABC' }, 'pan'], [{ bank_ifsc: 'ABCD1000000' }, 'bank_ifsc'], [{ bank_account_no: '12 34' }, 'bank_account_no'], [{ firm_email: 'office' }, 'firm_email'], [{ bank_account_type: 'Other' }, 'bank_account_type']]) {
    const r = await s.call('POST', 'setup', { ...good, ...change }); assert.equal(r.status, 422, field); assert.ok(r.data.fields[field], field);
  }
  assert.deepEqual((await s.call('POST', 'setup/check', good)).data, { ok: true });
  assert.equal(existsSync(LIVE_DB), false, 'nothing is made until the details are right'); assert.equal(done, null);
  assert.equal((await s.call('POST', 'setup', { ...good, ...details, shortcut: true })).status, 200); assert.deepEqual(done, { demo: false, network: 'local' }); assert.equal(shortcuts, 1);
  assert.equal((await s.call('POST', 'setup', good)).status, 409); s.close();
  const db = openDb(LIVE_DB); assert.equal(db.meta('network'), 'local'); assert.equal(db.get('SELECT COUNT(*) AS n FROM users').n, 1);
  const firm = db.get('SELECT * FROM firm'); assert.equal(firm.name, 'Test & Co'); assert.equal(firm.gstin, GSTIN); assert.equal(firm.state, 'Tamil Nadu'); assert.equal(firm.email, 'office@test.example'); assert.equal(firm.bank_ifsc, 'TEST0000001'); assert.equal(firm.address, '1 Test Street\nChennai'); assert.equal(firm.website, null); assert.equal(db.get('SELECT state FROM branches').state, 'Tamil Nadu');
  const user = db.get('SELECT * FROM users'); assert.equal(user.role, 'owner'); assert.ok(!user.password_hash.includes(PASSWORD));
  let stopped = 0; const control = { info: () => ({ network: 'local' }), setNetwork: () => ({ ok: true }), stop: () => { stopped++; return { ok: true }; } };
  const app = await open(createApp(db, { control }));
  assert.equal((await app.call('GET', 'config')).data.setup, undefined); assert.equal((await app.call('POST', 'setup', good)).status, 401, 'the setup is gone afterwards');
  const signIn = async (email) => ({ cookie: (await app.call('POST', 'login', { email, password: PASSWORD })).headers['set-cookie'][0].split(';')[0] });
  const owner = await signIn('olive@test.EXAMPLE'); assert.equal((await app.call('GET', 'system', null, owner)).data.here, true);
  db.insert('users', { code: 'E002', name: 'Sam Staff', email: 'sam@test.example', branch_id: 1, role: 'staff', password_hash: auth.hashPassword(PASSWORD) });
  const staff = await signIn('sam@test.example'); for (const [m, p] of [['GET', 'system'], ['POST', 'system/stop'], ['POST', 'system/network']]) assert.equal((await app.call(m, p, m === 'POST' ? {} : null, staff)).status, 403, p);
  assert.equal(stopped, 0); assert.equal((await app.call('POST', 'system/stop', {}, owner)).status, 200); assert.equal(stopped, 1);
  app.close(); db.close();
});
test('setup: test data is read from its folder, and the real office waits empty with the same sign-in', () => {
  const live = join(home, 'data/two.db'), file = join(home, 'data/two-test.db'), options = { live, test: file, folder: FOLDER };
  assert.deepEqual(createSetup(() => {}, options).create({ ...good, firm: 'Test & Co', test_data: true, network: 'office' }), { demo: true, network: 'local' });
  const db = openDb(file), n = (sql) => db.get(sql).n;
  assert.equal(db.meta('demo'), '1'); assert.ok(auth.login(db, 'olive@test.example', PASSWORD).token); assert.ok(auth.login(db, 'raja@test.example', 'Test@Raja2026').token, 'test staff can sign in at once');
  assert.equal(n('SELECT COUNT(*) AS n FROM users'), 4); assert.equal(n('SELECT COUNT(*) AS n FROM clients'), 6); assert.equal(n('SELECT COUNT(*) AS n FROM tasks'), 12); assert.equal(n('SELECT COUNT(*) AS n FROM register'), 5); assert.equal(n('SELECT COUNT(*) AS n FROM leads'), 2); assert.equal(n('SELECT COUNT(*) AS n FROM expenses'), 2);
  assert.equal(n("SELECT COUNT(*) AS n FROM tasks WHERE status='Ready for Review'"), 2); assert.equal(n("SELECT COUNT(*) AS n FROM invoices WHERE status='Final'"), 3); assert.equal(n("SELECT COUNT(*) AS n FROM invoices WHERE status='Draft'"), 1); assert.equal(n('SELECT COUNT(*) AS n FROM receipts'), 2);
  assert.equal(n('SELECT total AS n FROM invoices WHERE invoice_no LIKE \'%0001\''), 590000);
  db.close();
  const own = openDb(live); assert.equal(own.meta('testing'), '1'); assert.equal(own.meta('network'), 'office'); assert.equal(own.get('SELECT COUNT(*) AS n FROM clients').n, 0); assert.ok(auth.login(own, 'olive@test.example', PASSWORD).token); assert.equal(own.get('SELECT gstin FROM firm').gstin, null, 'made-up details stay out of the real office'); own.close();
});
test('setup: without the folder there is no test option, and a mistake in a file is named', () => {
  const empty = join(home, 'none'), broken = join(home, 'broken'), live = join(home, 'data/three.db'), file = join(home, 'data/three-test.db');
  assert.equal(createSetup(() => {}, { folder: empty }).state().testData, false);
  cpSync(FOLDER, broken, { recursive: true }); rmSync(join(broken, '3_Work.xlsx'));
  assert.throws(() => createSetup(() => {}, { live, test: file, folder: broken }).create({ ...good, test_data: true }), /3_Work\.xlsx is missing/);
  assert.equal(existsSync(file), false); assert.equal(existsSync(live), false, 'nothing half-made is left');
});
test('setup: data of an older version is copied, also while it is open, and the old folder is not changed', () => {
  const old = join(home, 'older'), live = join(home, 'data/four.db'); mkdirSync(join(old, 'data'), { recursive: true });
  const db = openDb(join(old, 'data/office.db')); createFirm(db, { ...good, email: 'old@test.example', details: {} }); db.insert('clients', { legal_name: 'Old Client', entity_type: 'LLP', branch_id: 1, risk: 'Low', status: 'Active', engagement: 'Signed' });
  assert.throws(() => bringOldData('older', live), /full folder address/); assert.throws(() => bringOldData(home + '\\nowhere', live), /No CAERPPRO data/); assert.throws(() => bringOldData(FOLDER, live), /Test data is not loaded here/); assert.throws(() => bringOldData('\\\\server\\share', live), /full folder address/);
  const result = bringOldData(`"${old}\\data"`, live); assert.equal(result.counts.clients, 1, 'entries still in the write-ahead file come too'); assert.equal(result.network, 'office');
  assert.equal(db.get('SELECT COUNT(*) AS n FROM clients').n, 1); assert.equal(db.meta('testing'), undefined); db.close();
  const made = openDb(live); assert.ok(auth.login(made, 'old@test.example', PASSWORD).token); made.close();
  assert.throws(() => bringOldData(old, live), /already has an office/);
});
test('setup: a failed certificate leaves no half-made office', () => {
  const file = join(home, 'data/other.db'), setup = createSetup(() => {}, { live: file, prepare: () => { throw new Error('no certificate'); } });
  assert.throws(() => setup.create({ ...good, network: 'office' }), /no certificate/); assert.equal(hasUsers(file), false); assert.equal(existsSync(file), false);
});
