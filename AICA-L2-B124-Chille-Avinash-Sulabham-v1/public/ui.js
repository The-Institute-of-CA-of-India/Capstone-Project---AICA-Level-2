export const $ = selector => document.querySelector(selector);
export const LABELS = {
  pending: 'Pending', processing: 'Processing', verified: 'Verified', revoked: 'Revoked',
  not_found: 'Not Found', not_verified: 'Not verified', cached: 'Previously Verified', failed: 'Verification Failed',
};
export const date = value => value
  ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(value) + ' IST'
  : 'Unavailable';
export function el(tag, content = '', className = '') {
  const value = document.createElement(tag);
  value.textContent = content;
  if (className) value.className = className;
  return value;
}
export function message(target, value) {
  target.textContent = value;
  target.hidden = !value;
}
export async function api(path, data, token) {
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  const settings = { headers, credentials: 'same-origin', cache: 'no-store', signal: AbortSignal.timeout(20_000) };
  if (data !== undefined) {
    headers['Content-Type'] = 'application/json';
    settings.method = 'POST';
    settings.body = JSON.stringify(data);
  }
  let response;
  try { response = await fetch(path, settings); } catch { throw new Error('The service could not be reached. Try again shortly.'); }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const protectedLink = location.hostname.endsWith('.trycloudflare.com');
    const fallback = protectedLink && [401, 403].includes(response.status)
      ? 'The share link did not accept your email sign-in. Reopen the full HTTPS link in your browser, complete the email check, and try again in the same tab.'
      : `The service could not complete that action (HTTP ${response.status}).`;
    const error = new Error(data.error || fallback);
    error.status = response.status;
    throw error;
  }
  return response;
}
export async function download(path, filename, token) {
  const response = await api(path, undefined, token);
  const url = URL.createObjectURL(await response.blob());
  const link = el('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 15_000);
}
