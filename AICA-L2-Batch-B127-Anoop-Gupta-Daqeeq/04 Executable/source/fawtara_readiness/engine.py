"""End-to-end pipeline: load -> prepare -> check -> duplicates -> score -> report."""

import time
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import PINT_VERSION
from . import __version__
from .checks import prepare, record_checks, shared_iban_findings
from .duplicates import find_duplicates
from .loader import load_master
from .report import write_report
from .scoring import enrich_findings, score_records
from .security import AuditLog, Pseudonymiser, file_sha256, load_or_create_key, mask_identifier, offline_guard

_NAME_FIELDS = {"name_en", "name_ar"}
_ID_FIELDS = {"vatin", "cr_number", "vatin/country", "iban", "id_value", "iban/country"}
_CONTACT_FIELDS = {"email", "phone"}


def _mask_outputs(findings, records, clusters, key):
    ps = Pseudonymiser(key)
    f = findings.copy()

    def _m(v, fld, code):
        v = "" if v is None else str(v)
        if not v or v.startswith("move to") or v in ("B2B", "B2G"):
            return v
        if code in ("DUP-01", "DUP-02", "DUP-04") and v[:1] in ("X", "P", "C") and v[1:].isdigit():
            return v                                  # cluster id
        if fld in _NAME_FIELDS:
            return ps.token(v, "NAME")
        if fld == "vatin/country":
            vat, _, ctry = v.partition(" / ")
            return f"{mask_identifier(vat)} / {ctry}"
        if fld in _ID_FIELDS:
            return mask_identifier(v)
        if fld in _CONTACT_FIELDS or fld == "email/phone":
            return ps.token(v, "CONTACT")
        return v

    for col in ("current_value", "proposed_value"):
        f[col] = [_m(v, fld, code) for v, fld, code in zip(f[col], f["field"], f["code"])]
    f.loc[f["code"].isin(["VAT-05", "DUP-03"]), "proposed_value"] = "(masked)"
    r = records.copy()
    r["name_en"] = r["name_en"].map(lambda v: ps.token(v, "NAME"))
    r["vatin"] = r["vatin"].map(mask_identifier)
    c = clusters.copy()
    if not c.empty:
        c["name_en"] = c["name_en"].map(lambda v: ps.token(v, "NAME"))
        c["name_ar"] = c["name_ar"].map(lambda v: ps.token(v, "NAME"))
        c["vatin"] = c["vatin"].map(mask_identifier)
        c["phone"] = c["phone"].map(lambda v: ps.token(v, "CONTACT"))
    return f, r, c


def run(input_path, out_dir, mapping_file=None, mask=False, as_of=None,
        key_path=None, default_entity="ENTITY-1", master_type="Customer", progress=None):
    """progress: optional callable(step_no, total_steps, text) used by the app to show each stage."""
    def _step(n, text):
        if progress:
            try:
                progress(n, 5, text)
            except Exception:  # noqa: BLE001  (display only; never stop the analysis)
                pass

    input_path, out_dir = Path(input_path), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audit = AuditLog(out_dir / "audit_log.jsonl")
    t0 = time.time()
    with offline_guard():
        audit.write("run_started", input_file=input_path.name, input_sha256=file_sha256(input_path),
                    masked_output=mask, version=__version__, master_type=master_type)
        _step(1, "Reading the file")
        df, mapping, unmapped = load_master(input_path, mapping_file, default_entity)
        p = prepare(df, as_of)
        _step(2, "Checking every record against the OTA rules")
        findings = record_checks(p, master_type)
        if master_type == "Vendor":
            findings += shared_iban_findings(p)
        _step(3, "Searching for duplicate customers and suppliers")
        dup_findings, clusters = find_duplicates(p)
        _step(4, "Scoring and ranking records")
        f = enrich_findings(findings + dup_findings)
        records = score_records(p, f)
        if mask:
            key = load_or_create_key(Path(key_path or Path.home() / ".fawtara_readiness" / "pseudonym.key"))
            f, records, clusters = _mask_outputs(f, records, clusters, key)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        suffix = "_MASKED" if mask else "_CONFIDENTIAL"
        out_file = out_dir / f"Daqeeq_{master_type.replace(' ', '')}_{input_path.stem}_{stamp}{suffix}.xlsx"
        meta = {
            "Run ID": audit.run_id, "Engine version": __version__, "Master type": master_type,
            "Input file": input_path.name, "Input SHA-256": file_sha256(input_path),
            "As-of date": str(pd.Timestamp(as_of or datetime.now()).date()),
            "Output": "Masked (shareable)" if mask else "Confidential (internal use only)",
            "Processing": "Local only; network access blocked during the run",
            "Run time (seconds)": round(time.time() - t0, 1),
            "Rule set": PINT_VERSION,
        }
        meta["master_type"] = master_type
        _step(5, "Writing the Excel report")
        write_report(out_file, p, f, records, clusters, mapping, unmapped, meta)
        elapsed = round(time.time() - t0, 1)
        audit.write("run_completed", records=len(p), findings=len(f), output_file=out_file.name,
                    output_sha256=file_sha256(out_file), seconds=elapsed)
    # prepared_df holds the unmasked working data in memory only (used by the app's Auto-Fix tab)
    return {"output": out_file, "records": len(p), "findings": len(f), "seconds": elapsed, "master_type": master_type,
            "findings_df": f, "records_df": records, "clusters_df": clusters, "prepared_df": p,
            "masked": mask, "input": input_path}
