# Funds Utilisation Certificate (UC) generator

Desktop app (Python + Tkinter) that turns the data you feed it into:

* **Annexure A** - Statements A, B, C + workings (Summary, Vouching, Budget vs Actual, Admin Cost Reco, Checks): Excel and PDF
* **Management Representation Letter** - Word and PDF
* **Independent Practitioner's Report (UC)** - Word and PDF, audited / unaudited switch

## Run

```powershell
pip install -r requirements.txt
python run_app.py
```

`File > Load Vilayadu reference case...` and pick this folder to load the Kelikkai Tamilnadu FY 2025-26 case from
`Vilayadu Foundation.xlsx`. Tests: `python -m unittest discover -s tests`.

## Workflow

1. Fill the Entity, Donor, Project, Funds & bank, Management and Firm tabs (`*` = needed for issue).
2. Budget (Annexure 2), Receipts and Vouching: import from Excel (sheet, header row and column mapping are shown, with an
   error report) or type rows in. `File > Export blank Excel import template` gives a ready layout.
3. The Generate menu recalculates everything and runs the reconciliation checks (FAIL / WARN / PASS) before producing outputs.
4. Generate drafts any time. **Issue & lock** needs zero failing checks (incl. UDIN, checklist, maker != checker); it writes
   `outputs/issued_vN/` with a SHA-256 manifest.
5. Every save is diffed and appended to the audit trail (who, when, old, new).

## Where each figure comes from (`fuc_app/calc.py`)

Statement B heads = counted vouching lines per budget code, mapped to a head in the Budget tab (P8). Fee = fixed amount or
rate x base x months/12 (D5). Closing = opening + receipts - fee - spend - refunds; negative = excess spent. 4b comes from
the *Budget phasing* table, never budget / 2.

## Decisions you may want to change

* **Spend basis** (Funds & bank): default *Incurred* (matches the existing workbook, which counts unpaid lines). *Paid only*
  treats unpaid lines as commitments, as section 3 of the requirements says. The app warns while incurred is used and
  lines are unpaid.
* A remark of "Duplicate available" is **not** treated as a duplicate entry (it would break the tie-out); it raises a warning.
  Real duplicates (same party + invoice no. + amount) fail the check until a line is excluded or marked cleared.
* The sample's 4b (6,53,702) is the workbook's budget / 2 placeholder: replace it with the approved phasing.
* The sample leaves PAN, CSR-1, CIN, MoU date, bank details, UDIN, signing dates blank on purpose.

## Not built (needs a server, out of scope for a single-user desktop app)

Web / mobile apps, client / partner roles and logins, multi-firm tenancy, billing, encryption at rest, Tally / bank / GST /
UDIN integrations. Project files are plain JSON; keep them on an encrypted drive. Preparer / reviewer names and the
maker-checker check stand in for roles.
