import os
import uuid
from flask import Flask, request, render_template, send_file, jsonify, session

import pandas as pd

from core.excel_converter import (
    VOUCHER_FIELDS, FIELD_SYNONYMS, auto_map_columns,
    build_voucher_xml, build_stock_items_xml, build_masters_xml, collect_masters,
)
from core.pdf_converter import pdf_to_voucher_rows
from core.xml_builder import clean_amount

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app = Flask(__name__)
app.secret_key = "tally-converter-secret-key-change-me"

# In-memory store of uploaded sheets keyed by a session id (simple, single-user friendly)
SESSIONS = {}


def get_sid():
    sid = session.get("sid")
    if not sid or sid not in SESSIONS:
        sid = str(uuid.uuid4())
        session["sid"] = sid
        SESSIONS[sid] = {}
    return sid


def _save_output(sid, key, fname, xml):
    """Write an XML file to OUTPUT_DIR and remember it for the download route."""
    out_path = os.path.join(OUTPUT_DIR, fname)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(xml)
    SESSIONS[sid].setdefault("files", {})[key] = out_path
    return out_path


def _voucher_outputs(sid, key, base, rows, voucher_type, company_name):
    """Build the masters file (import FIRST) and the voucher file (import SECOND)."""
    masters_xml = build_masters_xml(collect_masters(rows, voucher_type), company_name)
    voucher_xml = build_voucher_xml(rows, voucher_type, company_name)

    masters_name = f"{base}_1_masters.xml"
    voucher_name = f"{base}_2_vouchers.xml"
    _save_output(sid, f"{key}_masters", masters_name, masters_xml)
    _save_output(sid, key, voucher_name, voucher_xml)

    return {
        "download_url": f"/download/{key}", "filename": voucher_name,
        "masters_download_url": f"/download/{key}_masters", "masters_filename": masters_name,
        "preview_xml": voucher_xml[:3000],
    }


@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------------------
# EXCEL -> Sales / Purchase Register + Stock Items
# ---------------------------------------------------------------------------

@app.route("/excel/upload", methods=["POST"])
def excel_upload():
    sid = get_sid()
    file = request.files.get("file")
    sheet_purpose = request.form.get("purpose", "sales")  # sales | purchase | stock
    company_name = request.form.get("company_name", "")

    if not file or file.filename == "":
        return jsonify({"error": "No file uploaded"}), 400

    path = os.path.join(UPLOAD_DIR, f"{sid}_{sheet_purpose}_{file.filename}")
    file.save(path)

    try:
        # dtype=str keeps voucher numbers and HSN codes exactly as typed
        df = pd.read_excel(path, dtype=str)
    except Exception as e:
        try:
            df = pd.read_csv(path, dtype=str)
        except Exception:
            return jsonify({"error": f"Could not read file: {e}"}), 400

    df = df.fillna("")
    headers = list(df.columns)
    mapping = auto_map_columns(headers)

    SESSIONS[sid][sheet_purpose] = {
        "path": path,
        "headers": headers,
        "rows": df.to_dict(orient="records"),
        "mapping": mapping,
        "company_name": company_name,
    }

    return jsonify({
        "headers": headers,
        "mapping": mapping,
        "fields": VOUCHER_FIELDS,
        "preview": df.head(8).to_dict(orient="records"),
        "row_count": len(df),
    })


@app.route("/excel/generate", methods=["POST"])
def excel_generate():
    sid = get_sid()
    data = request.get_json(force=True)
    purpose = data.get("purpose")  # sales | purchase | stock
    mapping = data.get("mapping", {})
    company_name = data.get("company_name", "")

    store = SESSIONS.get(sid, {}).get(purpose)
    if not store:
        return jsonify({"error": "No uploaded data found for this purpose. Upload the sheet first."}), 400

    rows = store["rows"]
    canonical_rows = []
    for r in rows:
        crow = {}
        for field, header in mapping.items():
            if header and header in r:
                crow[field] = r[header]
        canonical_rows.append(crow)

    if purpose in ("sales", "purchase"):
        voucher_type = "Sales" if purpose == "sales" else "Purchase"
        base = f"{purpose}_register_{sid[:8]}"
        result = _voucher_outputs(sid, purpose, base, canonical_rows, voucher_type, company_name)
    elif purpose == "stock":
        # Stock items need their units, which are included in the same file
        xml = build_stock_items_xml(canonical_rows, company_name)
        fname = f"stock_items_{sid[:8]}.xml"
        _save_output(sid, purpose, fname, xml)
        result = {"download_url": f"/download/{purpose}", "filename": fname,
                  "masters_download_url": None, "masters_filename": None,
                  "preview_xml": xml[:3000]}
    else:
        return jsonify({"error": "Unknown purpose"}), 400

    return jsonify(result)


@app.route("/download/<key>")
def download(key):
    sid = get_sid()
    path = SESSIONS.get(sid, {}).get("files", {}).get(key)
    if not path or not os.path.exists(path):
        return "File not found. Please generate it again.", 404
    return send_file(path, as_attachment=True, download_name=os.path.basename(path),
                     mimetype="application/xml")


# ---------------------------------------------------------------------------
# PDF -> Tally XML
# ---------------------------------------------------------------------------

@app.route("/pdf/upload", methods=["POST"])
def pdf_upload():
    sid = get_sid()
    file = request.files.get("file")
    voucher_type = request.form.get("voucher_type", "Sales")
    company_name = request.form.get("company_name", "")

    if not file or file.filename == "":
        return jsonify({"error": "No file uploaded"}), 400

    path = os.path.join(UPLOAD_DIR, f"{sid}_pdf_{file.filename}")
    file.save(path)

    try:
        rows, header, text = pdf_to_voucher_rows(path, voucher_type)
    except Exception as e:
        return jsonify({"error": f"Could not parse PDF: {e}"}), 400

    SESSIONS[sid]["pdf"] = {
        "path": path, "rows": rows, "header": header,
        "voucher_type": voucher_type, "company_name": company_name,
    }

    return jsonify({
        "header": header,
        "rows": rows,
        "text_snippet": text[:1500],
    })


@app.route("/pdf/generate", methods=["POST"])
def pdf_generate():
    sid = get_sid()
    data = request.get_json(force=True)
    rows = data.get("rows")
    voucher_type = data.get("voucher_type", "Sales")
    company_name = data.get("company_name", "")

    store = SESSIONS.get(sid, {}).get("pdf")
    if not store:
        return jsonify({"error": "Upload a PDF first."}), 400

    if rows is None:
        rows = store["rows"]

    for r in rows:
        for k in ("quantity", "rate", "amount", "cgst_amount", "sgst_amount", "igst_amount"):
            if k in r:
                r[k] = clean_amount(r[k])

    base = f"pdf_{voucher_type.lower()}_{sid[:8]}"
    result = _voucher_outputs(sid, "pdf", base, rows, voucher_type, company_name)
    return jsonify(result)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
