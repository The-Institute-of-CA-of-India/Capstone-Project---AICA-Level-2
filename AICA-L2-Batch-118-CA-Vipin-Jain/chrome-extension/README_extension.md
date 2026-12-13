# GST Practice Helper — Chrome extension

## Install (2 minutes)
1. Unzip `gst-helper.zip` to a permanent folder (e.g. `D:\Tools\gst-helper`). Don't delete it later — Chrome loads from there.
2. Open `chrome://extensions` and switch on **Developer mode** (top right).
3. Click **Load unpacked** and select the `gst-helper` folder.
4. Click the puzzle icon in the toolbar and pin **GST Practice Helper**.

For staff: copy the same folder to their PC and repeat steps 2–4.

## Features
**Links** — one-click access to GST Portal, Search Taxpayer, E-Way Bill, IRP, GSTAT website and e-filing, CBIC, Income Tax, MCA, TaxGuru. Use **Edit links** to add, remove or rename; links sync across your Chrome sign-ins.

**GSTIN Check** — paste one GSTIN or a whole column from Excel. Checks length, format, state code and the 15th check digit; shows state, PAN and PAN type. Export with **Copy for Excel** or **Download CSV**. *Search on GST portal* copies the first GSTIN and opens Search Taxpayer (you paste it and enter the captcha there).
Note: this confirms a GSTIN is *structurally* valid, not that it is active — use the portal for status.

**Extract** — works on the page you have open:
- *GSTIN details* — on the Search Taxpayer result, pulls Legal Name, Trade Name, Status, Constitution, Taxpayer Type, Registration date, Principal Place, etc.
- *Tables on page* — pulls any visible table (e.g. after clicking **Show Filing Table**: FY, period, return type, filing date, status). If there are several, pick one from the drop-down.
- *Find GSTINs* — lists every GSTIN appearing on the page (invoices, ledgers, notices) and validates each.

The last result stays in the popup, so you can close it, copy, and come back.

**Tracker** (v1.4) — client-wise GSTR-1 / GSTR-3B filing status with due-date alerts.
1. Popup → Tracker → **Open full tracker** → **+ Add clients**. Paste from Excel: GSTIN | Name | Frequency (Monthly / Quarterly) | Staff. Frequency can be left blank.
2. Clients are grouped as **Monthly filers**, **Quarterly (QRMP)** and **Not classified**. Click a client name to set or change frequency (including quarter-wise changes during the year), staff, or the QRMP 22nd/24th group (auto from state code).
3. Fetch everything from the GST portal: **log in to the GST portal first** (any login of your firm — after login Search Taxpayer needs no captcha). In the tracker click **Check on GST portal** → choose clients → **Start**, then in the logged-in portal tab open **Search Taxpayer → Search by GSTIN/UIN**. The extension runs the whole list by itself, pausing a few seconds between clients, and saves for each: legal & trade name, location (district, state) and principal place of business, GSTIN status, return filing frequency (sets Monthly / QRMP automatically), and GSTR-1 / GSTR-3B filing dates for every tracked year. Use Pause / Skip / Stop on the panel at the bottom-right. If the session expires it pauses; log in again and reopen Search Taxpayer to resume.
   Not logged in? "Start on public page" works the same way, but you type the captcha for each client.
   You can still click any cell to enter a filing date / ARN by hand.
4. Each filed cell shows its **date of filing** (dd/mm). Highlights: orange dashed "?" = past due but not yet checked on the portal; red = portal check confirms it is not filed, amber = due within 5 days (change in Settings), blue dot = pending, green = filed, light amber tick = filed late. The **Action list** at the top lists everything needing attention, sorted by urgency, and the toolbar icon shows a count of overdue + due-soon returns.
5. Built-in due dates: GSTR-1 11th (monthly) / 13th after quarter (QRMP); GSTR-3B 20th (monthly) / 22nd or 24th after quarter (QRMP, by state). Add notified extensions under **Due-date extensions** (the March 2026 GSTR-3B extension to 21 April 2026 is pre-loaded).
6. Data is stored in this Chrome profile only. Use **Backup** regularly; **Restore** loads a backup on another PC (e.g. for staff).

## Privacy
Everything runs locally in your browser, including the client list and filing data. Nothing is sent anywhere; the extension reads a page only when you click an Extract button.

## Updating
After changing any file, click the reload icon on the extension's card at `chrome://extensions`.
