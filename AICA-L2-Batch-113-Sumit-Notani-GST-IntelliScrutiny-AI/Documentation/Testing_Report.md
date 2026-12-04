# Testing Report – GST IntelliScrutiny AI v3.0

## 1. Summary of test categories
| Category | Status | Evidence |
|---|---|---|
| Automated tests (pytest) | **Performed – 48 passed, 0 failed** (02-12-2026, Linux build workspace, Python 3.13) | `test_results.txt` |
| Simulated API tests (fake HTTP responses) | **Performed – included in the 47** | tests prefixed `test_gemini_*`, `test_ai_*` |
| UI smoke test (each of the 8 pages executed with a Streamlit stub) | **Performed – passed** | `test_every_page_renders_without_error` |
| Live Gemini API tests | **Not yet performed.** The build workspace had no API key and no internet access to Google | To be done on your PC (Acceptance checklist items 5–7, 10) |
| Real Streamlit UI on Windows | **Not yet performed.** Streamlit is not installed in the build workspace | Acceptance checklist items 1–4, 8–15 |
| User acceptance tests | **Not yet performed** | `Acceptance_Checklist.txt` |

No accuracy percentages, time savings or performance benchmarks are claimed.

## 2. Automated tests mapped to the required areas
| Required area | Test(s) | Result |
|---|---|---|
| 1 Mathematical reconciliation accuracy | `test_category_figures_match_case_study`, `test_headwise_unresolved`, `test_decimal_precision`, `test_zero_discrepancy_handled`, `test_favourable_difference_not_adverse` | Pass |
| 2 Aggregate totals | `test_aggregate_totals_and_percentages` (₹2,35,000 / ₹2,10,000 / ₹25,000 / 89.36% / 10.64%) | Pass |
| 3 Duplicate detection | `test_duplicate_record_id_rejected`, `test_duplicate_adjustment_not_counted_twice` | Pass |
| 4 Missing evidence detection | `test_missing_evidence_flagged_and_not_counted`, `test_pending_status_not_counted`, `test_excess_adjustment_flagged` | Pass |
| 5 Invalid numeric input | `test_invalid_number_rejected` (×4), `test_invalid_row_excluded_and_flagged`, `test_indian_format_and_negative_adjustment`, `test_missing_columns_and_fields`, `test_excel_input_supported` | Pass |
| 6 FY-based legal retrieval | `test_fy_parsing`, `test_74A_excluded_for_fy_2023_24_and_73_excluded_for_2024_25`, `test_gstr2b_regime_warning_for_old_year`, `test_retrieval_relevance` | Pass |
| 7 Invalid PDF rejection | `test_invalid_pdf_rejected`, `test_scanned_pdf_detected` | Pass |
| 8 Sample notice extraction | `test_sample_notice_extraction`, `test_offline_extract_does_not_invent`, `test_masking_roundtrip` | Pass |
| 9 Excel formula injection | `test_safe_cell`, `test_xlsx_export_neutralises_formula` | Pass |
| 10 Mandatory draft disclaimer | `test_offline_reply_has_disclaimer_and_unresolved`, `test_untraceable_amount_detected`, `test_risky_phrases_flagged` | Pass |
| 11 Word and PDF export | `test_docx_and_pdf_exports` | Pass |
| 12 Gemini integration (simulated) | `test_gemini_success_and_request_shape`, `test_gemini_error_mapping` (×6: invalid key, quota, model unavailable, server, empty, non-JSON), `test_gemini_timeout_network_and_no_key`, `test_gemini_invalid_json`, `test_ai_notice_analysis_masks_and_restores`, `test_ai_reply_labelled_and_unmasked`, `test_legal_research_falls_back_offline_on_api_error` | Pass |

## 3. Environment notes
* PDF extraction in the build workspace used the **pypdf** fallback because PyMuPDF was not installed. On your PC, `install.bat` installs PyMuPDF and the app uses it first.
* Plotly charts were exercised through a stub. The real rendering is to be verified in UAT.

## 4. How to re-run on your PC
`Application\run_tests.bat`, or from the project root: `python -m pytest Tests -v`.

## 5. Defects found and fixed during development
| Defect | Fix |
|---|---|
| The Rupee symbol does not render in the standard PDF fonts | PDF report uses "Rs." |
| Offline extraction missed label/value pairs printed on separate lines | Separator pattern accepts a colon/dash or a new line |
| Table figures merged into allegation text; a trailing year was cut off | Splitting limited to comma-formatted amount sequences |
| Reply editor text could be lost when navigating between pages (Streamlit widget state) | Draft stored separately in session state with a versioned widget key |
| UAT (03-12-2026): `gemini-2.5-flash` refused for a new API key ("model not available") | Default changed to `gemini-3.5-flash-lite` (tested live); model list updated; clearer error message |
| UAT: port 8501 still held by an earlier run, so the app would not restart | `run_app.bat` now detects a running copy and offers Restart / Open |
| UAT: PyMuPDF "fitz is deprecated" console warning | Uses `import pymupdf` (falls back to `fitz` on old versions) |
| UAT: checker flagged the honest sentence "have not been fully explained" as risky | Negated phrases are no longer flagged (new test `test_negated_phrase_not_flagged`) |
| UAT: clearing the API key did not switch the sidebar to offline mode (change not committed / browser re-fill) | Key field now keyed and protected from password-manager autofill; new **Clear key – switch to offline mode** button; sidebar refreshes on change |
| UAT: AI text showed raw `**` Markdown and hid tags such as `<draft>` | AI outputs rendered as Markdown in a bordered box; HTML in AI text is escaped, not interpreted |

## 6. Live / UAT results
To be recorded by the participant in `Acceptance_Checklist.txt` after testing on Windows. Update this section with the date and outcome.
