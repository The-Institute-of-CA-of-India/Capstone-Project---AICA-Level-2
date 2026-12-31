import { randomBytes } from 'node:crypto';
import { createServer } from 'node:http';
import { EventEmitter } from 'node:events';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { PassThrough } from 'node:stream';
import { setTimeout as delay } from 'node:timers/promises';
import test from 'node:test';
import assert from 'node:assert/strict';
import { Accounts } from '../src/accounts.mjs';
import { sealed } from '../src/common.mjs';
import { Engine } from '../src/engine.mjs';
import { adminServer, Workstation } from '../src/http.mjs';
import { createIcaiAssistant } from '../src/icai-assist.mjs';
import { memberServer } from '../src/member-server.mjs';
import { Relay } from '../src/relay.mjs';
import { batchWorkbook } from '../src/reports.mjs';
import { tenderFinancials } from '../src/tender-financials.mjs';
import { currentBatch, publishOfficialReport, publishReview, reviewExtract } from '../src/verification-batch.mjs';

const keys = () => randomBytes(32);
const operator = { name: 'Test owner', mobile: '9000000000', email: 'owner@example.com',
  interval: 10, days: 90, password: 'Test owner account long password' };
const alice = { username: 'alice.test', name: 'Test Alice', email: 'alice@example.com', mobile: '9888888888',
  password: 'V2a!8Q', pin: '0101' };
const bob = { username: 'bob.test', name: 'Test Bob', password: 'Test Bob long password', pin: '0202' };
const udin = '26000000AAAAAA0000';

async function serve(make) {
  const bridge = createServer();
  await new Promise(resolve => bridge.listen(0, '127.0.0.1', resolve));
  const origin = 'http://127.0.0.1:' + bridge.address().port;
  const logic = make(new URL(origin));
  bridge.on('request', (request, response) => logic.emit('request', request, response));
  return { origin, close: () => new Promise(resolve => { bridge.close(resolve); bridge.closeAllConnections(); }) };
}
const request = (origin, path, cookie, body) => fetch(origin + path, {
  method: body === undefined ? 'GET' : 'POST',
  headers: { Cookie: cookie ?? '', ...(body === undefined ? {} : { Origin: origin, 'Content-Type': 'application/json' }) },
  body: body === undefined ? undefined : JSON.stringify(body),
});
const cookie = response => response.headers.get('set-cookie').split(';')[0];

test('registration approval, both PINs, ownership, credential changes, and reuse of saved tender figures', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'udin-v2-test-'));
  const accounts = new Accounts(join(dir, 'accounts.sqlite'), keys());
  const engine = new Engine(join(dir, 'engine'), keys(), false);
  const relay = new Relay(join(dir, 'relay.sqlite'), keys(), false);
  const workstation = new Workstation(engine, { localRelay: relay });
  const owner = await serve(origin => adminServer(workstation, origin, undefined, accounts));
  const guest = await serve(origin => memberServer(relay, engine, accounts, origin));
  const g = (path, session, data) => request(guest.origin, path, session, data);
  const a = (path, session, data) => request(owner.origin, path, session, data);
  try {
    assert.equal((await g('/api/register', null, { ...alice, password: 'short' })).status, 400);
    assert.equal((await g('/api/register', null, { ...alice, pin: '01010' })).status, 400);
    assert.equal((await g('/api/register', null, alice)).status, 201);
    assert.equal((await g('/api/register', null, bob)).status, 201);
    assert.equal((await g('/api/sign-in', null, alice)).status, 403);
    assert.equal((await a('/api/admin/setup', null, operator)).status, 200);
    const legacyProfile = { name: operator.name, email: operator.email, mobile: operator.mobile };
    engine.set('profile', sealed(engine.key, JSON.stringify(legacyProfile), 'AAI admin profile v1').toString('base64'));
    assert.equal((await a('/api/admin/login', null, { username: alice.username, password: operator.password })).status, 401);
    const legacyLogin = await a('/api/admin/login', null, { username: 'admin', password: operator.password });
    assert.equal(legacyLogin.status, 200);
    assert.equal((await a('/api/admin/settings', cookie(legacyLogin), { ...operator, username: 'portal.owner' })).status, 200);
    assert.equal((await a('/api/admin/login', null, { username: 'admin', password: operator.password })).status, 401);
    const ownerCookie = cookie(await a('/api/admin/login', null, { username: 'portal.owner', password: operator.password }));
    const list = await (await a('/api/admin/members', ownerCookie)).json();
    assert.equal(list.length, 2);
    assert.equal(JSON.stringify(list).includes(alice.password), false);
    const aliceId = list.find(row => row.username === alice.username).id;
    const bobId = list.find(row => row.username === bob.username).id;
    assert.equal((await a('/api/admin/member-approve', null, { id: aliceId, pin: '0303' })).status, 401);
    assert.equal((await a('/api/admin/member-approve', ownerCookie, { id: aliceId, pin: '0303' })).status, 200);
    assert.equal((await a('/api/admin/member-approve', ownerCookie, { id: bobId, pin: '0303' })).status, 409);
    assert.equal((await a('/api/admin/member-approve', ownerCookie, { id: bobId, pin: '0404' })).status, 200);
    assert.equal((await g('/api/sign-in', null, { ...alice, pin: '0303' })).status, 401);
    const aliceCookie = cookie(await g('/api/sign-in', null, alice));
    const bobCookie = cookie(await g('/api/sign-in', null, bob));
    assert.equal((await g('/api/submit', aliceCookie, { udins: udin, requestPin: alice.pin })).status, 403);
    const first = await g('/api/submit', aliceCookie, { udins: udin, requestPin: '0303' });
    assert.equal(first.status, 201);
    const { id } = await first.json();
    assert.equal((await g('/api/admin/members', aliceCookie)).status, 404);
    assert.equal((await g('/api/admin/batch-current', aliceCookie)).status, 404);
    assert.equal((await g('/api/admin/icai-assist', aliceCookie, {})).status, 404);
    assert.equal((await g('/api/status?id=' + id, bobCookie)).status, 404);
    assert.equal((await g('/api/report?id=' + id + '&format=pdf', bobCookie)).status, 404);
    assert.equal((await a('/api/admin/batch', null, {})).status, 401);
    assert.equal((await a('/api/admin/icai-assist', null, {})).status, 401);
    assert.deepEqual(await (await a('/api/admin/icai-assist', ownerCookie)).json(), { stage: 'idle', running: false, continuous: false });
    const prepared = await (await a('/api/admin/batch', ownerCookie, {})).json();
    assert.equal(prepared.administrator, 'portal.owner');
    assert.deepEqual(prepared.verifier, { category: 'Others', name: operator.name, countryCode: '+91',
      mobile: operator.mobile, email: operator.email });
    assert.deepEqual(prepared.udins, [udin]);
    assert.equal(prepared.mode, 'Single Verify');
    assert.equal(prepared.url, 'https://udin.icai.org/ICAI/verifyUDIN');
    const savedFigures = 'Financial Year 01-04-2025 - 31-03-2026\nGross Turnover/Gross\nReceipt 120.5 (Lakhs) 1,20,50,000\nNet Worth: INR 7,65,432\nPrivate reference: internal@example.com';
    const sharedFigures = 'Financial year: 01-04-2025 - 31-03-2026\nGross Turnover/Gross Receipt: 120.5 (Lakhs) (converted value 1,20,50,000)\nNet Worth: INR 7,65,432';
    engine.finish(udin, { outcome: 'verified', attested: true, evidence: 'Synthetic fixture, never sent to ICAI',
      auditor: 'Fixture auditor' });
    await workstation.background();
    const own = await (await g('/api/status?id=' + id, aliceCookie)).json();
    assert.equal(own.items[0].result.auditor, 'Fixture auditor');
    const repeated = await (await g('/api/submit', bobCookie, { udins: udin, requestPin: '0404' })).json();
    assert.equal(repeated.reused, 1);
    const repeatedPath = '/api/status?id=' + repeated.id;
    assert.equal((await (await g(repeatedPath, bobCookie)).json()).items[0].result.financial, undefined);
    engine.db.prepare("UPDATE history SET data=json_set(data,'$.financial',?) WHERE udin=? AND checked=?")
      .run(savedFigures, udin, own.items[0].result.checked);
    const saved = await (await g('/api/status?id=' + repeated.id, bobCookie)).json();
    assert.deepEqual(saved.items[0].result, { udin, checked: own.items[0].result.checked, status: 'cached',
      basis: 'historical', financial: sharedFigures });
    const workbook = await g('/api/report?id=' + repeated.id + '&format=xlsx', bobCookie);
    assert.equal(workbook.status, 200);
    const workbookContents = Buffer.from(await workbook.arrayBuffer()).toString();
    assert.match(workbookContents, /Net Worth: INR 7,65,432/);
    assert.doesNotMatch(workbookContents, /internal@example.com|Fixture auditor/);
    const pdf = await g('/api/report?id=' + repeated.id + '&format=pdf', bobCookie);
    assert.equal(pdf.status, 200);
    assert.ok(Buffer.from(await pdf.arrayBuffer()).toString().includes(Buffer.from('Net Worth: INR 7,65,432').toString('hex')));
    assert.equal((await g('/api/evidence?id=' + repeated.id + '&udin=' + udin, bobCookie)).status, 404);
    const aliceReused = await (await g('/api/submit', aliceCookie, { udins: udin, requestPin: '0303' })).json();
    assert.equal((await (await g('/api/status?id=' + aliceReused.id, aliceCookie)).json()).items[0].result.financial, sharedFigures);
    assert.deepEqual((await (await g('/api/requests', bobCookie)).json()).map(row => row.id), [repeated.id]);
    const newPassword = 'X6z!9L';
    assert.equal((await g('/api/account', aliceCookie, { ...alice, newPassword, newPin: '0505' })).status, 200);
    assert.equal((await g('/api/status?id=' + id, aliceCookie)).status, 401);
    assert.equal((await g('/api/sign-in', null, alice)).status, 401);
    assert.equal((await g('/api/sign-in', null, { ...alice, password: newPassword, pin: '0505' })).status, 200);
    assert.equal((await a('/api/admin/member-disable', ownerCookie, { id: bobId })).status, 200);
    assert.equal((await g('/api/requests', bobCookie)).status, 401);

    const recoveryPin = { currentPassword: operator.password, pin: '0505' };
    const recoveredPassword = 'Administrator password after recovery';
    const reset = { username: 'portal.owner', pin: recoveryPin.pin, password: recoveredPassword, confirmPassword: recoveredPassword };
    assert.equal((await a('/api/admin/reset-password', null, reset)).status, 409);
    assert.equal((await a('/api/admin/recovery-pin', null, recoveryPin)).status, 401);
    assert.equal((await g('/api/admin/reset-password', aliceCookie, reset)).status, 404);
    assert.equal((await a('/api/admin/recovery-pin', ownerCookie, recoveryPin)).status, 200);
    assert.equal((await a('/api/admin/reset-password', null, { ...reset, confirmPassword: 'different' })).status, 400);
    assert.equal((await a('/api/admin/reset-password', null, reset)).status, 200);
    assert.equal((await a('/api/admin/members', ownerCookie)).status, 401);
    assert.equal((await a('/api/admin/login', null, { username: 'portal.owner', password: operator.password })).status, 401);
    assert.equal((await a('/api/admin/login', null, { username: 'portal.owner', password: recoveredPassword })).status, 200);
  } finally {
    await Promise.all([owner.close(), guest.close()]);
    accounts.db.close();
    engine.db.close();
    relay.db.close();
    await rm(dir, { recursive: true, force: true });
  }
});

test('administrator recovery limits attempts across a restart', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'udin-admin-recovery-'));
  const key = keys();
  let now = 1_700_000_000_000;
  let engine = new Engine(dir, key, false, () => now);
  const read = { username: 'admin', pin: '0000', password: 'New administrator password', confirmPassword: 'New administrator password' };
  try {
    engine.setup(operator);
    engine.setRecoveryPin({ currentPassword: operator.password, pin: '0000' });
    for (let count = 1; count <= 5; count++) {
      assert.throws(() => engine.resetAdminPassword({ ...read, pin: '0001' }), { status: count < 5 ? 401 : 429 });
    }
    engine.db.close();
    engine = new Engine(dir, key, false, () => now);
    assert.throws(() => engine.resetAdminPassword(read), { status: 429 });
    now += 30 * 60_000;
    engine.resetAdminPassword(read);
    assert.equal(engine.authenticate(read.password, 'admin'), true);
  } finally {
    engine.db.close();
    await rm(dir, { recursive: true, force: true });
  }
});

test('review imports only explicit batch matches and publication rolls back on a stale or invalid row', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'udin-v2-batch-'));
  const engine = new Engine(dir, keys(), false);
  const other = '26000000AAAAAA0001';
  try {
    engine.queue(udin);
    engine.queue(other);
    engine.tick(true);
    const batch = currentBatch(engine);
    assert.equal(batch.mode, 'Bulk Verify');
    const workbook = batchWorkbook(batch.udins);
    assert.equal(workbook.readUInt32LE(0), 0x04034b50);
    assert.match(workbook.toString(), /<t xml:space="preserve">UDIN<\/t>/);
    assert.doesNotMatch(workbook.toString(), /Document particulars/);
    const result = reviewExtract(engine, batch.id, `UDIN: ${udin}\nVerification Status: Verified\nUDIN: ${other}\nNo explicit outcome`);
    assert.deepEqual(result.rows.map(row => row.outcome), ['verified', '']);
    const page = 'Particulars Figures/Values Denomination Converted Value\n1. Gross Turnover/Gross\nReceipt 20 (Lakhs) 20,00,000\nVerification Date/Time: 01-01-2026\n';
    const paged = `UDIN: ${udin}\nStatus: Active\n\f\n${page}UDIN: ${other}\nParticulars: Figures/Values:\nDocument Description: Test\nStatus: Active`;
    const pdfReview = reviewExtract(engine, batch.id, paged);
    assert.equal(pdfReview.rows[0].financial, '');
    assert.equal(tenderFinancials(pdfReview.rows[1].financial), 'Gross Turnover/Gross Receipt: 20 (Lakhs) (converted value 20,00,000)');
    const unpaged = reviewExtract(engine, batch.id, paged.replace('\f', ''));
    assert.equal(unpaged.rows[1].financial, '');
    assert.throws(() => publishReview(engine, { batchId: batch.id, attested: true, rows: [
      { udin, outcome: 'verified', evidence: 'Test only' }, { udin: other, outcome: 'verified', evidence: '' },
    ] }));
    assert.equal(engine.active().length, 2);
    publishReview(engine, { batchId: batch.id, attested: true, rows: [{ udin, outcome: 'verified', evidence: 'Test only' }] });
    assert.equal(engine.active().length, 1);
    assert.throws(() => reviewExtract(engine, batch.id, 'Test after the batch changed'));
  } finally {
    engine.db.close();
    await rm(dir, { recursive: true, force: true });
  }
});

test('automatic bulk publication requires every exact UDIN and explicit outcome', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'udin-v2-auto-'));
  const engine = new Engine(dir, keys(), false);
  const other = '26000000AAAAAA0001';
  try {
    engine.queue(udin);
    engine.queue(other);
    engine.tick(true);
    const batch = currentBatch(engine);
    const first = `UDIN: ${udin}\nMRN/Name: 123456 / Test Auditor\nParticulars : Figures/Values\nParticulars Figures/Values Denomination Converted Value\n1. Financial Year 01-04-2025-31-03-2026\n2. Gross Turnover/Gross\nReceipt 12.00 (Lakhs) 12,00,000\n3. Shareholder Fund/Owners\nFund 1.00 (Crores) 1,00,00,000\nDocument Description: Official fixture\nStatus: Active`;
    const second = `UDIN: ${other}\nStatus: Revoked`;
    assert.throws(() => publishOfficialReport(engine, batch.id, `${first}\n${second}\nStatus: Unknown`));
    assert.throws(() => publishOfficialReport(engine, batch.id, `${first}\n${second.replace(other, '26000000AAAAAA0002')}`));
    assert.equal(engine.active().length, 2);
    assert.equal(publishOfficialReport(engine, batch.id, `${first}\n${second}`), 2);
    const [history] = engine.db.prepare('SELECT data FROM history WHERE udin=?').all(udin);
    assert.equal(tenderFinancials(JSON.parse(history.data).financial),
      'Financial year: 01-04-2025-31-03-2026\nGross Turnover/Gross Receipt: 12.00 (Lakhs) (converted value 12,00,000)\nShareholder Fund/Owners Fund: 1.00 (Crores) (converted value 1,00,00,000)');
    assert.equal(engine.active().length, 0);
    assert.throws(() => publishOfficialReport(engine, batch.id, `${first}\n${second}`));
    engine.retry(udin, true);
    engine.tick(true);
    const single = currentBatch(engine);
    assert.throws(() => publishOfficialReport(engine, single.id, second));
    assert.equal(publishOfficialReport(engine, single.id, first), 1);

    engine.retry(udin, true);
    engine.retry(other, true);
    engine.tick(true);
    const partial = currentBatch(engine);
    assert.throws(() => publishOfficialReport(engine, partial.id, first));
    assert.throws(() => publishOfficialReport(engine, partial.id, first, [other]));
    assert.equal(publishOfficialReport(engine, partial.id, first, [udin]), 1);
    const omitted = engine.db.prepare('SELECT outcome FROM history WHERE udin=? ORDER BY id DESC LIMIT 1').get(other);
    assert.equal(omitted.outcome, 'not_verified');
    engine.ingest([{ id: 'retry-member', requestId: 'new-request', udin: other }]);
    assert.equal(engine.outbox('new-request')[0].status, 'pending');
    // A UDIN with no definitive prior result is queued again for any new request.
    const unknown = '26000000AAAAAA0002';
    engine.retry(udin, true);
    engine.queue(unknown);
    engine.tick(true);
    assert.equal(publishOfficialReport(engine, currentBatch(engine).id, first, [udin]), 1);
    engine.ingest([{ id: 'a-retry', requestId: 'request-a', udin: unknown },
      { id: 'b-retry', requestId: 'request-b', udin: unknown }]);
    assert.equal(engine.outbox('request-a')[0].status, 'pending');
    assert.equal(engine.outbox('request-b')[0].status, 'pending');
    assert.equal(engine.tick(true).length, 1);
  } finally {
    engine.db.close();
    await rm(dir, { recursive: true, force: true });
  }
});

test('tender figures preserve explicit years and amounts and exclude unrelated text', () => {
  const financial = 'Annual Turnover for FY 2023-24: INR 9,00,000\nTurnover FY 2024-25: ₹12,00,000\nNet Worth as on 31-03-2025: (5,000)\nWorking Capital: 425\nFinancial year 2025-26\nNet worth: unavailable\n3. Net Block of Property 200\nNote: turnover is mentioned here';
  assert.equal(tenderFinancials(financial), 'Annual Turnover FY 2023-24: INR 9,00,000\nTurnover FY 2024-25: ₹12,00,000\nNet Worth as of 31-03-2025: (5,000)\nFinancial year: 2025-26');
  assert.equal(tenderFinancials('Financial Year 2025-26\nDocument Description: Turnover certificate'), '');
});

test('successful verification remains reusable past legacy expiry and during a manual recheck', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'udin-v2-history-'));
  let now = 1_700_000_000_000;
  const engine = new Engine(dir, keys(), false, () => now);
  try {
    engine.queue(udin);
    engine.tick(true);
    engine.finish(udin, { outcome: 'verified', evidence: 'Test only', attested: true });
    const checked = now;
    engine.db.prepare('UPDATE latest SET due=? WHERE udin=?').run(now + 1000, udin);
    now += 365 * 24 * 60 * 60_000;
    assert.deepEqual(engine.tick(true), []);
    engine.retry(udin, true);
    engine.ingest([{ id: 'repeat', requestId: 'repeat-request', udin }]);
    const [item] = engine.outbox('repeat-request');
    assert.equal(item.status, 'cached');
    assert.equal(item.result.checked, checked);
    assert.equal(engine.tick(true).length, 1);
    engine.finish(udin, { outcome: 'revoked', evidence: 'Test only', attested: true });
    engine.ingest([{ id: 'later', requestId: 'later-request', udin }]);
    assert.equal(engine.outbox('later-request')[0].status, 'revoked');
  } finally {
    engine.db.close();
    await rm(dir, { recursive: true, force: true });
  }
});

test('continuous verification waits for successful publication and the batch interval', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'udin-v2-queue-'));
  let now = 1_700_000_000_000;
  const engine = new Engine(dir, keys(), false, () => now);
  const sessions = [];
  const launch = () => {
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.stdout = new PassThrough();
    child.stdin.on('data', data => {
      if (data.toString() === 'advance\n') queueMicrotask(() => child.emit('close', 0));
    });
    sessions.push(child);
    return child;
  };
  const assistant = createIcaiAssistant(engine, { launch, pollMs: 10 });
  const publish = child => {
    const report = engine.active().map(({ udin }) => `UDIN: ${udin}\nStatus: Active`).join('\n');
    child.stdout.write('downloaded\n' + JSON.stringify({ report }) + '\n');
  };
  try {
    engine.configure(operator);
    for (let i = 0; i < 11; i++) engine.queue('26000000AAAAAA' + String(i).padStart(4, '0'));
    assistant.start(true);
    assert.equal(sessions.length, 1);
    assert.equal(engine.active().length, 10);
    publish(sessions[0]);
    await delay(20);
    assert.equal(assistant.status().stage, 'waiting-next');
    assert.equal(sessions.length, 1);

    now += 10 * 60_000;
    for (let tries = 0; tries < 10 && sessions.length < 2; tries++) await delay(10);
    assert.equal(sessions.length, 2);
    assert.equal(engine.active().length, 1);
    publish(sessions[1]);
    await delay(10);
    assert.equal(assistant.status().stage, 'queue-finished');
    assert.equal(assistant.status().continuous, false);

    engine.retry(udin, true);
    assistant.start(true);
    sessions[2].stdout.write('review-required\n');
    assert.equal(assistant.status().continuous, false);
    assert.equal(assistant.status().stage, 'review-required');
    assert.equal(engine.active().length, 1);
  } finally {
    assistant.stopQueue();
    engine.db.close();
    await rm(dir, { recursive: true, force: true });
  }
});
