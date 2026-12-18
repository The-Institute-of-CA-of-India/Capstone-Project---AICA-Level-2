"""Clients and their documents: creation, uniqueness, filing, pages, archive, flags."""
from __future__ import annotations

import re
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from ..core import naming
from ..core.db import now
from ..core.detect import (name_similarity, normalise_mobile, parse_date, valid_mobile,
                           valid_pan, verhoeff_valid)
from ..core.security import format_aadhaar, mask_aadhaar, sha256_file, valid_email
from .context import AppContext

MASTER_FIELDS = {"full_name", "pan", "father_name"}  # Admin only
EDITABLE_FIELDS = {"full_name", "pan", "father_name", "spouse_name", "dob", "gender", "address",
                   "aadhaar", "mobile", "email", "consent"}
ENCRYPTED = {"dob": "dob_enc", "address": "address_enc", "mobile": "mobile_enc", "email": "email_enc",
             "aadhaar": "aadhaar_enc"}
BUSINESS_FIELD = {"GST": "gstin", "UDYAM": "udyam_no", "FSSAI": "fssai_no", "SHOP_ACT": "shop_act_no",
                  "SANSTHAN_AADHAAR": "sansthan_aadhaar_no"}
FLAG_NAMES = {
    "PAN_COPY": "PAN copy pending",
    "AADHAAR_COPY": "Aadhaar copy pending",
    "MOBILE": "Mobile pending",
    "EMAIL": "Email pending",
}


class ClientError(Exception):
    pass


class DuplicatePAN(ClientError):
    def __init__(self, code: str, name: str):
        super().__init__(f"PAN already exists – Client: {name}, Code: {code}")
        self.code, self.name = code, name


class DeletedPAN(ClientError):
    """The PAN belongs to a client that was deleted and is still in the Recycle Bin."""

    def __init__(self, code: str, name: str):
        super().__init__(f"This PAN belonged to client {name}, Code: {code}, which was deleted "
                         "and is in the Recycle Bin.")
        self.code, self.name = code, name


DELETED_MARK = "#DEL"


class NameClash(ClientError):
    """Another client has the same full name; relation + father's name are required."""


@dataclass
class NewClient:
    pan: str
    full_name: str
    father_name: str = ""
    relation: str = "SO"
    spouse_name: str = ""
    dob: str = ""          # ISO yyyy-mm-dd
    gender: str = ""
    address: str = ""
    aadhaar: str = ""
    mobile: str = ""
    email: str = ""
    consent: bool = False
    pan_file: str | None = None      # path of the scanned PAN, or None for manual entry
    pan_source: str = "OCR"


@dataclass
class DocInput:
    doc_type: str
    src_path: str
    description: str = ""
    doc_number: str = ""
    trade_name: str = ""
    issue_date: str = ""
    expiry_date: str = ""
    registration_date: str = ""
    source: str = "OCR"
    name_on_document: str = ""
    extra: dict = field(default_factory=dict)


@dataclass
class Precheck:
    existing_files: int = 0           # >0 -> ask Replace or Add as page
    duplicate_file: str = ""          # file name already holding identical content
    name_warning: str = ""
    cross_client: list = field(default_factory=list)
    aadhaar_mismatch: str = ""

    @property
    def warnings(self) -> list[str]:
        out = []
        if self.duplicate_file:
            out.append(f"This exact file is already saved as {self.duplicate_file}.")
        if self.name_warning:
            out.append(self.name_warning)
        out.extend(self.cross_client)
        if self.aadhaar_mismatch:
            out.append(self.aadhaar_mismatch)
        return out


def validate_new(data: NewClient) -> list[str]:
    errors = []
    if not valid_pan(data.pan):
        errors.append("PAN number must look like ABCDE1234F.")
    if not data.full_name.strip():
        errors.append("Full name is required.")
    if data.aadhaar and not verhoeff_valid(data.aadhaar):
        errors.append("Aadhaar number is not valid (12 digits, checksum failed).")
    if data.mobile and not valid_mobile(data.mobile):
        errors.append("Mobile must be 10 digits starting with 6, 7, 8 or 9.")
    if data.email and not valid_email(data.email):
        errors.append("Email address is not valid.")
    if data.dob:
        d = parse_date(data.dob)
        if not d:
            errors.append("Date of birth is not a valid date.")
        elif d > date.today():
            errors.append("Date of birth cannot be in the future.")
    if data.relation and data.relation not in ("SO", "DO", "WO"):
        errors.append("Relation must be SO, DO or WO.")
    return errors


class ClientService:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.db = ctx.db
        self.cipher = ctx.cipher

    # ================================================================ helpers
    def include_code(self) -> bool:
        return self.db.get_setting("include_code_in_file_names", "1") == "1"

    def folder(self, code_or_row) -> Path:
        row = code_or_row if not isinstance(code_or_row, str) else self.get_row(code_or_row)
        return self.ctx.storage_root / row["folder_name"]

    def get_row(self, code: str):
        with self.db.read() as c:
            row = c.execute("SELECT * FROM clients WHERE code=? AND deleted=0", (code,)).fetchone()
        if not row:
            raise ClientError(f"Client {code} not found.")
        return row

    def find_by_pan(self, pan: str):
        with self.db.read() as c:
            return c.execute("SELECT code, full_name, deleted FROM clients WHERE pan=?",
                             (pan.strip().upper(),)).fetchone()

    def same_name_exists(self, full_name: str) -> bool:
        with self.db.read() as c:
            return c.execute("SELECT 1 FROM clients WHERE UPPER(full_name)=UPPER(?) AND deleted=0",
                             (full_name.strip(),)).fetchone() is not None

    def get(self, code: str, reveal_aadhaar: bool = False) -> dict:
        row = self.get_row(code)
        d = dict(row)
        for plain, enc in ENCRYPTED.items():
            d[plain] = self.cipher.decrypt(row[enc])
        d["aadhaar_display"] = format_aadhaar(d["aadhaar"]) if reveal_aadhaar else mask_aadhaar(d["aadhaar"])
        d["flags"] = [f for f in (row["pending_flags"] or "").split(",") if f]
        d["flag_names"] = [FLAG_NAMES[f] for f in d["flags"] if f in FLAG_NAMES]
        with self.db.read() as c:
            b = c.execute("SELECT * FROM business_details WHERE client_code=?", (code,)).fetchone()
        d["business"] = dict(b) if b else {}
        return d

    # ================================================================ create
    def create_client(self, data: NewClient, reuse_deleted: bool = False) -> str:
        """Create a client from a scanned PAN or manually entered details. Returns the code.

        If the PAN belongs to a deleted client, DeletedPAN is raised unless reuse_deleted=True;
        then the deleted record keeps its data (marked #DEL) and the PAN is free for the new client."""
        data.pan = data.pan.strip().upper()
        data.full_name = re.sub(r"\s+", " ", data.full_name).strip()
        data.father_name = re.sub(r"\s+", " ", data.father_name or "").strip()
        data.aadhaar = re.sub(r"\D", "", data.aadhaar or "")
        data.mobile = normalise_mobile(data.mobile) if data.mobile else ""
        errors = validate_new(data)
        if errors:
            raise ClientError("\n".join(errors))
        if data.pan_file and not Path(data.pan_file).exists():
            raise ClientError("The PAN file could not be found.")

        aadhaar_hash = self.cipher.lookup_hash(data.aadhaar) if data.aadhaar else None
        folder_path: Path | None = None
        with self.db.write() as c:
            dup = c.execute("SELECT code, full_name, deleted FROM clients WHERE pan=?", (data.pan,)).fetchone()
            if dup and dup["deleted"]:
                if not reuse_deleted:
                    raise DeletedPAN(dup["code"], dup["full_name"])
                c.execute("UPDATE clients SET pan=? WHERE code=?",
                          (f"{data.pan}{DELETED_MARK}{dup['code']}", dup["code"]))
                self.ctx.audit("PAN released from deleted client", dup["code"], conn=c)
            elif dup:
                raise DuplicatePAN(dup["code"], dup["full_name"])
            if aadhaar_hash:
                other = c.execute("SELECT code FROM clients WHERE aadhaar_hash=? AND deleted=0",
                                  (aadhaar_hash,)).fetchone()
                if other:
                    raise ClientError(f"This Aadhaar is linked to client {other['code']}.")
            clash = c.execute("SELECT 1 FROM clients WHERE UPPER(full_name)=UPPER(?) AND deleted=0",
                              (data.full_name,)).fetchone() is not None
            if clash and not data.father_name:
                raise NameClash("Another client has the same name. Enter the father's name and relation "
                                "so the folder name stays unique.")
            # allocate the lowest code not held by an active client, inside the locked transaction
            code = self._next_free_code(c)
            fname = naming.folder_name(data.full_name, code,
                                       data.relation if clash else None,
                                       data.father_name if clash else None)
            folder_path = self.ctx.storage_root / fname
            try:
                folder_path.mkdir(parents=False, exist_ok=False)
            except FileExistsError:
                raise ClientError(f"A folder named {fname} already exists on the drive. "
                                  "Run the Folder check tool or rename that folder.")
            except OSError as exc:
                raise ClientError(f"Could not create the client folder: {exc}")
            try:
                c.execute(
                    "INSERT INTO clients(code, full_name, father_name, relation, spouse_name, spouse_source, "
                    "dob_enc, gender, address_enc, pan, aadhaar_enc, aadhaar_hash, aadhaar_last4, mobile_enc, "
                    "email_enc, folder_name, consent, consent_date, created_by, created_on) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (code, data.full_name.upper(), data.father_name.upper() or None,
                     data.relation if clash else None, data.spouse_name or None,
                     "Manual" if data.spouse_name else None,
                     self.cipher.encrypt(data.dob), data.gender or None, self.cipher.encrypt(data.address),
                     data.pan, self.cipher.encrypt(data.aadhaar), aadhaar_hash,
                     data.aadhaar[-4:] if data.aadhaar else None,
                     self.cipher.encrypt(data.mobile), self.cipher.encrypt(data.email.strip()),
                     fname, 1 if data.consent else 0, now()[:10] if data.consent else None,
                     self.ctx.user_email, now()))
                c.execute("INSERT INTO business_details(client_code) VALUES(?)", (code,))
                if data.pan_file:
                    self._store_file(c, code, fname, naming.first_name(data.full_name),
                                     DocInput("PAN", data.pan_file, doc_number=data.pan, source=data.pan_source),
                                     mode="new")
                self._refresh_flags(c, code)
                self.ctx.audit("client created", code,
                               "PAN uploaded" if data.pan_file else "manual entry", conn=c)
            except Exception:
                shutil.rmtree(folder_path, ignore_errors=True)
                raise
        return code

    def _next_free_code(self, c) -> str:
        """Lowest code not used by an active client.  A deleted client holding that code is
        removed for good (its Recycle Bin copy included) so the code can be given again."""
        active = {int(r["code"]) for r in c.execute("SELECT code FROM clients WHERE deleted=0")}
        number = 1
        while number in active:
            number += 1
        code = naming.format_code(number)
        old = c.execute("SELECT code FROM clients WHERE code=? AND deleted=1", (code,)).fetchone()
        if old:
            self._purge_client(c, code)
        c.execute("UPDATE counters SET value=MAX(value, ?) WHERE name='client_code'", (number,))
        return code

    def _purge_client(self, c, code: str) -> None:
        """Permanently remove a deleted client's records and Recycle Bin files."""
        for b in c.execute("SELECT bin_path FROM recycle_bin WHERE client_code=?", (code,)).fetchall():
            p = Path(b["bin_path"])
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)
        c.execute("DELETE FROM recycle_bin WHERE client_code=?", (code,))
        c.execute("DELETE FROM rename_log WHERE document_id IN (SELECT id FROM documents WHERE client_code=?)",
                  (code,))
        c.execute("DELETE FROM documents WHERE client_code=?", (code,))
        c.execute("DELETE FROM business_details WHERE client_code=?", (code,))
        c.execute("DELETE FROM client_history WHERE client_code=?", (code,))
        c.execute("DELETE FROM clients WHERE code=? AND deleted=1", (code,))
        self.ctx.audit("deleted client removed permanently; code reused", code, conn=c)

    # ================================================================ documents
    def documents(self, code: str, include_archived: bool = False):
        sql = "SELECT * FROM documents WHERE client_code=? AND deleted=0"
        if not include_archived:
            sql += " AND archived=0"
        with self.db.read() as c:
            return c.execute(sql + " ORDER BY doc_type, COALESCE(page,0)", (code,)).fetchall()

    def _active_files(self, c, code: str, doc_type: str, description: str = ""):
        sql = ("SELECT * FROM documents WHERE client_code=? AND doc_type=? AND archived=0 AND deleted=0")
        args = [code, doc_type]
        if doc_type in naming.OTHER_TYPES:
            sql += " AND UPPER(COALESCE(description,''))=UPPER(?)"
            args.append(description or "")
        return c.execute(sql + " ORDER BY COALESCE(page,0)", args).fetchall()

    def precheck(self, code: str, doc: DocInput) -> Precheck:
        client = self.get(code)
        pc = Precheck()
        with self.db.read() as c:
            pc.existing_files = len(self._active_files(c, code, doc.doc_type, doc.description))
            digest = sha256_file(doc.src_path)
            same = c.execute("SELECT file_name FROM documents WHERE client_code=? AND file_hash=? "
                             "AND deleted=0 AND archived=0", (code, digest)).fetchone()
            if same:
                pc.duplicate_file = same["file_name"]
            number = (doc.doc_number or "").strip().upper()
            if doc.doc_type == "AADHAAR" and number:
                h = self.cipher.lookup_hash(number)
                other = c.execute("SELECT code FROM clients WHERE aadhaar_hash=? AND code<>? AND deleted=0",
                                  (h, code)).fetchone()
                if other:
                    pc.cross_client.append(f"This Aadhaar is linked to client {other['code']}.")
                if client["aadhaar"] and re.sub(r"\D", "", client["aadhaar"]) != re.sub(r"\D", "", number):
                    pc.aadhaar_mismatch = ("The Aadhaar number on this file differs from the one saved "
                                           f"for the client ({mask_aadhaar(client['aadhaar'])}).")
            elif doc.doc_type in BUSINESS_FIELD and number:
                col = BUSINESS_FIELD[doc.doc_type]
                other = c.execute(f"SELECT b.client_code FROM business_details b JOIN clients cl "
                                  f"ON cl.code=b.client_code WHERE UPPER(b.{col})=? AND b.client_code<>? "
                                  "AND cl.deleted=0", (number, code)).fetchone()
                if other:
                    pc.cross_client.append(
                        f"This {naming.DOC_DISPLAY_NAMES[doc.doc_type]} number is already saved "
                        f"under client {other['client_code']}.")
        if doc.name_on_document:
            score = name_similarity(doc.name_on_document, client["full_name"])
            if score < 80:
                pc.name_warning = (f"Name on document ({doc.name_on_document}) differs from PAN name "
                                   f"({client['full_name'].title()}).")
        return pc

    def add_document(self, code: str, doc: DocInput, mode: str = "new") -> str:
        """mode: 'new' (no existing file), 'replace' (archive old) or 'page' (add another page).
        Returns the stored file name."""
        if doc.doc_type not in naming.DOC_DISPLAY_NAMES:
            raise ClientError("Unknown document type.")
        if doc.doc_type in naming.OTHER_TYPES and not doc.description.strip():
            raise ClientError("Type a short description for Other documents.")
        if not Path(doc.src_path).exists():
            raise ClientError("The selected file could not be found.")
        with self.db.write() as c:
            row = c.execute("SELECT * FROM clients WHERE code=? AND deleted=0", (code,)).fetchone()
            if not row:
                raise ClientError(f"Client {code} not found.")
            name = self._store_file(c, code, row["folder_name"], naming.first_name(row["full_name"]),
                                    doc, mode)
            self._refresh_flags(c, code)
            self.ctx.audit("document uploaded", code,
                           f"{naming.DOC_DISPLAY_NAMES[doc.doc_type]} ({mode})", conn=c)
        return name

    def _store_file(self, c, code: str, folder_name: str, first: str, doc: DocInput, mode: str) -> str:
        folder = self.ctx.storage_root / folder_name
        if not folder.exists():
            raise ClientError(f"The client folder {folder_name} is missing on the drive.")
        labels = {r["doc_type"]: r["label"] for r in c.execute("SELECT * FROM doc_labels")}
        label = naming.doc_label(doc.doc_type, doc.description, labels)
        include = c.execute("SELECT value FROM settings WHERE key='include_code_in_file_names'").fetchone()
        include_code = (include["value"] if include else "1") == "1"
        ext = Path(doc.src_path).suffix.lower() or ".dat"
        existing = self._active_files(c, code, doc.doc_type, doc.description)

        if existing and mode == "new":
            raise ClientError("This document type already exists for the client. "
                              "Choose Replace or Add as additional page.")
        if mode == "replace":
            archive = folder / "_ARCHIVE"
            archive.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            for old in existing:
                src = folder / old["file_name"]
                if src.exists():
                    stem, suffix = Path(old["file_name"]).stem, Path(old["file_name"]).suffix
                    shutil.move(str(src), str(archive / f"{stem}_{stamp}{suffix}"))
                c.execute("UPDATE documents SET archived=1, file_name=? WHERE id=?",
                          (f"_ARCHIVE/{Path(old['file_name']).stem}_{stamp}{Path(old['file_name']).suffix}",
                           old["id"]))
            existing = []

        page = None
        if mode == "page" and existing:
            if len(existing) == 1 and existing[0]["page"] is None:
                # the single file becomes page 1
                first_doc = existing[0]
                old_ext = Path(first_doc["file_name"]).suffix
                new_first = naming.file_name(label, first, code, old_ext, include_code, page=1)
                self._rename(folder, first_doc["file_name"], new_first)
                c.execute("UPDATE documents SET page=1, file_name=? WHERE id=?", (new_first, first_doc["id"]))
                page = 2
            else:
                page = max((e["page"] or 1) for e in existing) + 1

        target_name = naming.file_name(label, first, code, ext, include_code, page=page)
        target = folder / target_name
        if target.exists():  # never overwrite
            raise ClientError(f"A file named {target_name} already exists in the folder. "
                              "Run the Folder check tool.")
        shutil.copy2(doc.src_path, target)  # exact copy, original format
        digest = sha256_file(target)
        c.execute(
            "INSERT INTO documents(client_code, doc_type, description, doc_number, trade_name, page, file_name, "
            "original_name, file_hash, issue_date, expiry_date, registration_date, source, uploaded_by, "
            "uploaded_on) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, doc.doc_type, doc.description or None, (doc.doc_number or "").strip().upper() or None,
             doc.trade_name or None, page, target_name, Path(doc.src_path).name, digest,
             doc.issue_date or None, doc.expiry_date or None, doc.registration_date or None,
             doc.source, self.ctx.user_email, now()))
        self._apply_document_numbers(c, code, doc)
        return target_name

    def _rename(self, folder: Path, old: str, new: str) -> None:
        if old == new:
            return
        src, dst = folder / old, folder / new
        if dst.exists():
            raise ClientError(f"Cannot rename to {new}: a file with that name already exists.")
        if src.exists():
            src.rename(dst)

    def _apply_document_numbers(self, c, code: str, doc: DocInput) -> None:
        number = (doc.doc_number or "").strip().upper()
        if doc.doc_type in BUSINESS_FIELD and number:
            c.execute(f"UPDATE business_details SET {BUSINESS_FIELD[doc.doc_type]}=? WHERE client_code=?",
                      (number, code))
        if doc.trade_name and doc.doc_type in BUSINESS_FIELD:
            c.execute("UPDATE business_details SET trade_name=COALESCE(trade_name, ?) WHERE client_code=?",
                      (doc.trade_name, code))
        if doc.doc_type == "AADHAAR" and number and verhoeff_valid(number):
            row = c.execute("SELECT aadhaar_enc FROM clients WHERE code=?", (code,)).fetchone()
            if not row["aadhaar_enc"]:
                c.execute("UPDATE clients SET aadhaar_enc=?, aadhaar_hash=?, aadhaar_last4=? WHERE code=?",
                          (self.cipher.encrypt(re.sub(r"\D", "", number)), self.cipher.lookup_hash(number),
                           re.sub(r"\D", "", number)[-4:], code))

    # ================================================================ flags
    def _refresh_flags(self, c, code: str) -> list[str]:
        row = c.execute("SELECT mobile_enc, email_enc FROM clients WHERE code=?", (code,)).fetchone()
        have = {r["doc_type"] for r in c.execute(
            "SELECT DISTINCT doc_type FROM documents WHERE client_code=? AND archived=0 AND deleted=0", (code,))}
        flags = []
        if "PAN" not in have:
            flags.append("PAN_COPY")
        if "AADHAAR" not in have:
            flags.append("AADHAAR_COPY")
        if not row["mobile_enc"]:
            flags.append("MOBILE")
        if not row["email_enc"]:
            flags.append("EMAIL")
        c.execute("UPDATE clients SET pending_flags=?, status=? WHERE code=?",
                  (",".join(flags), "Incomplete" if flags else "Complete", code))
        return flags

    # ================================================================ edit
    def update_client(self, code: str, changes: dict) -> None:
        unknown = set(changes) - EDITABLE_FIELDS
        if unknown:
            raise ClientError(f"Cannot edit: {', '.join(sorted(unknown))}")
        if set(changes) & MASTER_FIELDS:
            self.ctx.require_admin()
        current = self.get(code)
        changes = {k: (v.strip() if isinstance(v, str) else v) for k, v in changes.items()}
        if "pan" in changes:
            changes["pan"] = changes["pan"].upper()
            if not valid_pan(changes["pan"]):
                raise ClientError("PAN number must look like ABCDE1234F.")
            other = self.find_by_pan(changes["pan"])
            if other and other["code"] != code:
                if other["deleted"]:
                    raise DeletedPAN(other["code"], other["full_name"])
                raise DuplicatePAN(other["code"], other["full_name"])
        if "aadhaar" in changes and changes["aadhaar"]:
            changes["aadhaar"] = re.sub(r"\D", "", changes["aadhaar"])
            if not verhoeff_valid(changes["aadhaar"]):
                raise ClientError("Aadhaar number is not valid.")
        if changes.get("mobile"):
            if not valid_mobile(changes["mobile"]):
                raise ClientError("Mobile must be 10 digits starting with 6, 7, 8 or 9.")
            changes["mobile"] = normalise_mobile(changes["mobile"])
        if changes.get("email") and not valid_email(changes["email"]):
            raise ClientError("Email address is not valid.")
        if changes.get("dob"):
            d = parse_date(changes["dob"])
            if not d or d > date.today():
                raise ClientError("Date of birth is not valid.")
            changes["dob"] = d.isoformat()
        with self.db.write() as c:
            for key, value in changes.items():
                old = current.get(key)
                if key == "consent":
                    value = 1 if value else 0
                    c.execute("UPDATE clients SET consent=?, consent_date=? WHERE code=?",
                              (value, now()[:10] if value else None, code))
                elif key in ENCRYPTED:
                    if key == "aadhaar":
                        if value:
                            h = self.cipher.lookup_hash(value)
                            other = c.execute("SELECT code FROM clients WHERE aadhaar_hash=? AND code<>? "
                                              "AND deleted=0", (h, code)).fetchone()
                            if other:
                                raise ClientError(f"This Aadhaar is linked to client {other['code']}.")
                        c.execute("UPDATE clients SET aadhaar_enc=?, aadhaar_hash=?, aadhaar_last4=? WHERE code=?",
                                  (self.cipher.encrypt(value), self.cipher.lookup_hash(value) if value else None,
                                   value[-4:] if value else None, code))
                    else:
                        c.execute(f"UPDATE clients SET {ENCRYPTED[key]}=? WHERE code=?",
                                  (self.cipher.encrypt(value), code))
                elif key in ("full_name", "father_name"):
                    c.execute(f"UPDATE clients SET {key}=? WHERE code=?", (value.upper(), code))
                elif key == "spouse_name":
                    c.execute("UPDATE clients SET spouse_name=?, spouse_source=? WHERE code=?",
                              (value or None, changes.get("_spouse_source", "Manual") if value else None, code))
                else:
                    c.execute(f"UPDATE clients SET {key}=? WHERE code=?", (value, code))
                sensitive = key in ENCRYPTED
                c.execute("INSERT INTO client_history(client_code, field, old_value, new_value, changed_by, "
                          "changed_on) VALUES(?,?,?,?,?,?)",
                          (code, key, "(hidden)" if sensitive and old else (str(old) if old else ""),
                           "(hidden)" if sensitive and value else (str(value) if value else ""),
                           self.ctx.user_email, now()))
            self._refresh_flags(c, code)
            self.ctx.audit("client edited", code, ", ".join(sorted(changes)), conn=c)

    def set_spouse_from_aadhaar(self, code: str, spouse_name: str) -> None:
        with self.db.write() as c:
            old = c.execute("SELECT spouse_name FROM clients WHERE code=?", (code,)).fetchone()["spouse_name"]
            c.execute("UPDATE clients SET spouse_name=?, spouse_source='Aadhaar' WHERE code=?",
                      (spouse_name, code))
            c.execute("INSERT INTO client_history(client_code, field, old_value, new_value, changed_by, changed_on) "
                      "VALUES(?,?,?,?,?,?)", (code, "spouse_name", old or "", spouse_name,
                                              self.ctx.user_email, now()))
            self.ctx.audit("client edited", code, "spouse_name from Aadhaar", conn=c)

    def fill_from_aadhaar(self, code: str, fields: dict) -> list[str]:
        """Copy DOB, gender and address from an Aadhaar scan into fields that are still empty."""
        current = self.get(code)
        changes = {}
        dob = fields.get("dob")
        if dob and not current["dob"] and parse_date(dob) and parse_date(dob) <= date.today():
            changes["dob"] = dob
        if fields.get("gender") in ("Male", "Female") and not current["gender"]:
            changes["gender"] = fields["gender"]
        if fields.get("address") and len(fields["address"]) > 8 and not current["address"]:
            changes["address"] = fields["address"]
        if changes:
            self.update_client(code, changes)
        names = {"dob": "Date of birth", "gender": "Gender", "address": "Address"}
        return [names[k] for k in changes]

    def set_father_if_empty(self, code: str, father: str) -> None:
        with self.db.write() as c:
            c.execute("UPDATE clients SET father_name=? WHERE code=? AND (father_name IS NULL OR father_name='')",
                      (father.upper(), code))

    def history(self, code: str):
        with self.db.read() as c:
            return c.execute("SELECT * FROM client_history WHERE client_code=? ORDER BY id DESC",
                             (code,)).fetchall()

    # ================================================================ search
    def search(self, query: str = "", only_incomplete: bool = False, limit: int = 500) -> list[dict]:
        q = (query or "").strip()
        with self.db.read() as c:
            rows = c.execute("SELECT * FROM clients WHERE deleted=0 ORDER BY code").fetchall()
            docs = {}
            for r in c.execute("SELECT client_code, doc_type, doc_number FROM documents "
                               "WHERE deleted=0 AND archived=0"):
                docs.setdefault(r["client_code"], []).append(r)
            business = {r["client_code"]: r for r in c.execute("SELECT * FROM business_details")}
        out = []
        q_up = q.upper()
        q_digits = re.sub(r"\D", "", q)
        for r in rows:
            if only_incomplete and r["status"] == "Complete":
                continue
            score = 100
            if q and q.isdigit() and len(q) <= 6:
                if r["code"] != q.zfill(6):
                    continue
            elif q:
                fields = [r["code"], r["pan"], r["full_name"]]
                b = business.get(r["code"])
                if b:
                    fields += [b["gstin"] or "", b["udyam_no"] or "", b["fssai_no"] or ""]
                fields += [d["doc_number"] or "" for d in docs.get(r["code"], [])]
                hit = any(q_up in (f or "").upper() for f in fields)
                if not hit and q_digits and len(q_digits) >= 6:
                    hit = normalise_mobile(self.cipher.decrypt(r["mobile_enc"])).endswith(q_digits) or (
                        len(q_digits) == 12 and self.cipher.lookup_hash(q_digits) == r["aadhaar_hash"])
                if not hit:
                    score = name_fuzzy(q, r["full_name"])
                    hit = score >= 75
                if not hit:
                    continue
            have = {d["doc_type"] for d in docs.get(r["code"], [])}
            out.append({
                "code": r["code"], "full_name": r["full_name"], "father_name": r["father_name"] or "",
                "pan": r["pan"], "status": r["status"],
                "flags": [FLAG_NAMES[f] for f in (r["pending_flags"] or "").split(",") if f in FLAG_NAMES],
                "documents": have, "score": score, "created_on": r["created_on"],
            })
        if q:
            out.sort(key=lambda x: (-x["score"], x["code"]))
        return out[:limit]

    # ================================================================ alerts / stats
    def expiry_alerts(self, window_days: int | None = None) -> list[dict]:
        d1 = int(self.db.get_setting("expiry_alert_days_1", "30") or 30)
        d2 = window_days or int(self.db.get_setting("expiry_alert_days_2", "90") or 90)
        today = date.today()
        out = []
        with self.db.read() as c:
            rows = c.execute(
                "SELECT d.client_code, d.doc_type, d.description, d.expiry_date, c.full_name FROM documents d "
                "JOIN clients c ON c.code=d.client_code WHERE d.expiry_date IS NOT NULL AND d.archived=0 "
                "AND d.deleted=0 AND c.deleted=0").fetchall()
        seen = set()
        for r in rows:
            key = (r["client_code"], r["doc_type"], r["description"])
            if key in seen:
                continue
            seen.add(key)
            exp = parse_date(r["expiry_date"])
            if not exp:
                continue
            days = (exp - today).days
            if days > d2:
                continue
            bucket = "Expired" if days < 0 else (f"Within {d1} days" if days <= d1 else f"Within {d2} days")
            out.append({"code": r["client_code"], "name": r["full_name"],
                        "document": naming.DOC_DISPLAY_NAMES.get(r["doc_type"], r["doc_type"]),
                        "expiry": exp.isoformat(), "days": days, "bucket": bucket})
        out.sort(key=lambda x: x["days"])
        return out

    def dashboard(self) -> dict:
        with self.db.read() as c:
            total = c.execute("SELECT COUNT(*) FROM clients WHERE deleted=0").fetchone()[0]
            incomplete = c.execute("SELECT COUNT(*) FROM clients WHERE deleted=0 AND status<>'Complete'").fetchone()[0]
            recent = c.execute("SELECT d.client_code, d.doc_type, d.description, d.file_name, d.uploaded_by, "
                               "d.uploaded_on FROM documents d WHERE d.deleted=0 ORDER BY d.id DESC LIMIT 15"
                               ).fetchall()
        return {"total": total, "incomplete": incomplete, "recent": recent, "alerts": self.expiry_alerts()}

    # ================================================================ open / copy out
    def file_path(self, doc_row) -> Path:
        with self.db.read() as c:
            client = c.execute("SELECT folder_name FROM clients WHERE code=?", (doc_row["client_code"],)).fetchone()
        return self.ctx.storage_root / client["folder_name"] / doc_row["file_name"]

    def copy_out(self, doc_ids: list[int], target_dir: str, as_zip: bool = False) -> Path:
        """Copy selected files out of the app; copies always carry the client code."""
        import zipfile

        target = Path(target_dir)
        target.mkdir(parents=True, exist_ok=True)
        with self.db.read() as c:
            rows = [c.execute("SELECT * FROM documents WHERE id=?", (i,)).fetchone() for i in doc_ids]
        rows = [r for r in rows if r]
        if not rows:
            raise ClientError("Select at least one document.")
        if as_zip:
            codes = sorted({r["client_code"] for r in rows})
            zpath = target / f"KYC_{'_'.join(codes[:3])}_{datetime.now():%Y%m%d_%H%M}.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
                for r in rows:
                    z.write(self.file_path(r), naming.export_copy_name(Path(r["file_name"]).name, r["client_code"]))
            result = zpath
        else:
            for r in rows:
                dst = target / naming.export_copy_name(Path(r["file_name"]).name, r["client_code"])
                if dst.exists():
                    dst = dst.with_name(f"{dst.stem}_{uuid.uuid4().hex[:4]}{dst.suffix}")
                shutil.copy2(self.file_path(r), dst)
            result = target
        self.ctx.audit("documents exported", rows[0]["client_code"], f"{len(rows)} file(s)")
        return result

    # ================================================================ delete / recycle bin
    def delete_document(self, doc_id: int) -> None:
        self.ctx.require_admin()
        days = int(self.db.get_setting("recycle_days", "30") or 30)
        with self.db.write() as c:
            d = c.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
            if not d:
                raise ClientError("Document not found.")
            client = c.execute("SELECT folder_name FROM clients WHERE code=?", (d["client_code"],)).fetchone()
            src = self.ctx.storage_root / client["folder_name"] / d["file_name"]
            bin_dir = self.ctx.db.sys_dir / "RECYCLE_BIN" / d["client_code"]
            bin_dir.mkdir(parents=True, exist_ok=True)
            dst = bin_dir / f"{uuid.uuid4().hex[:8]}_{Path(d['file_name']).name}"
            if src.exists():
                shutil.move(str(src), str(dst))
            c.execute("UPDATE documents SET deleted=1 WHERE id=?", (doc_id,))
            c.execute("INSERT INTO recycle_bin(kind, ref_id, client_code, original_path, bin_path, deleted_by, "
                      "deleted_on, purge_after) VALUES('document',?,?,?,?,?,?,?)",
                      (doc_id, d["client_code"], str(src), str(dst), self.ctx.user_email, now(),
                       (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")))
            self._refresh_flags(c, d["client_code"])
            self.ctx.audit("document deleted", d["client_code"], naming.DOC_DISPLAY_NAMES.get(d["doc_type"], ""),
                           conn=c)

    def delete_client(self, code: str) -> None:
        self.ctx.require_admin()
        days = int(self.db.get_setting("recycle_days", "30") or 30)
        with self.db.write() as c:
            row = c.execute("SELECT * FROM clients WHERE code=? AND deleted=0", (code,)).fetchone()
            if not row:
                raise ClientError("Client not found.")
            src = self.ctx.storage_root / row["folder_name"]
            dst = self.ctx.db.sys_dir / "RECYCLE_BIN" / f"CLIENT_{row['folder_name']}_{uuid.uuid4().hex[:6]}"
            if src.exists():
                shutil.move(str(src), str(dst))
            c.execute("UPDATE clients SET deleted=1 WHERE code=?", (code,))
            c.execute("INSERT INTO recycle_bin(kind, ref_id, client_code, original_path, bin_path, deleted_by, "
                      "deleted_on, purge_after) VALUES('client',?,?,?,?,?,?,?)",
                      (row["id"], code, str(src), str(dst), self.ctx.user_email, now(),
                       (datetime.now() + timedelta(days=days)).isoformat(timespec="seconds")))
            self.ctx.audit("client deleted", code, conn=c)

    def recycle_bin(self):
        with self.db.read() as c:
            return c.execute("SELECT * FROM recycle_bin ORDER BY id DESC").fetchall()

    def restore(self, bin_id: int) -> None:
        self.ctx.require_admin()
        with self.db.write() as c:
            b = c.execute("SELECT * FROM recycle_bin WHERE id=?", (bin_id,)).fetchone()
            if not b:
                raise ClientError("Item not found in the Recycle Bin.")
            if Path(b["original_path"]).exists():
                raise ClientError("Something already exists at the original location.")
            if b["kind"] == "client":
                row = c.execute("SELECT pan, aadhaar_hash FROM clients WHERE code=?", (b["client_code"],)).fetchone()
                pan = row["pan"]
                if DELETED_MARK in pan:
                    original = pan.split(DELETED_MARK)[0]
                    taken = c.execute("SELECT code FROM clients WHERE pan=?", (original,)).fetchone()
                    if taken:
                        raise ClientError(f"Cannot restore: PAN {original} now belongs to client {taken['code']}.")
                    c.execute("UPDATE clients SET pan=? WHERE code=?", (original, b["client_code"]))
                if row["aadhaar_hash"]:
                    taken = c.execute("SELECT code FROM clients WHERE aadhaar_hash=? AND deleted=0 AND code<>?",
                                      (row["aadhaar_hash"], b["client_code"])).fetchone()
                    if taken:
                        raise ClientError(f"Cannot restore: the Aadhaar now belongs to client {taken['code']}.")
            Path(b["original_path"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(b["bin_path"], b["original_path"])
            if b["kind"] == "document":
                c.execute("UPDATE documents SET deleted=0 WHERE id=?", (b["ref_id"],))
            else:
                c.execute("UPDATE clients SET deleted=0 WHERE code=?", (b["client_code"],))
            c.execute("DELETE FROM recycle_bin WHERE id=?", (bin_id,))
            self._refresh_flags(c, b["client_code"])
            self.ctx.audit("restored from recycle bin", b["client_code"], b["kind"], conn=c)

    def restore_client(self, code: str) -> None:
        with self.db.read() as c:
            b = c.execute("SELECT id FROM recycle_bin WHERE kind='client' AND client_code=? ORDER BY id DESC",
                          (code,)).fetchone()
        if not b:
            raise ClientError("This client is no longer in the Recycle Bin.")
        self.restore(b["id"])

    def purge_recycle_bin(self) -> int:
        removed = 0
        with self.db.write() as c:
            for b in c.execute("SELECT * FROM recycle_bin WHERE purge_after < ?", (now(),)).fetchall():
                p = Path(b["bin_path"])
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    p.unlink(missing_ok=True)
                c.execute("DELETE FROM recycle_bin WHERE id=?", (b["id"],))
                removed += 1
        return removed

    # ================================================================ rename tool
    def rename_preview(self, include_code: bool) -> list[dict]:
        labels = self.db.labels()
        plan = []
        with self.db.read() as c:
            clients = {r["code"]: r for r in c.execute("SELECT * FROM clients WHERE deleted=0")}
            docs = c.execute("SELECT * FROM documents WHERE deleted=0 AND archived=0").fetchall()
        for d in docs:
            cl = clients.get(d["client_code"])
            if not cl:
                continue
            label = naming.doc_label(d["doc_type"], d["description"], labels)
            new = naming.file_name(label, naming.first_name(cl["full_name"]), cl["code"],
                                   Path(d["file_name"]).suffix, include_code, page=d["page"])
            if new != d["file_name"]:
                plan.append({"id": d["id"], "folder": cl["folder_name"], "old": d["file_name"], "new": new})
        return plan

    def rename_apply(self, plan: list[dict]) -> tuple[str, list[str]]:
        self.ctx.require_admin()
        batch = uuid.uuid4().hex[:10]
        skipped = []
        with self.db.write() as c:
            for p in plan:
                folder = self.ctx.storage_root / p["folder"]
                try:
                    if (folder / p["new"]).exists():
                        raise OSError("target exists")
                    (folder / p["old"]).rename(folder / p["new"])
                except OSError as exc:
                    skipped.append(f"{p['old']}: {exc}")
                    continue
                c.execute("UPDATE documents SET file_name=? WHERE id=?", (p["new"], p["id"]))
                c.execute("INSERT INTO rename_log(batch, document_id, old_name, new_name, ts) VALUES(?,?,?,?,?)",
                          (batch, p["id"], p["old"], p["new"], now()))
            self.ctx.audit("files renamed", details=f"batch {batch}, {len(plan) - len(skipped)} file(s)", conn=c)
        return batch, skipped

    def rename_undo(self, batch: str) -> int:
        self.ctx.require_admin()
        count = 0
        with self.db.write() as c:
            rows = c.execute("SELECT r.*, d.client_code FROM rename_log r JOIN documents d ON d.id=r.document_id "
                             "WHERE r.batch=? AND r.undone=0", (batch,)).fetchall()
            for r in rows:
                folder = self.ctx.storage_root / c.execute("SELECT folder_name FROM clients WHERE code=?",
                                                           (r["client_code"],)).fetchone()["folder_name"]
                try:
                    (folder / r["new_name"]).rename(folder / r["old_name"])
                except OSError:
                    continue
                c.execute("UPDATE documents SET file_name=? WHERE id=?", (r["old_name"], r["document_id"]))
                c.execute("UPDATE rename_log SET undone=1 WHERE id=?", (r["id"],))
                count += 1
            self.ctx.audit("file rename undone", details=f"batch {batch}, {count} file(s)", conn=c)
        return count

    def last_rename_batch(self) -> str | None:
        with self.db.read() as c:
            r = c.execute("SELECT batch FROM rename_log WHERE undone=0 ORDER BY id DESC LIMIT 1").fetchone()
        return r["batch"] if r else None

    # ================================================================ folder check
    def folder_check(self) -> dict:
        """Compare the database with what is actually on the shared drive."""
        missing, extra, missing_folders = [], [], []
        with self.db.read() as c:
            clients = c.execute("SELECT code, folder_name FROM clients WHERE deleted=0").fetchall()
            docs = c.execute("SELECT client_code, file_name FROM documents WHERE deleted=0").fetchall()
        known = {}
        for d in docs:
            known.setdefault(d["client_code"], set()).add(d["file_name"].replace("\\", "/"))
        for cl in clients:
            folder = self.ctx.storage_root / cl["folder_name"]
            if not folder.exists():
                missing_folders.append(cl["folder_name"])
                continue
            names = known.get(cl["code"], set())
            on_disk = set()
            for p in folder.rglob("*"):
                if p.is_file():
                    on_disk.add(p.relative_to(folder).as_posix())
            for n in sorted(names - on_disk):
                missing.append(f"{cl['folder_name']}/{n}")
            for n in sorted(on_disk - names):
                extra.append(f"{cl['folder_name']}/{n}")
        db_folders = {cl["folder_name"] for cl in clients}
        stray = sorted(p.name for p in self.ctx.storage_root.iterdir()
                       if p.is_dir() and not p.name.startswith("_") and p.name not in db_folders)
        return {"missing_files": missing, "unknown_files": extra,
                "missing_folders": missing_folders, "unknown_folders": stray}


def name_fuzzy(query: str, name: str) -> int:
    from rapidfuzz import fuzz

    return int(max(fuzz.partial_ratio(query.upper(), name.upper()),
                   fuzz.token_set_ratio(query.upper(), name.upper())))
