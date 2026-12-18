# Merchant Visit App

**AICA Level 2 Capstone Project**
**Participant:** Lijan Thankachan · **Batch:** 130 (Kuwait)

A mobile-first web app that lets field salesmen and merchandisers record every store visit (GPS check-in, stock check, photos, store review) on their phones. The Sales Director can see visits as they come in, plan routes and export reports for every sales channel: hypermarkets, co-operative societies, grocery outlets and wholesale.

---

## 1. Problem statement

Our field sales team visits more than 50 retail outlets in Kuwait every week. These include hypermarket chains such as **Lulu Hypermarket, Grand Hyper, City Hypermarket, Al Nasser and HyperMax**, plus **Co-operative Societies, Grocery Outlets and Wholesale** customers. Before this app, visit reporting was manual:

| Pain point | Effect on the business |
|---|---|
| Visits reported by WhatsApp messages, phone calls and paper sheets | No single record; reports lost or late |
| No proof that the salesman was physically in the store | Management cannot verify visits or working hours |
| Stock levels, out-of-stock and near-expiry products reported days later | Lost sales, empty shelves, expired stock returned |
| Shelf photos scattered across personal phones | No visual proof of display, price tags or promotions |
| Visit plans made verbally or in Excel | Branches missed for weeks, with nothing showing which ones |
| Monthly reports compiled by hand | Hours of admin work and numbers that are hard to trust |

**In one sentence:** the company had no reliable, real-time way to know *which outlet was visited, by whom, when, for how long, and what was on the shelf*.

## 2. Why we created this app

We created the Merchant Visit App to replace the manual process with one simple tool that:

1. Works on the salesman's **mobile phone** (installable like an app, English and Arabic).
2. **Records the visit at the store itself.** The GPS check-in only works inside the branch radius (default 200 m), and photos must be taken live with the camera.
3. Gives the Sales Director a **live dashboard, live map and reports** without waiting for anyone to send anything.
4. Covers **every sales channel**: hypermarkets, co-ops, groceries and wholesale.

## 3. Benefits

- **Live tracking record:** each check-in stores time, GPS position and distance from the branch. The live map and day timeline update as visits happen.
- **Proof of work:** GPS-verified check-in, check-out duration and at least 2 camera photos (shelf and display) for every visit.
- **Faster stock action:** out-of-stock and low-stock alerts reach the director immediately, along with order requests (packs) and nearest expiry dates.
- **Better coverage:** the Branch Status page shows "Not visited in 7+ days", so no outlet is forgotten.
- **Planning:** daily plans and a weekly routine per salesman, plus copy-to-next-week and plan compliance %.
- **Channel view:** the dashboard and reports can be filtered by chain or channel (Lulu, Grand, City, Co-op, Grocery, Wholesale…).
- **No manual reports:** one-click **Export Excel**.
- **Works offline:** visits are saved on the phone and uploaded automatically when the network returns ("waiting to upload" → "All synced").
- **Role-based access:** Salesman, Sales Director, and Finance (view only).

## 4. Users and roles

| Role | Device | What they do |
|---|---|---|
| **Salesman / Merchandiser** | Mobile phone | Sees today's plan, checks in at the branch, records stock, takes photos, rates the shelf, submits the visit |
| **Sales Director** | Laptop or mobile | Dashboard, visit planner, live map, branch status, reports, manage branches, channels, products and team |
| **Finance Director** | Laptop | View-only access to dashboard and reports |

## 5. Sales channels covered

| Channel | Examples | How it is set up |
|---|---|---|
| Hypermarkets | Lulu Hypermarket (15 branches), Grand Hyper (25), City Hypermarket (7), Al Nasser (1), HyperMax (2) | Pre-loaded: 50 branches with GPS locations |
| Co-operative Societies | Rawda Co-op, Salwa Co-op… | Director: **Branches → Add chain → Import CSV** |
| Grocery Outlets | Neighbourhood groceries (baqala) | Same as above |
| Wholesale | Shuwaikh wholesale market stalls | Same as above |

A ready-made import file is included: [`sample-data/sample_branches_import.csv`](sample-data/sample_branches_import.csv).

## 6. Step-by-step process (how the app is used)

**Salesman (mobile)**
1. Open the app on the phone and sign in.
2. See **Today's plan** (branches assigned by the director), or pick any branch from the list, filtered by channel and sorted by distance.
3. Tap the branch, then **Check in**. The phone's GPS must be within the branch radius, otherwise the app shows *"You are too far from this branch to check in."*
4. **Stock check** for each product (200 ml × 20, 330 ml × 20): Available / Low / Out of stock, packs on shelf, packs in store room, order needed, facings, shelf price (KD), nearest expiry.
5. **Photos:** take at least 2 live photos (Shelf, Display; optionally Price tag and Other). Old gallery photos are not accepted.
6. **Store review:** shelf condition (1–5 stars), promotion or extra display (Yes/No), competitor activity, store manager feedback.
7. **Notes** (optional), then **Complete & submit visit**. Duration is calculated automatically.
8. The home screen updates (*Visited today*, *Visits today 1/50*) and the record syncs to the server.

**Sales Director (desktop or mobile)**
1. **Dashboard:** visits, plan compliance, coverage, out-of-stock alerts, average visit time and photos. Filter by period, chain and salesman.
2. **Visit planner:** build a daily plan or weekly routine for each salesman. Use *Copy to same day next week* or *Create plans for next 2 weeks*.
3. **Live map:** where each visit happened today, with a day timeline per salesman.
4. **Branch status:** last visit, days since visit, last stock and nearest expiry for every branch.
5. **Reports:** team performance (planned vs visited, compliance %, time in stores, order requests, shelf rating), then **Export Excel**.
6. **Branches / Products / Team:** add channels (chains), import branches by CSV, set GPS location and radius, add products and salesmen.
7. **Director review:** open any visit to see the photos, mark it reviewed and leave a note for the salesman.

## 7. How to run the project (for the examiner)

With no database keys set, the app opens in **Demo mode** with sample data. Nothing is sent anywhere, and no account or key is needed.

**Option A: ready-made demo build (fastest, about 1 minute)**
```bash
cd demo-build
python -m http.server 8080        # or: npx serve -l 8080
```
Open <http://localhost:8080> in Chrome.

**Option B: run from source code (Node.js 18+)**
```bash
npm install
npm run dev                        # http://localhost:3000
# or a production build:
npm run build && npm start
```

**Option C: Windows desktop app.** Run the installer `Merch-Visits-Setup-2.0.0.exe`. It is about 80 MB, above GitHub's file limit, so it is shared separately: `<PASTE GOOGLE DRIVE LINK HERE>`. In the menu, **View → Phone size (salesman view)** shows the mobile layout.

**Live cloud app (production):** <https://merch-visits.vercel.app>. It is connected to the company database and needs a login, so please use the demo above to review.

For the salesman (mobile) view in a browser, press F12 → Toggle device toolbar → choose a phone.

### Demo logins
On the login screen, choose **Open the demo as**: *Sales Director*, *Salesman (Ahmed)* or *Finance Director*.

### Live mode (production set-up)
1. Create a Supabase project and run `supabase/schema.sql`, `supabase/schema_v2.sql` and `supabase/seed.sql`.
2. Copy `.env.example` to `.env.local` and fill in the Supabase URL and anon key, or enter them in the app under **Settings → Connection**.
3. Deploy to Vercel. Full guide: [`docs/DEPLOYMENT_GUIDE.md`](docs/DEPLOYMENT_GUIDE.md).

No keys are included in this repository.

## 8. Test case (sample input → expected output)

| Step | Input | Expected output |
|---|---|---|
| 1 | Login as **Salesman (Ahmed)** | Home shows "Hello, Ahmed Hassan", *Visits today 0 / 50*, branch list with distances |
| 2 | Open **HyperMax The Avenues** → Check in | "Checked in HH:MM · 39 m" (GPS verified) |
| 3 | Submit with no stock marked | Blocked: "Mark every product" |
| 4 | 200 ml = Available, 330 ml = Low, enter packs and prices | Next message: "Add at least 2 photos" |
| 5 | Add Shelf and Display photos | Next message: "Rate the shelf condition" |
| 6 | Rate 4 stars, Promotion = Yes, add feedback → Complete & submit | "Visit submitted" |
| 7 | Back to home | Branch shows **Visited today**, *Visits today 1 / 50*, "All synced" |
| 8 | Login as **Sales Director** → Dashboard → Today | Visits **1**, Coverage **1/50**, Photos **2**, HyperMax coverage 1/2 |
| 9 | Branches → Add chain "Co-operative Society", "Groceries Outlet", "Wholesale" → Import CSV `sample-data/sample_branches_import.csv` | 4 new branches listed; salesman sees **54** branches |

Full results: [`docs/TEST_PLAN.md`](docs/TEST_PLAN.md). Screenshots: [`screenshots/`](screenshots/).

## 9. Technology

| Layer | Technology |
|---|---|
| Front end | Next.js 14 (React, TypeScript), Tailwind CSS, Progressive Web App (installable on Android/iPhone, offline cache) |
| Maps and GPS | Browser Geolocation API, Leaflet + OpenStreetMap, Google Maps links |
| Backend (live mode) | Supabase: PostgreSQL, Auth, Storage for photos, Realtime for the live dashboard |
| Reports | ExcelJS (Excel export), CSV import |
| Desktop | Electron wrapper (`desktop/main.js`) → Windows installer |
| Languages | English and Arabic (RTL) |

## 10. Where AI was used and how it was checked

| Area | AI contribution | My validation |
|---|---|---|
| Requirements | Turned the field-visit problem into user stories and screens | Reviewed with the sales team's real workflow |
| Code | Generated the Next.js pages, Supabase schema, GPS check-in logic, offline queue and Excel export | Ran every screen; tested on phone; checked GPS radius, photo rule and required fields |
| Data | Branch list for Kuwait hypermarkets | Checked names and areas; corrected GPS pins with *Use my location* on site |
| Documentation | Drafted README, test plan and user guide | Edited and checked every step against the running app |

All prompts used are listed in [`docs/PROMPTS.md`](docs/PROMPTS.md).

## 11. Folder structure

```
├── README.md                     ← this file
├── src/                          ← source code (Next.js + TypeScript)
│   ├── app/app/                  ← salesman screens (home, visit)
│   ├── app/admin/                ← director screens (dashboard, planner, map, status, reports, branches, products, team)
│   ├── app/api/admin/users/      ← server route for creating salesman logins
│   └── lib/                      ← Supabase client, demo data, GPS, offline queue, Excel export, Arabic/English
├── supabase/                     ← database schema, seed data, edge functions (out-of-stock alert, admin users)
├── public/                       ← PWA manifest, service worker, icons
├── desktop/                      ← Electron wrapper + installer script (Windows app)
├── scripts/                      ← desktop build script
├── demo-build/                   ← ready-made static build (run with any static server)
├── docs/
│   ├── Merchant_Visit_App_Project_Report.docx  ← full project document
│   ├── PROMPTS.md                ← AI prompts used / reusable
│   ├── MASTER_PROMPT.md          ← master prompt for maintaining the code with an AI agent
│   ├── TEST_PLAN.md              ← developer and salesman test cases + results
│   ├── DEPLOYMENT_GUIDE.md       ← go-live guide (Supabase + Vercel)
│   └── SUBMISSION_STEPS.md       ← GitHub, video script, form answers
├── sample-data/                  ← sample input (Co-op, Grocery, Wholesale) + expected output
├── screenshots/                  ← app screens
├── package.json, tsconfig.json, tailwind.config.ts, next.config.mjs
└── .env.example                  ← template for keys (no real keys)
```

## 12. Data and privacy

Only fictional demo data is included (sample salesmen, sample stock figures). The repository contains no passwords, API keys or real customer records.
