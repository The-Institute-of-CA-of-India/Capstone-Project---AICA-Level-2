import { randomBytes, scryptSync } from 'node:crypto';
import readline from 'node:readline';
if (!process.stdin.isTTY) { console.error('Run in an interactive terminal; do not pass passwords in shell arguments.'); process.exit(1); }
process.stdout.write('New password (at least 14 characters; input hidden): ');
readline.emitKeypressEvents(process.stdin); process.stdin.setRawMode(true);
let password = '';
process.stdin.on('keypress', (s, key) => {
  if (key?.ctrl && key.name === 'c') process.exit(130);
  if (key?.name === 'return') {
    process.stdin.setRawMode(false); process.stdin.pause();
    if (password.length < 14) { console.error('\nPassword too short.'); process.exitCode = 1; return; }
    const salt = randomBytes(16).toString('hex');
    console.log(`\nAPP_PASSWORD_HASH=scrypt:${salt}:${scryptSync(password, salt, 64).toString('hex')}`);
  } else if (key?.name === 'backspace') password = password.slice(0, -1);
  else if (s && !key?.ctrl) password += s;
});
