# Research digest — Gemini answers to `RESEARCH_PROMPTS.md`

Source: a 13-turn Gemini transcript supplied by the owner on 2026-12-05 (private copy at
`Target/research/gemini-tallyprime-7.2-transcript.md`, git-ignored).

## How far it can be trusted

**Secondary and unverified.** The researcher had no running TallyPrime: every screenshot, colour,
font, build string and verbatim error message is marked "not observed", and the XML payloads are
written from documentation, not exported by Tally. Citations were not re-checked in this repository.
Use it to plan and to know what to look for. Never use it to claim parity.

## What it does not unblock

| Blocked item | Still needed |
|---|---|
| M4 import writes (DEC-010) | a real **Export Data** XML (All Masters + Vouchers) written by TallyPrime |
| M5 pixel parity | screenshots of the running target in `Target/screenshots/` |
| Exact validation text | observation of the running target |

## Leads worth verifying (documented claims, not facts)

| Lead | Relevance here | How to verify |
|---|---|---|
| Gateway letters: `C` Create, `A` Alter, `H` Chart of Accounts, `V` Vouchers, `K` Day Book, `N` Banking, `B` Balance Sheet, `P` P&L | our shell binds `K` to the company menu and does not bind `H`/`B`/`P`; menu underlines should match what keys do | press each key in the Gateway |
| `Alt+K` Company menu, `Alt+G` Go To, `Alt+F2` period, `F2` date | period change is not built | live check |
| Voucher keys `F4`–`F9` Contra/Payment/Receipt/Journal/Sales/Purchase, `F10` others, `Ctrl+A` accept | shape of the future voucher entry screen | live check |
| `Ctrl+B` Basis of Values, `Ctrl+H` Change View | our right rail labels these `B:`/`H:` (disabled) | live check |
| XML: `PARENT`, `OPENINGBALANCE` (negative = debit), `ISBILLWISEON`, `BILLCREDITPERIOD`, `ALLLEDGERENTRIES.LIST`, `ALLINVENTORYENTRIES.LIST`, `BATCHALLOCATIONS.LIST`, `BILLALLOCATIONS.LIST`, `BILLTYPE` = `Agst Ref`, `ISCANCELLED`, `ISPOSTDATED` | candidate mapping for the M4 write service; note our stored sign is positive = debit | compare with a real export |
| Report `F12` options and column headers for ten reports (transcript turn 7) | report screen backlog | live check |
| Educational mode accepts voucher dates 1st, 2nd and 31st only | tells the owner which dates to use when capturing evidence without a licence | try in TallyPrime |
| Offline exports possible without connected services (GST JSON, e-invoice/e-way JSON; turn 10) | offline rung for statutory features | check each export menu |

## Kept as unverified

Tier/TSS commercial facts (turn 9), `.900` file names (turn 13; we never parse them, DEC-003) and
print layout descriptions (turns 11–12).

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
