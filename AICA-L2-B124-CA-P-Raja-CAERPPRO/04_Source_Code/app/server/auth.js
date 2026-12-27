import { scryptSync, randomBytes, timingSafeEqual, createHash } from 'node:crypto';
import { fail, now } from './util.js';

const HOURS = 10, MAX_FAILS = 5, LOCK_MINUTES = 15;
const digest = (t) => createHash('sha256').update(t).digest('hex');

export function hashPassword(password) {
  const salt = randomBytes(16);
  return `scrypt$${salt.toString('hex')}$${scryptSync(password, salt, 64).toString('hex')}`;
}
export function verifyPassword(password, stored) {
  const [, salt, hash] = String(stored).split('$');
  if (!hash) return false;
  return timingSafeEqual(scryptSync(password, Buffer.from(salt, 'hex'), 64), Buffer.from(hash, 'hex'));
}
export function checkStrength(password) {
  if (typeof password !== 'string' || password.length < 12 || !/[a-z]/i.test(password) || !/\d/.test(password) || !/[^A-Za-z0-9\s]/.test(password))
    fail(422, 'Password must be at least 12 characters and include a letter, a number and a special character such as @ # $ !', { password: 'Too weak' });
}

const DUMMY = hashPassword('no-such-user-placeholder');

export function login(db, email, password) {
  const user = db.get('SELECT * FROM users WHERE email=?', String(email ?? '').trim());
  const locked = user?.locked_until && user.locked_until > now();
  // Always run the hash so response time does not reveal which emails exist.
  const ok = verifyPassword(String(password ?? ''), user?.password_hash ?? DUMMY);
  if (locked) fail(429, `Too many failed attempts. Try again after ${LOCK_MINUTES} minutes.`);
  if (!user || !user.active || !ok) {
    if (user) {
      const fails = user.failed_count + 1;
      db.update('users', user.id, fails >= MAX_FAILS
        ? { failed_count: 0, locked_until: new Date(Date.now() + LOCK_MINUTES * 6e4).toISOString() }
        : { failed_count: fails });
      db.audit(user.id, 'session', user.id, 'sign-in failed');
    }
    fail(401, 'Email or password is incorrect.');
  }
  db.update('users', user.id, { failed_count: 0, locked_until: null });
  const token = randomBytes(32).toString('base64url');
  db.run('DELETE FROM sessions WHERE expires_at<?', now());
  db.insert('sessions', { token_hash: digest(token), user_id: user.id, created_at: now(), expires_at: new Date(Date.now() + HOURS * 36e5).toISOString() });
  db.audit(user.id, 'session', user.id, 'signed in');
  return { token, maxAge: HOURS * 3600 };
}

export function userFromToken(db, token) {
  if (!token) return null;
  return db.get(`SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id
    WHERE s.token_hash=? AND s.expires_at>? AND u.active=1`, digest(token), now()) ?? null;
}
export const logout = (db, token) => token && db.run('DELETE FROM sessions WHERE token_hash=?', digest(token));
export const endSessions = (db, userId, exceptToken) =>
  db.run('DELETE FROM sessions WHERE user_id=? AND token_hash<>?', userId, exceptToken ? digest(exceptToken) : '');
