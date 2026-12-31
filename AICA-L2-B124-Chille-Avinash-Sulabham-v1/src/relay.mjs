import { randomUUID } from 'node:crypto';
import { DAY, ensure, hash, LABELS, openDb, parseUdins, randomToken, sealed, transaction, unsealed } from './common.mjs';

export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
export const TOKEN = /^[A-Za-z0-9_-]{43}$/;
const ACTIVE = new Set(['pending', 'processing']);

export class Relay {
  constructor(file, key, demo, clock = Date.now) {
    this.db = openDb(file);
    this.key = key;
    this.demo = demo;
    this.clock = clock;
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS relay_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS requests (
        id TEXT PRIMARY KEY, token_hash TEXT NOT NULL UNIQUE, created INTEGER NOT NULL, updated INTEGER NOT NULL,
        owner TEXT
      );
      CREATE TABLE IF NOT EXISTS submissions (
        seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
        request_id TEXT NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
        udin BLOB NOT NULL, status TEXT NOT NULL DEFAULT 'pending', result BLOB
      );
      CREATE INDEX IF NOT EXISTS submissions_request ON submissions(request_id);
      CREATE INDEX IF NOT EXISTS submissions_active ON submissions(seq) WHERE status IN ('pending','processing');
      CREATE TABLE IF NOT EXISTS rate (bucket TEXT NOT NULL, slot INTEGER NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(bucket,slot));
    `);
    if (!this.db.prepare('PRAGMA table_info(requests)').all().some(column => column.name === 'owner')) {
      this.db.exec('ALTER TABLE requests ADD COLUMN owner TEXT');
    }
    this.db.exec('CREATE INDEX IF NOT EXISTS request_owner ON requests(owner,created DESC)');
    const mode = demo ? 'demo' : 'manual';
    const modeRow = this.db.prepare("SELECT value FROM relay_state WHERE key='mode'").get();
    if (modeRow && modeRow.value !== mode) throw new Error('Use a separate relay database for each operating mode.');
    this.db.prepare("INSERT OR IGNORE INTO relay_state VALUES ('mode',?)").run(mode);
  }
  protect(value, purpose) { return sealed(this.key, JSON.stringify(value), purpose); }
  unlock(value, purpose) { return JSON.parse(unsealed(this.key, value, purpose)); }
  quota(bucket, limit) {
    const slot = Math.floor(this.clock() / 60_000);
    const { count } = this.db.prepare(`INSERT INTO rate VALUES (?,?,1) ON CONFLICT(bucket,slot)
      DO UPDATE SET count=count+1 RETURNING count`).get(bucket, slot);
    ensure(count <= limit, 429, 'Too many requests. Please try again in a minute.');
  }
  submit(input, owner = null) {
    let parsed;
    try {
      parsed = parseUdins(input, this.demo);
    } catch (error) {
      this.db.prepare(`INSERT INTO relay_state VALUES ('invalid','1') ON CONFLICT(key)
        DO UPDATE SET value=CAST(value AS INTEGER)+1`).run();
      throw error;
    }
    const { udins, duplicates } = parsed;
    const id = randomUUID();
    const token = randomToken();
    const created = this.clock();
    transaction(this.db, () => {
      const backlog = this.db.prepare("SELECT count(*) AS count FROM submissions WHERE status IN ('pending','processing')").get().count;
      ensure(backlog + udins.length <= 25000, 503, 'The verification queue is full. Please try again later.');
      this.db.prepare('INSERT INTO requests(id,token_hash,created,updated,owner) VALUES (?,?,?,?,?)').run(id, hash(token), created, created, owner);
      this.db.prepare(`INSERT INTO relay_state VALUES ('received','1') ON CONFLICT(key)
        DO UPDATE SET value=CAST(value AS INTEGER)+1`).run();
      for (const udin of udins) {
        const itemId = randomUUID();
        this.db.prepare('INSERT INTO submissions(id,request_id,udin) VALUES (?,?,?)')
          .run(itemId, id, this.protect(udin, 'udin:' + itemId));
      }
    });
    return { id, token, duplicates };
  }
  summary() {
    return {
      invalid: Number(this.db.prepare("SELECT value FROM relay_state WHERE key='invalid'").get()?.value ?? 0),
      received: Number(this.db.prepare("SELECT value FROM relay_state WHERE key='received'").get()?.value ?? 0),
    };
  }
  read(token) {
    ensure(TOKEN.test(token), 404, 'This tracking link is invalid or has expired.');
    const request = this.db.prepare('SELECT id,created,updated FROM requests WHERE token_hash=?').get(hash(token));
    return this.result(request);
  }
  readOwned(owner, id) {
    return this.result(this.db.prepare('SELECT id,created,updated FROM requests WHERE id=? AND owner=?').get(id ?? '', owner));
  }
  listOwned(owner, before = 0) {
    return this.db.prepare(`SELECT r.id,r.rowid AS cursor,r.created,r.updated,count(s.id) AS total,
      sum(CASE WHEN s.status NOT IN ('pending','processing') THEN 1 ELSE 0 END) AS complete
      FROM requests r JOIN submissions s ON s.request_id=r.id
      WHERE owner=? AND (?=0 OR r.rowid<?) GROUP BY r.id ORDER BY r.rowid DESC LIMIT 50`).all(owner, before, before);
  }
  result(request) {
    ensure(request, 404, 'This tracking link is invalid or has expired.');
    const items = this.db.prepare('SELECT id,udin,status,result FROM submissions WHERE request_id=? ORDER BY seq').all(request.id)
      .map(row => ({
        udin: this.unlock(row.udin, 'udin:' + row.id), status: row.status,
        result: row.result ? this.unlock(row.result, 'result:' + row.id) : null,
      }));
    return { ...request, demo: this.demo, online: this.online(), items, complete: items.every(row => !ACTIVE.has(row.status)) };
  }
  jobsForRequest(id) {
    return this.db.prepare('SELECT id,request_id,udin FROM submissions WHERE request_id=?').all(id)
      .map(row => ({ id: row.id, requestId: row.request_id, udin: this.unlock(row.udin, 'udin:' + row.id) }));
  }
  jobs(after) {
    return this.db.prepare(`SELECT seq,id,request_id,udin FROM submissions
      WHERE status IN ('pending','processing') AND seq>? ORDER BY seq LIMIT 100`).all(after)
      .map(row => ({ seq: row.seq, id: row.id, requestId: row.request_id, udin: this.unlock(row.udin, 'udin:' + row.id) }));
  }
  updates(items) {
    ensure(Array.isArray(items) && items.length <= 100, 400, 'Invalid engine update.');
    return transaction(this.db, () => {
      const update = this.db.prepare('UPDATE submissions SET status=?,result=? WHERE id=?');
      const find = this.db.prepare('SELECT request_id,udin,status FROM submissions WHERE id=?');
      for (const { id, status, result } of items) {
        ensure(UUID.test(id) && Object.hasOwn(LABELS, status), 400, 'Invalid engine status.');
        const row = find.get(id);
        if (!row || !ACTIVE.has(row.status)) continue;
        if (ACTIVE.has(status) && row.status === status) continue;
        ensure(ACTIVE.has(status) ? result === null : result?.status === status
          && result.udin === this.unlock(row.udin, 'udin:' + id)
          && Number.isFinite(result.checked), 400, 'Invalid engine result.');
        update.run(status, result ? this.protect(result, 'result:' + id) : null, id);
        this.db.prepare('UPDATE requests SET updated=? WHERE id=?').run(this.clock(), row.request_id);
      }
      this.db.prepare("INSERT INTO relay_state VALUES ('heartbeat',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value")
        .run(String(this.clock()));
    });
  }
  online() {
    const heartbeat = this.db.prepare("SELECT value FROM relay_state WHERE key='heartbeat'").get();
    return Boolean(heartbeat && this.clock() - Number(heartbeat.value) < 45_000);
  }
  maintenance(retentionDays) {
    this.db.prepare('DELETE FROM rate WHERE slot<?').run(Math.floor(this.clock() / 60_000) - 3);
    // Keep incomplete requests even when the engine has been offline for a long time.
    this.db.prepare(`DELETE FROM requests WHERE updated<? AND NOT EXISTS (
      SELECT 1 FROM submissions WHERE request_id=requests.id AND status IN ('pending','processing')
    )`).run(this.clock() - retentionDays * DAY);
  }
}

export class Synchronizer {
  constructor(engine, url, token, fetcher = fetch) {
    this.engine = engine;
    this.url = url;
    this.token = token;
    this.fetcher = fetcher;
    this.cursor = 0;
  }
  async request(path, data) {
    const headers = { Authorization: 'Bearer ' + this.token, 'X-AAI-Mode': this.engine.mode };
    const options = { headers, redirect: 'error', signal: AbortSignal.timeout(8000) };
    if (data !== undefined) {
      headers['Content-Type'] = 'application/json';
      options.method = 'POST';
      options.body = JSON.stringify(data);
    }
    const response = await this.fetcher(new URL(path, this.url), options);
    if (!response.ok) throw new Error('Relay rejected the engine connection.');
    return response.json();
  }
  async run() {
    try {
      const { items, summary } = await this.request('/internal/jobs?after=' + this.cursor);
      this.engine.ingest(items);
      this.cursor = items.length < 100 ? 0 : items.at(-1).seq;
      if (this.engine.configured()) this.engine.tick(this.engine.demo);
      if (this.engine.demo) this.engine.demoBatch();
      const updates = this.engine.outbox();
      await this.request('/internal/updates', updates);
      this.engine.delivered(updates);
      this.engine.relay = { online: true, lastContact: this.engine.clock(), summary };
    } catch {
      this.engine.relay.online = false;
    }
  }
}
