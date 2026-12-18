# KYC Document Manager

Offline Windows desktop app for a CA firm to scan, identify, file and retrieve client KYC documents
on a shared office drive. Built from the "KYC Document Manager – App build prompt".

- **Install and first start:** see `INSTALL.md`
- **How staff use it:** see `USER_GUIDE.md`

## Project layout

```
run_kyc_manager.py          entry point
kyc_manager/
  app.py                    start-up, single instance, kycmanager:// link handling
  core/
    config.py               per-PC settings (storage folder, Tesseract path)
    db.py                   shared SQLite database + lock file for multi-PC writes
    naming.py               folder and file naming rules
    security.py             bcrypt passwords, password rules, AES field encryption, masking
    ocr.py                  Tesseract + PyMuPDF + OpenCV clean-up (offline)
    detect.py               document type detection, field extraction, Verhoeff check
  services/
    users.py                sign-up, email verification, login, lockout, reset
    mailer.py               SMTP (verification/reset emails only)
    clients.py              clients, documents, pages, archive, flags, search, alerts,
                            recycle bin, rename tool, folder check
    export.py               Excel / PDF / CSV / JSON export, KYC summary, audit export
    importer.py             bulk import from Excel
    backup.py               daily backup and restore
  ui/                       PySide6 screens
tests/
  test_app.py               automated tests of the specification's test cases
  make_samples.py           creates fake sample documents for testing
  ui_smoke.py               opens every screen off-screen and saves screenshots
```

## Tests

```
python -m pytest -q tests/test_app.py
```

Covers: sign-up with verification by link and by code, weak passwords, lockout, password reset,
new client from a PAN scan, duplicate PAN blocked, same name with a different PAN, manual entry with
pending flags clearing on upload, validation, pages and replace/archive, wrong-type warning, file-name
case, Other Business Document, code-suffix setting with rename and undo, cross-client checks, spouse
from Aadhaar, search, export formats with Aadhaar masking, expiry alerts, bulk import, staff
permissions, recycle bin, folder check, backup, and concurrent code allocation.

## Notes and limits

- OCR accuracy depends on scan quality; staff always confirm extracted details before saving.
  Shop Act and Sansthan Aadhaar formats vary by state, so their numbers may need typing.
- SQLite on a network share is protected by a lock file and short transactions. It suits a small
  office (a few to ~20 staff PCs). For a much larger team, move the database to a server database.
- Keep `_KYC_SYSTEM\kyc.key` safe and backed up: it decrypts Aadhaar, mobile, email, DOB and address.
