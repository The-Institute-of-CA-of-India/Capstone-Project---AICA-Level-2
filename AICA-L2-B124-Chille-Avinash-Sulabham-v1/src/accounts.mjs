import { createHmac, randomBytes, randomUUID, scryptSync, timingSafeEqual } from 'node:crypto';
import { asText, ensure, openDb, randomToken, sealed, same, transaction, unsealed } from './common.mjs';

const USERNAME = /^[a-z0-9][a-z0-9._-]{2,31}$/;
const PIN = /^[0-9]{4}$/;
const WINDOW = 15 * 60_000;
const SESSION = 8 * 60 * 60_000;
const digestPassword = (password, salt) => scryptSync(password, salt, 32, {
  N: 2 ** 17, r: 8, p: 1, maxmem: 160 * 1024 * 1024,
});
const normalize = value => typeof value === 'string' ? value.trim().toLowerCase() : '';
const isPin = value => typeof value === 'string' && PIN.test(value);
const validPassword = value => typeof value === 'string' && value.length >= 6 && value.length <= 256;

export class Accounts {
  constructor(file, key, clock = Date.now) {
    this.db = openDb(file);
    this.key = key;
    this.clock = clock;
    this.sessions = new Map();
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS members (
        id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, profile BLOB NOT NULL,
        salt BLOB NOT NULL, password BLOB NOT NULL, login_pin TEXT NOT NULL UNIQUE,
        request_pin TEXT UNIQUE, status TEXT NOT NULL DEFAULT 'pending', created INTEGER NOT NULL
      );
      CREATE TABLE IF NOT EXISTS account_limits (
        key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, expires INTEGER NOT NULL
      );
    `);
  }
  digest(pin) { return createHmac('sha256', this.key).update('v2/member-pin/' + pin).digest('hex'); }
  profile(row) { return JSON.parse(unsealed(this.key, row.profile, 'v2/member/' + row.id)); }
  limit(key, threshold) {
    this.db.prepare('DELETE FROM account_limits WHERE expires<=?').run(this.clock());
    const row = this.db.prepare(`INSERT INTO account_limits VALUES (?,1,?) ON CONFLICT(key)
      DO UPDATE SET attempts=attempts+1 RETURNING attempts`).get(key, this.clock() + WINDOW);
    ensure(row.attempts <= threshold, 429, 'Too many tries. Wait up to 15 minutes and try again.');
  }
  clear(key) { this.db.prepare('DELETE FROM account_limits WHERE key=?').run(key); }
  assertUnused(digest) {
    ensure(!this.db.prepare('SELECT 1 FROM members WHERE login_pin=? OR request_pin=?').get(digest, digest),
      409, 'Choose a different PIN. This PIN is unavailable.');
  }
  register(input) {
    const username = normalize(input.username);
    const name = asText(input.name, 100, 'name');
    const email = asText(input.email ?? '', 254, 'email address');
    const mobile = asText(input.mobile ?? '', 10, 'mobile number');
    ensure(USERNAME.test(username) && name, 400, 'Enter a name and a username of 3–32 letters, digits or . _ - characters.');
    ensure(!email || /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email), 400, 'Enter a valid email address.');
    ensure(!mobile || /^[6-9][0-9]{9}$/.test(mobile), 400, 'Enter a valid 10-digit Indian mobile number.');
    ensure(validPassword(input.password) && isPin(input.pin), 400, 'Use a password of at least six characters and a four-digit personal PIN.');
    const id = randomUUID();
    const salt = randomBytes(16);
    const pin = this.digest(input.pin);
    const profile = sealed(this.key, JSON.stringify({ name, email, mobile }), 'v2/member/' + id);
    transaction(this.db, () => {
      ensure(!this.db.prepare('SELECT 1 FROM members WHERE username=?').get(username), 409, 'That username is unavailable.');
      this.assertUnused(pin);
      this.db.prepare(`INSERT INTO members(id,username,profile,salt,password,login_pin,created) VALUES (?,?,?,?,?,?,?)`)
        .run(id, username, profile, salt, digestPassword(input.password, salt), pin, this.clock());
    });
  }
  authenticate(row, password, pin) {
    const input = validPassword(password) ? password : '';
    const calculated = digestPassword(input, row?.salt ?? this.key.subarray(0, 16));
    const matches = timingSafeEqual(calculated, row?.password ?? Buffer.alloc(calculated.length));
    return Boolean(row && matches && isPin(pin) && same(this.digest(pin), row.login_pin));
  }
  login(input) {
    const username = normalize(input.username);
    const limiter = 'login:' + username;
    ensure(USERNAME.test(username), 401, 'Sign-in details were not accepted.');
    this.limit('login:all', 60);
    this.limit(limiter, 6);
    const row = this.db.prepare('SELECT * FROM members WHERE username=?').get(username);
    ensure(this.authenticate(row, input.password, input.pin), 401, 'Sign-in details were not accepted.');
    ensure(row.status === 'active', 403, row.status === 'pending' ? 'Your account is awaiting administrator approval.' : 'This account is disabled.');
    this.clear(limiter);
    for (const [token, session] of this.sessions) if (session.expires <= this.clock()) this.sessions.delete(token);
    if (this.sessions.size >= 128) this.sessions.delete(this.sessions.keys().next().value);
    const token = randomToken();
    this.sessions.set(token, { id: row.id, expires: this.clock() + SESSION });
    return token;
  }
  member(token) {
    const session = this.sessions.get(token);
    if (!session || session.expires <= this.clock()) return null;
    const row = this.db.prepare('SELECT id,username,profile FROM members WHERE id=? AND status=\'active\'').get(session.id);
    return row ? { id: row.id, username: row.username, name: this.profile(row).name } : null;
  }
  end(token) { this.sessions.delete(token); }
  revoke(id) {
    for (const [token, session] of this.sessions) if (session.id === id) this.sessions.delete(token);
  }
  changeCredentials(id, input) {
    this.limit('change:' + id, 6);
    const row = this.db.prepare('SELECT * FROM members WHERE id=?').get(id);
    ensure(this.authenticate(row, input.password, input.pin), 403, 'Enter your current password and personal PIN.');
    ensure(input.newPassword || input.newPin, 400, 'Enter a new password, a new personal PIN, or both.');
    ensure(!input.newPassword || validPassword(input.newPassword), 400, 'Use a password of at least six characters.');
    ensure(!input.newPin || isPin(input.newPin), 400, 'Enter a four-digit personal PIN.');
    transaction(this.db, () => {
      const pin = input.newPin ? this.digest(input.newPin) : row.login_pin;
      if (input.newPin) this.assertUnused(pin);
      const salt = input.newPassword ? randomBytes(16) : row.salt;
      const password = input.newPassword ? digestPassword(input.newPassword, salt) : row.password;
      this.db.prepare('UPDATE members SET salt=?,password=?,login_pin=? WHERE id=?').run(salt, password, pin, id);
    });
    this.clear('change:' + id);
    this.revoke(id);
  }
  checkRequestPin(id, input) {
    const limiter = 'request:' + id;
    this.limit(limiter, 5);
    const row = this.db.prepare("SELECT request_pin FROM members WHERE id=? AND status='active'").get(id);
    ensure(row && isPin(input) && same(this.digest(input), row.request_pin), 403, 'The administrator-issued request PIN was not accepted.');
    this.clear(limiter);
  }
  list() {
    return this.db.prepare('SELECT id,username,profile,status,created FROM members ORDER BY created DESC').all()
      .map(row => ({ id: row.id, username: row.username, status: row.status, created: row.created, ...this.profile(row) }));
  }
  approve(id, pin) {
    ensure(isPin(pin), 400, 'Assign exactly four digits.');
    transaction(this.db, () => {
      const digest = this.digest(pin);
      this.assertUnused(digest);
      const result = this.db.prepare("UPDATE members SET status='active', request_pin=? WHERE id=?").run(digest, id);
      ensure(result.changes, 404, 'This account does not exist.');
    });
    this.clear('request:' + id);
  }
  disable(id) {
    ensure(this.db.prepare("UPDATE members SET status='disabled', request_pin=NULL WHERE id=?").run(id).changes,
      404, 'This account does not exist.');
    this.revoke(id);
  }
}
