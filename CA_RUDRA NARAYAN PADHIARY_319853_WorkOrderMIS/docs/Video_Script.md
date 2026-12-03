# Video Script — Work Order MIS Dashboard (AICA Level 2 Capstone)

**Length:** about 9 minutes · **Show:** your face (webcam corner) + screen all the time
**Use:** the *Work Order MIS Dashboard — Demo* (fictitious data only)
**Keep ready:** `DEMO-101_Sample_Work_Order.pdf` on your desktop

---

## 1. Introduction (0:00 – 1:00) — face on screen

> "Namaste. I am CA [Your Name], membership number [Membership No.], from AICA Level 2,
> [Batch]. My capstone project is a **Work Order / Service Order MIS Dashboard**, built with AI.
>
> Contractors who work for large clients run many work orders at the same time: each has a
> rate, a quantity, a monthly target, a contractual minimum and penalty clauses. Daily
> production, diesel, equipment and manpower are kept in separate Excel sheets, so the
> monthly MIS is late, certification gaps are missed and penalties are noticed only when
> the bill is cut. My objective was one system that captures daily data once and gives
> management live monitoring, alerts and reports."

## 2. Dashboard (1:00 – 2:00)

Open **Dashboard**.
> "This is the management dashboard: 14 KPIs — active work orders, order value, monthly
> target and minimum, actual and certified production, pending certification, equipment,
> manpower, diesel, overtime and penalty exposure. Red and green tags show where action is needed."

Scroll to the alerts and the target-vs-actual chart.
Type "south" in **Site location** → pick it.
> "The filters are linked: choosing a site fills the work order, in-charge and status
> automatically."

## 3. Work Order Master + AI penalty reader (2:00 – 4:00) — the AI highlight

Open **Work Order Master** → **Edit** on DEMO-101.
> "Each work order holds its UOM items as Sl. No. 1, 2, 3, the rate, quantity, value,
> management target and the contractual minimum."

Clear the *Penalty clause / terms* box → **Upload file** → choose the sample PDF.
> "Now the AI part. I upload the work order PDF. The application reads the text of the
> PDF and asks Claude, a large language model, to summarise only the penalty and
> liquidated-damages terms in short lines."

Wait for the green message; point at the filled text.
> "In seconds it has picked out the shortfall penalty, housekeeping penalty, safety
> penalty and the delay LD with its 5 % cap — with clause numbers. As a professional I
> still check it before saving: AI drafts, the human approves." → **Save work order**.
> "The PDF stays attached for future reference — see the Attachment column."

## 4. Daily Entry (4:00 – 5:45)

Open **Daily Entry** → pick DEMO-101 with the search picker.
> "The site in-charge enters production by shift and Sl. No.; the day total and pending
> certification are calculated."

**A. Diesel issued** tab.
> "Equipment carries forward from the previous day; only the litres are entered fresh.
> Each column has an Excel-style filter."

**B. Manpower deployment** tab.
> "Employee name, safety pass number, category and designation carry forward and are
> locked; attendance and OT category are entered every day. OT P+1 to P+8 converts to hours
> automatically." Fill one line → **Save entry**.

## 5. Monitoring, penalty and reports (5:45 – 7:30)

**Monthly Monitoring** → "target vs minimum vs actual per work order."
**Penalty & Contract** → "penalty rules are approved by the administrator; exposure is estimated from the shortfall."
**Alerts & Exceptions** → "data not updated, target not achieved, certification pending."
**Reports & Export** → click **Excel** on one report, open the file.
> "Fourteen reports in Excel, PDF and CSV with the company name, period and page numbers —
> ready to send to management."

## 6. Control and testing (7:30 – 8:15)

**Users & Settings** → "every person signs in with their own User ID; the Super Admin
restricts each user to chosen work orders and screens."
**Audit Trail** → "every change is recorded: who, when, old and new value."
> "The project has 60 automated checks that test calculations, validations, roles,
> carry-forward and exports" (optionally run START_MIS.bat → option 3 and show the green panel).

## 7. Learning and close (8:15 – 9:00) — face on screen

> "What I learned in AICA Level 2: we can now **build** solutions with AI, not only use
> them. I described each requirement in plain language, the AI built it, and I tested and
> corrected it phase by phase. I also learned responsible use: only fictitious data in this
> demo, and every AI output is reviewed by a professional before it is saved.
> Thank you."

---

### Recording tips
- Microsoft Teams / Zoom: start a meeting alone, share screen, turn the camera on, record.
- OBS Studio (free) also works: add *Display capture* and *Video capture device*.
- 1080p, close other tabs and notifications, zoom the browser to 110 % so text is readable.
- Upload to YouTube as **Unlisted** (or Google Drive → *Anyone with the link*).
