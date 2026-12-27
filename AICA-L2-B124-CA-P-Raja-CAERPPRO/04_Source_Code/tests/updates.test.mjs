// The websites are imitated here; nothing is downloaded.
import test from 'node:test';
import assert from 'node:assert/strict';
import { openDb } from '../app/server/db.js';
import * as up from '../app/server/updates.js';

const u = { id: 1 }, src = (key, pages, read) => ({ key, name: key, pages, read });
const cbic = JSON.stringify([{ id: 5, updatedDate: new Date().toISOString().slice(0, 10).split('-').reverse().join('-'), notificationNo: '08/2026- Central Tax', notificationName: 'Amendment in CGST Rules', updateType: 'Notification' }]);
const it = '<div class="views-row"><div class="d-flex"><div class="up-date"> 16-Dec-2026</div></div><div class="d-flex gry-ft"> <p>CBDT notified X &amp; Y, vide Notification No. 167/2026 . <a href="http://www.incometax.gov.in/a.pdf###">Click here</a></p></div>\n</span></div></div> footer';
const fema = '<tr><td nowrap> Circular No. 31</td><td nowrap>04.12.2026</td><td><a class="link2" href=NotificationUser.aspx?Id=77&Mode=0>Debt Directions</a></td></tr>';
const rbi = '<rss><item><title><![CDATA[Debt Directions]]></title><link>https://www.rbi.org.in/scripts/NotificationUser.aspx?Id=77&amp;Mode=0</link><pubDate>Fri, 04 Dec 2026 15:35:00</pubDate></item></rss>';
const sebi = '<rss><item><title>Circular A</title><link>https://www.sebi.gov.in/legal/a.html</link><pubDate>22 Dec, 2026 +0530</pubDate></item><item><title>Order against a person</title><link>https://www.sebi.gov.in/enforcement/x.html</link><pubDate>22 Dec, 2026 +0530</pubDate></item></rss>';

test('updates: each source is read, merged and filtered', async () => {
  const db = openDb(':memory:'), pages = { cbic, it, fema, rbi, sebi };
  const base = 'https://www.rbi.org.in/Scripts/BS_ApCircularsDisplay.aspx';
  const sources = [src('gst', ['cbic'], up.READERS.cbic('GST')), src('it', ['it'], (t) => up.READERS.incomeTax(t, 'https://www.incometax.gov.in/news')), src('rbi', ['rbi'], up.READERS.rbi), src('fema', ['fema'], (t) => up.READERS.fema(t, base)), src('sebi', ['sebi'], up.READERS.sebi)];
  const get = async (p) => pages[p];
  assert.deepEqual(await up.refresh(db, { get, sources }), { added: 4, failed: 0 });
  assert.deepEqual(await up.refresh(db, { get, sources: [...sources].reverse() }), { added: 0, failed: 0 });
  const rows = up.listUpdates(db, u).rows, by = Object.fromEntries(rows.map((r) => [r.topic, r]));
  assert.equal(rows.length, 4); assert.equal(by.RBI, undefined, 'the same circular is listed once, under FEMA');
  assert.equal(by.FEMA.number, 'A.P. (DIR Series) Circular No. 31'); assert.equal(by.FEMA.date, '2026-12-04');
  assert.equal(by['Income Tax'].title, 'CBDT notified X & Y, vide Notification No. 167/2026.'); assert.equal(by['Income Tax'].url, 'https://www.incometax.gov.in/a.pdf'); assert.equal(by['Income Tax'].number, '167/2026');
  assert.equal(by.SEBI.title, 'Circular A'); assert.match(by.GST.url, /view-pdf\/5\/ENG\/Notifications$/);
  assert.equal(up.listUpdates(db, u, { q: '167/2026' }).rows.length, 1); assert.equal(up.listUpdates(db, u, { q: '%' }).rows.length, 0); assert.equal(up.listUpdates(db, u, { topic: 'GST' }).rows.length, 1);
  assert.ok(by.GST.fresh); up.markSeen(db, u); assert.equal(up.latest(db, u).fresh, 0); assert.ok(up.latest(db, { id: 2 }).fresh >= 1);
  await assert.rejects(up.checkNow(db, u), (e) => e.status === 429);
});
test('updates: a broken or offline source keeps what was collected', async () => {
  const db = openDb(':memory:'), good = src('gst', ['cbic'], up.READERS.cbic('GST'));
  await up.refresh(db, { get: async () => cbic, sources: [good] });
  const r = await up.refresh(db, { get: async (p) => { if (p === 'cbic') return '<html>Rejected</html>'; throw Object.assign(new TypeError('fetch failed'), { cause: {} }); }, sources: [good, src('it', ['it'], up.READERS.incomeTax)] });
  assert.equal(r.failed, 2); const d = up.listUpdates(db, u); assert.equal(d.rows.length, 1);
  assert.equal(d.sources.find((s) => s.name.startsWith('GST')).error, 'the site has changed'); assert.ok(d.sources.find((s) => s.name.startsWith('GST')).ok); assert.equal(d.sources.find((s) => s.name.startsWith('Income')).error, 'the site could not be reached');
});
test('updates: a notification is never given another one\'s number', () => {
  assert.equal(up.ownNumber('Corrigendum to Notification No. 161/2026, dated 27th November, 2026, vide Notification No. 166/2026 dated 9th December'), '166/2026');
  assert.equal(up.ownNumber('Corrigendum to Notification No. 161/2026'), ''); assert.equal(up.ownNumber('Rules notified by Notification No. 12/2026'), '12/2026');
  assert.equal(up.ownNumber('A vide Notification No. 1/2026 and B vide Notification No. 2/2026'), ''); assert.equal(up.ownNumber('No number here'), '');
});
const council = '<table><tr><th>Sr</th></tr><tr><td>1</td><td>08-10-2026</td><td><a href="/sites/default/files/p.pdf">Recommendations of the 57th Meeting of the GST Council<img></a>(Format: pdf, Size: 5 KB)</td></tr><tr><td>2</td><td>01-03-2024</td><td><a href="https://pib.gov.in/PressReleasePage.aspx?PRID=1">Gross GST revenue collected</a></td></tr></table>';
const circulars = '<table><tr><td>1</td><td>250/07/2025-GST</td><td><a href="/a.pdf">View</a> (Format: pdf)</td><td>24-06-2025</td><td>Reviewing authority</td></tr></table>';
test('updates: filters by subject, law and type', async () => {
  const db = openDb(':memory:'), base = 'https://gstcouncil.gov.in/x', pages = { cbic: JSON.stringify([...JSON.parse(cbic), { id: 9, updatedDate: '24-Jun-2025', notificationNo: '250/07/2025-GST', notificationName: 'Reviewing authority', updateType: 'Circular' }]), council, circulars, fema, it };
  await up.refresh(db, { get: async (p) => pages[p], sources: [src('gst', ['cbic'], up.READERS.cbic('GST')), src('c', ['council'], (t) => up.READERS.gstCouncil(t, base)), src('d', ['circulars'], (t) => up.READERS.gstCirculars(t, base)), src('fema', ['fema'], (t) => up.READERS.fema(t, 'https://www.rbi.org.in/Scripts/a.aspx')), src('it', ['it'], (t) => up.READERS.incomeTax(t, 'https://www.incometax.gov.in/news'))] });
  const list = (q) => up.listUpdates(db, u, q), gst = list({ group: 'GST' });
  assert.equal(gst.rows.length, 4, 'a circular published by both sites is listed once');
  assert.deepEqual(gst.kinds, { Circular: 1, 'GST Council meeting': 1, Notification: 1, 'Press release': 1 });
  const m = list({ group: 'GST', kind: 'GST Council meeting' }); assert.equal(m.rows.length, 1); assert.equal(m.rows[0].title, 'Recommendations of the 57th Meeting of the GST Council'); assert.equal(m.rows[0].fresh, list({}).rows.find((r) => r.id === m.rows[0].id).fresh);
  assert.equal(list({ group: 'GST', kind: 'Circular' }).rows[0].fresh, false, 'an old circular is not shown as new');
  assert.deepEqual(list({ group: 'Other' }).rows.map((r) => r.topic), ['FEMA']); assert.equal(list({ group: 'Income Tax', kind: 'Notification' }).rows.length, 1); assert.equal(list({ group: 'constructor' }).rows.length, 6);
  assert.equal(list({ from: '2025-01-01', to: '2025-12-31' }).rows.length, 1); assert.equal(list({ q: 'revenue' }).counts.GST, 1);
  db.run('UPDATE updates SET kind=NULL'); assert.equal(list({ group: 'GST', kind: 'Circular' }).rows.length, 1, 'entries kept by the earlier version are sorted too');
  for (const [title, url, kind] of [['As per Circular No.07/2026 the due dates', 'x/Circular-7-2026.pdf', 'Circular'], ['Offline utility of ITR-6 is available', 'x/returns', 'Returns and utilities'], ['CBDT has notified Form No. 173B', 'x/latest-news', 'Notification'], ['Hosting of note', 'x/a.pdf', 'Other news']]) assert.equal(up.kindOf({ topic: 'Income Tax', title, url }), kind, title);
});
test('updates: unsafe links and bad dates are refused', () => {
  for (const x of ['javascript:alert(1)', 'https://evil.example/a', 'https://rbi.org.in.evil.example/', 'https://a@www.rbi.org.in/', 'data:text/html,x']) assert.equal(up.safeUrl(x, 'https://www.rbi.org.in/'), null, x);
  assert.equal(up.readDate('31-Feb-2026'), null); assert.equal(up.readDate('22 Dec, 2026 +0530'), '2026-12-22'); assert.equal(up.plain('<b>a</b>&#8377;&lt;script&gt;'), 'a ₹<script>');
});
