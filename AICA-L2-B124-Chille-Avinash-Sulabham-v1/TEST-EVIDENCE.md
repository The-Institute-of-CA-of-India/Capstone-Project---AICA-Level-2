# Sulabham v1 test evidence

This release contains synthetic demo inputs and automated tests. The live-test summary uses counts and observed outcomes. Member identities, credentials, real UDINs, and original ICAI reports are excluded from this submission.

## Reproduce the demo

1. Open **Start Sulabham.cmd**, choose **S**, and keep the launcher window open.
2. Open the [local administrator console](http://127.0.0.1:8793/) and create a demo administrator.
3. Open the [local member portal](http://127.0.0.1:8792/) in a separate browser window. Register a fictitious member, approve the account in the administrator console, and assign a request PIN.
4. Sign in as the member and choose **Use sample UDINs**. Enter the request PIN, submit, and check the results in **My Requests**.

| Synthetic UDIN | Expected demo result |
| --- | --- |
| `99000000SAMPLE0001` | Verified |
| `99000000SAMPLE0002` | Revoked |
| `99000000SAMPLE0003` | Not Found |
| `99000000SAMPLE0004` | Verification Failed |

For a cross-account check, approve a second fictitious member and submit `99000000SAMPLE0001` again. The second member should see **Previously Verified**, the original date, and the illustrative turnover and net worth. The first member’s request and evidence should remain inaccessible to the second account.

## Automated tests

From the release folder in PowerShell, run:

```powershell
& './runtime/node.exe' --test --test-force-exit
```

The tests in [test/version2.test.mjs](test/version2.test.mjs) cover these cases.

| Test case | What it verifies |
| --- | --- |
| Accounts and request privacy | Registration, administrator approval, personal and request PINs, credential changes, request ownership, and reuse of saved tender figures in a member’s own results and downloads. |
| Tender figures | Explicit turnover and net worth, financial periods, denominations, and shareholders’ funds as labelled in the report. Unrelated text is excluded from shared figures. |
| Administrator recovery | A four-digit PIN can reset the password on the local console. Failed attempts trigger a lockout that survives a restart. |
| Result review | The importer matches explicit ICAI outcomes. Publication rolls back if a selected row is invalid or the batch has changed. |
| Automatic publication and retry | Single results and partial bulk results are matched to the correct batch. Omitted UDINs are marked **Not verified** and can be submitted again in a new request. |
| Reuse of successful verification | A saved successful result remains reusable past the former expiry period and retains the original verification date. |
| Batch handoff | In a simulated 11-UDIN run, the next batch waits for publication and the configured interval. A result that needs review pauses the run. |

## Live pilot observations

| Scenario | Observed result |
| --- | --- |
| Remote member access | An invited Android user opened the private member portal after resolving a phone DNS issue. |
| Bulk verification | Sulabham saved the ICAI report, published both matched results from a two-UDIN run, and delivered them to the member portal. |
| Partial bulk verification | ICAI returned 8 of 10 results. Sulabham published 8 as **Verified** and 2 as **Not verified**. |
| Single verification | ICAI returned a success confirmation. The shorter wording was added to Selenium’s recognition rules and verified in a local browser test. The live confirmation was acknowledged, and Sulabham delivered the verified result without repeating the ICAI lookup. |

The live portal snapshot taken on **28 December 2026** recorded **4 active member accounts**, **8 submitted requests**, and **35 request items**. Those items included **30 Verified**, **2 Previously Verified**, and **3 Not verified**. There were **31 recorded checks** in verification history and zero pending jobs or undelivered results at the time of the snapshot. Multiple requests can include the same UDIN, so the number of request items can exceed the number of distinct documents.
