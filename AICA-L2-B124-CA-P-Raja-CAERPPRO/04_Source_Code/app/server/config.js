import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { createHash } from 'node:crypto';

const PROJECT = fileURLToPath(new URL('..', import.meta.url));
// The .exe sets CA_HOME to its own folder so data stays beside it across upgrades.
export const VERSION = 'ver 2.2';
// Different from the first release (4180) so both can run on one computer.
export const DEFAULT_PORT = 4190;
export const root = (path) => join(process.env.CA_HOME || PROJECT, path);
// Demo and real data are kept in separate files so they can never be mixed.
export const DEMO_DB = root('data/demo.db');
export const LIVE_DB = process.env.CA_DB || root('data/office.db');
// Tells this copy, in this folder, from any other program or copy on the same port.
export const FOLDER_ID = createHash('sha256').update(root('').toLowerCase()).digest('hex').slice(0, 10);
export const APP_ID = `CAERPPRO ${VERSION} ${FOLDER_ID}`;
