// Headlines from official websites. Only public pages are read; nothing about the firm, its clients or its staff is sent.
// Each headline keeps a link to the original, which is what should be relied on.
import { createHash } from 'node:crypto';
import { fail, isDate, json, now } from './util.js';

const EVERY = 6 * 3600e3, PAUSE = 5 * 60e3, LIMIT = 4e6;
export const TOPICS = ['GST', 'Income Tax', 'FEMA', 'RBI', 'SEBI', 'Customs & Excise'];
// The two main subjects, then everything else.
export const GROUPS = { GST: ['GST'], 'Income Tax': ['Income Tax'], Other: ['FEMA', 'RBI', 'SEBI', 'Customs & Excise'] };
export const KINDS = ['Notification', 'Circular', 'GST Council meeting', 'Press release', 'Returns and utilities', 'Other news'];
/** What sort of update it is, worked out from the stored headline, so that older entries can be sorted too. */
export function kindOf({ topic, ref = '', title = '', url = '' }) {
  if (ref.startsWith('gstcouncil:')) return /council/i.test(title) && /meeting|recommend|decision|\d+(st|nd|rd|th)/i.test(title) ? 'GST Council meeting' : 'Press release';
  if (topic === 'GST' || topic === 'Customs & Excise') return ref.startsWith('gstcircular:') || /\/Circulars$/.test(url) ? 'Circular' : 'Notification';
  if (topic === 'FEMA') return 'Circular';
  if (topic === 'RBI') return 'Notification';
  if (topic === 'SEBI') return /\/circulars\//i.test(url) ? 'Circular' : /\/press-releases\//i.test(url) ? 'Press release' : 'Other news';
  const file = url.split('/').pop();
  if (/circular/i.test(file)) return 'Circular';
  if (/notification/i.test(file) || /notification\s+no|has notified/i.test(title)) return 'Notification';
  if (/circular\s+no/i.test(title)) return 'Circular';
  return /utilit|\bITR\b|filing|\bform/i.test(title) ? 'Returns and utilities' : 'Other news';
}
const TRUSTED = /(^|\.)(gov\.in|rbi\.org\.in)$/;

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', ndash: '–', mdash: '—', lsquo: '‘', rsquo: '’', ldquo: '“', rdquo: '”', hellip: '…' };
const decode = (s) => s.replace(/&(?:#(\d+)|#x([\da-f]+)|(\w+));/gi, (all, dec, hex, name) => {
  const code = dec ? Number(dec) : hex ? parseInt(hex, 16) : 0;
  return code ? (code <= 0x10ffff ? String.fromCodePoint(code) : ' ') : ENTITIES[name?.toLowerCase()] ?? all;
});
export const plain = (html) => decode(String(html ?? '').replace(/<!\[CDATA\[|\]\]>/g, '').replace(/<[^>]*>/g, ' ')).replace(/\s+/g, ' ').trim();
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
export function readDate(s) {
  const m = String(s ?? '').match(/(\d{1,2})[\s.\/-]+(\d{1,2}|[A-Za-z]{3})[a-z]*,?[\s.\/-]+(\d{4})/);
  if (!m) return null;
  const month = /\d/.test(m[2]) ? Number(m[2]) : MONTHS.indexOf(m[2].toLowerCase()) + 1;
  const date = `${m[3]}-${String(month).padStart(2, '0')}-${m[1].padStart(2, '0')}`;
  return isDate(date) ? date : null;
}
/** Only secure links to official sites are kept. */
export function safeUrl(href, base) {
  try {
    const url = new URL(decode(String(href)).trim().replace(/#+$/, ''), base);
    if (url.protocol === 'http:') url.protocol = 'https:';
    return url.protocol === 'https:' && !url.username && TRUSTED.test(url.hostname) ? url.href : null;
  } catch { return null; }
}
const tag = (xml, name) => xml.match(new RegExp(`<${name}[^>]*>([\\s\\S]*?)</${name}>`, 'i'))?.[1] ?? '';
const items = (xml) => xml.match(/<item[\s>][\s\S]*?<\/item>/gi) ?? [];
const rbiRef = (url) => 'rbi:' + (url?.match(/[?&]Id=(\d+)/i)?.[1] ?? url);

/** The number of the notification itself. Others it mentions must not be shown as its own, so when in doubt it is left blank. */
export function ownNumber(title) {
  const vide = [...title.matchAll(/vide\s+(?:CBDT\s+)?Notification\s+No\.?\s*(\d+\/\d{4})/gi)].map((m) => m[1]);
  const all = new Set([...title.matchAll(/Notification\s+No\.?\s*(\d+\/\d{4})/gi)].map((m) => m[1]));
  return new Set(vide).size === 1 ? vide[0] : !vide.length && all.size === 1 && !/corrigendum|amend|rescind|supersed/i.test(title) ? [...all][0] : '';
}

// CBIC and the GST Council both publish GST circulars; the number keeps them as one entry.
const circularRef = (number, other) => 'gstcircular:' + (String(number).match(/\d+\/\d+\/\d{4}/)?.[0] ?? other);
const rowsOf = (text) => (text.match(/<tr[\s>][\s\S]*?<\/tr>/gi) ?? []).map((r) => r.split(/<td[^>]*>/i).slice(1)).filter((r) => r.length > 2);
const firstLink = (cell, base) => { const href = cell?.match(/href="([^"]+)"/i)?.[1]; return href ? safeUrl(href, base) : null; };

export const READERS = {
  gstCirculars: (text, base) => rowsOf(text).filter((c) => c.length > 4).map((c) => ({ ref: circularRef(plain(c[1]), plain(c[1])), topic: 'GST', date: readDate(plain(c[3])), number: plain(c[1]), title: plain(c[4]), url: firstLink(c[2], base) })),
  gstCouncil: (text, base) => rowsOf(text).map((c) => { const url = firstLink(c[2], base); return { ref: 'gstcouncil:' + url, topic: 'GST', date: readDate(plain(c[1])), number: '', title: plain(c[2]).replace(/\s*\(Format:.*$/i, ''), url }; }),
  cbic: (topic) => (text) => JSON.parse(text).map((x) => ({
    ref: topic === 'GST' && x.updateType === 'Circular' ? circularRef(x.notificationNo, x.id) : `cbic:${x.updateType}:${x.id}`, topic, date: readDate(x.updatedDate), number: plain(x.notificationNo), title: plain(x.notificationName),
    url: safeUrl(`https://taxinformation.cbic.gov.in/view-pdf/${Number(x.id)}/ENG/${x.updateType === 'Circular' ? 'Circulars' : 'Notifications'}`) })),
  incomeTax: (text, base) => text.split(/class="views-row"/).slice(1).map((row) => {
    const body = (row.split(/gry-ft">/)[1] ?? '').split(/<\/span>\s*<\/div>\s*<\/div>/)[0];
    const title = plain(body.replace(/<a\b[^>]*>\s*(click here|here)\s*\.?\s*<\/a>/gi, ' ')).replace(/\s+([.,])/g, '$1'), link = body.match(/href="([^"]+)"/i)?.[1];
    return { ref: 'it:' + createHash('sha256').update(title).digest('hex').slice(0, 24), topic: 'Income Tax', date: readDate(plain(row.match(/up-date">([\s\S]*?)<\/div>/)?.[1])), number: ownNumber(title), title, url: (link && safeUrl(link, base)) || base };
  }),
  fema: (text, base) => (text.match(/<tr>[\s\S]*?<\/tr>/gi) ?? []).filter((r) => /Circular No/i.test(r)).map((row) => {
    const cell = row.split(/<td[^>]*>/i).slice(1), url = safeUrl(cell[2]?.match(/href=["']?([^\s"'>]+)/i)?.[1], base);
    return { ref: rbiRef(url), topic: 'FEMA', date: readDate(plain(cell[1])), number: 'A.P. (DIR Series) ' + plain(cell[0]), title: plain(cell[2]), url };
  }),
  rbi: (text) => items(text).map((x) => { const url = safeUrl(plain(tag(x, 'link'))); return { ref: rbiRef(url), topic: 'RBI', date: readDate(tag(x, 'pubDate')), number: '', title: plain(tag(x, 'title')), url }; }),
  // Enforcement orders are left out: they name individuals, often with their PAN.
  sebi: (text) => items(text).map((x) => { const url = safeUrl(plain(tag(x, 'link'))); return { ref: 'sebi:' + url, topic: 'SEBI', date: readDate(tag(x, 'pubDate')), number: '', title: plain(tag(x, 'title')), url }; })
    .filter((x) => x.url && !/\/enforcement\//i.test(x.url)),
};
const COUNCIL = 'https://gstcouncil.gov.in/', CBIC = 'https://taxinformation.cbic.gov.in/api/cbic-notification-msts/fetchUpdatesByTaxId/', IT = 'https://www.incometax.gov.in/iec/foportal/latest-news';
export const SOURCES = [
  { key: 'gst', name: 'GST: CBIC tax portal', site: 'https://taxinformation.cbic.gov.in/', pages: [CBIC + '1000001'], read: READERS.cbic('GST') },
  { key: 'gstcouncil', name: 'GST Council: meetings and press releases', site: COUNCIL + 'archive-press-release', pages: [COUNCIL + 'archive-press-release', COUNCIL + 'archive-press-release?page=1'], read: READERS.gstCouncil },
  { key: 'gstcirculars', name: 'GST circulars: GST Council', site: COUNCIL + 'cgst-circulars', pages: [COUNCIL + 'cgst-circulars', COUNCIL + 'cgst-circulars?page=1'], read: READERS.gstCirculars },
  { key: 'it', name: 'Income Tax: e-filing portal', site: IT, pages: [IT, IT + '?page=%2C1', IT + '?page=%2C2'], read: READERS.incomeTax },
  { key: 'fema', name: 'FEMA: RBI A.P. (DIR Series) circulars', site: 'https://www.rbi.org.in/Scripts/BS_ApCircularsDisplay.aspx', pages: ['https://www.rbi.org.in/Scripts/BS_ApCircularsDisplay.aspx'], read: READERS.fema },
  { key: 'rbi', name: 'RBI notifications', site: 'https://www.rbi.org.in/Scripts/NotificationUser.aspx', pages: ['https://www.rbi.org.in/notifications_rss.xml'], read: READERS.rbi },
  { key: 'sebi', name: 'SEBI circulars and press releases', site: 'https://www.sebi.gov.in/', pages: ['https://www.sebi.gov.in/sebirss.xml'], read: READERS.sebi },
  { key: 'customs', name: 'Customs: CBIC tax portal', site: 'https://taxinformation.cbic.gov.in/', pages: [CBIC + '1000002'], read: READERS.cbic('Customs & Excise') },
  { key: 'excise', name: 'Central Excise: CBIC tax portal', site: 'https://taxinformation.cbic.gov.in/', pages: [CBIC + '1000003'], read: READERS.cbic('Customs & Excise') },
];
// Sites that do not allow automatic reading, offered as links.
const LINKS = [['All GST circulars and notifications (CBIC: open the GST menu)', 'https://taxinformation.cbic.gov.in/'], ['GST portal news (GSTN advisories)', 'https://www.gst.gov.in/newsandupdates'], ['Income Tax Department', 'https://www.incometaxindia.gov.in/'], ['MCA (Companies Act, LLP)', 'https://www.mca.gov.in/'], ['GST Council', 'https://gstcouncil.gov.in/'],
  ['FEMA notifications (RBI)', 'https://www.rbi.org.in/Scripts/BS_FemaNotifications.aspx'], ['ICAI announcements', 'https://www.icai.org/category/announcements'], ['EPFO', 'https://www.epfindia.gov.in/'], ['DGFT', 'https://www.dgft.gov.in/']];

async function download(url) {
  const res = await fetch(url, { signal: AbortSignal.timeout(20000), headers: { 'user-agent': 'Mozilla/5.0 (compatible; office update reader)' } });
  if (!res.ok) throw new Error(`the site answered ${res.status}`);
  let size = 0; const parts = [];
  for await (const part of res.body) { if ((size += part.length) > LIMIT) throw new Error('the page is too large'); parts.push(part); }
  return Buffer.concat(parts).toString('utf8').replace(/^\uFEFF/, '');
}

const status = (db) => json(db.meta('updates_status'), {});
let running = null;
/** Reads every source. One that fails does not stop the others, and what was collected before is kept. */
export function refresh(db, { get = download, sources = SOURCES } = {}) {
  return running ??= (async () => {
    let added = 0; const state = status(db);
    const results = await Promise.all(sources.map(async (s) => {
      try {
        const found = (await Promise.all(s.pages.map(async (p) => s.read(await get(p), p)))).flat().filter((x) => x.url && x.date && x.title.length > 3);
        if (!found.length && s.key !== 'sebi') throw new Error('no headlines were found; the site may have changed');
        return { s, found };
      } catch (e) { return { s, error: e.name === 'TimeoutError' ? 'the site took too long' : e.cause ? 'the site could not be reached' : e instanceof SyntaxError ? 'the site has changed' : e.message }; }
    }));
    db.tx(() => {
      for (const { s, found, error } of results) {
        state[s.key] = { ok: error ? state[s.key]?.ok ?? null : now(), error: error ?? null };
        for (const x of found ?? []) {
          if (!db.get('SELECT 1 FROM updates WHERE ref=?', x.ref)) added++;
          // A FEMA circular also appears in RBI's general feed; it stays under FEMA whichever is read first.
          db.run(`INSERT INTO updates(ref,topic,date,number,title,url,seen_at,kind) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(ref) DO UPDATE SET title=excluded.title, kind=CASE WHEN updates.topic='FEMA' THEN updates.kind ELSE excluded.kind END, url=excluded.url, date=excluded.date,
            topic=CASE WHEN updates.topic='FEMA' THEN updates.topic ELSE excluded.topic END, number=CASE WHEN excluded.number='' THEN updates.number ELSE excluded.number END`,
          x.ref, x.topic, x.date, x.number.slice(0, 120), x.title.slice(0, 1000), x.url, now(), kindOf(x));
        }
      }
      db.setMeta('updates_status', JSON.stringify(state)); db.setMeta('updates_checked', now());
    });
    return { added, failed: results.filter((r) => r.error).length };
  })().finally(() => { running = null; });
}

export async function checkNow(db, u, options) {
  const last = Date.parse(db.meta('updates_checked') ?? 0);
  if (Date.now() - last < PAUSE) fail(429, 'The sources were checked less than 5 minutes ago.');
  return refresh(db, options);
}
/** Checks at the start and every six hours while the app is open. */
export function startUpdates(db) {
  const run = () => refresh(db).then((r) => { if (r.failed) console.log(`Tax updates: ${r.failed} source(s) could not be read. See Tax Updates in the app.`); }).catch((e) => console.error('TAX UPDATES: ' + e.message));
  if (Date.now() - Date.parse(db.meta('updates_checked') ?? 0) > PAUSE) run();
  setInterval(run, EVERY).unref();
}

// Older papers that arrive when a source is first read are not news.
const FRESH = "seen_at>? AND date>=date(seen_at,'-45 days')";
const visit = (u) => `updates_seen_${u.id}`;
export function latest(db, u) {
  const since = db.meta(visit(u)) ?? '';
  return { rows: ['GST', 'Income Tax', 'FEMA'].flatMap((t) => db.all('SELECT * FROM updates WHERE topic=? ORDER BY date DESC, id DESC LIMIT 2', t)).sort((a, b) => b.date.localeCompare(a.date)), fresh: db.get(`SELECT COUNT(*) AS n FROM updates WHERE ${FRESH}`, since).n };
}
export function listUpdates(db, u, q = {}) {
  for (const r of db.all('SELECT * FROM updates WHERE kind IS NULL')) db.run('UPDATE updates SET kind=? WHERE id=?', kindOf(r), r.id);
  const where = ['1=1'], values = [], since = db.meta(visit(u)) ?? '';
  const count = (column) => Object.fromEntries(db.all(`SELECT ${column} AS k, COUNT(*) AS n FROM updates WHERE ${where.join(' AND ')} GROUP BY ${column}`, ...values).map((r) => [r.k, r.n]));
  if (isDate(q.from ?? '')) { where.push('date>=?'); values.push(q.from); }
  if (isDate(q.to ?? '')) { where.push('date<=?'); values.push(q.to); }
  if (q.q) { where.push("(title LIKE ? ESCAPE '\\' OR number LIKE ? ESCAPE '\\')"); const like = `%${String(q.q).slice(0, 100).replace(/[\\%_]/g, '\\$&')}%`; values.push(like, like); }
  const counts = count('topic'), group = Object.hasOwn(GROUPS, q.group ?? '') ? GROUPS[q.group] : null;
  if (group) { where.push(`topic IN (${group.map(() => '?').join(',')})`); values.push(...group); }
  if (TOPICS.includes(q.topic)) { where.push('topic=?'); values.push(q.topic); }
  const kinds = count('kind');
  if (KINDS.includes(q.kind)) { where.push('kind=?'); values.push(q.kind); }
  const rows = db.all(`SELECT *, (${FRESH}) AS fresh FROM updates WHERE ${where.join(' AND ')} ORDER BY date DESC, id DESC LIMIT 300`, since, ...values).map((r) => ({ ...r, fresh: !!r.fresh })), state = status(db);
  return {
    rows, topics: TOPICS, groups: GROUPS, kindNames: KINDS, kinds, unread: db.get(`SELECT COUNT(*) AS n FROM updates WHERE ${FRESH}`, since).n, checked: db.meta('updates_checked') ?? null, links: LINKS.map(([name, url]) => ({ name, url })),
    counts,
    sources: SOURCES.map(({ key, name, site }) => ({ name, site, ok: state[key]?.ok ?? null, error: state[key]?.error ?? null })),
  };
}
export function markSeen(db, u) { db.setMeta(visit(u), now()); return { ok: true }; }
