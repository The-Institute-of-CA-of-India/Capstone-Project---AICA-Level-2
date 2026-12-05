TAX UPDATE DESK - PHASE 5
C S Hora & Co, Chartered Accountants

INCOME TAX
  1. Run your download tool (new tool\tax-update-desk\Run-Tax-Update-Downloader.bat).
     Its end date is fixed inside that file: update --to-date first.
  2. The dashboard imports the saved PDFs every 30 minutes while it is running,
     or at once with CHECK-NOW.bat. It does not start your tool and does not
     contact the Income Tax website.
  To use another folder, create data\import.json: {"folder": "C:/path/IncomeTaxNotifications"}
WHAT IS MANUAL (use Upload)
  CBIC / GST, GSTN, GST Council, e-Gazette, PIB.

UPGRADING (keep your "data" folder)
 1. Close the black window. Copy the whole folder somewhere safe.
 2. Copy the new files over your folder, choosing "Replace".
 3. Double-click UPGRADE.bat.
 4. Start with 2-START.bat or 3-START-OFFICE-NETWORK.bat.

NEW INSTALLATION: install Python 3.10 or later from python.org, then run
1-SETUP.bat, GO-LIVE.bat, CHECK-NOW.bat and 2-START.bat in that order.

IMPORT
 - An alert shows if the download list is over 48 hours old or reports a failure.
 - A changed file is marked Amended and loses approval. Your tool keeps files it
   already has, so it will not pick up a corrected PDF with the same title.
 - Where your list has no PDF address, the official link opens the listing page.
 - The date shown is the publish date; confirm the date of issue in the PDF.

AI DRAFTS (free)
 - Create a free key at https://aistudio.google.com using the firm's Gmail. Do not
   enable billing. Run SET-AI-KEY.bat and paste it there only.
 - Only official document text is sent. Google may use it and reviewers may read it
   on the free service. Never paste client information into a prompt.
 - Free daily limits apply and can change. Without a key, use "Copy prompt".
 - The number and date check is a safety net, not proof. Read the PDF before
   approving.

EMAIL AND WHATSAPP
 1. On the firm's Google account switch on 2-Step Verification, then create an
    app password at https://myaccount.google.com/apppasswords
 2. Run SET-GMAIL.bat and paste it there only. It is stored encrypted in "data".
 3. On the Team page add each person's email. Then restart 2-START.bat.
 - Client messages need an approved summary, recorded consent, and your click.
 - WhatsApp messages are prepared only; you send each one and mark it sent.
 - Replies of STOP are not read automatically: enter the opt-out date on the client.
 - Team digests (6:30 PM daily, Saturday weekly) need the dashboard running.
 - Personal Gmail has daily sending limits; Google can block bulk-looking mail.

SECURITY AND BACKUP (Phase 5)
 - Upgrading: run UPGRADE.bat once, then 2-START.bat.
 - Each person sets up two-step sign-in with a free authenticator app.
   Locked out: RESET-2FA.bat on the dashboard computer.
 - 3-START-OFFICE-NETWORK.bat now uses https on port 8443. Install
   data\https\install-on-office-computers.crt on each office computer.
 - BACKUP.bat sets up encrypted backups; RESTORE.bat restores one.
 - Full instructions are in the User Manual.
