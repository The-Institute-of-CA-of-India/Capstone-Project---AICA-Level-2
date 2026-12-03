"""Client master management (CRUD, bulk Excel import, secure credential migration)."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

import pandas as pd

from .db import Database, now
from .gstin import normalize_gstin, validate_gstin
from .paths import remove_client_data
from .vault import UnlockedVault, VaultError


class ClientError(Exception):
    pass


@dataclass
class Client:
    id: int
    name: str
    gstin: str
    portal_user_id: str
    has_password: bool
    notes: str = ""

    @property
    def label(self) -> str:
        return f"{self.name} ({self.gstin})"


def _row_to_client(r: dict) -> Client:
    return Client(id=r["id"], name=r["name"], gstin=r["gstin"],
                  portal_user_id=r["portal_user_id"] or "",
                  has_password=bool(r["password_enc"]), notes=r["notes"] or "")


class ClientManager:
    def __init__(self, db: Database):
        self.db = db

    # ---- queries ----------------------------------------------------------
    def list(self) -> list[Client]:
        return [_row_to_client(r) for r in self.db.query("SELECT * FROM clients ORDER BY name")]

    def get(self, client_id: int) -> Client:
        rows = self.db.query("SELECT * FROM clients WHERE id=?", (client_id,))
        if not rows:
            raise ClientError("Client not found")
        return _row_to_client(rows[0])

    # ---- mutations --------------------------------------------------------
    def _validate(self, name: str, gstin: str) -> tuple[str, str]:
        name = (name or "").strip()
        if not name:
            raise ClientError("Client name is required")
        g = normalize_gstin(gstin)
        ok, reason = validate_gstin(g)
        if not ok:
            raise ClientError(f"GSTIN {g or '(blank)'}: {reason}")
        return name, g

    def add(self, name: str, gstin: str, user_id: str = "", password: str | None = None,
            vault: UnlockedVault | None = None, notes: str = "") -> int:
        name, g = self._validate(name, gstin)
        if self.db.query("SELECT id FROM clients WHERE gstin=?", (g,)):
            raise ClientError(f"A client with GSTIN {g} already exists")
        enc = self._encrypt(password, vault)
        cur = self.db.execute(
            "INSERT INTO clients(name, gstin, portal_user_id, password_enc, notes, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?)", (name, g, (user_id or "").strip(), enc, notes, now(), now()))
        self.db.audit("CLIENT_ADDED", f"GSTIN {g}; credential stored: {bool(enc)}",
                      cur.lastrowid, name)
        return cur.lastrowid

    def update(self, client_id: int, name: str, gstin: str, user_id: str, notes: str = "",
               password: str | None = None, vault: UnlockedVault | None = None,
               clear_password: bool = False) -> None:
        name, g = self._validate(name, gstin)
        clash = self.db.query("SELECT id FROM clients WHERE gstin=? AND id<>?", (g, client_id))
        if clash:
            raise ClientError(f"Another client already uses GSTIN {g}")
        self.db.execute("UPDATE clients SET name=?, gstin=?, portal_user_id=?, notes=?, updated_at=?"
                        " WHERE id=?", (name, g, (user_id or "").strip(), notes, now(), client_id))
        if clear_password:
            self.db.execute("UPDATE clients SET password_enc=NULL WHERE id=?", (client_id,))
        elif password:
            self.db.execute("UPDATE clients SET password_enc=? WHERE id=?",
                            (self._encrypt(password, vault), client_id))
        self.db.audit("CLIENT_UPDATED",
                      "credential changed" if password else ("credential removed" if clear_password else ""),
                      client_id, name)

    def delete(self, client_id: int, remove_files: bool = False) -> None:
        c = self.get(client_id)
        self.db.execute("DELETE FROM clients WHERE id=?", (client_id,))
        removed = remove_client_data(c.name, c.gstin) if remove_files else False
        self.db.audit("CLIENT_DELETED", f"GSTIN {c.gstin}; local files removed: {removed}",
                      client_id, c.name)

    def get_password(self, client_id: int, vault: UnlockedVault) -> str | None:
        rows = self.db.query("SELECT password_enc FROM clients WHERE id=?", (client_id,))
        if not rows or not rows[0]["password_enc"]:
            return None
        return vault.decrypt(rows[0]["password_enc"])

    @staticmethod
    def _encrypt(password: str | None, vault: UnlockedVault | None) -> str | None:
        if not password:
            return None
        if vault is None:
            raise VaultError("Vault is locked - log in to store credentials")
        return vault.encrypt(password)

    # ---- bulk import ------------------------------------------------------
    COLUMN_PATTERNS = {
        "name": r"client|name|trade|legal",
        "gstin": r"gstin|gst ?no|gst number",
        "user_id": r"user|login|username",
        "password": r"pass|pwd",
    }

    def parse_import(self, data: bytes, filename: str) -> pd.DataFrame:
        """Read a client master spreadsheet into Name/GSTIN/User ID/Password columns.

        The file is read only from memory and is never written to disk.
        """
        if filename.lower().endswith(".csv"):
            raw = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
        else:
            raw = pd.read_excel(io.BytesIO(data), dtype=str, keep_default_na=False)
        mapping: dict[str, str] = {}
        for col in raw.columns:
            key = str(col).strip().lower()
            for field, pat in self.COLUMN_PATTERNS.items():
                if field in mapping:
                    continue
                # "user" columns often contain "name" too - test user/password first.
                if field == "name" and re.search(self.COLUMN_PATTERNS["user_id"], key):
                    continue
                if field == "name" and re.search(self.COLUMN_PATTERNS["password"], key):
                    continue
                if re.search(pat, key):
                    mapping[field] = col
                    break
        if "name" not in mapping or "gstin" not in mapping:
            raise ClientError("Could not find 'Client Name' and 'GSTIN' columns in the spreadsheet")
        out = pd.DataFrame({
            "Client Name": raw[mapping["name"]].astype(str).str.strip(),
            "GSTIN": raw[mapping["gstin"]].map(normalize_gstin),
            "User ID": raw[mapping["user_id"]].astype(str).str.strip() if "user_id" in mapping else "",
            "Password": raw[mapping["password"]].astype(str) if "password" in mapping else "",
        })
        out = out[(out["Client Name"] != "") | (out["GSTIN"] != "")].reset_index(drop=True)
        existing = {c.gstin for c in self.list()}
        statuses = []
        for _, r in out.iterrows():
            ok, reason = validate_gstin(r["GSTIN"])
            if not r["Client Name"]:
                statuses.append("Error: missing name")
            elif not ok:
                statuses.append(f"Error: {reason}")
            elif r["GSTIN"] in existing:
                statuses.append("Skip: already exists")
            else:
                statuses.append("Ready")
        out["Status"] = statuses
        dup = out["GSTIN"].duplicated(keep="first") & (out["Status"] == "Ready")
        out.loc[dup, "Status"] = "Skip: duplicate in file"
        return out

    def import_rows(self, rows: pd.DataFrame, vault: UnlockedVault | None,
                    migrate_passwords: bool) -> dict:
        added, skipped, errors = 0, 0, []
        for _, r in rows.iterrows():
            if r["Status"] != "Ready":
                skipped += 1
                continue
            pw = r["Password"] if (migrate_passwords and str(r["Password"]).strip()) else None
            try:
                self.add(r["Client Name"], r["GSTIN"], r["User ID"], pw, vault)
                added += 1
            except (ClientError, VaultError) as exc:
                errors.append(f"{r['GSTIN']}: {exc}")
        self.db.audit("CLIENT_BULK_IMPORT",
                      f"added={added} skipped={skipped} errors={len(errors)} "
                      f"credentials_migrated={migrate_passwords}")
        return {"added": added, "skipped": skipped, "errors": errors}

    @staticmethod
    def template_bytes() -> bytes:
        buf = io.BytesIO()
        pd.DataFrame(columns=["Client Name", "GSTIN", "GST Portal User ID"]).to_excel(buf, index=False)
        return buf.getvalue()
