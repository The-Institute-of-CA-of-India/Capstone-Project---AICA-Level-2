# KYC Document Manager – Installation (Windows)

Do steps 1–3 once, on one office PC. Steps 4–5 are for every staff PC.

## 1. Install Python (only needed to build the app)

1. Download Python 3.11 or newer from https://www.python.org/downloads/windows/
2. Run the installer and **tick "Add python.exe to PATH"**, then click Install Now.

## 2. Install Tesseract OCR (needed on every PC that scans documents)

1. Download the Windows installer from https://github.com/UB-Mannheim/tesseract/wiki
2. During installation, open **Additional language data** and tick **Hindi**.
   (English is included by default.)
3. Keep the default folder: `C:\Program Files\Tesseract-OCR\`

The app finds Tesseract there automatically. If you install it elsewhere, set the
path in the app under **Settings → This computer**.

## 3. Build the app

1. Unzip `KYC_Document_Manager.zip` into a folder, e.g. `C:\KYC_Build`.
2. Double-click **`build_exe.bat`**. It installs everything, runs the automated tests and
   builds the app. This takes 5–10 minutes the first time.
3. The finished app is **`dist\KYC_Manager.exe`** (one file).

To try the app without building, double-click `run_from_source.bat` instead.

## 4. Put the app on each staff PC

1. Copy `KYC_Manager.exe` to the PC (e.g. `C:\KYC\KYC_Manager.exe`) or to the shared drive.
2. Right-click it → **Send to → Desktop (create shortcut)**.
3. Install Tesseract on that PC (step 2).

## 5. First start

1. **Storage folder** – choose the shared office folder that will hold all client folders,
   e.g. `\\OfficeServer\KYC` or a mapped drive like `K:\KYC`. Every PC must choose the same folder.
2. **Email setup** (first PC only, done by the Admin) – the app needs the firm's mail account to send
   verification and password-reset emails. This is the only time it uses the internet, and these
   emails never contain client data.
   - **Gmail**: server `smtp.gmail.com`, port `587`, TLS on, your Gmail address, and an
     **App Password** (Google Account → Security → 2-Step Verification → App passwords).
   - **Outlook / Microsoft 365**: server `smtp.office365.com`, port `587`, TLS on.
   - Click **Send test email** to check it works.
3. **Create the first account** – the first account becomes the **Admin**. Enter your email and a
   strong password (8+ characters with a capital letter, a small letter, a number and a special
   character). Then click the link in the verification email, or type its 6-digit code on the
   **Verify email** tab.
4. **Add staff** – Admin opens **Users → Add user** and enters each staff member's email. Staff then
   open the app on their PC, choose **Sign up**, set their password and verify their email.

The verification link works when the app has been started at least once on that PC (it registers
the `kycmanager://` link type for the Windows user). If a link does not open the app, use the
6-digit code from the same email.

## What is stored where

| Location | Contents |
| --- | --- |
| `<storage folder>\RAHUL_KUMAR_SHARMA_000001\` | The client's documents, in their original format |
| `<storage folder>\…\_ARCHIVE\` | Replaced versions, with date-time in the name |
| `<storage folder>\_KYC_SYSTEM\kyc.db` | Shared database (clients, documents, users, audit log) |
| `<storage folder>\_KYC_SYSTEM\kyc.key` | Encryption key for Aadhaar, mobile, email, DOB and address. **Keep it safe; without it these fields cannot be read.** |
| `<storage folder>\_KYC_SYSTEM\BACKUP\` | Daily backups of the database and key (last 60 kept) |
| `<storage folder>\_KYC_SYSTEM\RECYCLE_BIN\` | Deleted items, kept 30 days |
| `%APPDATA%\KYCManager\config.json` | This PC's storage-folder and Tesseract settings |

Restrict the `_KYC_SYSTEM` folder on the server so that only staff accounts can open it, and include
the whole storage folder in the office's normal server backup.
