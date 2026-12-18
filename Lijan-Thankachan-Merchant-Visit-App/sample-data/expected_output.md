# Sample input and expected output

## Sample 1: new sales channels (`sample_branches_import.csv`)

**Before import:** sign in as **Sales Director** → **Branches** → click **Add chain** three times and enter:
1. `Co-operative Society` (Arabic: الجمعيات التعاونية)
2. `Groceries Outlet` (Arabic: البقالات)
3. `Wholesale` (Arabic: الجملة)

Then click **Import CSV** and choose `sample_branches_import.csv`.

CSV columns: `chain,name,name_ar,area,lat,lng,radius_m`. The `chain` value must match an existing chain name.

**Expected output**
- Branches page shows the 3 new chains with these branches:
  - Co-operative Society → Rawda Co-op Main Branch, Salwa Co-op Branch 1
  - Groceries Outlet → Al Noor Grocery Hawally (100 m radius)
  - Wholesale → Shuwaikh Wholesale Market Stall 12 (250 m radius)
- Salesman home shows **Visits today 0 / 54** (50 hypermarkets + 4 new outlets).

## Sample 2: one complete visit

| Field | Input |
|---|---|
| Salesman | Ahmed Hassan (demo) |
| Branch | HyperMax The Avenues |
| 200 ml × 20 | Available · shelf 12 · store room 30 · order 0 · facings 6 · price 1.250 KD |
| 330 ml × 20 | Low · shelf 18 · store room 4 · order 20 · facings 4 · price 1.750 KD |
| Photos | Shelf, Display |
| Shelf condition | 4 stars |
| Promotion in place | Yes |
| Competitor activity | Competitor running 10% off on 330 ml |
| Manager feedback | Manager happy with display, wants POS material |

**Expected output**
- Salesman: "Visit submitted"; branch shows **Visited today**; counter **1 / 50**; "All synced".
- Director dashboard (Today): **Visits 1**, **Coverage 1/50 (2%)**, **Photos 2**, HyperMax coverage **1/2**.
- Live map day timeline: `Ahmed Hassan — HH:MM · HyperMax The Avenues`.
