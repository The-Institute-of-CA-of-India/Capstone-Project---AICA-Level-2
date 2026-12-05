# Excel/PDF → Tally XML Converter

A self-contained web app that converts:

1. **Excel sheets → Tally-importable XML** for:
   - Sales Register (sales vouchers)
   - Purchase Register (purchase vouchers)
   - Stock Items (stock item masters, with optional opening balances)
2. **PDF invoices → Tally-importable XML** (sales or purchase vouchers), using
   heuristic text extraction with an on-screen review/edit step before XML
   generation.

All XML follows Tally's standard `ENVELOPE / HEADER / BODY / IMPORTDATA`
format and can be imported via:

> **Gateway of Tally → Import Data → Vouchers / Masters**, or by selecting the
> `.xml` file directly from that menu.

(Works with Tally ERP 9 and Tally Prime, which both consume this XML dialect.)

## 1. Install

```bash
cd tally_converter
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Requires Python 3.9+. Dependencies: Flask, pandas, openpyxl (Excel), pypdf (PDF).

## 2. Run

```bash
python app.py
```

Then open **http://localhost:5000** in a browser.

## 3. How to use

### Sales / Purchase Register (from Excel)
1. Go to the "Sales Register" or "Purchase Register" tab.
2. Upload your `.xlsx`/`.xls`/`.csv` file. Sample templates are in
   `sample_templates/` — use them as a reference for column names, or just
   upload your own file (headers can be named however you like).
3. The app auto-detects which of your columns map to Date, Voucher No, Party
   Name, Item Name, Qty, Rate, Amount, CGST/SGST/IGST, GSTIN, etc. Review and
   correct the mapping dropdowns if needed.
4. Click **Generate Tally XML**. You get **two files**:
   - `…_1_masters.xml` — every ledger (parties, Sales/Purchase accounts,
     CGST/SGST/IGST), unit and stock item the vouchers use. Created
     automatically from your sheet.
   - `…_2_vouchers.xml` — the invoices.
5. In Tally, import **in this order**:
   1. `Gateway of Tally → Import Data → Masters` → the `_1_masters.xml` file
   2. `Gateway of Tally → Import Data → Vouchers` → the `_2_vouchers.xml` file

Rows that share the same **Voucher Number** are automatically grouped into a
single multi-line invoice voucher (so you can put every line item of one bill
on its own Excel row).

### Stock Items (from Excel)
1. Go to the "Stock Items" tab, upload a sheet with Item Name (required),
   and optionally HSN Code, Unit, Opening Qty, Opening Rate.
2. Map columns (Opening Qty / Opening Rate / Opening Value are auto-detected),
   generate XML, import via `Gateway of Tally → Import Data → Masters`.
   The file also creates the units (Nos, Kgs, …) the items use, so it can be
   imported into an empty company.

### PDF → Tally XML
1. Go to the "PDF → Tally XML" tab, choose Sales or Purchase, upload the
   invoice PDF (must be a text-based PDF, not a scanned image).
2. The app extracts invoice number, date, party name, GSTIN, line items
   (description/qty/rate/amount) and CGST/SGST/IGST/total where it can find
   them, and shows an editable table.
3. **Always review the extracted fields** — PDF layouts vary, so check
   amounts, dates, and GSTIN before generating XML.
4. Click **Generate Tally XML** and import the two files in the order shown
   (masters first, then vouchers), as described for the Excel registers.

> Scanned/image-only PDFs are not supported out of the box (no OCR engine is
> bundled). If you need that, the fields can still be entered manually in the
> review table before generating XML — upload any PDF to open the editor and
> type the values in directly.

## 4. Before importing into Tally

- **Masters first, vouchers second.** The masters file creates the parties,
  ledgers, units and stock items the vouchers refer to, so nothing has to be
  set up by hand. Existing items are left as they are (Tally reports them as
  ignored, not as errors).
- Import into a **backup/test company** first and check a few vouchers before
  bulk-importing into your live data.
- Voucher dates must fall inside the company's financial year, and voucher
  numbers already present in Tally will be rejected as duplicates.
- A stock item first created from a voucher has no opening balance. If you
  also have a stock sheet with opening balances, import that sheet before the
  vouchers, or it will not set the opening balance.

## 5. Project structure

```
tally_converter/
├── app.py                     # Flask web server & routes
├── core/
│   ├── xml_builder.py         # low-level XML + date/amount helpers
│   ├── excel_converter.py     # Excel row -> voucher/stock XML logic + column auto-mapping
│   └── pdf_converter.py       # PDF text/line extraction -> voucher rows -> XML
├── templates/index.html       # single-page UI (upload, map, preview, download)
├── sample_templates/          # example Excel files to copy column headers from
├── uploads/                   # uploaded files land here (runtime)
├── output/                    # generated XML files land here (runtime)
└── requirements.txt
```

## 6. Notes & limitations

- This is a lightweight, template-free converter: it builds "Invoice Voucher
  View" sales/purchase vouchers with inventory + tax ledger allocations. It
  does not model every GST edge case (e.g. multi-rate splits across several
  tax percentages per row, TCS, e-way bill fields) — extend
  `core/excel_converter.py` if you need those.
- PDF extraction uses regex heuristics, not a layout-aware parser, so complex
  multi-column invoice templates may need manual correction in the review
  step.
- The app runs single-process/in-memory per browser session (via a cookie),
  fine for personal/small-office use. For multi-user deployment, swap the
  in-memory `SESSIONS` dict for a proper database/cache.
