import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { ensure, UDIN } from './common.mjs';
import { currentBatch, publishOfficialReport } from './verification-batch.mjs';

const driver = fileURLToPath(new URL('../runtime/msedgedriver.exe', import.meta.url));
const script = fileURLToPath(new URL('./icai_assist.py', import.meta.url));
const reviewStages = new Set(['submission-review', 'export-manual', 'review-required']);
const progress = new Set(['ready', 'manual', 'submitting', 'opening-results', 'exporting', 'downloaded', ...reviewStages, 'failed']);

function launchEdge() {
  ensure(process.platform === 'win32' && existsSync(driver), 503, 'The Microsoft Edge driver is unavailable. Use the manual workflow.');
  const localPython = join(process.env.LOCALAPPDATA ?? '', 'Python', 'pythoncore-3.14-64', 'python.exe');
  const python = process.env.PRIVATE_UDIN_V2_PYTHON || (existsSync(localPython) ? localPython : 'python.exe');
  return spawn(python, ['-u', script], { stdio: ['pipe', 'pipe', 'ignore'], windowsHide: true });
}

export function createIcaiAssistant(engine, { launch = launchEdge, pollMs = 2000 } = {}) {
  let active;
  let stage = 'idle';
  let continuous = false;
  let next;
  const status = () => ({ stage, running: Boolean(active), continuous });

  function stopQueue() {
    continuous = false;
    clearTimeout(next);
    if (stage === 'waiting-next') stage = 'queue-paused';
    return status();
  }

  function advance() {
    if (!continuous || active) return;
    try {
      engine.tick();
      const batch = currentBatch(engine);
      if (batch.udins.length) {
        startBatch(batch);
      } else if (engine.hasQueuedJobs()) {
        stage = 'waiting-next';
        next = setTimeout(advance, pollMs);
        next.unref();
      } else {
        stopQueue();
        stage = 'queue-finished';
      }
    } catch {
      stopQueue();
      stage = 'failed';
    }
  }

  function start(runQueue = false) {
    ensure(!engine.demo, 403, 'Selenium assistance is available only in live mode.');
    ensure(!active && !continuous, 409, 'An assisted ICAI session is already running.');
    engine.tick(true);
    const state = startBatch(currentBatch(engine));
    continuous = runQueue;
    return { ...state, continuous };
  }

  function startBatch(batch) {
    ensure(batch.udins.length, 409, 'There are no pending UDINs to verify.');
    ensure(batch.udins.length <= 10 && batch.udins.every(udin => UDIN.test(udin)), 409, 'Check the UDINs in the active batch.');
    const { name, mobile, email, countryCode } = batch.verifier;
    ensure(name.trim() && /^[0-9]{10}$/.test(mobile) && email.trim() && countryCode === '+91',
      409, 'Save your ICAI verifier name, 10-digit mobile number and email in Administrator settings.');

    const child = launch();
    active = child;
    stage = 'starting';
    createInterface({ input: child.stdout }).on('line', line => {
      if (active !== child) return;
      if (progress.has(line)) {
        stage = line;
        if (reviewStages.has(stage) || stage === 'failed') stopQueue();
      } else if (stage === 'downloaded') {
        try {
          const { report, returnedUdins } = JSON.parse(line);
          publishOfficialReport(engine, batch.id, report, returnedUdins);
          stage = 'published';
        } catch {
          stage = 'review-required';
          stopQueue();
        }
        child.stdin.end(continuous && stage === 'published' ? 'advance\n' : 'keep\n');
      }
    });
    child.stdin.on('error', () => {});
    child.stdin.write(JSON.stringify({ name, mobile, email, udins: batch.udins }) + '\n', 'utf8');
    child.once('error', () => { stage = 'failed'; stopQueue(); });
    child.once('close', code => {
      active = undefined;
      if (code !== 0 || stage === 'failed') {
        stopQueue();
        stage = 'failed';
      } else if (stage === 'published') {
        advance();
      } else {
        const interrupted = continuous;
        stopQueue();
        if (!reviewStages.has(stage)) stage = interrupted ? 'queue-paused' : 'closed';
      }
    });
    return status();
  }

  return { start, status, stopQueue };
}
