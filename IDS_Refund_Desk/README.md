# IDS Refund Desk

A desktop tool for a GST refund of unutilised input tax credit on account of an inverted duty
structure: reconciliation, Statement 1A, refund computation, upload JSON and CA certificate.

AICA Level 2 capstone project. All data in this folder is made-up demonstration data.

## The problem

Statement 1A is a long sheet of inward and outward documents. Preparing it by hand means matching
the books with GSTR-2B, finding ineligible credit, and fixing rounding and format errors before the
portal accepts the file.

## What the tool does

| Step | Feature |
|---|---|
| Load data | Excel files, the GSTR-2B Excel file downloaded from the portal, or vouchers from TallyPrime |
| Reconcile | Books against GSTR-2B, document by document, one colour for each kind of difference |
| Check | Leaves out ineligible or incomplete lines and states the reason |
| Compute | Rule 89(5) formula, and the portal figure limited by the credit ledger balance |
| Statement 1A | Rounds to two decimals, validates, and writes the upload JSON |
| Certificate | Drafts the CA certificate in Word |

![Dashboard](screenshots/dashboard.png)

## How to run

Needs Windows and Python 3.10 or later.

    pip install -r requirements.txt
    python ids_refund_checker.py

To make a standalone exe, run `build_exe.bat`. The exe is created in the `dist` folder.

## Try it with the sample data

Open the three files in `sample_data` from the Dashboard, then click **Run checks**
(period 112026, sample GSTIN 33AAAFD1234F1Z8).

| Result | Value |
|---|---|
| Refund as per formula | Rs. 47,11,131.20 |
| Rows ready, inward / outward | 834 / 533 |
| Lines excluded | 39 |
| Documents in the JSON | 1,367 |

## Privacy

The tool works on your computer. Its only network connection is to TallyPrime on the same computer
(port 9000).

## Limitations

- Applies the Rule 89(5) formula in force from 1 November 2026. It does not compute the earlier
  formula for older periods.
- Only sales at 5% are treated as inverted rated supplies.
- From Tally, 17(5) blocking is assumed to be nil, and imports and ISD credit are not detected.
- The JSON layout follows the Statement 1A offline utility version 3.0. It has not been uploaded to
  the GST portal. Check the current utility version before use.
- It is an aid to preparation. The figures need professional verification before filing.

## Built with

Python, customtkinter, openpyxl, pyxlsb and PyInstaller. Developed with the help of an AI assistant
(Claude).
