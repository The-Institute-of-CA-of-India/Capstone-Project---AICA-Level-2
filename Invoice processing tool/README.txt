=====================================================================
INVOICE PROCESSING TOOL - DOHA
Feature Guide and README
=====================================================================

Note: this guide describes the features defined in the project
specification for the single-file PyQt6 application (invoice_tool.py).
Check the code itself for the final behaviour of any item marked
"optional" or "to confirm".


---------------------------------------------------------------------
1. OVERVIEW
---------------------------------------------------------------------
The Invoice Processing Tool - Doha is a desktop application that
reads supplier invoices in PDF, JPG, JPEG and PNG formats, extracts
the key invoice data, lets you review and correct it in an on-screen
table, and exports the results to Excel, CSV and PDF.

It is designed for Qatari invoices: amounts are shown in Qatari
Riyal (QAR), and both English and Arabic invoices are supported.

- Delivered as ONE Python file (invoice_tool.py).
- Runs with F5 in IDLE. No command line steps are needed.
- No database, no login, no internet account. All data stays in
  memory on your computer while the app is open.
- No sample or demo invoices are included. The app starts empty.


---------------------------------------------------------------------
2. HOW TO RUN
---------------------------------------------------------------------
1. Open invoice_tool.py in IDLE.
2. Press F5 (Run > Run Module).
3. On first launch the app checks for required libraries. Any
   missing library is installed automatically, with a progress
   dialog. You do not need to install anything by hand.
4. If an automatic install fails, the app shows a clear message.
   You can then install the libraries manually with the single
   pip command listed in the README notes of the code.


---------------------------------------------------------------------
3. AUTOMATIC SETUP (DEPENDENCY CHECK)
---------------------------------------------------------------------
- Checks every required library before the main window opens.
- Installs missing libraries with pip, using the same Python that
  runs the app.
- Uses only pip-installable packages. No Tesseract, Poppler, Java
  or other system-level installs are needed.
- Never shows a "No module named ..." error on launch.


---------------------------------------------------------------------
4. UPLOADING INVOICES
---------------------------------------------------------------------
Three ways to add invoices:

a) BROWSE
   Opens a file dialog. You can select one or many files at once.
   Accepted types: PDF, JPG, JPEG, PNG.

b) DRAG AND DROP
   Drag files from File Explorer onto the upload area.
   The same file types are accepted.

c) CAMERA CAPTURE
   Opens a live camera preview. Click the capture button to take a
   photo of an invoice, then process it like any other image.
   The rear camera is preferred when one is available. On a desktop
   computer, the camera that is attached to the computer is used.

Each uploaded file is shown in the upload list with its status.


---------------------------------------------------------------------
5. PAGE HANDLING AND INVOICE GROUPING
---------------------------------------------------------------------
- Every page of a PDF is treated as a separate candidate invoice.
- Pages are combined into ONE invoice only when there is clear
  evidence in the document, such as:
    * a "Page 1 of 2" style marker, or
    * the same invoice number repeated on the next page.
- The app never combines pages on a guess. Pages that cannot be
  matched with certainty are kept separate and flagged for review.


---------------------------------------------------------------------
6. DUPLICATE PREVENTION
---------------------------------------------------------------------
The app blocks two kinds of duplicate:
- The same file, detected by a SHA-256 fingerprint of the file.
- The same invoice, detected when the supplier name and the invoice
  number both match an invoice already in the list.
When a duplicate is found, you see a warning and you decide what to
do. Nothing is dropped silently.


---------------------------------------------------------------------
7. DATA EXTRACTION
---------------------------------------------------------------------
The app extracts the following fields, only where they are printed
on the invoice:

- Supplier name (kept exactly as printed)
- Buyer name (kept exactly as printed)
- Supplier CR number
- Supplier TIN
- Invoice number
- Invoice date
- Line items: description, quantity, unit price and amount
- Subtotal
- Discount
- Other charges, such as delivery or service fees
- Tax amount, ONLY if it is printed on the invoice
- Round-off
- Total
- Currency
- Expense head (chosen by you, see section 9)

Extraction rules:
- Nothing is guessed. If a field is not printed, it is left empty
  and the invoice is flagged.
- No tax is calculated or assumed.
- Arabic-Indic digits (for example, the numerals shown in Arabic
  script) are converted to standard digits for numbers only.
- Names are kept in the language they are printed in. They are not
  translated.
- Dates are read as DD/MM/YYYY.
- If only a Hijri date is printed, the invoice is flagged for you.
  The date is NOT converted to the Gregorian calendar.
- Scanned images are read with an offline OCR engine (RapidOCR).
  Accuracy depends on the scan quality.


---------------------------------------------------------------------
8. CURRENCY RULES
---------------------------------------------------------------------
- QAR, QR and the Arabic form of the currency are all treated as
  Qatari Riyal.
- Amounts are always displayed as: QAR 12,345.67
- Invoices in any other currency keep their ORIGINAL amounts.
  Those amounts are NOT converted.
- Non-QAR invoices are excluded from all QAR totals and charts until
  you enter an exchange rate for them.


---------------------------------------------------------------------
9. EDITING, EXPENSE HEADS AND SELECTION
---------------------------------------------------------------------
- Every extracted field can be edited directly in the table.
- Expense head is chosen from an editable dropdown. It is blank by
  default and is never filled in automatically.
- Single or multiple rows can be selected.
- Selected invoices can be edited or deleted.
- Delete asks for confirmation before anything is removed.


---------------------------------------------------------------------
10. VALIDATION AND FLAGS
---------------------------------------------------------------------
The app checks each invoice and shows problems in red:

- Line items, discount, other charges, printed tax and round-off
  must add up to the total (tolerance of 0.01). A mismatch is flagged.
- A missing invoice number is flagged.
- A missing invoice date is flagged.
- A missing total is flagged.
- A Hijri-only date is flagged.
- A non-QAR invoice is flagged as excluded from QAR totals.
- A corrupt, blank or unreadable file gets the status "Needs Review".
  It never crashes the application.

Flagged invoices remain in the list, so you can correct them.


---------------------------------------------------------------------
11. INVOICE MANAGER
---------------------------------------------------------------------
- Shows every processed invoice in an editable table.
- Arabic text is displayed right-to-left.
- Shows a summary panel for the selected invoice.
- Shows a batch summary for the whole list.
- Supports single and multiple selection, edit and delete.


---------------------------------------------------------------------
12. DASHBOARD
---------------------------------------------------------------------
KPI tiles:
- Total invoices processed
- Total spend in QAR
- Number of flagged invoices

Interactive charts (pyqtgraph, with hover and zoom):
- Expense-wise spend
- Monthly spend trend
- Top 10 suppliers by spend

Charts use QAR totals only. Invoices in other currencies are not
included until an exchange rate is entered.


---------------------------------------------------------------------
13. EXPORT
---------------------------------------------------------------------
Excel (.xlsx)
- Built with openpyxl.
- Amounts are formatted as #,##0.00.
- Arabic text is preserved.
- Includes a batch summary sheet.

CSV
- Saved as UTF-8 with a BOM, so Arabic text opens correctly in Excel.

PDF
- Built with reportlab.
- Arabic text is reshaped and displayed right-to-left.
- Uses a TrueType font that is available on your computer.
- If no suitable font is found, a clear message is shown.

Export options:
- Export all invoices, or only the selected ones.
- Export individual invoice summaries, or the batch summary.


---------------------------------------------------------------------
14. CAMERA CAPTURE
---------------------------------------------------------------------
- Live preview from the camera.
- Capture button takes a photo.
- The photo is processed exactly like an uploaded image.
- Rear camera is preferred when available.


---------------------------------------------------------------------
15. NAVIGATION AND LOOK
---------------------------------------------------------------------
- Left-hand navigation panel in blue and white.
- Sections: Dashboard, Upload, Invoice Manager, Camera Capture,
  Reports, Settings.
- Coloured accents in the main area for a clear, modern look.
- Long tasks (installing libraries, reading invoices) run in the
  background, so the window stays responsive.


---------------------------------------------------------------------
16. SAFETY AND PRIVACY
---------------------------------------------------------------------
- The application makes no network calls, unless the optional AI
  extraction service is enabled (see section 17).
- No data is written to a database. Data lives in memory only and is
  cleared when the app closes, unless you export it.
- File names are cleaned before any file is saved.
- Each file is processed on its own, so one bad file does not stop
  the rest of the batch.


---------------------------------------------------------------------
17. OPTIONAL AI EXTRACTION (TO CONFIRM)
---------------------------------------------------------------------
The project plan includes an optional AI-assisted extraction using
DeepSeek or Gemini, intended to improve accuracy on difficult
invoices. Confirm in the code whether this option is included, and
how it is enabled and secured. If it is used, invoice content leaves
your computer, so check your company's data policy first.


---------------------------------------------------------------------
18. REQUIREMENTS
---------------------------------------------------------------------
- Windows with Python 3 and IDLE.
- Internet access is needed only the first time, for the automatic
  library installation.

Libraries used (installed automatically):
PyQt6, pymupdf, Pillow, openpyxl, reportlab, arabic-reshaper,
python-bidi, pyqtgraph, rapidocr-onnxruntime


---------------------------------------------------------------------
19. KNOWN LIMITS
---------------------------------------------------------------------
- OCR accuracy depends on scan quality, skew and handwriting.
  Always review flagged invoices.
- A desktop computer uses the cameras attached to it. A rear phone
  camera is not available in the desktop app.
- The PDF export needs an Arabic-capable font installed on the
  computer (for example Arial or Tahoma on Windows).
- Data is not saved between sessions. Export before closing the app.
- Invoices in other currencies are excluded from QAR totals until an
  exchange rate is entered.


---------------------------------------------------------------------
20. QUICK CHECKLIST
---------------------------------------------------------------------
[ ] Press F5 in IDLE and let the automatic setup finish
[ ] Add invoices by Browse, drag and drop, or camera
[ ] Review red flags and correct the fields in the table
[ ] Assign expense heads
[ ] Check the Dashboard
[ ] Export to Excel, CSV or PDF before closing the app

=====================================================================
End of guide
=====================================================================
