// The browser is imitated here; no real one is started.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { printWith, printable } from '../app/server/pdf.js';

const browser = (act) => (exe, args, options, done) => act({ pdf: args.find((a) => a.startsWith('--print-to-pdf=')).slice(15), page: fileURLToPath(args.at(-1)) }, done);
const quick = { afterExit: 1500, afterFailure: 200, limit: 3000 };

test('PDF: waits when the browser exits early and finishes in the background', async () => {
  let pageThere;
  const run = browser(({ pdf, page }, done) => { done(null); setTimeout(() => writeFileSync(pdf, '%PDF-1.4 half'), 200); setTimeout(() => { pageThere = existsSync(page); writeFileSync(pdf, '%PDF-1.4 whole\n%%EOF\n'); }, 600); });
  assert.match((await printWith('x', '<p>hi</p>', { ...quick, run })).toString(), /whole/);
  assert.equal(pageThere, true, 'the page is kept until the file is complete');
});
test('PDF: a failing or blocked browser is reported quickly', async () => {
  await assert.rejects(printWith('x', '', { ...quick, run: browser((_, done) => done({ code: 5 })) }), /stopped with 5/);
  await assert.rejects(printWith('x', '', { ...quick, run: () => { throw Object.assign(new Error('no'), { code: 'EPERM' }); } }), /EPERM/);
  assert.match(printable('<html><body><h1>A</h1></body></html>'), /Ctrl\+P[\s\S]*<h1>A/);
});
