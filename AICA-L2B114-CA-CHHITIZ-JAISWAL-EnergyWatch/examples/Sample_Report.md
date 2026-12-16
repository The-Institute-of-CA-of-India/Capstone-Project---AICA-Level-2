# EnergyWatch — investigation report

Period: 2026-09-01 to 2026-11-29
Valid days: 90 | Consumption: 113,274.7 kWh | Cost: 906,197.36
Anomalies: 5 | Idle consumption review days: 13
Flagged excess: 2,867.6 kWh | Estimated cost: 22,940.94

## Method
Robust linear baseline: fixed daily load + production × variable load
Reference: Exploratory fit to uploaded data; 90 days.
Tolerance: greater of 3.0 × residual scale or 15.0% of expected consumption.

## Flagged readings
- 2026-09-13: actual 630.4; expected 108.6; excess 521.8 kWh. Idle-day consumption above idle baseline tolerance.
- 2026-10-02: actual 2,048.5; expected 1,385.3; excess 663.2 kWh. Above baseline plus statistical and percentage tolerance.
- 2026-10-18: actual 482.1; expected 108.6; excess 373.5 kWh. Idle-day consumption above idle baseline tolerance.
- 2026-10-24: actual 2,210.4; expected 1,660.3; excess 550.1 kWh. Above baseline plus statistical and percentage tolerance.
- 2026-11-16: actual 1,956.2; expected 1,197.2; excess 759.0 kWh. Above baseline plus statistical and percentage tolerance.

## Investigation steps
Verify readings and production units; check operating hours, product mix, maintenance, weather and standby equipment.

## Limitations
Excess cost is an investigation estimate, not verified wastage or guaranteed savings. The model does not establish root cause. Flat tariff excludes demand charges and time-of-use pricing.