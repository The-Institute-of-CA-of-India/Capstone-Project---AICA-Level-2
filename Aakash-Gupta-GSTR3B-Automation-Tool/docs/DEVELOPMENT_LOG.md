# Development Log – How the Tool Was Built with AI

The tool was developed in a long conversation with an AI coding agent (Claude): 113 turns, mostly code and tool output. This is a structured summary, not a word-for-word transcript. Client-identifying details have been removed.

## Standing instructions given to the AI

- Real-data testing is done by the CA; the AI does only light checks (build, self-test, synthetic data).
- No .exe file or installer kit. Deliver one runnable `.py` file.
- Output in Excel only (no HTML/PDF): one consolidated working plus its mail copy, with no centre-wise files.
- No Checkpoints, Exceptions or Notes sheets in the Excel output. The mail copy has no empty lines.
- Due date = 20th of the following month.
- Masters and mapping must never guess silently. A check that was not performed shows "Not Available for Verification", never "Matched".

## Change requests, in order

| # | Request | Result |
|---|---|---|
| 1 | Master development prompt: full GSTR-3B system (masters, import, mapping, Sales/ITC reconciliation, Rule 42/43, Table 5, HSN, checkpoints, outputs) | Built in modules, bundled into one file |
| 2 | Excel-style column filters on Review Sales / ITC / Table 5 | Done |
| 3 | E-invoice upload with auto mapping | Done (Excel, CSV, JSON, PDF) |
| 4 | RCM auto order: previous month, then history, then TB RCM ledgers, then rent | Done |
| 5 | Remove "Review with AI"; dashboard opening too slow | AI review removed; dashboard speed fixed |
| 6 | Only consolidated 3B and its mail copy; no HTML/PDF; remove CA Checking and Results tabs | Done |
| 7 | TB in Excel as well as PDF; many e-invoice PDFs, merged multi-invoice PDFs | Done |
| 8 | Bulk HSN entry for many selected Sales rows | Done |
| 9 | Process stuck at 88% with no error; wanted an error tab | Errors tab and stall watchdog added; real cause fixed in mail-copy writing |
| 10 | "Open output folder" button after final process | Added |
| 11 | Checkpoints/Exceptions/Notes still in a state-template working | Removed from every output, including template-based ones |
| 12 | Button to fetch cash and credit ledger balances from the GST portal | Built over several rounds (see below) |
| 13 | IRN column in Sales from e-invoices | Added |
| 14 | GSTR-1: B2B comes from e-invoices; user fills only B2C, B2CL, Exempt | B2B with an IRN is left out of GSTR-1; tie-out row shows it |

## GST portal ledger fetch – iterations

This took several rounds because the portal page layout was known only from screenshots.

1. The captcha click was blocked by the portal's loading overlay. Fixed by waiting for the overlay to clear.
2. The fetch button now opens the browser, fills the saved ID/password and **waits for the user to type the captcha**.
3. "Access Denied" was caused by opening the ledger by a typed address. Now the tool clicks *Services → Ledgers* the way a person would.
4. **Cash ledger:** click the balance amount at the top. The popup shows Integrated / Central / State Tax, and the Total of each head is filled as IGST / CGST / SGST. Confirmed working.
5. **Credit ledger:** click "Electronic Credit Ledger", enter the return-period dates, press Go and take the closing Balance row. Confirmed working.
6. After reading, the tool logs out of the portal and brings its own window to the front.

## Lessons from the process

- Screenshots of the real screen were the fastest way to fix browser-automation steps.
- The "process stuck at 88%" issue showed the value of an Errors tab and a watchdog: visible errors make AI-assisted debugging much faster.
- Clear standing rules (output format, no silent guessing) stopped the AI from drifting between rounds.
