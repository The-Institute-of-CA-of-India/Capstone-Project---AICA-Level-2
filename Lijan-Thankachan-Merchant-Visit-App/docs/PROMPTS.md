# Merchant Visit App: AI Prompts

These are the prompts used to plan, build, test and document the Merchant Visit App. You can paste them into an AI assistant (e.g. Claude) to rebuild or extend the project. Replace anything in `<angle brackets>`.

---

## Prompt 1: Problem analysis and requirements

```
Act as a senior business analyst for an FMCG (bottled water) distribution company in Kuwait.

Our salesmen/merchandisers visit retail outlets every day across these sales channels:
- Hypermarkets: Lulu Hypermarket, Grand Hyper, City Hypermarket, Al Nasser, HyperMax
- Co-operative Societies (Co-ops)
- Grocery outlets (baqala)
- Wholesale customers

Today visits are reported by WhatsApp, phone calls and paper. Management cannot prove a
visit happened, sees out-of-stock and near-expiry products late, and spends hours building
monthly reports in Excel.

Write:
1. A clear problem statement (max 120 words).
2. Objectives of a "Merchant Visit App".
3. User roles (Salesman, Sales Director, Finance view-only) and their user stories.
4. Functional requirements grouped by screen.
5. Non-functional requirements: mobile-first, works offline, English + Arabic (RTL), GPS proof,
   photo proof, role-based security, no keys in source code.
6. Success measures (KPIs) for the first 3 months.
```

## Prompt 2: Build the app (master build prompt)

```
Build a mobile-first Progressive Web App called "Merchant Visit App" using Next.js (App Router,
static export), React, Tailwind CSS and Supabase (Postgres, Auth, Storage, Realtime).
Also include a Demo mode that runs fully in the browser with sample data (localStorage) so a
reviewer can test without any account.

ROLES
- salesman (mobile), director (full admin), viewer/finance (read-only).

DATA MODEL (write schema.sql with Row Level Security)
- chains (id, name, name_ar, color, sort_order)    -- a sales channel: Lulu, Grand, Co-op, Grocery, Wholesale
- branches (id, chain_id, name, name_ar, area, lat, lng, radius_m default 200, active)
- products (id, name, name_ar, size_ml, pack_size, sku_code, sort_order, active)
- profiles (id, full_name, phone, role, active)
- plans (id, salesman_id, branch_id, date, note_for_salesman, sort_order)
- weekly_routine (salesman_id, weekday, branch_id)
- visits (id, salesman_id, branch_id, check_in_at, check_in_lat, check_in_lng, distance_m,
          check_out_at, duration_min, shelf_rating 1-5, promotion bool, competitor, manager_feedback,
          notes, reviewed, director_note)
- visit_stock (visit_id, product_id, status available/low/out, shelf_packs, store_packs,
               order_packs, facings, shelf_price_kd, nearest_expiry)
- visit_photos (visit_id, kind shelf/display/price/other, storage_path, taken_at)
- alerts (out-of-stock, resolved_at)

SALESMAN SCREENS (/app)
1. Home: greeting, "Visits today X / N", Today's plan, all branches searchable, filter chips per
   chain, sorted by GPS distance, sync status (All synced / waiting to upload / Offline).
2. Visit (/app/visit?b=<branchId>) in 5 numbered steps:
   (1) Check in: read GPS; allow only if distance <= branch radius, else show
       "You are too far from this branch to check in."
   (2) Stock check per product: Available/Low/Out of stock + packs on shelf, packs in store room,
       order needed, facings, shelf price (KD), nearest expiry.
   (3) Photos: camera only (capture="environment"), reject photos older than a few minutes,
       compress to JPEG, at least 2 (Shelf + Display).
   (4) Store review: 1-5 stars, promotion yes/no, competitor activity, store manager feedback.
   (5) Notes, then "Complete & submit visit" with validation messages in this order:
       "Mark every product" -> "Add at least 2 photos" -> "Rate the shelf condition".
   Save drafts locally; queue submissions offline and upload when online.

DIRECTOR SCREENS (/admin)
- Dashboard: Today/Yesterday/7/30 days; filter by chain & salesman; KPIs (Visits, Plan compliance,
  Coverage, Out-of-stock alerts, Avg visit, Photos); coverage grid per chain; alerts with Resolve;
  team cards; visit drawer with photos, Mark reviewed, director note; Export Excel (ExcelJS).
- Visit planner: daily plan & weekly routine per salesman, "Copy to same day next week",
  "Create plans for next 2 weeks", note for salesman.
- Live map (Leaflet + OpenStreetMap): today's check-ins and a day timeline per salesman, live via
  Supabase Realtime.
- Branch status: last visit, days since visit (highlight 7+ days), last stock, nearest expiry,
  visits in 30 days.
- Reports: per salesman planned/visited/compliance/missed/unplanned/avg visit/time in stores/
  first check-in/out of stock/order requests/photos/shelf rating; coverage per chain; Export Excel.
- Branches: Add chain, Import CSV (chain,name,name_ar,area,lat,lng,radius_m), edit branch,
  "Use my location" to set GPS pin, radius.
- Products, Team (add salesman, reset password), Settings (Supabase URL + anon key; Demo mode).

OTHER
- Full English/Arabic translation with RTL, timezone Asia/Kuwait, currency KD.
- PWA manifest + service worker, installable on Android and iPhone.
- Seed demo data: 50 Kuwait hypermarket branches (Lulu 15, Grand Hyper 25, City Hyper 7,
  Al Nasser 1, HyperMax 2), products 200 ml x 20 and 330 ml x 20, 4 demo salesmen.
- Electron wrapper (main.js) that serves the static build and adds menu
  "View > Phone size (salesman view)"; package as a Windows installer.
- Never hard-code keys. Give me the full file tree, then each file.
```

## Prompt 3: Add new sales channels (Co-op, Grocery, Wholesale)

```
In the Merchant Visit App, sales channels are stored in the "chains" table.
Write a CSV (columns: chain,name,name_ar,area,lat,lng,radius_m) with sample outlets for
Co-operative Society, Groceries Outlet and Wholesale in Kuwait, with Arabic names and realistic
GPS coordinates. Use radius 100 m for small groceries and 250 m for wholesale markets.
Then list the exact clicks for the Sales Director to add these channels and import the file.
```

## Prompt 4: Test plan (developer + salesman)

```
Create a test plan for the Merchant Visit App with two sections:
A) Developer tests: role routing, GPS check-in and geofence, every validation message,
   submit flow, dashboard numbers after a visit, live map, alerts, reports, Excel export,
   CSV import of new channels, Arabic/RTL, offline queue, security (finance is view-only,
   no secrets in repo).
B) Salesman user-acceptance tests written in simple language for a salesman using a phone.
For each test give: ID, steps, expected result, status (Pass / Device). Also give one sample input
and the exact expected output that an examiner can reproduce in Demo mode.
```

## Prompt 5: README for the examiner

```
Write a README.md for the GitHub submission of my AICA Level 2 capstone "Merchant Visit App".
Include: problem statement, why we created it, benefits, roles, sales channels (Lulu, Grand,
City, Al Nasser, HyperMax, Co-ops, Groceries, Wholesale), step-by-step process for salesman and
director, how to run (demo-build folder with python -m http.server; Windows installer link; demo
logins), one test case with expected output, technology table, where AI was used and how I
validated it, folder structure, and a privacy note (demo data only, no keys).
```

## Prompt 6: Video walkthrough script

```
Write a 5-6 minute walkthrough script for my capstone video with my webcam visible.
Sections: introduction (name, project title, who it helps), problem in 2 sentences,
live demo as Salesman on phone view (check in, stock, photos, review, submit),
live demo as Sales Director (dashboard updates, live map, branch status, reports, Excel,
add Co-op channel by CSV), one verification check I performed, what AI contributed and what
I validated myself, closing. Use fictional data only.
```

## Prompt 7: Submission form description

```
Write a project description (150-200 words) for the AICA submission form for "Merchant Visit App".
Cover: the problem, the solution, how AI was used, and how I validated the result.
```

## Prompt 8: Go-live checklist (after the capstone)

```
Give me a go-live checklist to move the Merchant Visit App from Demo mode to Live mode with
Supabase: create project, run schema.sql, Row Level Security checks, create director and
salesman users, import real branches with GPS, storage bucket for photos, Realtime enabled,
deploy the web app (Vercel/Netlify), install on salesmen phones, 1-week pilot plan,
and the KPIs to review after the pilot.
```
