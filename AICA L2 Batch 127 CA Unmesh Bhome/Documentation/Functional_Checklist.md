# Functional coverage and acceptance checklist

CA Unmesh Bhome | ICAI Membership No. 125660 | AICA Level II, Batch 127 | Muscat, Oman | Build #7 | 30 November 2026

| Module | Evidence / current status |
|---|---|
| Seed data (80 proposals, 10 clients, 3 groups, 20 additional contacts, seven accounts) | Regression pass |
| Authentication / role-scoped navigation | Regression pass |
| Dashboard and manager/group filters | Regression pass (HTTP) |
| Client master / KYC | Regression pass |
| Create no-file intake, commercial save, original submission, revision, outcome | Regression pass (HTTP) |
| Inactivity approval and reminders | Regression pass |
| Record lock and restricted junior access | Regression pass; extended UI heartbeat pending |
| CSV/XLSX/PDF export and report metadata | Regression pass + actual customised filtered exports |
| Ticker and embedded assets | Regression pass (HTTP) |
| Financial calculations | Regression pass |
| Optional multi-file document upload with metadata | In source; manual browser verification pending |
| Competitor intelligence across revisions | In source; manual browser verification pending |
| Advanced filters, sortable/customisable columns, saved browser view | In source; filtered HTTP export tested; UI UAT pending |
| PNG preview, clipboard and email | Browser dependent; UAT pending |
| Bulk import, enterprise controls, advanced renewals, full backup restoration | Deferred / incomplete |

## Owner's final manual acceptance checks
- [ ] Start from clean copied folder; check admin login and dashboard.
- [ ] Create proposal with no attachment or amount; commercial screen opens.
- [ ] Enter partial costs, then financial numbers; save, reopen and confirm persistence.
- [ ] Upload two fictional documents under email/RFP/Other; test received date and description.
- [ ] Record submission, R1 and competitor details; confirm historic R0 remains.
- [ ] Verify manager workload; test partner/manager/junior scope and edit access in two browser profiles.
- [ ] Add discussion, custom reminder, snooze and request inactivity; approve and reactivate.
- [ ] Filter report by audit, date, client, group, competitor and fee; choose columns and compare CSV/PDF/Excel output.
- [ ] Screenshot preview and email fallback; ensure confidential fields not inadvertently shared.
- [ ] Record face and technical demonstration; verify video sharing link.
- [ ] Confirm correct GitHub repository, public-folder contents and submission form.
