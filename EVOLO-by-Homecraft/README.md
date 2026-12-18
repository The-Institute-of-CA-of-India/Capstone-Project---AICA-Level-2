# EVOLO by Homecraft: Interior Planning with Cost, GST and Budget Control

**AICA Level 2 Capstone Project**
**Submitted by:** CA Uravashi Bhimani

| | |
|---|---|
| Demo video | `https://drive.google.com/file/d/1x0deXe5gim_YMzg8cP1meWrgdKkss8DO/view?usp=drive_link` |
| Windows program (.exe, 91 MB) | `https://drive.google.com/file/d/1FFNPD3wPvMI6nxHzx4m6MwYz77f2Cb3q/view?usp=drive_link` (too large for GitHub) |

---

## 1. Problem statement

Interior design quotations are usually prepared in separate tools: one for the drawings and another for the numbers. When the plan changes, the quantities, GST and budget check have to be redone by hand, and errors creep in. A chartered accountant advising a design business or a client needs one place where the design, the quantities, the tax and the budget stay consistent, and where the arithmetic can be verified independently.

## 2. Objectives

1. Let a user define a home (rooms, doors and windows, furniture) and see it as a 2D plan, wall elevations and a 3D model.
2. Turn the design automatically into a bill of quantities and a quotation with contingency, GST (CGST and SGST, or IGST), a budget check and a payment schedule.
3. Use generative AI (Google Gemini) for design advice, furniture layout suggestions and a chartered-accountant-style review of the estimate.
4. Provide an independent Python check that recomputes an exported estimate and flags any difference.
5. Package everything so it can run on a Windows computer without installing anything.

## 3. What the application does

| Screen | What it does |
|---|---|
| Home and Setup, Rooms, Doors and Windows, Furniture | Data entry for the project, in metric or imperial units |
| 2D Floor Plan | Plan with rooms, openings and furniture; prints to PDF |
| Elevations | Wall elevations drawn automatically from the project data |
| 3D View | Interactive 3D model |
| Cost and GST | Bill of quantities, editable rates, contingency, GST, budget check, payment schedule, Excel (CSV) export, printable quotation, AI cost review |
| Checks and AI | Geometry checks (for example a room outside the building footprint) and the AI Design Advisor |

![2D floor plan](docs/01-floor-plan.png)
![Wall elevation](docs/02-wall-elevation.png)
![Cost estimate](docs/03-cost-estimate.png)
![Checks and AI](docs/04-checks.png)
![3D view](docs/05-3d-view.png)

## 4. How the cost estimate is calculated

- **Floor and ceiling area** = room length x width.
- **Wall area** = perimeter x height, less the area of doors, windows and openings in that room.
- **Doors, windows and openings** are costed by area at a rate per square metre.
- **Furniture and fittings** are costed per item.
- **Subtotal** = sum of all line amounts (each rounded to 2 decimals).
- **Contingency** = subtotal x contingency %.
- **Taxable value** = subtotal + contingency.
- **GST** = taxable value x GST %. For a same-state supply it is split into CGST and SGST, and SGST is computed as GST minus CGST so the two always add up exactly to the GST. For an other-state supply the whole amount is IGST.
- **Grand total** = taxable value + GST. The **payment schedule** (advance, progress, handover) is a percentage split of the grand total.
- **Budget check** compares the grand total with the client budget and shows how much of it is used.

The default rates are indicative placeholders for demonstration. Replace them with actual vendor rates.

## 5. Independent verification (Python)

`tools/verify_estimate.py` reads an estimate exported from the app and recomputes every line, the subtotal, contingency, GST split, grand total, payment schedule and budget variance using exact decimal arithmetic. It reports OK or FAIL for each and exits with a non-zero code if anything differs.

```
python tools/verify_estimate.py samples/sample-cost-estimate.csv
```

I tested it on the sample file (all checks pass), on an inter-state file at a different GST rate and contingency (pass), and on copies where I deliberately changed a line amount, the grand total and the CGST (each correctly flagged).

## 6. How AI is used

The Express server in `server.ts` calls the Gemini API with role-based prompts for three features: the Design Advisor, the Smart Layout (structured JSON response with positions and reasoning) and the AI Cost Review (budget variance, rate reasonableness, GST treatment, contingency and payment-milestone risk). The API key stays on the server and is never shipped to the browser. If no key is configured, each feature returns a built-in rule-based answer, so the program still works offline. Only fictional sample data is sent to the model.

## 7. Mapping to the five days of the course

| Day | Used in this project |
|---|---|
| 1. AI concepts, prompting, confidentiality | Role and format prompts for the three AI features; server-side key; fictional data only |
| 2. Google AI Studio and Gemini | Gemini API integration with structured output and an offline fallback; charts and drawings for data visualisation |
| 3. Python | `tools/verify_estimate.py` for independent recomputation of the estimate |
| 4. Full-stack web application | React and TypeScript front end with an Express back end, run locally and packaged as a single Windows program |
| 5. Workflow automation and agentic AI | Not covered in this version. A possible extension is a workflow that emails the exported quotation automatically |

Not used: Supabase, Android app, Tally integration, n8n, offline language models.

## 8. How to run

**Windows program (no installation):** download the .exe from the link above and double-click it. Your browser opens the app. If Windows SmartScreen warns that the publisher is unknown, choose More info and then Run anyway, because the file is not code-signed. Close the black window to stop it.

**To enable live Gemini AI:** create a file named `.env` next to the .exe (or in the project folder when running from source) containing `GEMINI_API_KEY=your_key`. Without it the app uses the offline answers.

**From source (Node.js 22 or later):**

```
npm install
npm run dev
```

Then open http://localhost:3000.

**Rebuild the Windows program:** `npm run build:exe` (see `scripts/build-exe.mjs`).

## 9. Data, confidentiality and limitations

- All project data, names and amounts in this repository are fictional sample data. No client data is included.
- Rates are indicative and not market quotations.
- GST is applied at one rate on the whole taxable value. Real interior work may combine works-contract services and supply of goods at different rates and HSN codes, so the correct treatment must be confirmed before issuing an invoice.
- The 3D and 2D drawings are for planning and are not construction drawings.
- The Windows program is not code-signed.
- AI output is advice to be reviewed by a professional, not a substitute for judgement.

## 10. Technology

React 19, TypeScript, Vite, Tailwind CSS, three.js, Express, Google Gemini API (`@google/genai`), Python 3 (standard library only).

## 11. Development approach

The first version of the application was generated in Google AI Studio. It was then refined with AI assistance (Claude): fixing build and path errors, adding autosave and project import, replacing hard-coded elevations with drawings generated from project data, adding the Cost and GST module, the Python verifier, the Windows packaging and this documentation. The author directed the scope and reviewed the outputs.
