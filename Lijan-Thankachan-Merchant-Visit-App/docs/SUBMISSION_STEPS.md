# Merchant Visit App: Submission Steps (AICA Level 2)

**Deadline:** 23 December 2026. Aim to submit by **22 December**. Responses cannot be edited after submitting.
**Project title (use exactly the same everywhere):** `Merchant Visit App`

---

## Step 1: Prepare the project folder (done)

The GitHub-ready folder `Lijan-Thankachan-Merchant-Visit-App` contains the full source code (src/, supabase/, public/, desktop/), a ready-made demo build (demo-build/), docs/, sample-data/, screenshots/ and README.md. The live database key file (.env.production) has been left out.

Verified on 18 Dec 2026: `npm install` + `npm run build` succeed, and the app opens in Demo mode with no keys.

Before uploading:
- [ ] **Do not upload** `Merch-Visits-Setup-2.0.0 (2).exe` to GitHub (80 MB, above the 25 MB browser limit). Upload it to Google Drive (Anyone with the link → Viewer) and paste the link into README.md section 7.
- [ ] Check that no passwords, API keys or real customer data are in any file.
- [ ] Test as a reviewer: `cd demo-build` → `python -m http.server 8080` → open http://localhost:8080 in an incognito window → run the test case in README section 8.

## Step 2: Upload to GitHub

> Ask your batch coordinator which repository receives the pull request. If there is no answer, use the one linked in the form:
> **https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2**
> (The manual names: https://github.com/aiinicai/AICA-Level-2-Projects)

1. Sign in to GitHub → open the repository → **Fork → Create fork**.
2. In your fork: **Add file → Upload files** → drag the whole folder `Lijan-Thankachan-Merchant-Visit-App` (without the .exe).
   - The folder has many small files. If the browser upload struggles, use Git:
     ```bash
     git clone https://github.com/<your-username>/Capstone-Project---AICA-Level-2.git
     cd Capstone-Project---AICA-Level-2
     # copy your project folder in here (without the .exe), then:
     git add "Lijan-Thankachan-Merchant-Visit-App"
     git commit -m "Add AICA Level 2 capstone - Lijan Thankachan - Merchant Visit App"
     git push
     ```
3. Commit message: `Add AICA Level 2 capstone – Lijan Thankachan – Merchant Visit App` → commit to **main**.
4. **Contribute → Open pull request** → base: `main` of the ICAI repository, compare: `main` of your fork → title: `AICA L2 Capstone – Lijan Thankachan (Batch 130) – Merchant Visit App` → **Create pull request**.
5. Save both links:
   - **GitHub project link (for the form):**
     `https://github.com/<your-username>/Capstone-Project---AICA-Level-2/tree/main/Lijan-Thankachan-Merchant-Visit-App`
   - Pull request link (for your tracking).
6. Open the project link in an incognito window and confirm the README is shown.

## Step 3: Record the video walkthrough (webcam on, about 5–6 minutes)

| Time | Show | Say (script) |
|---|---|---|
| 0:00–0:30 | Webcam + title slide / README | "Hello, I am Lijan Thankachan, Batch 130, Kuwait. My capstone project is the **Merchant Visit App**, built for our field sales team and the sales director." |
| 0:30–1:15 | README problem table | "Our salesmen visit more than 50 outlets: hypermarkets like Lulu, Grand and City, plus co-operative societies, groceries and wholesale. Visits were reported on WhatsApp and paper, so we had no proof of visit, saw out-of-stock late, and spent hours on reports. This app solves that." |
| 1:15–3:00 | App in phone view → login as **Salesman (Ahmed)** | "This is the salesman's phone. He sees today's plan and branches sorted by distance. I open HyperMax The Avenues and check in. The app records time and GPS distance, and it will not allow check-in if he is too far. I mark stock: 200 ml available, 330 ml low, packs, price, expiry. If I try to submit early, the app stops me: *Mark every product*, then *Add at least 2 photos*. I take a shelf and a display photo with the camera, rate the shelf 4 stars, add competitor and manager feedback, and submit." |
| 3:00–4:30 | Login as **Sales Director** (desktop) | "Now the director. The dashboard already shows 1 visit, coverage 1 of 50 and 2 photos. Here are the out-of-stock alerts, the live map with today's timeline, branch status showing branches not visited in 7+ days, reports with plan compliance per salesman, and Export Excel. In Branches I add new channels, Co-operative Society, Groceries Outlet and Wholesale, and import them from a CSV file. The salesman now sees 54 branches." |
| 4:30–5:15 | TEST_PLAN.md | "**Verification:** I compared the dashboard with the visit I submitted. Visits went from 0 to 1, coverage to 1/50, photos to 2. I also confirmed each validation rule and the CSV import count (50 → 54)." |
| 5:15–5:45 | PROMPTS.md | "**AI use:** I used an AI assistant to turn the problem into requirements, generate the code, the database design and the test plan. I checked every screen myself, tested the GPS and photo rules, and corrected branch data. All prompts are in docs/PROMPTS.md." |
| 5:45–6:00 | Webcam | "Thank you. The GitHub link and the full report are in my submission." |

Upload: **YouTube → Unlisted**, or **Google Drive → Share → Anyone with the link → Viewer**. Test the link in an incognito window.

Use only demo data on screen. Close email, WhatsApp and company files before recording.

## Step 4: Google Form answers

Form: https://forms.gle/cucnBGn34bVHFaxt9

| # | Field | Answer |
|---|---|---|
| 1 | Email | Tick to record your signed-in email |
| 2 | Name | Lijan Thankachan |
| 3 | Batch number | 130 |
| 4 | Membership number | `<your ICAI membership number>` |
| 5 | Phone number | `<your phone number>` |
| 6 | Registered Email ID | `<email used for AICA registration>` |
| 7 | Project title | Merchant Visit App |
| 8 | Project description | *(copy the text below)* |
| 9 | Video link | `<YouTube unlisted / Google Drive link>` |
| 10 | GitHub project link | `https://github.com/<your-username>/Capstone-Project---AICA-Level-2/tree/main/Lijan-Thankachan-Merchant-Visit-App` |
| 11 | Participant declaration | Read and tick |

### Project description (paste into field 8)

> **Problem:** Our field salesmen visit 50+ outlets in Kuwait across hypermarkets (Lulu, Grand Hyper, City Hypermarket, Al Nasser, HyperMax), co-operative societies, grocery outlets and wholesale. Visits were reported on WhatsApp and paper. There was no proof of visit, out-of-stock and near-expiry products were reported late, and monthly reports took hours.
> **Solution:** The Merchant Visit App is a mobile-first web app (installable on phones, English/Arabic). Salesmen check in with GPS inside the branch radius, record stock, order needs and expiry, take at least two live camera photos and rate the shelf. The Sales Director gets a live dashboard, live map, visit planner, branch status, reports with plan compliance and one-click Excel export, and can add any sales channel by CSV.
> **AI use:** An AI assistant helped convert the problem into requirements and generate the code, database design, test plan and documentation.
> **Validation:** I wrote 36 developer and salesman test cases; 27 were executed in demo mode and all passed (the rest need a real phone). For example, after submitting one visit the dashboard showed Visits 1, Coverage 1/50 and Photos 2, matching the input, and importing 4 co-op/grocery/wholesale outlets increased the branch count from 50 to 54.

## Step 5: Final check before Submit

- [ ] Title is "Merchant Visit App" in the form, README and video
- [ ] Batch and membership numbers correct
- [ ] Video link and GitHub link both open in incognito
- [ ] Submit once → save the confirmation screen and the emailed copy
