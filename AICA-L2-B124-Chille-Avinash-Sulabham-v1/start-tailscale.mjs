import { execFileSync, spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const program = join(process.env.ProgramFiles ?? 'C:\\Program Files', 'Tailscale', 'tailscale.exe');
const target = 'http://127.0.0.1:8792';
const owner = 'http://127.0.0.1:8793';
const state = (...args) => {
  const output = execFileSync(program, args, { encoding: 'utf8', windowsHide: true, timeout: 8000 });
  return output.trim() ? JSON.parse(output) ?? {} : {};
};

try {
  if (!existsSync(program)) throw new Error('Install Tailscale for Windows and sign in to your personal account first.');
  const connected = state('status', '--json');
  const host = connected.Self?.DNSName?.replace(/\.$/, '');
  if (connected.BackendState !== 'Running' || !host?.endsWith('.ts.net')) {
    throw new Error('Open Tailscale from the Windows system tray and sign in before starting the live portal.');
  }
  const origin = 'https://' + host;
  const endpoint = host + ':443';
  const routes = state('serve', 'status', '--json');
  if (Object.values(routes.AllowFunnel ?? {}).some(Boolean)) {
    throw new Error('A public Tailscale Funnel is enabled on this laptop. Turn it off before sharing live UDINs.');
  }
  const previous = routes.Web?.[endpoint]?.Handlers?.['/'];
  if ((routes.TCP?.['443'] || previous) && previous?.Proxy !== target) {
    throw new Error('Tailscale HTTPS port 443 is already configured for another service. Choose a separate setup before continuing.');
  }
  if (!previous) {
    console.log('Setting up the private Tailscale member route. Complete any HTTPS approval shown by Tailscale.');
    execFileSync(program, ['serve', '--bg', target], { stdio: 'inherit' });
  }
  const existing = await fetch(owner + '/api/admin/session', { signal: AbortSignal.timeout(1200) })
    .then(response => response.ok ? response.json() : null).catch(() => null);
  if (existing) {
    if (existing.demo || existing.portal !== origin) {
      throw new Error('Close the existing Sulabham v1 window with Ctrl+C, then open this launcher again.');
    }
    console.log('The live portal is already running.');
    console.log('Private member link: ' + origin);
    console.log('Administrator console on this laptop: ' + owner);
  } else {
    const app = spawn(process.execPath, [fileURLToPath(new URL('./start.mjs', import.meta.url)), origin], { stdio: 'inherit' });
    const [code] = await once(app, 'exit');
    process.exitCode = code ?? 0;
  }
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
