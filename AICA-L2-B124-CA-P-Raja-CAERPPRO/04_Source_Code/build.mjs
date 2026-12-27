// Makes ..\CAERPPRO_ver2.2.exe from this folder. Run:  node build.mjs   (Node.js 26 or later; close the app first)
import { execFileSync } from 'node:child_process';
import { closeSync, existsSync, openSync, readdirSync, readSync, rmSync, writeFileSync, writeSync } from 'node:fs';
import { join } from 'node:path';

const here = import.meta.dirname, config = join(here, 'sea-config.json');
const assets = Object.fromEntries(readdirSync(join(here, 'app'), { recursive: true, withFileTypes: true }).filter((f) => f.isFile())
  .map((f) => join(f.parentPath, f.name)).map((path) => [path.slice(join(here, 'app').length + 1).replaceAll('\\', '/'), path]));
// Without the Test_Data folder here, the program is made without the test data option.
if (existsSync(join(here, 'Test_Data'))) for (const name of readdirSync(join(here, 'Test_Data'))) if (!name.startsWith('~$')) assets[`Test_Data/${name}`] = join(here, 'Test_Data', name);
const output = process.argv[2] ?? join(here, '..', 'CAERPPRO_ver2.2.exe');
writeFileSync(config, JSON.stringify({ main: join(here, 'boot.js'), output, disableExperimentalSEAWarning: true, assets }));
try { execFileSync(process.execPath, ['--build-sea', config], { stdio: 'inherit' }); } finally { rmSync(config, { force: true }); }
// Marks the program as a windowed one, so that Windows opens no black console window with it.
const file = openSync(output, 'r+'), word = Buffer.alloc(4);
readSync(file, word, 0, 4, 0x3c);
const subsystem = word.readUInt32LE() + 24 + 68;
readSync(file, word, 0, 2, subsystem);
if (word.readUInt16LE() !== 3) throw new Error('Unexpected program layout; the console window was not removed.');
word.writeUInt16LE(2); writeSync(file, word, 0, 2, subsystem); closeSync(file);
console.log(`${output} (${Object.keys(assets).length} files inside)`);
