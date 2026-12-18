# KYC Document Manager – Staff guide

## Signing in
Open the app, enter your email and password. After 5 wrong passwords the account locks for
15 minutes. If you forget your password, use **Forgot password** – a reset link and code are emailed
to you. The app locks itself after 15 minutes without use; type your password to continue.

## New client
1. Click **New client**.
2. **Upload PAN card** (or drag the file onto the box). The app reads the PAN number, name,
   father's name and date of birth. **Check every field against the card** – OCR can misread.
3. Add the Aadhaar number, mobile, email and address if you have them, and tick **KYC consent**
   once the client has given it.
4. Click **Create client**.

- If the PAN is already saved, the app says *"PAN already exists – Client: …, Code: …"*, saves
  nothing and offers **Open existing client**.
- If another client has the same name, enter the **father's name** and pick **SO / DO / WO**. The
  folder becomes e.g. `RAHUL_KUMAR_SHARMA_SO_SURESH_SHARMA_000002`.
- No PAN copy yet? Click **Enter details manually**. The client shows a red **PAN copy pending**
  badge until the copy is uploaded. The same happens for Aadhaar copy, mobile and email.

## Adding documents
Open the client (double-click in **Clients**) and click **Add document** on the Personal or
Business tab, or simply drag files onto the client window.

- The app detects the document type and fills in the number and dates. Change anything that's wrong.
- If you pick a type that doesn't match the scan, it warns you (e.g. *"This looks like a Voter ID"*).
- If the type already exists you choose **Replace** (old file moves to `_ARCHIVE`) or
  **Add as additional page**. With more than one file, every file gets a page number:
  `Aadhaar_Rahul_1_000001.jpg`, `Aadhaar_Rahul_2_000001.jpg`.
- For **Other Document** / **Other Business Document**, type a description (e.g. Trade License).
- On an Aadhaar, the app reads W/O, C/O, S/O or D/O from the address. W/O fills the spouse's name
  (you confirm); for C/O you choose Spouse or Father. Empty DOB, gender and address are filled too.
- **Add many files / folder** reads a whole batch and lets you check each type before saving.

Files keep their original format and are named like `PAN_Rahul_000001.pdf`.

## Finding clients
Type in the search box on **Clients**: part of a name (spelling mistakes are tolerated), the code
(`12` finds 000012), PAN, mobile, GSTIN or Udyam number. Tick **Pending items only** to see
incomplete clients.

## In the client window
- **Open** / double-click a file to view it; **Open folder** opens it in File Explorer.
- **Copy to…** and **Zip export** copy files out – copies always include the client code.
- **Edit details** changes spouse's name, DOB, Aadhaar, mobile, email, address and consent.
  Only an Admin can change the name, PAN or father's name. Every change is kept in **Change history**.
- **Show Aadhaar** shows the full number for 10 seconds (recorded in the log).
- **KYC summary PDF** makes a one-page summary of the client.

## Export
**Export / Import** → tick the columns (the first nine are Code No., Name, Father's Name, Spouse's
Name, DOB, PAN, Aadhaar, Mobile, Email), choose which clients, pick Excel, PDF, CSV or JSON and click
**Export**. Aadhaar is masked (XXXX XXXX 1234); only an Admin can export full numbers, with a reason.
**Pending items report** lists every client with something missing.

## For Admins
- **Users**: add staff emails, enable/disable, change role, unlock, send password reset.
- **Staff activity log**: every login, upload, view, edit, export and delete; export to Excel.
- **Settings → General**: client code in file names (ON by default), expiry alert days, lock time.
  Turning the code off changes only new files; **Rename existing files to match** shows a preview,
  renames after you confirm, and **Undo last rename** reverses it.
- **Settings → Backups and tools**: back up now / restore, and **Folder check** (finds files added or
  renamed outside the app).
- **Settings → Recycle Bin**: restore deleted documents or clients within 30 days.
- **Export / Import → Bulk import**: download the Excel template, fill it, import. Duplicate PANs and
  invalid rows are listed with the reason.
