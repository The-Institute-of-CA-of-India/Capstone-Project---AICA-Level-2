# Demonstration script and presentation outline

Record your own voice and screen. Add your name, membership number and batch to the report/README before recording. Follow your batch's requirements for face visibility, duration and submission channel.

## Suggested 4–5 minute walkthrough

**0:00–0:35 — Problem.** “A high electricity reading is not necessarily inefficient when production is high. EnergyWatch compares daily consumption with production and separates idle days so a manager can focus an investigation.”

**0:35–1:05 — Technology and data.** “This is a Python application using Streamlit, pandas, NumPy and Plotly. The sample is 90 days of fictional factory readings, with labels kept outside the model inputs. No external AI API is used during analysis.”

**1:05–2:00 — Dashboard.** Open the default sample. Point out total consumption (113,274.67 kWh), production (40,468 units), five anomaly days and the charts. Explain that high production can justify high energy. Show red markers and the threshold line.

**2:00–2:45 — Investigation.** Open Investigation register. Compare an operating spike with an idle spike. Explain actual, expected and excess consumption. Thirteen idle consumption days are review candidates, not thirteen proven faults. Two idle days contain planted anomalies.

**2:45–3:20 — Controls.** Change tariff from 8 to 10; flags stay the same but costs change. Increase percentage tolerance enough to suppress a flag, then reset it to 15%. Filter the period; explain that the baseline is not refitted by display filters.

**3:20–4:00 — Quality and exports.** Open Data quality, then download the workbook and report. If time permits, switch to upload mode and use invalid_rows_demo.csv to demonstrate exclusions. Reset to sample afterward.

**4:00–4:40 — Validation and limits.** “Tests check production adjustment, planted anomalies, invalid readings, idle history, cost calculations and Excel output. Default settings find the five synthetic spikes. This does not prove field accuracy or verified savings. Product mix, weather and tariff complexity are future scope.”

**4:40–5:00 — Close.** Explain your own review and contribution. Mention future meter integration and thank the evaluator.

## Presentation outline

1. Title: EnergyWatch; participant identity and batch.
2. Problem statement: daily energy readings lack production context.
3. Technology used: Python architecture and statistical method.
4. Demo: input → dashboard → investigation → export.
5. Results, limits and future scope; thank you.

These are suggested slides, not an assertion of ICAI's mandatory individual presentation format. The supplied class notes section 4.8 lists Problem statement, Technology used, Demo, Thank you and also mentions group-identification slides.
