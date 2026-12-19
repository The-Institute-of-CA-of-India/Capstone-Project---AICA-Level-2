// Local secret-file maintenance only. No network calls or API credential validation requests.
import { readFile, writeFile, lstat, rename, unlink } from 'node:fs/promises';
import { randomBytes } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import readline from 'node:readline';
import { validateApiKey, hiddenInput } from './local-setup.js';
export function replaceApiKey(contents, key) {
  validateApiKey(key);
  if (!key) return contents; // Enter cancels; never silently erase an existing key.
  // Ignore assignment-looking text inside other quoted multiline values.
  const matches = []; let quote = null, offset = 0;
  for (const raw of contents.match(/[^\n]*\n|[^\n]+$/g) || []) {
    const line = raw.replace(/[\r\n]+$/, '');
    if (quote) { if (line.includes(quote)) quote = null; offset += raw.length; continue; }
    const parsed = /^[\t ]*(?:export[\t ]+)?([A-Za-z_][A-Za-z0-9_]*)[\t ]*=[\t ]*(.*)$/.exec(line);
    if (parsed) {
      const value = parsed[2], delimiter = value[0];
      const multiline = ['"', "'", '`'].includes(delimiter) && !value.slice(1).includes(delimiter);
      if (parsed[1] === 'OPENAI_API_KEY') {
        if (multiline) throw new Error('The API key assignment spans multiple lines. No settings changed; repair it privately first.');
        matches.push({index:offset,length:line.length});
      }
      if (multiline) quote = delimiter;
    }
    offset += raw.length;
  }
  if (quote) throw new Error('Configuration contains an unfinished quoted value. No settings changed.');
  if (matches.length > 1) throw new Error('Multiple API key assignments found. No settings changed. Resolve duplicate OPENAI_API_KEY entries privately before retrying.');
  if (matches.length) return contents.slice(0,matches[0].index) + `OPENAI_API_KEY=${key}` + contents.slice(matches[0].index + matches[0].length);
  const newline = contents.includes('\r\n') ? '\r\n' : '\n';
  return contents + (contents && !contents.endsWith('\n') ? newline : '') + `OPENAI_API_KEY=${key}${newline}`;
}
export async function saveApiKey(destination, key) {
  validateApiKey(key);
  if (!key) return false;
  const lock = `${destination}.majlis.lock`, temp = `${destination}.majlis-${randomBytes(8).toString('hex')}.tmp`;
  let locked = false;
  try {
    await writeFile(lock, '', {flag:'wx',mode:0o600}); locked = true;
    const info = await lstat(destination);
    if (!info.isFile() || info.isSymbolicLink()) throw new Error('Configuration must be a regular .env file. No settings changed.');
    const before = await readFile(destination, 'utf8');
    const after = replaceApiKey(before, key);
    await writeFile(temp, after, {flag:'wx',mode:info.mode & 0o777});
    const current = await lstat(destination);
    if (current.ino !== info.ino || current.dev !== info.dev || (await readFile(destination,'utf8')) !== before) throw new Error('Configuration changed during update. Close any editor and try again.');
    await rename(temp, destination);
    return true;
  } finally {
    await unlink(temp).catch(() => {});
    if (locked) await unlink(lock).catch(() => {});
  }
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  try {
    if (!process.stdin.isTTY) throw new Error('Open Configure-API-Key.cmd in a normal terminal.');
    const destination = fileURLToPath(new URL('../.env',import.meta.url));
    await lstat(destination);
    console.log('Stop Majlis with Ctrl+C in its launch window first. Close any editor showing .env.\nThis updates only OPENAI_API_KEY; it preserves your login password and other settings.\nNo key is shown, sent over the network or tested here. Paid usage starts only when you start live translation.\nInput is hidden. Press Enter without a key to cancel.');
    readline.emitKeypressEvents(process.stdin);
    const key = await hiddenInput('Paste your OpenAI API key (Enter cancels): ');
    const changed = await saveApiKey(destination,key);
    console.log(changed ? 'API key saved locally. Restart Launch-Majlis.cmd and refresh the browser. Account access and billing have not been tested.' : 'Cancelled. No settings changed.');
  } catch (error) {
    if (error.code === 'ENOENT') console.error('No .env found. Run Setup-Majlis.cmd once to create your login first.');
    else if (error.code === 'EEXIST') console.error('Another update is in progress or a .env.majlis.lock remains. Close other setup windows; no settings were overwritten.');
    else console.error(error.message);
    process.exitCode = 1;
  }
}
