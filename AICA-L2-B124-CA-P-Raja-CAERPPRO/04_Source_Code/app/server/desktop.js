// What the app does on the server computer itself: opens the browser and adds a Desktop shortcut.
import { execFile, spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join } from 'node:path';

const chrome = () => [process.env.ProgramFiles, process.env['ProgramFiles(x86)'], process.env.LOCALAPPDATA].filter(Boolean).map((p) => join(p, 'Google', 'Chrome', 'Application', 'chrome.exe')).find(existsSync);
/** Google Chrome when it is installed, otherwise the usual browser. */
export function openBrowser(url) {
  const child = spawn(chrome() ?? 'explorer.exe', [url], { detached: true, stdio: 'ignore' });
  child.on('error', (e) => console.error('BROWSER: ' + e.message)); child.unref();
}
// The path goes in through the environment, never into the script text.
const SCRIPT = `$w = New-Object -ComObject WScript.Shell; $s = $w.CreateShortcut((Join-Path $w.SpecialFolders.Item('Desktop') 'CAERPPRO.lnk')); $s.TargetPath = $env:CA_EXE; $s.WorkingDirectory = Split-Path $env:CA_EXE; $s.Description = 'CAERPPRO office software'; $s.Save()`;
export function addShortcut() {
  if (!process.env.CA_HOME) return;
  execFile('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', SCRIPT], { windowsHide: true, timeout: 20000, env: { ...process.env, CA_EXE: process.execPath } }, (e) => console.log(e ? 'SHORTCUT: could not be made.' : 'Desktop shortcut made.'));
}
