# Observed tests — original V9 prototype

Participant supplied results from live application and SQL editor; educational derivative not deployed or independently retested.

- 28/28 public tables had RLS enabled; anon had no SELECT, INSERT, UPDATE or DELETE table grants.
- 39 function permission records reviewed; no anon business RPC execution. Exception `rls_auto_enable` is an event-trigger function, not a normal RPC. 38 non-event functions exported.
- 34 authenticated role-based table policies reviewed. Active user helpers use `auth.uid()` and active profile. Role-specific RPC enforcement is not comprehensively tested.
- 16 views: no anonymous SELECT; 13 security invoker, 3 special views with explicit role filters. Simulated authenticated identity without active profile returned null role and zero records for attendance employee directory, technician transactions and technician stock.
- 28 Nov 2026: Gemini `gemini-3.5-flash-lite` re-scan after credential rotation returned DEMO-YARN-001, 100 kg at 360, taxable value 36000, illustrative IGST 1800, grand total 37800. Missing GSTIN and synthetic warning correctly surfaced. Draft not saved or posted. UI disabled posting because verified sample/opening stock check did not pass; prior posting already completed. This message alone is not evidence of duplicate constraint execution.
- Earlier approved synthetic purchase: Dr raw materials 36000; Dr simulated recoverable GST 1800; Cr supplier payable 37800. Black yarn 30 kg at 265 -> 130 kg at 338.0769; closing stock value 43950. Net trial balance debit and credit each 4483850. See examples/verified_balances.csv. Dates 30 Nov and 1 Dec 2026 are simulated.
- Duplicate supplier/invoice control previously exercised separately. Same-key retry not separately verified.

## Remaining limitations
Legacy authentication fallback in some non-demo RPCs (e.g. sales); direct INSERT of calculated balances not comprehensively tested; authorized-role API tests, view nesting, storage security, rate limiting, output schema validation and full production audit pending. Native APK, generalized invoice posting, payroll, manufacturing costing and real GST compliance not demonstrated. No actual GST credit or payment permitted for example.


## V9.1 mobile authentication
On 28 November 2026 the participant reported successful Android browser login through the original AI Studio application after an administrative password update, a successful fresh Supabase password grant and global refresh-session revocation. This does not establish that the sanitized derivative has been built or tested.
