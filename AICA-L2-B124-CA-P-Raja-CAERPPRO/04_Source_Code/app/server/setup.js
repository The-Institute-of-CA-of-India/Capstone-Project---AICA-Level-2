// First-time setup, filled in on a page in the browser of this computer.
import { existsSync, renameSync, rmSync } from 'node:fs';
import { openDb } from './db.js';
import { hashPassword, checkStrength } from './auth.js';
import { seedCatalogue } from './catalogue.js';
import { fail } from './util.js';
import { firmDetails } from './masters.js';
import { STATE_LIST } from './gst.js';
import { fillFirm, hasTestData, loadTestData, testFolder } from './testdata.js';
import { bringOldData } from './olddata.js';
import { DEMO_DB, LIVE_DB } from './config.js';

const text = (body, key, label, max = 120) => {
  const value = String(body[key] ?? '').trim().replace(/\s+/g, ' ');
  if (!value) fail(422, `Enter ${label}.`, { [key]: 'Required' });
  if (value.length > max) fail(422, `Keep ${label} under ${max} characters.`, { [key]: 'Too long' });
  return value;
};
/** Checks what was typed on the page. */
export function readAccount(body) {
  const name = text(body, 'name', 'your name', 80), email = text(body, 'email', 'your email', 160).toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) fail(422, 'Enter a valid email address, for example name@gmail.com. It is your User ID.', { email: 'Not valid' });
  checkStrength(body.password);
  if (body.password !== body.again) fail(422, 'The two passwords are not the same.', { again: 'Different' });
  const firm = text(body, 'firm', 'the firm name'), branch = text(body, 'branch', 'the head office city or branch', 60);
  return { firm, branch, name, email, password: body.password, details: firmDetails(body) };
}

/** A real, empty office with its first user, the Firm Owner. */
export function createFirm(db, a) {
  if (db.get('SELECT 1 FROM users')) fail(409, 'This office is already set up. Please sign in.');
  db.tx(() => {
    if (!db.get('SELECT 1 FROM firm')) db.insert('firm', { ...a.details, name: a.firm });
    const branch = db.insert('branches', { code: 'HO', name: a.branch, address: a.details.address ?? null, state: a.details.state ?? null });
    const owner = db.insert('users', { code: 'E001', name: a.name, email: a.email, branch_id: branch, role: 'owner', designation: 'Proprietor / Partner', password_hash: hashPassword(a.password) });
    db.update('branches', branch, { manager_id: owner });
    seedCatalogue(db);
  });
}

const SUFFIXES = ['', '-wal', '-shm'];
const remove = (file) => { for (const s of SUFFIXES) rmSync(file + s, { force: true }); };
const inside = (file, work) => { const db = openDb(file); try { return work(db); } finally { db.close(); } };
export const hasUsers = (file) => existsSync(file) && inside(file, (db) => !!db.get('SELECT 1 FROM users'));

/** What the setup page can ask for. `done` receives { demo, network } once an office is ready to open. */
export function createSetup(done, { live = LIVE_DB, test = DEMO_DB, folder = testFolder(), prepare = () => {}, shortcut = () => {} } = {}) {
  let busy = false;
  const once = (work) => {
    if (busy) fail(409, 'Setup is already finishing. Please wait.');
    busy = true;
    try { return work(); } catch (e) { busy = false; throw e; }
  };
  return {
    state: () => ({ testData: hasTestData(folder), states: STATE_LIST.map((s) => s.name) }),
    finish: done,
    /** The first step only checks what was typed; nothing is saved. */
    check: (body) => { readAccount(body); return { ok: true }; },
    create: (body) => once(() => {
      const account = readAccount(body), testing = body.test_data === true, network = body.network === 'office' ? 'office' : 'local';
      // The certificate comes first: if Windows cannot make it, no half-finished office is left behind.
      if (network === 'office') prepare();
      if (testing) {
        const kept = `${test}.old-${Date.now()}`;
        for (const s of SUFFIXES) if (existsSync(test + s)) renameSync(test + s, kept + s);
        try {
          inside(test, (db) => { db.setMeta('demo', '1'); createFirm(db, { ...account, details: fillFirm(account.details) }); loadTestData(db, folder); });
        } catch (e) { remove(test); throw e; }
      }
      // The real office is made at the same time, empty, with the same sign-in. It opens when testing is finished.
      inside(live, (db) => { createFirm(db, account); db.setMeta('network', network); db.setMeta('testing', testing ? '1' : '0'); });
      if (body.shortcut === true) shortcut();
      return { demo: testing, network: testing ? 'local' : network };
    }),
    bring: (body) => once(() => {
      const result = bringOldData(body.folder, live);
      if (result.network === 'office') prepare();
      if (body.shortcut === true) shortcut();
      return result;
    }),
  };
}
