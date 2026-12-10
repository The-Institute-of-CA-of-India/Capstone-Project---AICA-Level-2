# Challan Email Automation Tool
**Windows Desktop Application | Python | PyQt6 | SQLite | Playwright | Gmail API**

## 1. Project Overview

Challan Email Automation Tool is a Windows desktop application designed to maintain client particulars, prepare Income Tax challan drafts, assist with the Income Tax e-Filing portal workflow, attach downloaded challan PDFs, and send the PDF to a client by email through Gmail OAuth.

The application is intended to assist the operator. The user remains responsible for reviewing client details, challan particulars, portal information, payment and the final email before taking action.

## 2. Main Modules

The application currently contains three tabs.

### A. Client Master

- Add a client.
- Edit the selected client.
- Delete the selected client.
- Search clients by name or PAN.
- Store client name, PAN, portal password, mobile number and email address.
- Mask the password in the client list.

**Important:** The application stores client credentials in its local SQLite database. The password is masked in the table, but this does not mean the database field is encrypted. Restrict access to the Windows account and application folder. Do not store credentials unless you are authorised to do so.

### B. Challan Entry

- Select a client.
- Enter the tax year.
- Select the Type of Payment (Minor Head).
- Enter tax, surcharge, cess, interest, penalty and other amounts.
- Calculate the total amount.
- Display the amount in words using Indian numbering.
- Save the challan as a Draft.
- View saved challans.
- Load a selected saved challan.
- Delete a selected Draft.
- Attach a downloaded challan PDF.
- Open the Income Tax portal manually.
- Use the browser workflow to assist with portal login and challan PDF capture.
- Copy the selected client's PAN.
- Copy the selected client's password to the clipboard; the application schedules a clipboard clear after 30 seconds.
- Watch the Windows Downloads folder for a newly downloaded PDF and attach it to the selected challan.

**Portal workflow limitations and user responsibility**

- The application opens a visible browser session.
- The browser workflow attempts to enter the saved PAN and password.
- OTP and CAPTCHA are for the user to complete manually.
- The challan form and payment steps must be checked and completed by the user on the official portal.
- Verify the tax year, minor head, amounts and all other details on the official portal before payment.
- The PDF watcher checks the user's Downloads folder for a newly downloaded PDF while it is enabled. Make sure the correct challan is selected before starting the watcher.
- Browser behaviour and portal page structure may change. If the portal changes, the browser workflow may need code updates.
- Manual portal access is also available from the application.

### C. Email & Gmail

- Select a client from the client list.
- Populate the recipient address from the selected client's saved email address.
- Edit the recipient, subject and message before sending.
- Connect Gmail through Google OAuth.
- Attach the PDF linked to the selected challan.
- Review the recipient and attachment in a final confirmation prompt.
- Send the email through the Gmail API.
- Record the email result in the local email log and update the challan status to `Email Sent` when Gmail accepts the send request.

The application requests this Gmail permission:

`https://www.googleapis.com/auth/gmail.send`

This is a send-only permission. The application does not need Gmail inbox-reading permission for the described sending workflow.

## 3. Technology Stack

| Component | Technology |
|---|---|
| Desktop user interface | PyQt6 |
| Local database | SQLite |
| Browser automation | Playwright |
| Gmail integration | Gmail API |
| Authentication | Google OAuth 2.0 Desktop application flow |
| PDF handling | Local PDF file attachment and storage |
| Runtime | Python 3.11 or 3.12 recommended |

## 4. Project Folder Structure

After extracting the project and completing setup, the folder will look similar to this:

```text
Challan_Email_Automation/
│
├── main.py
├── requirements.txt
├── README.md
├── SETUP_REQUIREMENTS.bat
├── START_TOOL.bat
├── credentials.json             # Add your own downloaded OAuth file
├── token.json                   # Created after successful OAuth
│
├── .venv/                       # Created by setup
│
├── data/
│   ├── challan_manager.db       # Created automatically
│   └── chrome_profile/          # Browser profile may be created here
│
└── challans/
    └── challan_<id>.pdf         # Attached challan PDFs
```

`credentials.json`, `token.json`, the SQLite database and client challan PDFs are private. They should not be committed to a public source-code repository.

## 5. System Requirements

- Windows 10 or Windows 11.
- Python 3.11 or 3.12, 64-bit recommended.
- Internet access for initial package installation, Google OAuth and Gmail sending.
- Google account used for sending emails.
- Google Cloud project with Gmail API enabled.
- A writable project folder.
- Google Chrome or Microsoft Edge is recommended for the portal workflow. Playwright Chromium can also be installed by the setup script.

## 6. Installation – First Time

### Step 1: Extract the project

Extract the ZIP file to a normal writable folder, for example:

`C:\Challan_Email_Automation`

Avoid extracting it inside `C:\Windows\System32` or another protected Windows folder.

### Step 2: Install Python

Install Python 3.11 or 3.12 from the official Python website:

https://www.python.org/downloads/

During installation, enable **Add Python to PATH**.

### Step 3: Run setup

Open the extracted project folder and double-click:

`SETUP_REQUIREMENTS.bat`

The setup script:

1. Creates the `.venv` virtual environment if it does not exist.
2. Upgrades pip.
3. Installs the packages listed in `requirements.txt`.
4. Installs the Playwright Chromium browser.

Keep the computer connected to the internet until setup finishes.

### Step 4: Start the application

Double-click:

`START_TOOL.bat`

The application should open if the installation completed successfully.

## 7. Manual Installation Commands

Open Command Prompt in the project folder.

Create the virtual environment if it does not already exist:

```bat
py -3 -m venv .venv
```

Upgrade pip:

```bat
.venv\Scripts\python.exe -m pip install --upgrade pip
```

Install all requirements:

```bat
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Install Playwright Chromium:

```bat
.venv\Scripts\python.exe -m playwright install chromium
```

Check installed package dependencies:

```bat
.venv\Scripts\python.exe -m pip check
```

Run the application:

```bat
.venv\Scripts\python.exe main.py
```

Run these commands from the folder containing `main.py` and `requirements.txt`.

## 8. Python Requirements

The `requirements.txt` file should contain:

```text
PyQt6
playwright
google-api-python-client
google-auth
google-auth-oauthlib
google-auth-httplib2
```

If a Google authentication module is reported missing, run:

```bat
.venv\Scripts\python.exe -m pip install --upgrade google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
```

Do not try to install a package named `google.auth2`. The correct PyPI package is `google-auth`.

## 9. Google Cloud and Gmail OAuth Setup

Use the separate illustrated document:

**Google_OAuth_Visual_Guide.pdf**

The high-level setup is:

1. Sign in to Google Cloud Console: https://console.cloud.google.com/
2. Create or select a Google Cloud project.
3. Enable the Gmail API for that project.
4. Configure the Google Auth Platform / OAuth consent screen and application branding as requested by Google.
5. Configure the audience. If the application is in Testing mode, add the Gmail account that will authorise the application as a test user.
6. Create an OAuth client ID with application type **Desktop app**.
7. Download the actual OAuth client JSON file from Google Cloud.
8. Rename the downloaded file to exactly `credentials.json`.
9. Place `credentials.json` in the same folder as `main.py`.
10. Start the application.
11. Open the `Email & Gmail` tab and select **Connect Gmail (OAuth)**.
12. Complete Google's sign-in and consent steps in the browser.

After successful authorisation, the application writes `token.json` in the application folder. The token is used for subsequent authorised Gmail API calls and may be refreshed when required.

### Important OAuth file notes

- Do not create an empty or manually fabricated `credentials.json`.
- Use the JSON file downloaded from your own Google Cloud project.
- Check that Windows has not added an extra `.txt` extension.
- Keep both `credentials.json` and `token.json` private.
- If you delete `token.json`, the application may ask you to authorise Gmail again.
- OAuth testing-mode restrictions and token expiry/re-authorisation requirements are controlled by Google's OAuth configuration.

## 10. Google Cloud Billing – Standard Tier

For this project's Gmail API sending workflow:

- The application uses the Gmail REST API and the `gmail.send` scope.
- Google Workspace API Standard Tier usage is the no-charge tier described in Google's API usage-tier documentation.
- A billing account or credit card is not required merely to use Gmail API under Standard Tier.
- Do not opt into Scaled Tier or a paid upgrade for this application unless you have separately reviewed the applicable pricing and deliberately intend to do so.
- Exceeding a Gmail API quota can result in throttling or quota errors; it should not be treated as an instruction to enable a paid tier automatically.
- This statement applies to the Gmail API Standard Tier usage described here. It does not make unrelated Google Cloud products, services, subscriptions or third-party services free.

Official documentation:
- Google Workspace API usage tiers: https://developers.google.com/workspace/guides/quota-usage-tiers
- Gmail API quotas: https://developers.google.com/workspace/gmail/api/reference/quota

## 11. Normal Operating Workflow

### A. Add client details

1. Open `Client Master`.
2. Select `Add Client`.
3. Enter client name and PAN.
4. Enter other details such as portal password, mobile number and email address if required.
5. Save the client.
6. Confirm the client appears in the client list.

### B. Prepare a challan draft

1. Open `Challan Entry`.
2. Select the client.
3. Select the tax year.
4. Select the appropriate minor head.
5. Enter the relevant tax components.
6. Review the calculated total and amount in words.
7. Select `Save as Draft`.
8. Confirm the saved challan appears in the saved challans list.

### C. Use the Income Tax portal

1. Select the relevant saved challan.
2. Use the portal workflow or open the portal manually.
3. Verify the selected client's PAN and other particulars.
4. Complete OTP/CAPTCHA yourself.
5. Enter and verify challan particulars on the official portal.
6. Review the amount and other details carefully before payment.
7. Download the challan PDF after completing the required portal process.
8. Confirm the PDF is attached to the correct challan record.

### D. Send the challan by Gmail

1. Open `Email & Gmail`.
2. Select the client/challan as applicable.
3. Confirm the recipient email address.
4. Review and edit the subject and message.
5. Confirm that the correct challan PDF is attached.
6. Select `Connect Gmail (OAuth)` if Gmail is not already authorised.
7. Select `Verify & Send Email`.
8. Read the final confirmation prompt and confirm only if the recipient and attachment are correct.
9. Check the email log and challan status.

## 12. Local Database and File Storage

The application creates and uses:

| Path | Contents |
|---|---|
| `data\challan_manager.db` | Client records, challan records and email logs |
| `challans\` | Attached challan PDF files |
| `data\chrome_profile\` | Browser profile used by the portal workflow, when created |
| `credentials.json` | Google OAuth Desktop client configuration downloaded by the user |
| `token.json` | OAuth authorisation token created by the application |

The database is local to the computer. This package does not configure a cloud database or automatic cloud backup.

## 13. Backup and Update Instructions

Before updating the application:

1. Close the application.
2. Make a backup copy of the complete `data` folder.
3. Make a backup copy of the `challans` folder.
4. Keep `credentials.json` and `token.json` in a secure location.
5. Replace only the application files that are part of the update.
6. Do not overwrite existing database or challan folders with empty folders from a fresh ZIP.
7. Run the setup BAT again if dependencies have changed.
8. Start the application and verify existing records.

A backup should be stored in a secure location accessible only to authorised persons.

## 14. Security and Privacy

This application may contain sensitive client information, including PAN, portal passwords, email addresses and challan PDFs.

- Use it only on a trusted Windows user account.
- Set a strong Windows login password and enable device security.
- Restrict access to the application folder and backup location.
- Do not share the database, client PDFs, OAuth credentials or token files.
- Do not upload private files to a public GitHub repository.
- Do not email a challan until the recipient and PDF have been checked.
- Do not leave client passwords visible or copied to the clipboard longer than necessary.
- The password is masked in the client table, but the current source stores it in the local SQLite database without database encryption. Treat the database as sensitive.
- The `.gitignore` file is provided to help exclude private files from Git. Review it before committing or publishing the project.

## 15. Troubleshooting

### Error: `ModuleNotFoundError: No module named 'PyQt6'`

Run:

```bat
.venv\Scripts\python.exe -m pip install PyQt6
```

### Error: `No module named 'google'` or Google OAuth module missing

Run:

```bat
.venv\Scripts\python.exe -m pip install --upgrade google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
```

### Error: `credentials.json not found`

- Download the Desktop OAuth client JSON from your Google Cloud project.
- Rename it to `credentials.json`.
- Place it beside `main.py`.
- Check that Windows has not saved it as `credentials.json.json` or `credentials.json.txt`.

### Error: `access_denied` during OAuth

- Check that the Google account is added as a test user if the OAuth app is in Testing mode.
- Check the OAuth audience and consent-screen settings.
- Confirm that the Gmail API is enabled in the same Google Cloud project as the OAuth client.

### Error: Playwright browser executable missing

Run:

```bat
.venv\Scripts\python.exe -m playwright install chromium
```

### Error: `pip` or Python is not recognised

Install Python and enable `Add Python to PATH`. Close and reopen Command Prompt after installation.

### Error: `.venv\Scripts\python.exe` not found

From the project folder run:

```bat
py -3 -m venv .venv
```

Then install requirements again.

### Gmail quota or rate-limit error

Review Google's current Gmail API quota documentation. Avoid repeated automatic retries. A quota error is not a reason to enable a paid tier without reviewing the actual error and pricing first.

## 16. Limitations and Important Disclaimers

- The application is a desktop productivity tool, not an official Income Tax Department application.
- It is not affiliated with or endorsed by the Income Tax Department or Google.
- Portal user interface, security controls and browser behaviour may change without notice.
- OTP, CAPTCHA, challan verification and payment confirmation remain the user's responsibility.
- Always verify the official portal acknowledgement and downloaded challan PDF.
- Gmail API acceptance confirms that Gmail accepted the send request; it does not guarantee that the recipient has read the email or that delivery was not later rejected.
- The application should be tested with non-critical/sample records before being used for live client work.
- No claim is made here that the portal workflow, OAuth configuration or email delivery has been tested in every Windows/Google account environment.

## 17. Project Launch

After setup, launch the application by double-clicking:

`START_TOOL.bat`

Or run:

```bat
.venv\Scripts\python.exe main.py
```

---

**Project:** Challan Email Automation Tool  
**Primary file:** `main.py`  
**Database:** SQLite (`data\challan_manager.db`)  
**Email service:** Gmail API through Google OAuth Desktop flow  
**Operating system:** Windows 10 / Windows 11
