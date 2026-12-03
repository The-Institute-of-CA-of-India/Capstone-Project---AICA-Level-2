# Bills and vouchers to enter live (showcase company)

All suppliers below already exist in the showcase books, so they appear in the drop-down. Use today's date unless
a date is given. Amounts are OMR; leave the VAT box blank and let the program calculate 5 %.

## Supplier invoices (New supplier invoice)

| # | Supplier | Invoice no. | Line: account | Description | Net | VAT code | What it shows |
|---|---|---|---|---|---|---|---|
| 1 | Al Jazeera Foods Distribution LLC | AJF-9001 | 5000 Purchases – goods for resale | Grocery and beverages | 310.000 | SR | Registered supplier: VAT 15.500 goes to input VAT recoverable |
| | (same invoice, second line) | | 5000 Purchases – goods for resale | Rice and sugar (zero-rated) | 120.000 | ZR | Zero-rated line on the same bill |
| 2 | Ruwi Cleaning Supplies (cash shop) | RCS-9002 | 6110 Cleaning | Floor cleaner and mops | 22.000 | SR | **No VATIN**: the 1.100 VAT becomes a cost and exception E03 appears |
| 3 | Gulf Packaging Co | GPC-9003 | 5020 Packaging | Carrier bags, 20 cartons | 95.000 | SR | Enter this one logged in as **cashier**: it is below the approval threshold, so it posts straight away |
| 4 | Gulf Packaging Co | GPC-9004 | 5020 Packaging | Festive gift boxes, bulk | 180.000 | SR | Enter as **cashier**: above the OMR 100 threshold, so it waits in Approvals for the manager |

Tip: attach any photo or PDF to bill 1 to show the "View attached copy" button afterwards.

## Petty cash vouchers (Petty cash voucher)

| # | Paid to | Account | What for | Net | VAT code | Payee VATIN | Approved by | What it shows |
|---|---|---|---|---|---|---|---|---|
| 1 | Taxi | 6120 Transport & fuel | Bank and municipality visits | 3.500 | OS | (blank) | Ravi Menon | Out-of-scope expense, no VAT |
| 2 | Hardware store | 6080 Repairs & maintenance | Replacement lock for the store room | 8.000 | SR | OM1100300099 | Ravi Menon | VAT recovered because a VATIN tax invoice was received |

## Pay a supplier

| Supplier | Date | Amount | Paid from | Reference | What it shows |
|---|---|---|---|---|---|
| Al Jazeera Foods Distribution LLC | today | 425.500 | Bank | TRF-9001 | Settles bill 1 (310 + 120 + 15.5 VAT); supplier ledger and ageing update |

## Customer receipt (Tax invoices → Receive payment)

| Customer | Date | Amount | Received by | Reference | What it shows |
|---|---|---|---|---|---|
| Star Catering Services SPC | today | 100.000 | Bank | TRF 88201 | Part payment of the November event invoice; customer ageing updates |

## Bank reconciliation

Import `bank_statement_to_import_live.csv` (Bank reconciliation → Import bank CSV). The lines are the last three
days' cash deposits, card settlements and a transfer. Click a line: matching ledger entries are suggested; pick one.
The "CARD TERMINAL RENTAL" line already in the books has no ledger entry, so post it directly to 6070 Card & bank charges.
