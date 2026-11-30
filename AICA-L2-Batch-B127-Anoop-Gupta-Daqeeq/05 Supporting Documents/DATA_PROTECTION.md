# Data protection design (PDPL-Aligned)

**PDPL-Aligned** means the tool is built to support the controls of Oman's Personal Data Protection Law. It is a design statement, not a certification: compliance depends on how the organisation uses the outputs.

Customer and vendor masters contain personal data wherever a party is an individual, a sole proprietor or a named contact person (names, phone numbers, emails). In Oman this falls under the Personal Data Protection Law, Royal Decree 6/2022, and its Executive Regulations, Ministerial Decision 34/2024. The law became fully enforceable on 5 February 2026, with the Ministry of Transport, Communications and Information Technology supervising compliance. Requirements include controls on cross-border transfers and timely breach notification.

The tool is designed so that master data never leaves the company's machine.

| Control | How it works | Where |
| --- | --- | --- |
| Offline processing | All outbound network connections are blocked for the whole run. Any attempt raises an error. | `security.offline_guard` |
| No cloud, no AI service | The engine is pure Python. No data is sent to an API, an LLM or a SaaS tool. | whole package |
| Data minimisation | Only the mapped fields are loaded (up to 27, including IBAN and identifiers for vendors). Every other column (credit limits, payment terms, notes) is dropped on load and listed in the report. | `loader.load_master` |
| Pseudonymisation | `--mask` replaces names, emails and phones with keyed HMAC-SHA256 tokens. The same party always gets the same token, so duplicates stay visible, but the token cannot be reversed without the key. | `security.Pseudonymiser` |
| Identifier masking | VATIN, CR, Civil ID, passport and other identifiers, and IBANs show only the last 4 characters in masked output (OM******2379). The cross-check masks both sides. | `security.mask_identifier` |
| Key management | The pseudonymisation key is created once per installation in the user's home folder (`~/.fawtara_readiness/pseudonym.key`) with owner-only permissions. Never share it with the masked file. | `security.load_or_create_key` |
| Audit trail | Each run logs run ID, user, machine, time, input file SHA-256, options, record count and output SHA-256. No record-level data is logged. | `output/audit_log.jsonl` |
| Output labelling | File names end in `_CONFIDENTIAL` (internal) or `_MASKED` (shareable). | `engine.run` |
| Counts-only outputs | Steering committee PDF and Progress snapshots hold counts and error codes only, no names or identifiers. | `steering.py`, `history.py` |
| Local XML validation | E-invoice files are validated on the PC with the OTA's own validation files; nothing is uploaded. | `einvoice.py` |
| New Party Check reference | After each analysis a minimal copy (code, entity, normalised name, VAT, CR, phone, IBAN) is kept for duplicate searches, encrypted with the user's Windows login (DPAPI). Settings > Clear reference data deletes it. | `refindex.py` |
| Action Tracker | Stores entity, party code, error code, owner, status and dates only. | `tracker.py` |
| Sealed patches (3.2) | A patch (.dqp) is installed only if its RSA signature matches the public key built into the exe and every file matches its SHA-256 in the signed manifest; the installed copy is re-checked at every start. Patches contain program code only, never data, and nothing is downloaded: the user installs a file they received. The signing key is kept outside the project on the build PC. | `app/patching.py`, `tools/patch_tool.py` |
| Run history clean-up (3.2) | Progress lets the user delete selected runs or clear the history, so test runs and old snapshots are not kept longer than needed. | `history.delete_snapshots` |
| Wrong-file guard | The app refuses its own reports and unrecognised files, so confidential outputs are not re-processed by mistake. | `loader.guard_file` |

## Operating rules for users

1. Run the tool on a company-managed laptop or server with disk encryption (BitLocker or FileVault).
2. Keep `_CONFIDENTIAL` reports inside the finance share. Share only `_MASKED` reports with consultants, auditors or the AICA assessors.
3. Use only synthetic or masked data for demos, videos, GitHub uploads and any AI prompt.
4. Delete working exports once the clean-up cycle is closed, in line with the company's retention policy; clear old runs in Progress the same way.
5. Install patches only from the person who builds Daqeeq for the company, and keep the patch signing key (`%USERPROFILE%\.daqeeq-signing`) backed up and private.
6. Confirm lawful basis and retention with the Data Protection Officer before first use.

This note describes technical controls. It is not legal advice.
