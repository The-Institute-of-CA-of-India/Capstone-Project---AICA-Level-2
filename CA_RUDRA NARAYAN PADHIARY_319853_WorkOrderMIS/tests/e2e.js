// WO MIS - end-to-end browser tests (Node.js + Playwright, uses the Microsoft Edge or Chrome already installed).
// Run from START_MIS.bat (option 4) or:  cd tests  &&  npm install  &&  node e2e.js [baseUrl]
const { chromium } = require('playwright-core');
const fs = require('fs'), path = require('path');
const BASE = process.argv[2] || 'http://localhost:8080';
const OUT = path.join(__dirname, 'e2e-results'); fs.mkdirSync(OUT, { recursive: true });

async function launch() {
  for (const channel of ['msedge', 'chrome']) { try { return await chromium.launch({ channel, headless: true }); } catch (e) { } }
  throw new Error('Neither Microsoft Edge nor Google Chrome could be started.');
}
(async () => {
  const browser = await launch();
  const results = []; let failed = 0;
  const check = (name, cond, detail) => { results.push({ name, ok: !!cond, detail: detail || '' }); if (!cond) failed++; console.log((cond ? '  PASS ' : '  FAIL ') + name + (cond || !detail ? '' : ' - ' + detail)); };
  try {
    // 1. full automated suite (in-memory test database)
    console.log('\n[1] Automated test suite');
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const p = await ctx.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
    await p.goto(BASE + '/tests/test.html');
    await p.waitForFunction(() => window.__testResults, null, { timeout: 180000 });
    const r = await p.evaluate(() => window.__testResults);
    r.list.forEach(t => check(t.name, t.ok, t.error));
    check('No script errors during the suite', !errs.length, errs.join(' | '));
    await p.screenshot({ path: path.join(OUT, '1-test-suite.png') });
    await ctx.close();

    // 2. demo mode screens on desktop, tablet and phone
    console.log('\n[2] Screens with demo data');
    for (const [label, vp] of [['desktop', { width: 1440, height: 900 }], ['tablet', { width: 820, height: 1180 }], ['phone', { width: 390, height: 844 }]]) {
      const c = await browser.newContext({ viewport: vp }); const pg = await c.newPage(); const e2 = []; pg.on('pageerror', e => e2.push(e.message));
      await pg.goto(BASE + '/app/demo.html');
      await pg.waitForFunction(() => window.M && Object.keys(M.S.wo).length >= 3 && Object.keys(M.S.sheets).length > 3, null, { timeout: 120000 });
      for (const scr of ['dashboard', 'analytics', 'entry', 'register', 'mis']) {
        await pg.evaluate(s => M.go(s), scr); await pg.waitForTimeout(500);
        const wide = await pg.evaluate(() => document.documentElement.scrollWidth > innerWidth + 2);
        check(label + ' / ' + scr + ' fits the screen width', !wide);
        await pg.screenshot({ path: path.join(OUT, '2-' + label + '-' + scr + '.png'), fullPage: scr === 'dashboard' });
      }
      check(label + ': no script errors', !e2.length, e2.join(' | '));
      await pg.evaluate(() => { try { localStorage.removeItem('womis-demo-v1'); } catch (e) { } });
      await c.close();
    }

    // 3. exports produced from the demo data
    console.log('\n[3] Report files');
    const c3 = await browser.newContext({ acceptDownloads: true }); const p3 = await c3.newPage();
    await p3.goto(BASE + '/app/demo.html');
    await p3.waitForFunction(() => window.M && Object.keys(M.S.sheets).length > 3, null, { timeout: 120000 });
    const files = await p3.evaluate(async () => {
      M.S.filter.mode = 'fy';
      const enc = async b => { const u = new Uint8Array(await b.arrayBuffer()); let s = ''; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
      return [['MIS_Workbook.xlsx', await enc(M.xport.xlsx(M.R.CATALOG.map(([k]) => M.R.build(k))))], ['Consolidated_MIS.pdf', await enc(M.xport.pdf(M.R.consolidated('month')))], ['Management_Summary.pdf', await enc(M.xport.pdf(M.R.summary()))], ['Daily_Production.csv', await enc(M.xport.csv(M.R.production({})))]];
    });
    files.forEach(([n, b]) => { const buf = Buffer.from(b, 'base64'); fs.writeFileSync(path.join(OUT, n), buf); check(n + ' created (' + Math.round(buf.length / 1024) + ' KB)', buf.length > 500); });
    await p3.evaluate(() => { try { localStorage.removeItem('womis-demo-v1'); } catch (e) { } });
    await c3.close();
  } catch (e) { failed++; console.log('  FAIL run aborted - ' + e.message); results.push({ name: 'run', ok: false, detail: e.message }); }
  await browser.close();
  const pass = results.filter(r => r.ok).length;
  const html = '<!DOCTYPE html><meta charset="utf-8"><title>WO MIS test report</title><body style="font:14px system-ui;margin:24px"><h1>WO MIS test report</h1><p>' + new Date().toLocaleString() + ' &middot; ' + pass + ' passed, ' + failed + ' failed</p><table border="1" cellpadding="6" style="border-collapse:collapse">' + results.map(r => '<tr><td style="color:' + (r.ok ? 'green' : 'red') + '">' + (r.ok ? 'PASS' : 'FAIL') + '</td><td>' + r.name.replace(/</g, '&lt;') + '</td><td>' + String(r.detail).replace(/</g, '&lt;') + '</td></tr>').join('') + '</table><p>Screenshots and sample report files are in this folder.</p></body>';
  fs.writeFileSync(path.join(OUT, 'report.html'), html);
  console.log('\n' + pass + ' passed, ' + failed + ' failed. Report: ' + path.join(OUT, 'report.html'));
  process.exit(failed ? 1 : 0);
})();
