import { existsSync, mkdirSync } from 'node:fs';
import { openDb } from './db.js';
import { LIVE_DB, root } from './config.js';

if (!existsSync(LIVE_DB)) { console.error('No database to back up.'); process.exit(1); }
const dir = process.env.BACKUP_DIR || root('backups');
mkdirSync(dir, { recursive: true });
const target = `${dir}/office-${new Date().toISOString().replace(/[:.]/g, '-')}.db`;
const db = openDb(LIVE_DB);
db.backupTo(target);
db.close();
console.log('Backup written to ' + target);
