import { createCipheriv, createDecipheriv, createHash, randomBytes, timingSafeEqual } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { chmodSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { spawnSync } from 'node:child_process';

export const DAY = 86_400_000;
export const UDIN = /^[0-9]{8}[A-Z]{6}[0-9]{4}$/;
export const SAMPLE = /^99000000SAMPLE000[1-4]$/;
export const LABELS = {
  pending: 'Pending', processing: 'Processing', verified: 'Verified', revoked: 'Revoked',
  not_found: 'Not Found', not_verified: 'Not verified', cached: 'Previously Verified', failed: 'Verification Failed',
};
export const OUTCOMES = ['verified', 'revoked', 'not_found', 'failed', 'not_verified'];
export const randomToken = () => randomBytes(32).toString('base64url');
export const hash = value => createHash('sha256').update(value).digest('hex');
export const same = (a, b) => typeof a === 'string' && typeof b === 'string'
  && timingSafeEqual(Buffer.from(hash(a), 'hex'), Buffer.from(hash(b), 'hex'));

export class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}
export function ensure(condition, status, message) {
  if (!condition) throw new HttpError(status, message);
}

export function parseUdins(input, demo) {
  ensure(typeof input === 'string' && input.length <= 10_000, 400, 'Enter up to 100 UDINs.');
  const values = input.trim().split(/[\s,;]+/u).filter(Boolean);
  ensure(values.length >= 1 && values.length <= 100, 400, 'Enter between 1 and 100 UDINs.');
  const canonical = values.map(value => value.toUpperCase());
  const invalid = canonical.findIndex((value, index) =>
    !/^[A-Za-z0-9]{18}$/.test(values[index]) || !UDIN.test(value) || (demo ? !SAMPLE.test(value) : SAMPLE.test(value)));
  ensure(invalid === -1, 400, demo
    ? 'Use the supplied sample UDINs in this demonstration.'
    : `Entry ${invalid + 1} is invalid. Use eight digits, six letters and four digits.`);
  return { udins: [...new Set(canonical)], duplicates: canonical.length - new Set(canonical).size };
}

export function openDb(file) {
  mkdirSync(dirname(file), { recursive: true, mode: 0o700 });
  const db = new DatabaseSync(file);
  db.exec('PRAGMA journal_mode = WAL; PRAGMA foreign_keys = ON; PRAGMA synchronous = FULL; PRAGMA busy_timeout = 5000');
  return db;
}
export function transaction(db, action) {
  db.exec('BEGIN IMMEDIATE');
  try {
    const result = action();
    db.exec('COMMIT');
    return result;
  } catch (error) {
    db.exec('ROLLBACK');
    throw error;
  }
}

export function sealed(key, value, purpose) {
  const nonce = randomBytes(12);
  const cipher = createCipheriv('aes-256-gcm', key, nonce);
  cipher.setAAD(Buffer.from(purpose));
  const encrypted = Buffer.concat([cipher.update(value), cipher.final()]);
  return Buffer.concat([nonce, cipher.getAuthTag(), encrypted]);
}
export function unsealed(key, value, purpose) {
  const bytes = Buffer.from(value);
  const cipher = createDecipheriv('aes-256-gcm', key, bytes.subarray(0, 12));
  cipher.setAAD(Buffer.from(purpose));
  cipher.setAuthTag(bytes.subarray(12, 28));
  return Buffer.concat([cipher.update(bytes.subarray(28)), cipher.final()]);
}

function dpapi(operation, input) {
  const command = '$ErrorActionPreference="Stop"; Add-Type -AssemblyName System.Security; ' +
    '$data=[Convert]::FromBase64String([Console]::In.ReadToEnd()); ' +
    `[Console]::Write([Convert]::ToBase64String([Security.Cryptography.ProtectedData]::${operation}(` +
    '$data,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)))';
  const root = process.env.SystemRoot || 'C:\\Windows';
  const result = spawnSync(root + '\\System32\\WindowsPowerShell\\v1.0\\powershell.exe',
    ['-NoProfile', '-NonInteractive', '-Command', command],
    { input: input.toString('base64'), encoding: 'utf8', windowsHide: true, timeout: 15_000 });
  if (result.status !== 0) throw new Error('Windows could not unlock or protect the local credentials.');
  return Buffer.from(result.stdout, 'base64');
}

export function loadKey(file, protectOnWindows) {
  mkdirSync(dirname(file), { recursive: true, mode: 0o700 });
  const protect = protectOnWindows && process.platform === 'win32';
  try {
    const input = readFileSync(file);
    const key = protect ? dpapi('Unprotect', input) : input;
    if (key.length !== 32) throw new Error('The application key file is invalid.');
    return key;
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  const key = randomBytes(32);
  try {
    writeFileSync(file, protect ? dpapi('Protect', key) : key, { flag: 'wx', mode: 0o600 });
    if (!protect && process.platform !== 'win32') chmodSync(file, 0o600);
  } catch (error) {
    if (error.code === 'EEXIST') return loadKey(file, protectOnWindows);
    throw error;
  }
  return key;
}

export function asText(value, max, name) {
  ensure(typeof value === 'string' && value.length <= max && !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(value),
    400, `Check the ${name} field.`);
  return value.trim();
}
