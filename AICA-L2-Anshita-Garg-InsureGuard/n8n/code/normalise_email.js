// n8n Code node "Prepare email" (mode: Run Once for All Items).
// Input: emails from "Incident email received" (Email Trigger, IMAP, format Simple)
// or from "Sample incident email". Output: one item per email to read, in the
// shape POST /extract-incident expects. Emails whose subject does not contain
// Config.subjectFilter are skipped, so ordinary mail never reaches the AI API.
// Emails whose subject starts with "[InsureGuard]" (this workflow's own approval
// and review emails) are always skipped, so the same inbox can be used for both.
const config = $('Config').first().json;
const filter = String(config.subjectFilter || '').trim().toLowerCase();

// Small stable hash, used only when an email has no Message-ID.
const hash = (s) => {
  let h = 5381;
  for (const ch of String(s)) h = ((h * 33) ^ ch.codePointAt(0)) >>> 0;
  return h.toString(16).padStart(8, '0');
};
const text = (v) => (v === null || v === undefined ? '' : String(v)).trim();
const header = (json, name) => {
  const meta = json.metadata || {};
  const key = Object.keys(meta).find((k) => k.toLowerCase() === name);
  return key ? text(meta[key]) : '';
};

return $input.all()
  .map((item) => item.json)
  .filter((json) => {
    const subject = text(json.subject).toLowerCase();
    // Never read this workflow's own emails (reviewTo may be the watched inbox).
    if (subject.startsWith('[insureguard]')) return false;
    return !filter || filter.split(',').map((f) => f.trim()).filter(Boolean).some((f) => subject.includes(f));
  })
  .map((json) => {
    const subject = text(json.subject);
    const sender = typeof json.from === 'object' && json.from ? text(json.from.text || json.from.value?.[0]?.address) : text(json.from);
    const sentAt = text(json.date);
    const body = text(json.textPlain || json.text);
    const bodyHtml = text(json.textHtml || json.html);
    const messageId = text(json.messageId) || header(json, 'message-id') || `no-message-id:${hash(`${sender}|${sentAt}|${subject}|${body.slice(0, 500)}`)}`;
    return { json: { subject, body: body || null, body_html: body ? null : bodyHtml || null, sender, sent_at: sentAt || null, message_id: messageId } };
  });
