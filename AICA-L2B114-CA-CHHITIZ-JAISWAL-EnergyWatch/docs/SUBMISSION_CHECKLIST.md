# GitHub capstone submission checklist

## Personalise and review

- [ ] Replace name, membership number, batch/location and video placeholders in README.md and PROJECT_REPORT.md.
- [ ] Read the methodology and review the code; describe your actual contribution truthfully.
- [ ] Run the application on your own machine and inspect the sample workbook.
- [ ] Run `python -m unittest discover -s tests -v` from the project folder.
- [ ] Record the demo and set the video link to the access level required by your batch.
- [ ] Add the video link to README.md and PROJECT_REPORT.md.
- [ ] Optionally convert the Markdown project report/user guide to PDF if your batch requests that format.
- [ ] Use synthetic or authorised anonymised data; exclude personal data and secrets.

## Package contents

- [ ] Complete source, requirements and launch scripts.
- [ ] Project report, user guide, methodology and data dictionary.
- [ ] Prompt/development record and honest AI contribution statement.
- [ ] 90-day sample, separate ground truth and sample outputs.
- [ ] Validation tests/evidence and demonstration link.

## GitHub workflow

Follow your current batch instructions if different. The public repository observed in this chat is https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2 and participant submissions use separate folders and pull requests. This package does not claim a mandatory folder naming rule.

1. Sign in to GitHub and fork the ICAI repository.
2. In your fork, create a separate folder such as `AICA-L2B114-CA-CHHITIZ-JAISWAL-EnergyWatch`.
3. Upload this project's contents inside that folder. Preserve its structure and hidden .gitignore file where possible.
4. Exclude .venv, __pycache__, downloaded private data and machine-specific files. Do not change the shared root README or other participant folders.
5. Commit your files with a clear message.
6. Open a pull request targeting the ICAI repository and appropriate branch specified by the batch. Inspect its Files changed tab: only your own folder should appear.
7. Use the PR title/body example below, replacing the placeholders.
8. Save the PR URL and complete any additional Google Form/video submission required for your batch. A GitHub PR is not itself proof of certification or successful evaluation.

## Suggested pull request

Title: `AICA L2B114 — CA Chhitiz Jaiswal — EnergyWatch`

Body:

> Individual capstone: EnergyWatch, a Python dashboard for production-adjusted energy anomaly review. Includes source code, setup instructions, project report, prompts, 90-day synthetic dataset, sample outputs and validation evidence.
>
> Participant: [name]; membership: [number]; batch/location: [details].
>
> Demo: [accessible link].
>
> Validation: [insert your actual test result]. No real client/factory data or API keys included.

## Still intentionally manual

Participant identity, recorded demonstration, GitHub upload/PR, and any batch form submission. The application has not been published online or packaged as a tested Windows .exe.

## Repository clarification

The target above was updated to the repository supplied by the participant in this chat. Its root README and SUBMISSION_STEPS.md describe another participant’s project; the latter still links to the older aiinicai repository. Treat those participant files as examples, not definitive committee-wide instructions. Use the destination provided by your batch and confirm the base repository before opening the PR.
