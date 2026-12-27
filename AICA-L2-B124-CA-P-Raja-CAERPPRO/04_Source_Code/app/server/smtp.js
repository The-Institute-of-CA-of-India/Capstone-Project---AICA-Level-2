// A small, strict SMTP-over-TLS sender (Gmail: smtp.gmail.com, port 465).
import tls from 'node:tls';
import { randomUUID } from 'node:crypto';

const clean = (s) => String(s).replace(/[\r\n\0]+/g, ' ').trim();
const isAscii = (s) => /^[\x20-\x7e]*$/.test(s);
/** Encodes names and subjects that hold Tamil, Hindi or other non-English letters. */
function encoded(s) {
  if (isAscii(s)) return s;
  const parts = [''];
  for (const ch of s) {
    if (Buffer.byteLength(parts.at(-1) + ch) > 42) parts.push(ch);
    else parts[parts.length - 1] += ch;
  }
  return parts.map((p) => `=?UTF-8?B?${Buffer.from(p).toString('base64')}?=`).join('\r\n ');
}
const displayName = (s) => (isAscii(s) ? `"${s.replace(/["\\]/g, '\\$&')}"` : encoded(s));
const base64Lines = (s) => Buffer.from(s).toString('base64').replace(/.{76}/g, '$&\r\n');

export function mimeMessage({ from, fromName, to, toName, subject, text, html, attachment }) {
  const mark = 'b_' + randomUUID();
  const part = (type, content) => `--${mark}\r\nContent-Type: ${type}; charset=utf-8\r\nContent-Transfer-Encoding: base64\r\n\r\n${base64Lines(content)}\r\n`;
  const headers = [
    `From: ${displayName(clean(fromName))} <${from}>`, `To: ${displayName(clean(toName))} <${to}>`, `Subject: ${encoded(clean(subject))}`,
    `Date: ${new Date().toUTCString().replace('GMT', '+0000')}`, `Message-ID: <${randomUUID()}@${from.split('@')[1]}>`, 'MIME-Version: 1.0',
  ];
  const content = `Content-Type: multipart/alternative; boundary="${mark}"\r\n\r\n` + part('text/plain', text) + part('text/html', html) + `--${mark}--\r\n`;
  if (!attachment) return headers.join('\r\n') + '\r\n' + content;
  const outer = 'm_' + randomUUID(), file = attachment.name.replace(/[^\w.-]/g, '_');
  return headers.join('\r\n') + `\r\nContent-Type: multipart/mixed; boundary="${outer}"\r\n\r\n--${outer}\r\n${content}\r\n--${outer}\r\nContent-Type: application/pdf; name="${file}"\r\n`
    + `Content-Disposition: attachment; filename="${file}"\r\nContent-Transfer-Encoding: base64\r\n\r\n${base64Lines(attachment.data)}\r\n--${outer}--\r\n`;
}

// Office antivirus often inspects mail with its own certificate, which Windows trusts but Node alone does not.
const authorities = () => { try { return [...tls.getCACertificates('default'), ...tls.getCACertificates('system')]; } catch { return undefined; } };
const OFFLINE = /ENOTFOUND|EAI_AGAIN|ECONNREFUSED|ENETUNREACH|ETIMEDOUT|EHOSTUNREACH/;

/** Rejects with an Error; `uncertain` is true when the server may already have accepted the message. */
export function sendSmtp(message, { user, pass, host = 'smtp.gmail.com', port = 465, ca }) {
  if (![message.from, message.to].every((a) => /^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(a))) return Promise.reject(new Error('The email address is not valid.'));
  return new Promise((resolve, reject) => {
    const socket = tls.connect({ host, port, servername: host, ca: ca ?? authorities() });
    let buffer = '', waiting = null, finished = false, handedOver = false;
    const end = (error) => {
      if (finished) return;
      finished = true;
      socket.destroy();
      if (error) reject(Object.assign(error, { uncertain: handedOver && !error.smtp })); else resolve();
    };
    const pump = () => {
      const reply = buffer.match(/^(?:\d{3}-.*\r?\n)*(\d{3})(?: .*)?\r?\n/);
      if (!reply || !waiting) return;
      buffer = buffer.slice(reply[0].length);
      const next = waiting;
      waiting = null;
      next(Number(reply[1]), reply[0]);
    };
    socket.setEncoding('utf8');
    socket.setTimeout(30000, () => end(new Error('The mail server did not answer in time.')));
    socket.on('error', (e) => end(new Error(OFFLINE.test(e.code) ? 'Could not reach the mail server. Check the internet connection.' : `Mail connection failed: ${e.message}`)));
    socket.on('close', () => end(new Error('The mail server closed the connection.')));
    socket.on('data', (chunk) => { buffer += chunk; pump(); });
    const step = (line, expected) => new Promise((next, stop) => {
      waiting = (code, text) => {
        if (code === expected) return next();
        const refused = code === 535 || code === 534;
        stop(Object.assign(new Error(refused ? 'Gmail did not accept the address and App Password. Create a new App Password and save it again.'
          : 'The mail server refused the message: ' + clean(text).slice(0, 200)), { smtp: code }));
      };
      if (line !== null) socket.write(line + '\r\n');
      pump();
    });
    (async () => {
      await step(null, 220);
      await step('EHLO caerppro.local', 250);
      await step('AUTH PLAIN ' + Buffer.from(`\0${user}\0${pass}`).toString('base64'), 235);
      await step(`MAIL FROM:<${message.from}>`, 250);
      await step(`RCPT TO:<${message.to}>`, 250);
      await step('DATA', 354);
      handedOver = true;
      await step(mimeMessage(message).replace(/^\./gm, '..') + '.', 250);
      socket.write('QUIT\r\n');
      end();
    })().catch(end);
  });
}
