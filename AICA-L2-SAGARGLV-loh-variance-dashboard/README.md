# Forecast Variance Dashboard (Labor & Overhead)

## Problem
Each month Finance compares two forecasts and must explain the movement by plant, market and vehicle line.
Doing this by hand in Excel is slow, hard to repeat and easy to get wrong.

## Solution
One Python script reads the monthly Excel extract, validates it, splits the variance and writes a
self-contained HTML dashboard (no server, no internet).

| Driver | Method |
| --- | --- |
| Exchange | Prior cost restated at current rates |
| Volume | Change in units x linear cost per unit, less sourcing |
| Sourcing | Shift between component plants in the same group |
| Cost performance | Balancing figure |

## Cost performance explanations
The first run of each comparison creates `explanations/Explanations_<current>_vs_<prior>.xlsx`, pre-filled with cost
performance by plant. Fill the yellow cells, save, and run again. The file is never overwritten.
The sample has invented explanations in `sample/explanations/`.
In **Absorbed**, each selection shows its share of the plant explanations plus **allocation mix** (movement from volume
shifting between markets).

Each table shows **Change in units** (current less prior) next to the total variance.

Views: **Incurred** (plant where cost is spent) and **Absorbed** (market where the vehicle is sold).

## Try it with made-up data
    pip install -r requirements.txt
    python make_sample_data.py
    python loh_dashboard.py --open
With nothing in `input/`, the sample data is used. All sample names and figures are invented.

## Monthly run with real data (keep local)
1. First time only: place your private `settings.xlsx` next to the script.
2. Save the new extract into `input/` (the newest file is used).
3. Double-click `run_dashboard.bat`.
4. Check the printed totals and the "Method & checks" tab. Dashboard is saved in `output/`.

If a new plant, market or rate is missing, the run stops and lists what to add in `settings.xlsx`.
Controller comments go on its `Comments` tab (the comparison name must match, e.g. `7+5 vs 6+6`).

## Input layout
Tabs: Exchange, PTO Current, PTO Prior, VO Current, VO Prior, PT Volume Current, PT Volume Prior,
VO Volume Current, VO Volume Prior. In Exchange the left rate block is the current forecast, the right is prior.

## Customise the design
Colours and font are at the top of `dashboard_template.html`.

## Use of AI
An AI assistant helped with data profiling, method design, Python and HTML. Business rules, linear rates
and design choices came from the author. Review all results before use.

## Data privacy
This repository holds code and invented data only.
