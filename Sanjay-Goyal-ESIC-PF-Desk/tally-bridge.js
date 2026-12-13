// ESIC & PF Desk — Tally bridge.
// Serves the desk at http://127.0.0.1:9100 and passes its XML requests to TallyPrime's
// built-in server (http://localhost:9000). Browsers will not read Tally's replies directly,
// so the desk talks to Tally through this bridge. Listens on this computer only; read-only use.
// Usage: node tally-bridge.js [--port 9100] [--tally http://localhost:9000]
'use strict';
const http = require('http'), fs = require('fs'), path = require('path');
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const PORT = +arg('--port', 9100), TALLY = new URL(arg('--tally', 'http://localhost:9000'));
const PAGE = path.join(__dirname, 'ESIC-PF-Desk.html');

// The desk only reads from Tally. Refuse anything that asks Tally to import or change data.
const readOnly = xml => /<TALLYREQUEST>\s*Export\s*<\/TALLYREQUEST>/i.test(xml) && !/<TALLYREQUEST>\s*Import/i.test(xml) && !/ACTION\s*=\s*"(Create|Alter|Delete|Cancel)"/i.test(xml);

function toTally(body, res){
  const req = http.request({hostname: TALLY.hostname, port: TALLY.port || 9000, path: '/', method: 'POST',
    headers: {'Content-Type': 'text/xml;charset=utf-8', 'Content-Length': Buffer.byteLength(body)}, timeout: 120000}, tr => {
    const chunks = []; tr.on('data', c => chunks.push(c));
    tr.on('end', () => {
      let buf = Buffer.concat(chunks);
      // Tally answers in UTF-16 when asked for Unicode; normalise to UTF-8
      const txt = buf[0] === 0xff && buf[1] === 0xfe ? buf.slice(2).toString('utf16le') : buf.toString('utf8');
      res.writeHead(200, {'Content-Type': 'text/xml; charset=utf-8', 'Cache-Control': 'no-store'}); res.end(txt);
    });
  });
  req.on('timeout', () => req.destroy(new Error('Tally took too long to answer')));
  req.on('error', e => { res.writeHead(502, {'Content-Type': 'application/json'}); res.end(JSON.stringify({error: `Cannot reach Tally at ${TALLY.origin}: ${e.code || e.message}. Is TallyPrime open with the company loaded, and is its server switched on (port ${TALLY.port || 9000})?`})); });
  req.end(body);
}

http.createServer((req, res) => {
  const host = (req.headers.host || '').split(':')[0];
  if(!['127.0.0.1', 'localhost'].includes(host)){ res.writeHead(403); return res.end(); } // blocks DNS-rebinding pages
  if(req.method === 'GET' && (req.url === '/' || req.url.startsWith('/?') || req.url === '/ESIC-PF-Desk.html')){
    return fs.readFile(PAGE, (e, d) => { if(e){ res.writeHead(404); return res.end('ESIC-PF-Desk.html must sit next to tally-bridge.js'); } res.writeHead(200, {'Content-Type': 'text/html; charset=utf-8'}); res.end(d); });
  }
  if(req.method === 'GET' && req.url === '/bridge/ping'){ res.writeHead(200, {'Content-Type': 'application/json'}); return res.end(JSON.stringify({ok: true, tally: TALLY.origin})); }
  if(req.method === 'POST' && req.url === '/tally'){
    if(req.headers.origin && !/^http:\/\/(127\.0\.0\.1|localhost):\d+$/.test(req.headers.origin)){ res.writeHead(403); return res.end(); }
    const chunks = []; let size = 0;
    req.on('data', c => { size += c.length; if(size > 1e6) req.destroy(); else chunks.push(c); });
    req.on('end', () => { const body = Buffer.concat(chunks).toString('utf8'); if(!readOnly(body)){ res.writeHead(400); return res.end('Only export requests are passed to Tally'); } toTally(body, res); });
    return;
  }
  res.writeHead(404); res.end();
}).listen(PORT, '127.0.0.1', () => {
  console.log(`\n  ESIC & PF Desk is running:  http://127.0.0.1:${PORT}\n  Reading Tally at:           ${TALLY.origin}\n  Keep this window open while you use the desk. Press Ctrl+C to stop.\n`);
}).on('error', e => { console.error(e.code === 'EADDRINUSE' ? `  Port ${PORT} is busy: the desk may already be running. Open http://127.0.0.1:${PORT}` : e.message); process.exitCode = 1; });
