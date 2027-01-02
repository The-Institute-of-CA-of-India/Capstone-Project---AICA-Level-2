# MSME Compliance Desk

**AICA Level 2 Capstone Project** | CA Manjunath G | Batch 124, Chengalpet Branch

An offline Windows desktop app that takes a client's Tally data and prepares the MSME figures for the tax audit, the income-tax return, MCA and the accounts, and explains why those figures differ.

![Tax result](screenshots/3_tax_result.png)

## The problem

Delayed payment to a micro or small supplier affects five filings, each with its own rule:

| Filing | What it asks for | Time limit |
| --- | --- | --- |
| Tax audit and income-tax return | Expense disallowed under section 43B(h). From Tax Year 2026-27, section 37(2)(g) of the Income-tax Act, 2025 | 15 days, or the agreed days up to 45 with a written agreement |
| MSME Form 1 (MCA) | Payments made after 45 days and dues beyond 45 days, every half-year | Always 45 days |
| Note under section 22 of the MSMED Act | Principal and interest due to micro and small enterprises | 15 or agreed days |
| Interest under section 16 | Compound interest at three times the Bank Rate, never deductible | 15 or agreed days |
| Schedule III payables ageing | MSME and other dues by age | From the due date |

In practice these are prepared in separate Excel sheets. Supplier status is taken without proof, interest is missed, payments are not matched to bills, and the filings do not agree with each other.

## The solution

1. **Load** Tally exports (XML or Excel), or any Excel, CSV, Word or PDF list. Clients without bill references are also covered: payments clear the oldest bill first, and the result is marked Estimated.
2. **Verify** suppliers by reading their Udyam certificates (PDF). Suppliers without proof stay Pending.
3. **Calculate** the due date of each bill, the disallowance, the allowance in the year of payment, and the interest month by month.
4. **Report** in the form each filing needs, including MCA's own Excel template for MSME Form 1.
5. **Reconcile** with the report "Do the filings agree?", which explains every difference down to the bill.
6. **Plan** with a dashboard, a pay-first list, a what-if calculator, and reminders that are sent only after approval.

Every figure opens to the bill and the Tally voucher. Changes by hand need a reason, and a finished year can be locked.

## Result on the made-up practice client (FY 2025-26)

| Figure | Amount (Rs.) |
| --- | ---: |
| MSME dues in the section 22 note | 12,22,000 |
| Of which unpaid beyond 45 days (MSME Form 1) | 10,42,000 |
| Disallowed in the tax audit | 7,33,000 |
| Interest under the MSMED Act, not deductible | 56,550 |

These are the figures after loading the certificates, with 3 vendors still pending. READ_ME_FIRST.txt also settles 2 of them by hand, which takes the disallowance to Rs. 7,98,000.

## How to run it

Needs 64-bit Windows 10 or 11. Python is not needed.

1. Download `MSME_Compliance_Desk_Setup.exe` and double-click it. If Windows shows "Windows protected your PC", press **More info**, then **Run anyway**. It appears because the file is not signed with a paid certificate.
2. Open **MSME Compliance Desk** from the desktop.
3. Create a login, press **Practice client**, and choose the first one.
4. Open **Vendors**, press **Add certificates**, open the `certificates` folder, select all the PDFs, press **Load** and accept.
5. Open **Tax result** and **Reports**, and choose FY 2025-26 at the top right.

To run it from Python instead, follow `source/READ_ME_FIRST.txt`.

To check the calculation: **Tax result > Rules > Run self-test**. It should show 33 of 33 passed.

## What is in this folder

| Item | Contents |
| --- | --- |
| `MSME_Compliance_Desk_Setup.exe` | The app, version 5.2, ready to install |
| `source` | The app, its guides, and three made-up practice clients with expected answers |
| `docs` | Problem and solution write-up, and the prompt used to build the app |
| `sample_outputs` | Seven reports made by the app from the practice client |
| `screenshots` | Main screens |

## How AI was used

I gave the requirements, the rules and the report formats in plain language. Claude, an AI tool by Anthropic, wrote the Python code in five stages. I ran the app on my PC, reported what was wrong or unclear, and it was corrected. The prompt is in `docs/Build_prompt.txt`.

The app itself does not use AI or the internet. All calculations are fixed rules that can be checked, and client data stays on the PC.

## Limits

- It gives working figures. It does not file any form. A CA must check the supplier status, the agreements and the final figures.
- It has been tested on made-up data. Compare the unpaid total with Tally before using it for a real client.
- Scanned PDFs cannot be read. Those details are typed in.
- Legal positions, such as leaving out traders, are settings that the user can change.

**All names, PANs, GSTINs, certificates and figures in this folder are made up.** The MCA and Income Tax Department templates are official blank forms.
