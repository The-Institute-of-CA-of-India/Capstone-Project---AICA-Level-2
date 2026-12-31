import { randomBytes, scryptSync, timingSafeEqual } from 'node:crypto';
import { backup, DatabaseSync } from 'node:sqlite';
import { mkdir, readFile, readdir, rename, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { asText, DAY, ensure, openDb, OUTCOMES, SAMPLE, sealed, transaction, UDIN, unsealed } from './common.mjs';

const BACKUP_PURPOSE = 'AAI UDIN engine database backup v1';
const dayName = time => new Date(time).toISOString().slice(0, 10);
const decode = value => value ? JSON.parse(value) : null;
const passwordHash = (password, salt) => scryptSync(password, salt, 64, { N: 2 ** 17, r: 8, p: 1, maxmem: 160 * 1024 * 1024 });
const recoveryPin = /^[0-9]{4}$/;
const recoveryWait = 30 * 60_000;

function newAdminPassword(value) {
  const password = asText(value, 256, 'password');
  ensure(password === value && password.length >= 14, 400, 'Use a password of at least 14 characters without outer spaces.');
  return password;
}

export class Engine {
  constructor(directory, key, demo, clock = Date.now) {
    this.directory = directory;
    this.file = join(directory, 'engine.sqlite');
    this.key = key;
    this.demo = demo;
    this.clock = clock;
    this.db = openDb(this.file);
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY, udin TEXT NOT NULL, data TEXT NOT NULL, checked INTEGER NOT NULL, outcome TEXT NOT NULL
      );
      CREATE INDEX IF NOT EXISTS history_udin ON history(udin,id DESC);
      CREATE TABLE IF NOT EXISTS latest (
        udin TEXT PRIMARY KEY, history_id INTEGER NOT NULL REFERENCES history(id), due INTEGER
      );
      CREATE TABLE IF NOT EXISTS jobs (
        udin TEXT PRIMARY KEY, queued INTEGER NOT NULL, started INTEGER
      );
      CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(started, queued);
      CREATE TABLE IF NOT EXISTS items (
        id TEXT PRIMARY KEY, request_id TEXT NOT NULL, udin TEXT NOT NULL, status TEXT NOT NULL,
        result TEXT, version INTEGER NOT NULL DEFAULT 1, sent INTEGER NOT NULL DEFAULT 0
      );
      CREATE INDEX IF NOT EXISTS items_udin ON items(udin, status);
      CREATE INDEX IF NOT EXISTS items_outbox ON items(id) WHERE sent < version;
      CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, event TEXT NOT NULL, subject TEXT NOT NULL, time INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS admin (id INTEGER PRIMARY KEY CHECK(id=1), salt BLOB NOT NULL, verifier BLOB NOT NULL);
    `);
    const storedMode = this.setting('mode');
    if (storedMode && storedMode !== this.mode) throw new Error('Use separate data folders for demonstration and live mode.');
    this.set('mode', this.mode);
    this.relay = { online: false, lastContact: null };
  }
  get mode() { return this.demo ? 'demo' : 'manual'; }
  setting(key, fallback = null) {
    const row = this.db.prepare('SELECT value FROM settings WHERE key=?').get(key);
    return row ? JSON.parse(row.value) : fallback;
  }
  set(key, value) {
    this.db.prepare('INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value')
      .run(key, JSON.stringify(value));
  }
  audit(event, subject = '') {
    this.db.prepare('INSERT INTO audit(event,subject,time) VALUES (?,?,?)').run(event, subject, this.clock());
  }
  configured() { return Boolean(this.db.prepare('SELECT 1 FROM admin').get()); }
  setup(data) {
    const password = newAdminPassword(data.password);
    const salt = randomBytes(16);
    const verifier = passwordHash(password, salt);
    transaction(this.db, () => {
      ensure(!this.configured(), 409, 'Setup has already been completed.');
      this.db.prepare('INSERT INTO admin VALUES (1,?,?)').run(salt, verifier);
      this.configure(data);
      this.audit('Administrator account created');
    });
  }
  authenticate(password, username) {
    if (typeof password !== 'string' || password.length > 256 || typeof username !== 'string' ||
        username.trim().toLowerCase() !== this.profile().username) return false;
    const row = this.db.prepare('SELECT salt,verifier FROM admin').get();
    return Boolean(row && timingSafeEqual(passwordHash(password, row.salt), row.verifier));
  }
  hasRecoveryPin() { return Boolean(this.setting('adminRecovery')); }
  setRecoveryPin({ currentPassword, pin }) {
    ensure(typeof pin === 'string' && recoveryPin.test(pin), 400, 'Enter exactly four digits for the recovery PIN.');
    ensure(this.authenticate(currentPassword, this.profile().username), 403, 'The current administrator password was not accepted.');
    const salt = randomBytes(16);
    const verifier = passwordHash(pin, Buffer.concat([salt, this.key]));
    transaction(this.db, () => {
      this.set('adminRecovery', { salt: salt.toString('base64'), verifier: verifier.toString('base64'), failures: 0, lockedUntil: 0 });
      this.audit('Administrator recovery PIN saved');
    });
  }
  resetAdminPassword({ username, pin, password: value, confirmPassword }) {
    const password = newAdminPassword(value);
    ensure(value === confirmPassword, 400, 'The new passwords do not match.');
    ensure(typeof pin === 'string' && recoveryPin.test(pin), 400, 'Enter exactly four digits for the recovery PIN.');
    const recovery = this.setting('adminRecovery');
    ensure(recovery, 409, 'Set an administrator recovery PIN before using password reset.');
    const now = this.clock();
    ensure(recovery.lockedUntil <= now, 429, 'Too many recovery attempts. Try again later.');
    const salt = Buffer.from(recovery.salt, 'base64');
    const expected = Buffer.from(recovery.verifier, 'base64');
    const input = passwordHash(pin, Buffer.concat([salt, this.key]));
    const pinMatches = timingSafeEqual(input, expected);
    if (!pinMatches || typeof username !== 'string' || username.trim().toLowerCase() !== this.profile().username) {
      recovery.failures = Math.min(recovery.failures + 1, 30);
      if (recovery.failures % 5 === 0) recovery.lockedUntil = now + recoveryWait * 2 ** (recovery.failures / 5 - 1);
      this.set('adminRecovery', recovery);
      ensure(false, recovery.lockedUntil > now ? 429 : 401,
        recovery.lockedUntil > now ? 'Too many recovery attempts. Try again later.' : 'The administrator username or recovery PIN was not accepted.');
    }
    const passwordSalt = randomBytes(16);
    const verifier = passwordHash(password, passwordSalt);
    transaction(this.db, () => {
      this.db.prepare('UPDATE admin SET salt=?,verifier=? WHERE id=1').run(passwordSalt, verifier);
      this.set('adminRecovery', { ...recovery, failures: 0, lockedUntil: 0 });
      this.audit('Administrator password reset with recovery PIN');
    });
  }
  profile() {
    const protectedValue = this.setting('profile');
    if (!protectedValue) return {};
    const profile = JSON.parse(unsealed(this.key, Buffer.from(protectedValue, 'base64'), 'AAI admin profile v1'));
    return { username: 'admin', ...profile };
  }
  configure(data) {
    const username = asText(data.username ?? this.profile().username ?? 'admin', 32, 'administrator username').toLowerCase();
    const name = asText(data.name, 120, 'name');
    const email = asText(data.email, 254, 'email');
    const mobile = asText(data.mobile, 20, 'mobile');
    const interval = Number(data.interval);
    const days = Number(data.days);
    ensure(/^[a-z0-9][a-z0-9._-]{2,31}$/.test(username), 400, 'Use an administrator username of 3–32 letters, digits or . _ - characters.');
    ensure(name && /^[6-9][0-9]{9}$/.test(mobile) && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email), 400,
      'Enter a name, a valid email and a 10-digit Indian mobile number.');
    ensure(Number.isInteger(interval) && interval >= 1 && interval <= 1440 && [30, 90, 180].includes(days),
      400, 'Use a batch interval from 1 to 1,440 minutes and a valid recheck period.');
    this.set('profile', sealed(this.key, JSON.stringify({ username, name, email, mobile }), 'AAI admin profile v1').toString('base64'));
    if (days !== this.setting('days', 90)) {
      this.db.prepare(`UPDATE latest SET due=(SELECT checked FROM history WHERE id=history_id) + ?
        WHERE due IS NOT NULL AND history_id IN (SELECT id FROM history WHERE outcome = 'revoked')`).run(days * DAY);
    }
    if (interval !== this.setting('interval', 10)) this.set('nextAt', this.clock() + interval * 60_000);
    this.set('interval', interval);
    this.set('days', days);
    this.audit('Settings saved');
  }
  ingest(items) {
    transaction(this.db, () => {
      for (const { id, requestId, udin } of items) {
        ensure(UDIN.test(udin) && this.demo === SAMPLE.test(udin), 409, 'Portal and engine modes differ.');
        if (this.db.prepare('SELECT 1 FROM items WHERE id=?').get(id)) continue;
        const job = this.db.prepare('SELECT started FROM jobs WHERE udin=?').get(udin);
        const existing = this.db.prepare(`SELECT h.data,h.checked,h.outcome,l.due FROM latest l JOIN history h ON h.id=l.history_id WHERE l.udin=?`).get(udin);
        const current = !job && existing?.outcome === 'revoked' &&
          existing.due > this.clock() && existing.checked + this.setting('days', 90) * DAY > this.clock();
        if (existing?.outcome === 'verified' || current) {
          const history = decode(existing.data);
          const status = history.outcome === 'verified' ? 'cached' : history.outcome;
          this.db.prepare('INSERT INTO items(id,request_id,udin,status,result) VALUES (?,?,?,?,?)')
            .run(id, requestId, udin, status, JSON.stringify({ ...history, status, basis: 'historical' }));
          continue;
        }
        this.db.prepare('INSERT INTO items(id,request_id,udin,status) VALUES (?,?,?,?)')
          .run(id, requestId, udin, job?.started != null ? 'processing' : 'pending');
        this.queue(udin);
      }
    });
  }
  verifiedFinancialsAt(udin, checked) {
    const row = this.db.prepare("SELECT data FROM history WHERE udin=? AND checked=? AND outcome='verified' ORDER BY id DESC LIMIT 1")
      .get(udin, checked);
    return decode(row?.data)?.financial ?? '';
  }
  queue(udin) {
    this.db.prepare('INSERT OR IGNORE INTO jobs(udin,queued) VALUES (?,?)').run(udin, this.clock());
  }
  tick(nowOnly = false) {
    return transaction(this.db, () => {
      const now = this.clock();
      const due = this.db.prepare(`SELECT l.udin FROM latest l JOIN history h ON h.id=l.history_id
        WHERE l.due <= ? AND h.outcome = 'revoked' ORDER BY l.due LIMIT 100`).all(now);
      for (const { udin } of due) {
        this.queue(udin);
        this.db.prepare('UPDATE latest SET due=NULL WHERE udin=?').run(udin);
      }
      if (this.db.prepare('SELECT 1 FROM jobs WHERE started IS NOT NULL LIMIT 1').get()) return [];
      if (!nowOnly && this.setting('nextAt', 0) > now) return [];
      const jobs = this.db.prepare('SELECT udin FROM jobs ORDER BY queued,udin LIMIT 10').all();
      this.set('nextAt', now + this.setting('interval', 10) * 60_000);
      for (const { udin } of jobs) {
        this.db.prepare('UPDATE jobs SET started=? WHERE udin=?').run(now, udin);
        this.db.prepare("UPDATE items SET status='processing',version=version+1 WHERE udin=? AND status='pending'").run(udin);
      }
      if (jobs.length) this.audit('Batch opened', jobs.map(job => job.udin).join(', '));
      return jobs;
    });
  }
  finish(udin, data, commit = action => transaction(this.db, action), source = 'ICAI portal, transcribed by administrator') {
    const outcome = data.outcome;
    const attempt = outcome === 'failed' || outcome === 'not_verified';
    ensure(OUTCOMES.includes(outcome), 400, 'Choose a verification outcome.');
    const evidence = asText(data.evidence ?? '', 2400, 'evidence');
    if (!this.demo && outcome !== 'failed') {
      ensure(data.attested === true && evidence, 400, 'Confirm that you checked ICAI and enter the visible evidence or reference.');
    }
    const result = {
      udin, outcome, status: outcome, checked: this.clock(),
      basis: attempt ? 'attempt' : 'fresh',
      source: this.demo ? 'Demonstration sample' : outcome === 'failed' ? 'Administrator recorded an unsuccessful attempt' : source,
      auditor: asText(data.auditor ?? '', 120, 'auditor'),
      membership: asText(data.membership ?? '', 20, 'membership number'),
      document: asText(data.document ?? '', 500, 'document particulars'),
      financial: asText(data.financial ?? '', 1500, 'financial figures'), evidence,
    };
    if (result.membership) ensure(/^\d{6}$/.test(result.membership), 400, 'Enter a six-digit ICAI membership number.');
    commit(() => {
      ensure(this.db.prepare('SELECT 1 FROM jobs WHERE udin=? AND started IS NOT NULL').get(udin), 409, 'This UDIN is outside the active batch.');
      const saved = JSON.stringify(result);
      const record = this.db.prepare('INSERT INTO history(udin,data,checked,outcome) VALUES (?,?,?,?)')
        .run(udin, saved, result.checked, outcome);
      if (outcome !== 'failed') {
        this.db.prepare(`INSERT INTO latest VALUES (?,?,?) ON CONFLICT(udin)
          DO UPDATE SET history_id=excluded.history_id,due=excluded.due`)
          .run(udin, record.lastInsertRowid, outcome === 'revoked' ? result.checked + this.setting('days', 90) * DAY : null);
      } else {
        this.db.prepare(`UPDATE latest SET due=? WHERE udin=? AND
          history_id IN (SELECT id FROM history WHERE outcome = 'revoked')`).run(result.checked + DAY, udin);
      }
      this.db.prepare("UPDATE items SET status=?, result=?, version=version+1 WHERE udin=? AND status IN ('pending','processing')")
        .run(outcome, saved, udin);
      this.db.prepare('DELETE FROM jobs WHERE udin=?').run(udin);
      this.audit('Outcome recorded', `${udin} · ${outcome}`);
    });
    return result;
  }
  demoBatch() {
    for (const { udin } of this.active()) {
      const outcome = OUTCOMES[Number(udin.at(-1)) - 1];
      const verified = outcome === 'verified';
      this.finish(udin, {
        outcome, auditor: verified ? 'Sample Auditor' : '', membership: verified ? '000000' : '',
        document: verified ? 'Illustrative audit certificate' : '',
        financial: verified ? 'Illustrative turnover: INR 2,500,000\nIllustrative net worth: INR 900,000' : '',
        evidence: 'Synthetic result for training. ICAI was not contacted.',
      });
    }
  }
  retry(udin, force) {
    ensure(UDIN.test(udin) && this.demo === SAMPLE.test(udin), 400, 'Enter a valid UDIN for this mode.');
    transaction(this.db, () => {
      if (!force) {
        ensure(this.db.prepare('SELECT 1 FROM jobs WHERE udin=? AND started IS NOT NULL').get(udin), 409, 'Choose a UDIN in the active batch.');
        this.db.prepare('UPDATE jobs SET started=NULL,queued=? WHERE udin=?').run(this.clock(), udin);
        this.db.prepare("UPDATE items SET status='pending',version=version+1 WHERE udin=? AND status='processing'").run(udin);
      } else {
        this.queue(udin);
      }
      this.audit(force ? 'Re-verification queued' : 'Attempt returned to queue', udin);
    });
  }
  active() { return this.db.prepare('SELECT udin,started FROM jobs WHERE started IS NOT NULL ORDER BY udin').all(); }
  hasQueuedJobs() { return Boolean(this.db.prepare('SELECT 1 FROM jobs WHERE started IS NULL LIMIT 1').get()); }
  outbox(requestId = null) {
    const base = 'SELECT id,version,status,result FROM items WHERE sent<version';
    const rows = requestId
      ? this.db.prepare(base + ' AND request_id=? ORDER BY id LIMIT 100').all(requestId)
      : this.db.prepare(base + ' ORDER BY id LIMIT 100').all();
    return rows
      .map(item => ({ ...item, result: decode(item.result) }));
  }
  delivered(items) {
    transaction(this.db, () => {
      for (const { id, version } of items) this.db.prepare('UPDATE items SET sent=max(sent,?) WHERE id=?').run(version, id);
    });
  }
  dashboard(search = '') {
    const matches = '%' + search.replace(/[\\%_]/g, '\\$&') + '%';
    const audit = this.db.prepare("SELECT event,subject,time FROM audit WHERE event LIKE ? ESCAPE '\\' OR subject LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT 100")
      .all(matches, matches);
    const latestBack = this.setting('lastBackup');
    return {
      demo: this.demo, profile: this.profile(), interval: this.setting('interval', 10), days: this.setting('days', 90),
      nextAt: this.setting('nextAt'), relay: this.relay, active: this.active(), latestBack, audit,
      requests: this.db.prepare('SELECT count(DISTINCT request_id) AS count FROM items').get().count,
      counts: Object.fromEntries(this.db.prepare('SELECT status,count(*) AS count FROM items GROUP BY status').all()
        .map(({ status, count }) => [status,count])),
      pendingJobs: this.db.prepare('SELECT count(*) AS count FROM jobs WHERE started IS NULL').get().count,
      database: 'Available',
    };
  }
  report(days) {
    ensure([1, 7, 30].includes(days), 400, 'Choose a daily, weekly or monthly report.');
    const rows = this.db.prepare(`SELECT result FROM items WHERE json_extract(result,'$.checked')>=? ORDER BY udin LIMIT 5001`)
      .all(this.clock() - days * DAY);
    ensure(rows.length <= 5000, 413, 'This report exceeds 5,000 records. Choose a shorter period.');
    return rows.map(row => decode(row.result));
  }
  async makeBackup({ trim = true } = {}) {
    const dir = join(this.directory, 'backups');
    await mkdir(dir, { recursive: true, mode: 0o700 });
    const name = `${new Date(this.clock()).toISOString().replace(/[:.]/g, '-')}-${randomBytes(4).toString('hex')}.aai-backup`;
    const copy = join(dir, `snapshot-${randomBytes(8).toString('hex')}.sqlite`);
    const output = join(dir, name);
    try {
      await backup(this.db, copy);
      const encrypted = sealed(this.key, await readFile(copy), BACKUP_PURPOSE);
      await writeFile(output + '.tmp', encrypted, { mode: 0o600 });
      await rename(output + '.tmp', output);
      this.set('lastBackup', this.clock());
      this.audit('Encrypted backup created', name);
      if (trim) {
        const list = (await this.backupList()).slice(30);
        await Promise.all(list.map(file => rm(join(dir, file), { force: true })));
      }
      return name;
    } finally {
      await rm(copy, { force: true });
      await rm(output + '.tmp', { force: true });
    }
  }
  async backupList() {
    const entries = await readdir(join(this.directory, 'backups')).catch(error => {
      if (error.code === 'ENOENT') return [];
      throw error;
    });
    return entries.filter(name => /^[0-9T-Z-]+(?:-[0-9a-f]{8})?\.aai-backup$/.test(name)).sort().reverse();
  }
  async dailyBackup() {
    const previous = this.setting('lastBackup');
    if (previous == null || dayName(previous) !== dayName(this.clock())) await this.makeBackup();
  }
  maintenance() {
    const check = this.db.prepare('PRAGMA quick_check').get();
    ensure(check.quick_check === 'ok', 500, 'Database check failed. Contact the service desk.');
    this.db.exec('PRAGMA optimize; PRAGMA wal_checkpoint(PASSIVE)');
    this.audit('Database maintenance completed');
  }
  async restore(name) {
    ensure((await this.backupList()).includes(name), 404, 'Choose a backup from this computer.');
    const snapshot = join(this.directory, 'restore-' + randomBytes(8).toString('hex') + '.sqlite');
    try {
      const bytes = unsealed(this.key, await readFile(join(this.directory, 'backups', name)), BACKUP_PURPOSE);
      await writeFile(snapshot, bytes, { flag: 'wx', mode: 0o600 });
      const source = new DatabaseSync(snapshot);
      try {
        ensure(source.prepare('PRAGMA quick_check').get().quick_check === 'ok', 400, 'The backup could not be validated.');
        ensure(source.prepare("SELECT value FROM settings WHERE key='mode'").get()?.value === JSON.stringify(this.mode),
          400, 'Select a backup created in this operating mode.');
        await backup(source, this.file, { rate: 1000 });
      } finally {
        source.close();
      }
      this.db.close();
      this.db = openDb(this.file);
      this.db.exec("UPDATE items SET sent=0 WHERE status IN ('pending','processing')");
      this.audit('Backup restored', name);
    } finally {
      await rm(snapshot, { force: true });
    }
  }
}
