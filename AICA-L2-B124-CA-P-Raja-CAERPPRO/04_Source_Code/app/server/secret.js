// The Gmail App Password lives in its own file, readable only by this Windows user and the system.
// It is not in the database, so backups never contain it. It is not encrypted: never copy it off the server.
import { execFile } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { userInfo } from 'node:os';
import { root } from './config.js';

const file = () => root('data/mail-secret.txt');

/** Removes inherited access. Resolves false if Windows would not change it. */
const restrict = (path) => new Promise((resolve) => {
  try {
    const user = process.env.USERDOMAIN ? `${process.env.USERDOMAIN}\\${userInfo().username}` : userInfo().username;
    execFile('icacls.exe', [path, '/inheritance:r', '/grant:r', `${user}:F`, '*S-1-5-18:F'], { windowsHide: true }, (error) => resolve(!error));
  } catch { resolve(false); }
});

export const secretStore = {
  exists: () => existsSync(file()),
  async save(value) {
    mkdirSync(dirname(file()), { recursive: true });
    rmSync(file(), { force: true });
    writeFileSync(file(), '');
    if (!(await restrict(file()))) console.error('EMAIL: could not limit who can read data\\mail-secret.txt. Keep the data folder private.');
    writeFileSync(file(), value);
  },
  read: async () => readFileSync(file(), 'utf8').trim(),
  clear: () => rmSync(file(), { force: true }),
};
