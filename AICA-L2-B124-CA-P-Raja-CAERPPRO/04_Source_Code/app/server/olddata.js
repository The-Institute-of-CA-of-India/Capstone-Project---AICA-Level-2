// Brings the data of an older CAERPPRO into a new, empty one. The old folder is only read.
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { dirname, join, resolve } from 'node:path';
import { openDb } from './db.js';
import { secretStore } from './secret.js';
import { fail } from './util.js';
import { LIVE_DB, root } from './config.js';

const wrong = (message) => fail(422, message, { folder: 'Check' });

export function bringOldData(typed, live = LIVE_DB) {
  let folder = String(typed ?? '').trim().replace(/^"|"$/g, '').replace(/[\\/]+$/, '');
  if (!/^[a-z]:[\\/]/i.test(folder)) wrong('Enter the full folder address, for example D:\\CAERPPRO_ver1.0');
  if (/\.exe$/i.test(folder) || /[\\/]office\.db$/i.test(folder)) folder = dirname(folder);
  if (/[\\/]data$/i.test(folder)) folder = dirname(folder);
  if (/[\\/]test_data$/i.test(folder)) wrong('Test data is not loaded here. Leave this box, fill in the page below, press Next, and choose "Yes, load test data".');
  const source = join(folder, 'data', 'office.db');
  if (!existsSync(source)) wrong('No CAERPPRO data was found there. The folder should contain "data\\office.db".');
  if (resolve(source).toLowerCase() === resolve(live).toLowerCase()) wrong('That is this same folder. Enter the folder of the older version.');
  if (existsSync(live)) fail(409, 'This folder already has an office.');
  mkdirSync(dirname(live), { recursive: true });
  const remove = () => { for (const s of ['', '-wal', '-shm']) rmSync(live + s, { force: true }); };
  try {
    const old = new DatabaseSync(source, { readOnly: true });
    try { old.exec('PRAGMA busy_timeout=5000'); old.prepare('VACUUM INTO ?').run(live); } finally { old.close(); }
    const db = openDb(live);
    try {
      const n = (table) => db.get(`SELECT COUNT(*) AS n FROM ${table}`).n;
      if (db.get('PRAGMA integrity_check').integrity_check !== 'ok') wrong('The old data file is damaged. Use a file from its backups folder.');
      if (db.meta('demo') === '1' || !n('users')) wrong('That folder has no real office data.');
      db.setMeta('testing', '0');
      // The same certificate keeps the other computers in the office working.
      if (existsSync(join(folder, 'certs', 'server.pfx'))) cpSync(join(folder, 'certs'), root('certs'), { recursive: true });
      const mail = join(folder, 'data', 'mail-secret.txt');
      if (existsSync(mail)) secretStore.save(readFileSync(mail, 'utf8').trim()).catch((e) => console.error('EMAIL: ' + e.message));
      return { demo: false, network: db.meta('network') ?? 'office', counts: { staff: n('users'), clients: n('clients'), work: n('tasks'), invoices: n('invoices') } };
    } finally { db.close(); }
  } catch (e) {
    remove();
    if (e.status) throw e;
    console.error(e);
    return wrong('The old data could not be read. Close the older CAERPPRO and try again.');
  }
}
