# Testing and Validation

## 1. Automated test suite

Run with `python -m pytest -v`, or `run.bat test` on Windows. The full output is in `sample_outputs/test_results.txt`.

**Result (v1.0.1): 64 tests, 64 passed, 0 failed.** These are the 42 original tests plus 22 new tests for the
OpenAI provider and retries. Executed on Python 3.13, pytest 9.1.

| Area (requirement) | Test file / tests | What is verified |
|---|---|---|
| Valid ledger uploads | `test_upload_validation.py`: `test_valid_csv_upload`, `test_valid_xlsx_upload`, `test_flexible_column_mapping` | CSV and XLSX read; all 504 demo rows valid; synonyms map `Txn Date`, `Vch No`, `Dr Amount`, etc. |
| Amount parsing | `test_parse_amount` (6 cases) | `1,23,456.50`, `(500)`, blank, `₹ 2,000`, text, and negative numbers |
| Invalid / incomplete uploads | `test_unsupported_and_empty_files`, `test_missing_required_columns`, `test_duplicate_source_mapping_rejected`, `test_bad_rows_excluded_with_warnings`, `test_mostly_invalid_file_fails`, `test_optional_columns_unmapped_skip_checks` | Wrong file type, empty file, header-only file, unmapped required fields, one column mapped twice, unreadable dates and amounts, a file more than 50% invalid, and optional columns missing |
| Duplicate detection | `test_exception_engine.py`: `test_duplicate_detection` | A 3-entry group flags only the 2nd and 3rd entries; party matching is case- and space-insensitive; a different date or a 1-paisa difference is not a duplicate |
| Exception identification | `test_individual_rules`, `test_demo_matches_expected_results_exactly`, `test_every_category_present_in_demo`, `test_thresholds_are_configurable`, `test_risk_classification_escalates_at_materiality`, `test_finding_fields_complete` | Each of the 10 rules fires precisely; the demo output equals the expected-results file; thresholds and enabled checks work; risk escalates at materiality |
| Financial exposure | `test_exposure_not_double_counted`, `test_demo_summary_metrics` | 1 transaction with 3 flags gives 3 exceptions and exposure of INR 2,50,000, not 7,50,000; demo exposure equals the expected-file sum per unique row |
| Privacy masking | `test_privacy_ai.py`: `test_scrub_identifiers`, `test_party_masker_consistent_and_reversible`, `test_payload_masks_parties_and_excludes_narrations`, `test_payload_with_authorised_narrations_is_scrubbed` | PAN, GSTIN, e-mail, phone, account number and IFSC are removed; no party name, narration or voucher number appears in the payload |
| API failure handling | `test_api_failure_raises_and_never_fabricates` (network, auth, quota), `test_malformed_ai_response_rejected` (empty, non-JSON, missing keys), `test_missing_api_key`, `test_successful_ai_call_with_mock`, `test_hallucination_guard`, `test_offline_mode_clearly_labelled` | Each failure raises `AIServiceError` and no content is produced; prompts and JSON mode are sent correctly; the guard catches a fake ID, a fake figure and a "Section" citation; offline output is labelled NOT AI-generated |
| OpenAI integration (v1.0.1) | `test_providers_retry.py`: `test_openai_success_structured_output`, `test_openai_payload_contains_no_party_names`, `test_openai_malformed_response_rejected` (3), `test_openai_auth_error_not_retried`, `test_openai_missing_key`, `test_offline_provider_never_calls_api`, `test_env_configuration` | System prompt, JSON mode and masked payload are sent; no party names are transmitted; bad responses are rejected; an invalid key fails without retry; `OPENAI_API_KEY` and `OPENAI_MODEL` are read from the environment; Offline Mode never calls an API |
| Automatic retries (v1.0.1) | `test_transient_classification` (9 cases), `test_retry_recovers_from_503_gemini`, `test_retry_recovers_openai_rate_limit`, `test_retries_are_limited`, `test_call_with_retries_returns_attempt_count` | 503, 429, 5xx, timeouts and connection errors are retried and 400/401 are not; two 503s then success gives 3 calls with 2 s and 4 s waits; retries stop after 3 attempts with a clear message |
| Excel generation | `test_reports.py`: `test_excel_without_ai`, `test_excel_with_offline_and_review_status`, `test_reports_handle_no_findings` | 5 sheets in the required order; the register has 57 rows; review status and remarks are exported; the offline label is present |
| PDF generation | `test_pdf_generation`, `test_reports_handle_no_findings` | Valid PDF with and without AI content (including special characters `<&>`); a report is produced even with zero findings |

The Gemini and OpenAI APIs are **mocked** in the tests, so no network access or key is needed. A live call should be
checked manually (see section 3). In addition, the real OpenAI SDK path was exercised with a dummy key from a network
without OpenAI access. It made 3 attempts in about 7 seconds and then showed a clear error, with no content generated.

## 2. Validation against the synthetic dataset

`sample_data/demo_ledger.csv` contains 504 transactions for a fictional entity. Clean rows are generated so that they
cannot trigger any rule: weekdays only, inside the period, non-round amounts, amounts within the ledger's range,
narrations present and no keywords. Exceptions are then injected deliberately and listed in
`sample_data/expected_results.csv`.

| Category | Planted | Detected |
|---|---|---|
| Potential duplicate | 4 | 4 |
| Missing narration | 7 | 7 |
| Missing voucher number | 6 | 6 |
| Unusually large for ledger | 8 | 8 |
| Round-number amount | 8 | 8 |
| Weekend transaction | 8 | 8 |
| Potential personal expense | 6 | 6 |
| Negative amount | 3 | 3 |
| Both Dr and Cr | 3 | 3 |
| Outside period | 4 | 4 |
| **Total** | **57 on 49 transactions** | **57 (0 missing, 0 extra)** |

Demo KPIs:

- Total value: INR 2,37,09,337.39
- High-risk exceptions: 24
- Unique exposure: INR 21,91,767.65
- Gross flagged amount before de-duplication: INR 33,61,668.95
- Transactions with more than one flag: 6

## 3. Manual / UI test checklist

UI checks performed:

| # | Step | Expected | Result |
|---|---|---|---|
| 1 | Launch the app | Header, stepper and tabs render | Pass |
| 2 | Load demonstration data | Preview and mapping appear; stepper shows Upload and Validate done | Pass |
| 3 | Validate tab | 504 rows received and analysed, 0 excluded | Pass |
| 4 | Analyse tab | 6 KPIs, 2 charts, register with 57 findings | Pass |
| 5 | Change a status in the register | Status persists; progress bar updates | Pass (logic) |
| 6 | AI Review without a key | AI button disabled; offline button works; NOT AI-generated badge shown | Pass |
| 7 | Export | Excel and PDF download | Pass |
| 8 | Page exceptions or console errors | None | Pass (automated browser check) |
| 9 | Sidebar → AI provider = OpenAI | OpenAI key field, model `gpt-5.4-mini`, consent text names OpenAI | Pass |
| 10 | Sidebar → AI provider = Offline Mode | AI button disabled; offline output labelled NOT AI-generated | Pass |

The Playwright screenshots are in `sample_outputs/screenshots/`.

**Live AI check (to perform with your own key, for each provider you use):**

1. Put the key in `.env` and select the provider in the sidebar.
2. Tick consent and click **Generate AI interpretation**.
3. Confirm that the badge reads "AI-generated interpretation (OpenAI - ...)" or "(Google Gemini - ...)".
4. Check the hallucination-guard line.
5. Spot-check that every figure quoted appears in the dashboard.
6. Disconnect from the network and retry. A clear error should appear, and no content should be generated.

## 4. Known limitations of testing

- Neither live API returned a successful response in the automated suite. Behaviour is verified with mocks that use the SDK's
  interface.
- The tests use synthetic data. Real ledgers may have formats (for example multi-line Tally exports or merged headers)
  that need preprocessing.
