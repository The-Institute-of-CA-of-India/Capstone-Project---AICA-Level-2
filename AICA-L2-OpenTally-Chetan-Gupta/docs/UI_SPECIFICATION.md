# UI specification — OpenTally

**Observation status: NO SCREENSHOTS CAPTURED YET.** TallyPrime has never been running in this
session. Nothing here is measured from a screenshot. In addition to the recon list below, the user
supplied a **written UI directive** (2026-12-04) with exact values; it is recorded as a specification
from the user, not as observation, and pixel comparison (M5-17) is still blocked.

## User-supplied text directive (2026-12-04) — implemented in `apps/desktop/renderer/styles.css`

| Token | Value | Use |
|---|---|---|
| Navbar | `#1B365D` | top bar; open trigger `#000000` |
| Context bar | `#8AB8E6` | view title / company name strip |
| Workspace | `#FFFFFF` | canvas |
| Floating surface | `#E3EFFB`, border `#8BB5DF` | menus, overlays |
| Overlay header | `#2864AE` | floating title bars |
| Selection | `#F8C133` | active row / menu item |
| Submenu trail | `#FCE39C` | parent trail |
| Active field | `#FCE6A8`, border `#3A75C4` | form inputs |
| Search pill | `#EBF3FC`, border `#9EC0E6` | find box |
| Key rail | `#DCE9F7`, border `#B5CCE4` | right rail |
| Cells | `#FFFFFF`, border `#B8CCE4`; disabled `#F2F6FB`/`#9AA8B8` | rail and bottom bar |
| Scrim | `rgba(155,165,175,0.58)` | modal dimming |
| Hotkey | `#1D5BA6`; headers `#5A82B0`; rules `#C6D9EC`/`#D0DFEF` | text |
| Type | `Segoe UI, Tahoma, Arial`, 12 px/18 px, 11.5 px titles, 10.5 px headers, radius 0 | all surfaces |

**Implemented from the directive (M5-16):** 4-zone shell (52 px navbar, 20 px context bar, 132 px
right rail, 22 px bottom bar), zero radius, underlined navbar keys, blue mnemonic letters in the
Gateway menu, arrow/Enter cursor on the Gateway menu, Alt+F search focus, K/F3/Alt+C/Alt+F3 company
menu, F1 help, and registry-backed screens: Gateway of Tally (split view), Chart of Accounts, Day Book, Trial Balance,
Balance Sheet, Profit & Loss, Stock Summary.

**Known deviations (deliberate):** our own wordmark and icon (no Tally artwork/fonts), the find box
filters the company list (global master search is not built), the Windows frame keeps the native
title bar and system buttons (no fake window controls), and every screen that does not exist is
shown disabled with a reason instead of pretending to work.

## What is verified about the target UI (environment only)

- The application is a 32-bit Windows desktop program (`tally.exe`, 18.5 MB) that reads
  `Width=1920`, `Height=1080`, `ComfortView=Bright`, `ShowBtmToolbar=Yes` from `tally.ini`.
- Infrastructure switches that change the UI/complexity: `ShowDashboardOnCompanyLoad=No` here,
  `EnableOptimizedReportsLoading=Yes`, `EnableOptimizedCmpLoading=Yes`, `User TDL=Yes`.
- The install ships one language dictionary (`lang\0000arabic.dct`), so a non-English UI is a real
  configuration axis, not a hypothetical one.

## Interaction model (to be verified key by key)

TallyPrime is keyboard-first. The following key map is **the publicly known convention**, recorded
here as the hypothesis to test — every row must be confirmed against the running app before it is
implemented:

| Key | Hypothesised behaviour | In our build | Against target |
|---|---|---|---|
| F2 | change date / period | not implemented | no |
| F3 | select company | implemented (company menu) | no |
| Alt+C / Alt+F3 | company menu | implemented + tested + journey | no |
| Alt+F | find / search focus | implemented + tested + journey | no |
| Alt+F12 | filter | deliberately unregistered (no filter UI) | no |
| F11 | company features | not implemented | no |
| F12 | configure current screen | not implemented (footer shows it: known gap) | no |
| F1 | help | implemented (shortcut/unavailable panel) | no |
| Esc | back one screen / close panel | implemented + journey | no |
| Enter | select / drill down | implemented on Gateway menu | no |
| PgUp / PgDn | page lists | not implemented | no |
| Ctrl+N | calculator | not implemented | no |

Matchers live in `apps/desktop/renderer/keys.ts` and are unit-tested (`test/keys.test.ts`); the live
journey dispatches Alt+F, Alt+C and Alt+F3 and asserts focus/overlay. "Against target" stays no until
the target is captured (see `docs/RESEARCH_PROMPTS.md`).

## Screens to capture (release-1 recon list)

Capture each at 1920×1080 (the configured size) and at 1366×768 to expose layout behaviour. Put files
in `Target/screenshots/` with the pattern `NN-<screen>-<viewport>.png`.

| # | Screen | What to record |
|---|---|---|
| 01 | Gateway of Tally (company loaded) | menu items, order, right/bottom bars, info panel fields |
| 02 | Company creation form | every field, labels, required markers, validation messages |
| 03 | Create Ledger | field order, dropdowns, GST/banking sections, "More details" behaviour |
| 04 | Create Stock Item | tabs/sections, units, GST/HSN, opening balance |
| 05 | Sales voucher — item mode | header fields, item grid columns, tax lines, totals, shortcuts shown |
| 06 | Sales voucher — accounting mode | how it differs from item mode |
| 07 | Payment voucher | bank/cheque fields |
| 08 | Balance Sheet | columns, grouping, drill cue, period control, F12 panel |
| 09 | Profit & Loss | same |
| 10 | Trial Balance | columns and totals row |
| 11 | Day Book | columns, filter row |
| 12 | Ledger voucher screen | opening/closing presentation |
| 13 | Stock Summary | columns, valuation display |
| 14 | Error/validation dialog | exact wording and placement |
| 15 | Calculator | size, position, keys |
| 16 | Print preview of an invoice | page furniture, but **do not copy** artwork |

## Design tokens

The palette and type scale above come from the user's written directive and are already in
`apps/desktop/renderer/styles.css`. Per-screen measurements that the directive does not pin down
(row heights beyond the rail, table padding, scrollbar style, focus ring) still need screenshots:
record them here with the screenshot file that justified each value before changing the CSS.

**Rule:** do not guess a value beyond the directive. If it is neither specified nor captured, it is
not specified.

## Our own identity

We do not copy Tally's artwork, icons, fonts or invoice layouts. Layout proportions and interaction
behaviour are reproduced; visual assets are ours (open-licensed icons and fonts, documented in
`ATTRIBUTION.md` when they are added).

---

© 2026 CA Chetan Gupta. All rights reserved. No copying or use without written permission — see `LICENSE`.
