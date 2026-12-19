// Optional first-run helper. No network requests, paid calls, package installs or application changes.
import { randomBytes, scryptSync } from 'node:crypto';
import { writeFile, access } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import readline from 'node:readline';
export function validateApiKey(key = '') {
  if (key !== '' && (typeof key !== 'string' || key.length < 20 || key.length > 1024 || !/^[A-Za-z0-9_-]+$/.test(key))) throw new Error('Paste the API key only, without spaces or quotation marks, or press Enter to skip.');
  return key;
}
export function localEnvironment(password, key = '') {
  if (password.length < 14 || password.length > 512) throw new Error('Choose a password between 14 and 512 characters.');
  validateApiKey(key);
  const salt = randomBytes(16).toString('hex');
  return `APP_PASSWORD_HASH=scrypt:${salt}:${scryptSync(password, salt, 64).toString('hex')}\nSESSION_SECRET=${randomBytes(32).toString('hex')}\nAPP_ORIGIN=http://localhost:3000\nHOST=127.0.0.1\nPORT=3000\nOPENAI_API_KEY=${key}\nOPENAI_REALTIME_MODEL=gpt-realtime\nNODE_ENV=development\n`;
}
export function hiddenInput(prompt) {
  process.stdout.write(prompt);
  return new Promise(resolve => {
    let value = '';
    process.stdin.setRawMode(true); process.stdin.resume();
    function onKey(text, key) {
      if (key?.ctrl && key.name === 'c') { process.stdin.setRawMode(false); process.exit(130); }
      if (key?.name === 'return') { process.stdin.off('keypress', onKey); process.stdin.setRawMode(false); process.stdin.pause(); process.stdout.write('\n'); resolve(value); }
      else if (key?.name === 'backspace') value = value.slice(0, -1);
      else if (text && !key?.ctrl && !/[\r\n\x00]/.test(text)) value += text;
    }
    process.stdin.on('keypress', onKey);
  });
}
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  try {
    if (!process.stdin.isTTY) throw new Error('Open Setup-Majlis.cmd in a normal terminal.');
    const destination = new URL('../.env', import.meta.url);
    try { await access(destination); throw new Error('A .env already exists. Setup will not overwrite it. Use Launch-Majlis.cmd. To add or change an API key later, use Configure-API-Key.cmd; your password and settings will be preserved.'); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
    console.log('Majlis local setup — nothing will be installed or sent over the internet.\nUse only if your workplace permits portable programs. Demo and microphone diagnostics need no API key or purchase.\nAn optional key will be saved in a private local .env file, not browser code or Git.\nLive use is billed by OpenAI; setup does not test or charge the key.\nInput below is hidden: you will not see dots or letters as you type or paste.');
    readline.emitKeypressEvents(process.stdin);
    const password = await hiddenInput('Choose your Majlis password (at least 14 characters): ');
    const confirmation = await hiddenInput('Enter the same password again: ');
    if (password !== confirmation) throw new Error('Passwords did not match. Run setup again.');
    const key = await hiddenInput('Optional OpenAI API key (press Enter to skip and use free demo/microphone tests): ');
    const contents = localEnvironment(password, key);
    await writeFile(destination, contents, { flag: 'wx', mode: 0o600 });
    console.log(`${key ? 'Optional API key saved; API access has NOT been tested.' : 'Password-only setup saved. Live translation requires API configuration. Demo and local microphone tests are ready.'}\nAdd a key later with Configure-API-Key.cmd.\n`);
    console.log('Setup complete. Close this window, run Launch-Majlis.cmd, then open http://localhost:3000 and sign in.');
  } catch (error) { console.error(error.message); process.exitCode = 1; }
}
