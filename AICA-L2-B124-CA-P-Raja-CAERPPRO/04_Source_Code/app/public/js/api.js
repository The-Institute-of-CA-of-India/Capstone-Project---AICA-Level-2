// Data-access layer: the only place the screens talk to the server.
export class ApiError extends Error {
  constructor(status, body) { super(body?.error || 'The server could not be reached.'); this.status = status; this.fields = body?.fields; }
}
let onSignedOut = () => {};
export const whenSignedOut = (fn) => { onSignedOut = fn; };

export const query = (params = {}) => {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString();
  return q ? '?' + q : '';
};

async function call(method, path, body, file) {
  let res;
  try {
    res = await fetch('/api/' + path, {
      method, headers: method === 'GET' ? {} : { 'content-type': file ? 'application/octet-stream' : 'application/json', 'x-requested-with': 'ca-office' },
      body: file ?? (body ? JSON.stringify(body) : undefined),
    });
  } catch { throw new ApiError(0); }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && path !== 'login') onSignedOut();
    throw new ApiError(res.status, data);
  }
  return data;
}

export const api = {
  get: (path, params) => call('GET', path + query(params)),
  post: (path, body = {}) => call('POST', path, body),
  put: (path, body = {}) => call('PUT', path, body),
  upload: (path, file) => call('POST', path, null, file),
  exportUrl: (path, params) => '/api/export/' + path + query(params),
};
