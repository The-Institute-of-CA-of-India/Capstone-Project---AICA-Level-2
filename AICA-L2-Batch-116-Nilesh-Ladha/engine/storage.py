"""
Optional cloud storage of the review trail (AI drafts, decisions, accepted commentary) in Supabase.

- Uses Supabase's REST API (PostgREST) with plain HTTP requests (no extra library).
- The SECRET key is used only on the server (Streamlit secrets / environment). It is never sent to the
  browser. The table has Row Level Security switched on with no policies, so the public (publishable)
  key cannot read it at all.
- Each user saves into a private WORKSPACE identified by a hash of "workspace name + passcode", so
  different users (e.g. different evaluators) never see each other's work.
- If Supabase is not configured, paused or unreachable, the app falls back to session-only saving.

Create the table once in Supabase > SQL Editor - see SETUP_SQL below (also in SUPABASE_SETUP.md).
"""
import hashlib

import requests

TABLE = "finsight_review_log"
FIELDS = ["timestamp", "reviewer", "period", "module", "item", "ai_output", "decision", "final_text", "source",
          "company"]

SETUP_SQL = f"""
create table if not exists public.{TABLE} (
  id           bigint generated always as identity primary key,
  workspace_id text not null,
  created_at   timestamptz not null default now(),
  timestamp text, reviewer text, period text, module text, item text,
  ai_output text, decision text, final_text text, source text, company text
);
create index if not exists {TABLE}_ws_idx on public.{TABLE} (workspace_id, created_at);
alter table public.{TABLE} enable row level security;
-- No policies on purpose: only the server-side secret key can read or write this table.
revoke all on table public.{TABLE} from anon, authenticated;
grant select, insert on table public.{TABLE} to service_role;
"""


def workspace_id(name, passcode):
    raw = f"finsight::{name.strip().lower()}::{passcode}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class SupabaseStore:
    def __init__(self, url, key, timeout=8):
        self.url = (url or "").strip().rstrip("/")
        if self.url.endswith("/rest/v1"):
            self.url = self.url[: -len("/rest/v1")]
        self.key = (key or "").strip()
        self.timeout = timeout
        self.error = None

    @property
    def configured(self):
        return bool(self.url and self.key)

    def _headers(self, extra=None):
        h = {"apikey": self.key, "Content-Type": "application/json"}
        if not self.key.startswith("sb_"):  # legacy JWT keys (service_role) also need the Bearer header
            h["Authorization"] = f"Bearer {self.key}"
        if extra:
            h.update(extra)
        return h

    def _endpoint(self):
        return f"{self.url}/rest/v1/{TABLE}"

    def _fail(self, e, resp=None):
        if resp is not None:
            msg = resp.text[:200]
            if resp.status_code == 404 or "does not exist" in msg or "PGRST205" in msg:
                msg = f"table '{TABLE}' not found - run the setup SQL in Supabase"
            elif resp.status_code in (401, 403):
                msg = "key rejected - use the project's SECRET key (sb_secret_...)"
            self.error = f"Supabase {resp.status_code}: {msg}"
        else:
            self.error = f"Supabase not reachable ({type(e).__name__}). It may be paused - resume it in the dashboard."
        return None

    def ping(self):
        """True if the table is reachable with this key."""
        if not self.configured:
            self.error = "Supabase not configured"
            return False
        try:
            r = requests.get(self._endpoint(), headers=self._headers(), params={"select": "id", "limit": 1},
                             timeout=self.timeout)
            if r.ok:
                self.error = None
                return True
            self._fail(None, r)
        except requests.RequestException as e:
            self._fail(e)
        return False

    def load(self, ws_id):
        """All rows for a workspace (oldest first) as a list of dicts, or None on error."""
        try:
            r = requests.get(self._endpoint(), headers=self._headers(),
                             params={"select": ",".join(FIELDS), "workspace_id": f"eq.{ws_id}",
                                     "order": "created_at.asc", "limit": 5000}, timeout=self.timeout)
            if r.ok:
                return r.json()
            return self._fail(None, r)
        except requests.RequestException as e:
            return self._fail(e)

    def save(self, ws_id, row):
        """Insert one log row. Returns True on success."""
        payload = {k: (None if row.get(k) is None else str(row.get(k))) for k in FIELDS}
        payload["workspace_id"] = ws_id
        try:
            r = requests.post(self._endpoint(), headers=self._headers({"Prefer": "return=minimal"}),
                              json=payload, timeout=self.timeout)
            if r.ok:
                return True
            self._fail(None, r)
        except requests.RequestException as e:
            self._fail(e)
        return False
