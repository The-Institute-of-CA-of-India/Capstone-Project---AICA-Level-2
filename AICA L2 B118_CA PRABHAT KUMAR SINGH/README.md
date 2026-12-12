# Indian Economy MCQ Examination System

## Included
- Windows desktop application built with Python + PyQt6.
- SQLite database created automatically on first run.
- 1,000 seeded MCQ records across Indian economy topics.
- Each exam randomly selects 10 questions from 10 distinct categories (maximum one question per category).
- 30-minute countdown; automatic submission on expiry.
- +1 for each correct answer; zero for incorrect or unattempted.
- Unlimited attempts; student identity is matched by email.
- Immediate result with answer review and explanations.
- Password-protected admin area, exam history, question-bank JSON import, Excel export and database backup.
- Excel workbook `exam_results.xlsx` is updated after each completed exam.

## Requirements
Windows 10/11, Python 3.10 or later.

## Installation
1. Extract the ZIP to a normal writable folder (for example `C:\IndianEconomyMCQ`).
2. Open Command Prompt in that folder.
3. Run:
   ```
   py -m pip install -r requirements.txt
   py mcq_exam.py
   ```

## First administrator login
- Default password: `ChangeMe@123`
- Open the Administrator tab and log in.
- Immediately use **Change admin password** to set your own password.

## Files created automatically
- `mcq_exam.db` — SQLite database and examination history.
- `exam_results.xlsx` — Excel result register.
- `question_bank.json` — seeded MCQ question bank (included).

Keep the application folder writable. Close the Excel workbook before an exam result is written, because Excel may lock the workbook while it is open.

## Important notes
- The included question bank is a starter practice bank. It contains repeated testing formulations derived from a smaller curated set of underlying facts to reach 1,000 records; it is not 1,000 wholly independent facts. Review and replace/expand it before using the application for a formal examination.
- Economic current-affairs questions can become outdated. Update them periodically through the JSON import feature.
- The local desktop version is designed for one computer. It is not a secure remote proctoring system. Unlimited retakes are allowed, and students can potentially consult other resources on the same computer.
- Do not run multiple application instances against the same Excel workbook simultaneously.
