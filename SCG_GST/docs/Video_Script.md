# GST SMART RECON
## Demonstration video script | Approx. 4 minutes
CA Suresh Chandra Gupta | ICAI AICA Level 2 Batch 82

## 0:00 - 0:35 | Introduction
Show the title screen. Say: "I am CA Suresh Chandra Gupta, Batch 82 of AICA Level 2. My individual capstone is GST SMART RECON. It addresses the repetitive task of matching GSTR-2B with the purchase register. The application is designed to work locally using Python and Tkinter. It requires no AI service or internet during reconciliation. I used AI assistance in development and reviewed the workflow."

## 0:35 - 1:10 | Input and mapping
Show the dummy purchase register and GSTR-2B spreadsheet; emphasise that the data is fictional. Demonstrate Import Purchase Register, select the sheet/header row and inspect the mappings. Do the same for GSTR-2B, or load the sample quickly. Explain that the application accepts prepared invoice-level XLSX or CSV data.

## 1:10 - 2:00 | Reconciliation and dashboard
Click Reconcile with default tolerance INR 1 per component, zero days, 85% similarity. Say: "The sample has 16 purchase rows and 14 GSTR-2B rows. They appear in 19 result records, including six exact matches and one within tolerance. Other statuses include amount/date mismatch, approximate suggestion, missing records, duplicate, invalid data and amendment review." Show the dashboard and known tax totals. Explain that one invalid tax cell is excluded; known tax is not a definitive eligible ITC amount.

## 2:00 - 2:40 | Exception review
Filter Suggested match, double-click and show source row references and amounts. Approve only the fictional example after checking, with the note "Demo only - fictional invoice reference checked". Show PR-only, duplicate and amendment review, and point out RCM/ITC review flags. Say: "Suggestions require human judgment, and amendments are reviewed rather than automatically netted."

## 2:40 - 3:25 | Reports
Open Supplier summary. Export Excel and PDF and show the actual files. In Excel, show Tax summary, All results, Supplier follow-up, and Review decisions. In PDF, show summary and invoice references. Say: "All reports remain local, and the original source rows are traceable."

## 3:25 - 4:00 | Learning and conclusion
Say: "This project applies AICA learning on structured prompting, data visualization, Python desktop applications, modular design and workflow automation. The application is a review tool, not a legal determination of ITC. It uses deterministic matching rules; some formats and amendment histories need manual preparation. The automated engine tests passed, and I will confirm the Windows demonstration before submission. Thank you."
Before recording, validate the local GUI and update the statement to reflect only tests actually performed. Save genuine screenshots using the dummy data, record a short MP4 with your screen recorder, upload it yourself as unlisted YouTube or anyone-with-link Google Drive, and add the accessible link to README. Do not include real client data, membership credentials or confidential information in the video. No actual video has been recorded or published by the assistant.
