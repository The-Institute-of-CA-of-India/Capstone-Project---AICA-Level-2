# Sample documents

Synthetic, fictional test inputs for InsureGuard. **No real insurer, insured, broker,
policy or address is used.** Each PDF carries a "SPECIMEN" banner and running header.

## Property policy wordings

Three versions of one fictional Industrial All Risks (property) policy, written by
`generate_policy_wordings.py` (needs `reportlab`). Re-running the script produces
byte-identical files.

```powershell
python samples/generate_policy_wordings.py
```

| File | Policy number | Wording | Period |
| --- | --- | --- | --- |
| `property_policy_2025-26.pdf` | IG/PAR/2025-26/0101 | 2025-26 v1 (base) | 1 Apr 2025 – 31 Mar 2026 |
| `property_policy_2024-25.pdf` | IG/PAR/2024-25/0101 | 2024-25 v1 (prior year) | 1 Apr 2024 – 31 Mar 2025 |
| `property_policy_2025-26_variant.pdf` | IG/PAR/2025-26/0101 | 2025-26 v2 (Option B) | 1 Apr 2025 – 31 Mar 2026 |

Parties (all fictional): insured **Veltora Refining & Terminals Pvt Ltd**; lead insurer
**Saptarishi General Insurance Co. Ltd** (40%), followers Kestrel General Insurance Ltd (30%)
and Nilgiri General Assurance Co. Ltd (30%); broker Lighthouse Insurance Brokers Pvt Ltd.

### Layout (same in all three files)

Every file is 5 pages. Clauses are numbered `section.clause`, and each page footer
shows the policy number, wording version and `Page X of 5`.

| Page | Section | Clauses |
| --- | --- | --- |
| 1 | 1. Schedule: policy number, insured, insurers, broker, period, locations, sum insured, deductible, premium, claim notification period, jurisdiction | 1.1 – 1.11 |
| 2 | 2. Insuring clause · 3. Sub-limits | 2.1 – 2.4, 3.1 – 3.8 |
| 3 | 4. Exclusions (4.4 is fire and explosion) | 4.1 – 4.12 |
| 4 | 5. Warranties · 6. General conditions | 5.1 – 5.5, 6.1 – 6.10 |
| 5 | 7. Claims procedure (7.1 is notification) | 7.1 – 7.6 |

### Key values (answer key for extraction)

| Field | Clause, page | 2025-26 v1 | 2024-25 v1 | 2025-26 v2 (Option B) |
| --- | --- | --- | --- | --- |
| Total sum insured | 1.7, p.1 | INR 12,500 crore | INR 11,800 crore | INR 12,500 crore |
| Deductible (each and every loss) | 1.8, p.1 | INR 25 crore | INR 25 crore | **INR 40 crore** |
| Net premium | 1.9, p.1 | INR 18.75 crore (1.50‰) | INR 18.88 crore (1.60‰) | INR 18.75 crore (1.50‰) |
| Claim notification period | 1.10, p.1 and 7.1, p.5 | 30 days | 30 days | **14 days** |
| Earthquake sub-limit | 3.1, p.2 | INR 2,500 crore aggregate | INR 2,000 crore aggregate | INR 2,500 crore aggregate |
| STFI sub-limit | 3.2, p.2 | INR 3,000 crore any one loss | same | same |
| Fire and explosion exclusion | 4.4, p.3 | broad | broad | **narrower** |

### Expected differences

**2025-26 v1 against 2024-25 v1 (renewal):** policy number and period; sum insured per item
(buildings 2,050 → 2,150, plant and machinery 8,400 → 8,900, stocks 1,350 → 1,450; total
11,800 → 12,500 crore); premium rate 1.60‰ → 1.50‰ (net premium 18.88 → 18.75 crore);
earthquake sub-limit 2,000 → 2,500 crore. Everything else is word-for-word the same.

**2025-26 v2 (Option B) against 2025-26 v1:** only these four clauses differ (plus the
version label and a note under the title):

| Clause | v1 | v2 (Option B) |
| --- | --- | --- |
| 1.8 Deductible | INR 25 crore | INR 40 crore |
| 1.10 Claim notification period | 30 days | 14 days |
| 7.1 Notification | within 30 days | within 14 days |
| 4.4 Fire and explosion | Excludes boiler / pressure-vessel explosion **and any resulting fire or explosion damage to other property**, and any loss from heating, fermentation or spontaneous combustion **with the fire so caused and resulting damage to other property**. | Excludes only damage to **the vessel itself** from its own explosion, and only **the part of the property** that itself ferments, heats or combusts. Resulting fire or explosion damage to other property is expressly **not** excluded. |

Two smaller differences inside 4.4 are also real and a good comparison should report them: (a) no longer names **pipelines** among the pressure apparatus, and (b) no longer excludes loss from the property **undergoing a heating or drying process**. Both widen cover.

"Narrower" here means the exclusion takes away less cover, so Option B is broader on
fire and explosion but carries a higher deductible and a shorter notification period.
The premium is deliberately left unchanged so that only these three requested changes
show up in a comparison.
