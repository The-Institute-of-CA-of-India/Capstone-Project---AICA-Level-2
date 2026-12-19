import { test } from 'node:test';
import assert from 'node:assert/strict';
import { scryptSync } from 'node:crypto';
import { localEnvironment } from '../scripts/local-setup.js';
test('local setup hashes password, generates independent secrets and creates loopback-only config', () => {
  const password = 'test-setup-password', key = 'sk-fake-setup-key-not-valid';
  const first = localEnvironment(password, key), second = localEnvironment(password, key);
  assert.ok(!first.includes(password)); assert.notEqual(first, second);
  const lines = Object.fromEntries(first.trim().split('\n').map(line => { const i = line.indexOf('='); return [line.slice(0, i), line.slice(i + 1)]; }));
  const [, salt, hash] = lines.APP_PASSWORD_HASH.split(':'); assert.equal(scryptSync(password, salt, 64).toString('hex'), hash);
  assert.equal(lines.SESSION_SECRET.length, 64); assert.equal(lines.OPENAI_API_KEY, key); assert.equal(lines.HOST, '127.0.0.1'); assert.equal(lines.APP_ORIGIN, 'http://localhost:3000');
});
test('local setup rejects weak passwords and dotenv-injection characters', () => {
  assert.throws(() => localEnvironment('short', 'sk-fake-key-not-valid-at-all'), /password/);
  for (const key of ['sk-fake-key-that-contains\nHOST=0.0.0.0', 'key with spaces not valid', 'short', 'sk-quoted"key-not-valid']) assert.throws(() => localEnvironment('test-setup-password', key));
});

test('password-only setup creates a valid login with no API key', () => {
  for (const contents of [localEnvironment('test-only-password'),localEnvironment('test-only-password','')]) {
    assert.match(contents, /^OPENAI_API_KEY=$/m); assert.match(contents, /^APP_PASSWORD_HASH=scrypt:/m);
    assert.match(contents, /^SESSION_SECRET=[a-f0-9]{64}$/m);
  }
});
