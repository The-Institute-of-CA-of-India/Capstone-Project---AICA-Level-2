# Merchant Visit App: Test Plan and Results

**Tester:** Lijan Thankachan (Developer) · **Build:** v2.0.0 · **Mode:** Demo (sample data)
**Environment:** Chrome (desktop 1400×900 and phone 400×860), Windows desktop app
**Date executed:** 18 Dec 2026

The plan tests from two points of view:
- **Developer:** does each function, validation rule and data flow work?
- **Salesman (end user):** can a salesman finish a real visit on a phone without help?

Status key: **Pass** = executed and matched expected · **Device** = must be executed on a real phone or in Live (Supabase) mode before go-live.

---

## A. Developer tests

| ID | Area | Steps | Expected result | Status |
|---|---|---|---|---|
| D-01 | App loads | Serve `demo-build/` and open `/` | Login page: "Merch Visits", channel line, Demo mode banner | Pass |
| D-02 | Role routing | Demo as Salesman | Redirect to `/app/` (mobile home) | Pass |
| D-03 | Role routing | Demo as Sales Director | Redirect to `/admin/` (dashboard + menu) | Pass |
| D-04 | Branch data | Salesman home | 50 hypermarket branches, sorted by distance, filter chips per chain | Pass |
| D-05 | GPS check-in | Open branch → Check in | "Checked in HH:MM · NN m" shows time and distance | Pass |
| D-06 | Validation: stock | Submit without marking products | Blocked with "Mark every product" | Pass |
| D-07 | Validation: photos | Mark products, submit with 0 photos | Blocked with "Add at least 2 photos" | Pass |
| D-08 | Validation: review | Add 2 photos, no rating | Blocked with "Rate the shelf condition" | Pass |
| D-09 | Submit | Complete all fields → Complete & submit visit | "Visit submitted" screen | Pass |
| D-10 | Data flow | Director dashboard → Today | Visits 1, Coverage 1/50, Photos 2, HyperMax 1/2 | Pass |
| D-11 | Live map | Director → Live map | Day timeline: "Ahmed Hassan · HH:MM · HyperMax The Avenues" | Pass |
| D-12 | Out-of-stock | Dashboard alerts | Out-of-stock alerts listed with branch, time, **Resolve** | Pass |
| D-13 | Reports | Reports → 7 days | Team table: planned, visited, compliance %, missed, time in stores, order requests, shelf rating | Pass |
| D-14 | New channels | Branches → Add chain ×3 (Co-operative Society, Groceries Outlet, Wholesale) | 3 new chains created | Pass |
| D-15 | CSV import | Import `sample-data/sample_branches_import.csv` | 4 branches added under the new channels | Pass |
| D-16 | Channel visible to salesman | Login as salesman after D-15 | Visits today shows **0 / 54**; Rawda Co-op listed | Pass |
| D-17 | Arabic | Tap "عربي" | Whole UI switches to Arabic (RTL); chain names in Arabic | Pass |
| D-18 | Products | Director → Products | 200 ml × 20 and 330 ml × 20 with Arabic names | Pass |
| D-19 | Team | Director → Team | 4 salesmen + Finance (view only) + Director | Pass |
| D-20 | Excel export | Reports → Export Excel | .xlsx downloads and opens with visit rows | Device |
| D-21 | Geofence | Live mode: check in 1 km away from branch | "You are too far from this branch to check in." (Demo mode simulates GPS, so test in Live mode) | Device |
| D-22 | Offline | Phone in airplane mode → submit visit → reconnect | Shows "waiting to upload", then "All synced" | Device |
| D-23 | Security | Finance login → open /admin/planner | View only, no editing | Device |
| D-24 | Secrets | Search repo for keys | No Supabase keys / passwords in repo | Pass |

## B. Salesman (user acceptance) tests

| ID | Scenario | What the salesman does | Expected | Status |
|---|---|---|---|---|
| S-01 | Start of day | Opens app on phone | Sees name, today's plan and visits counter | Pass |
| S-02 | Find a store | Types "Lulu" in search or taps a chain chip | List filtered; distance shown | Pass |
| S-03 | Navigate | Taps **Open in Maps** | Google Maps opens with directions | Device |
| S-04 | Check in at store | Taps **Check in** inside the store | Green "Checked in" with time | Pass |
| S-05 | Stock count | Marks Available/Low/Out of stock and enters packs | Fields accept numbers; price in KD | Pass |
| S-06 | Photos | Taps Shelf → Take photo, then Display → Take photo | 2 photo tiles with labels; delete button available | Pass |
| S-07 | Gallery photo attempt | Tries to choose an old gallery photo | Rejected: "Please take a new photo now with the camera." | Device |
| S-08 | Store review | Stars, Promotion Yes/No, competitor and manager feedback | Saved with visit | Pass |
| S-09 | Finish | **Complete & submit visit** | "Visit submitted", branch marked *Visited today* | Pass |
| S-10 | Director note | Director leaves note in planner | Salesman sees "Director's note" on the branch | Device |
| S-11 | Language | Taps عربي / EN | Switches language instantly | Pass |
| S-12 | Install on phone | Chrome menu → *Add to Home screen* (Android) / Safari Share → *Add to Home Screen* (iPhone) | App icon on home screen, opens full-screen | Device |

## C. Evidence

Screenshots for the main tests are in `/screenshots`:

| File | Test |
|---|---|
| 01_login.png | D-01 |
| 02_salesman_home.png | D-04, S-01 |
| 03_visit_checkin.png / 06_visit_filled.png | D-05 to D-08, S-04 to S-08 |
| 07_submitted.png / 08_home_after.png | D-09, S-09 |
| 09_dashboard.png | D-10, D-12 |
| 11_planner.png | Visit planner |
| 12_branch_status.png | Branch status |
| 13_reports.png | D-13 |
| 14_branches.png / 19_channels_imported.png | D-14, D-15 |
| 20_salesman_channels.png | D-16 |
| 18_arabic.png | D-17 |
| 16_products.png / 15_team.png | D-18, D-19 |

## D. Summary

- 24 developer tests: **19 Pass**, 5 to be executed on a device or in Live mode.
- 12 salesman tests: **8 Pass**, 4 to be executed on a device.
- No defects found in the executed tests.
