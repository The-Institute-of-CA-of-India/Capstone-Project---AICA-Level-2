NCE Financials 2.1  -  Tally to ICAI Guidance Note financial statements (Non-Corporate Entities)
Software prepared by CA Rushabh Shah

RUN
  Double-click NCEFinancials.exe. Nothing else needs to be installed (64-bit Windows 10/11).
  The EXE is not code-signed, so Windows SmartScreen may say "Windows protected your PC":
  click More info > Run anyway.

MAKE A BALANCE SHEET
  1. TallyPrime: F1 > Settings > Connectivity: acts as "Both", port 9000. Keep the company open.
  2. In the app: Connect > choose Company and Year > Refresh from Tally.
     Keep "Previous year from Tally" ticked to get two-year figures (the company must hold last year's data).
  3. Stock & Settings: choose the constitution and fill the signature block.
     Fixed Assets: enter depreciation for each asset.
  4. Ledgers / Mapping: map anything unmapped. Clear every ERROR on the Checks tab.
  5. Export Excel (with formulas) or Export PDF.
  Without Tally: File > Import old workbook.

WHAT IS NEW
  * Dashboard tab: key figures, red flags, charts, ratios, statutory and internal audit observations.
    "Export Auditor MIS report (PDF)" saves the same as a report.
  * Export Genius Import: Balance Sheet / P&L workbook in the Genius import layout. It is saved only
    if it ties to the statements.
  * Capital account: opening, additions, profit/loss, withdrawals, closing - totals only.
    Additions/withdrawals are the year's credits/debits from Tally vouchers when you press
    "Refresh from Tally". Where vouchers are not available (auto refresh only keeps the last ones,
    previous year, imported workbook) the net movement is shown.
  * Trial Balance sheet for both years.
  * Clubbing: Ledgers tab > Club selected ledgers / Club a whole Tally group / Un-club.
    The clubbed ledgers are listed on the "Clubbed Ledgers" sheet.

AGEING AND CONFIRMATIONS
  * Statements tab > Show > Ageing: age of debtors and creditors from Tally vouchers (press "Refresh from Tally").
  * Statements tab > "Balance confirmation letters (PDF)": one letter per party.

NEW IN 2.1
  * Sales and purchases appear as totals in the notes; ledger-wise details are in the Annexure.
  * Advances from customers / to suppliers appear as one total each, party-wise in the Annexure.
  * Balances opposite to their normal nature are highlighted yellow and listed on "Reverse Balances".
  * Trading and P&L account sheet removed.
  * Tax Audit (3CD) tab: key points, Form 3CA/3CB draft, clause-wise Form 3CD draft, schedules and an
    audit working programme. Select a clause to write your own text. Export to Excel or PDF.
    Press "Refresh from Tally" first: cash, loan, TDS, addition, quantity and GST schedules are read
    from vouchers, and auto refresh does not re-read them.
    Form 3CD applies up to FY 2025-26. From FY 2026-27 the law prescribes Form No. 26.
    These are drafts picked up by rules and ledger names; verify every clause before signing.

GOOD TO KNOW
  * The app only reads from Tally. It never posts or alters anything.
  * Client files: %APPDATA%\NCEFinancials  (your old client files open as they are).
  * Dashboard observations come from fixed rules on ledger balances. Verify them; they are not an audit opinion.
  * Not prepared: cash flow statement, deferred tax working.

REBUILD FROM SOURCE (only if you change the code)
  Install Python 3.12, then run build.bat inside the source folder.
