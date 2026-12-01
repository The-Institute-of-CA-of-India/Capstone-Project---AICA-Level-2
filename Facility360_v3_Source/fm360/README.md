# Facility360 - Facility Management Command Centre (Goa)

Demo platform for a facility-management company (manpower, housekeeping, consumables). 12 fictional client sites
(5 GREEN, 4 AMBER, 3 RED), Jun-Nov 2026. Statutory compliance (PF/ESIC/TDS/GST) is deliberately out of scope.

## Run
    pip install -r requirements.txt
    python generate_data.py        # only if data/ is missing
    streamlit run app.py

## Navigation (left panel)
Overview - Goa Site Map - Client 360 - Revenue - Gross Margin - Manpower Shortage (with next-month forecast) -
Attrition - Consumables - Complaints & SLA - Import Data.
Use the **Month** selector in the sidebar; "Demo controls" resets the data.

## Demo the import (data/test_uploads, December 2026)
1. Import Data -> *Use a demo test file* -> `7_attendance_2026-12_with_errors.csv` -> Validate: 6 bad rows rejected with reasons, rest loads.
2. Load `1_` to `5_` (or the `6_` Excel pack for consumption, financials and complaints). Pick **December 2026** in the sidebar - every tab updates.
3. Re-load any file: nothing is duplicated. "Add a client site" puts a new blue square on the Goa map.

## Definitions and assumptions
- Revenue = invoice. Leakage = contract value - invoice (shortage deductions + SLA penalties).
- Gross margin = revenue - labour - consumables (actual) - other direct (incl. Rs 8,000 recruitment per joiner - assumption).
- Flags: shortage >5%, attrition >3%/month, overtime >8%, consumables >8% over standard, SLA below 90%, margin <8%.
  Health: RED 4+ flags, AMBER 2-3, GREEN 0-1. Forecast = deployed - 3-month avg leavers + 3-month avg joiners.
- Data are fictional. Offline map is a schematic outline; online tile styles need internet.

## Tests
    python -m pytest tests -q

## HTML demo (recommended for the ICAI presentation)
    python generate_data.py           # 12 months Dec 2025 - Nov 2026 (+ Dec 2026 test month)
    python web/build_geo.py           # once; needs /tmp/geo/taluk.geojson (GADM talukas via github.com/geohacker/india)
    python web/build.py               # -> ../Facility360_Demo.html  and  ../demo_files/*.xlsx
Open Facility360_Demo.html in any browser (works offline). The JS engine in web/template.html mirrors fm/kpi.py and fm/store.py
and is the specification for the future FastAPI backend / Lovable front end.
