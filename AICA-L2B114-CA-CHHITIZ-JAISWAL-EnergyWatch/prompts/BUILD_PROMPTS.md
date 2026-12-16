# Prompt and development record

## User's final build instruction

“Build EnergyWatch in Python with the features you described, a 90-day sample dataset, and the documentation needed for my GitHub capstone submission.”

## Agreed scope preceding the instruction

Python application using Streamlit, pandas and Plotly; CSV/Excel input; daily consumption/cost/production/intensity dashboard; production-adjusted baseline; separate idle-day review; sensitivity controls; actual/expected/excess/cost investigation table; downloadable report; one site, daily readings and flat tariff; 90 fictional days with planted anomalies.

## Implementation brief distilled from that scope

Build a local Python dashboard with validation independent of the UI. Keep synthetic truth labels outside model inputs. Fit an explainable robust operating-day baseline and separate idle baseline; do not imply every idle kWh is wasted. Make costs reproducible, provide CSV/Excel/report exports, and document limitations and participant review obligations. Test planted anomalies, data errors, production effects, sensitivity, tariff scaling, idle-history shortages, exports and UI.

## AI contribution

The assistant generated the initial Python source, sample generator, tests and Markdown documentation in this chat. No multi-agent workflow was used. No LLM or external AI API is called by the running dashboard. The detector is statistical; AI-assisted development should not be presented as an LLM feature within the product.

## Participant completion

Before submission, add a dated account of your own review, any prompts you used to revise the project, test outcomes on your computer and changes you made. Do not represent this distilled brief as an unedited transcript of every internal development step.
