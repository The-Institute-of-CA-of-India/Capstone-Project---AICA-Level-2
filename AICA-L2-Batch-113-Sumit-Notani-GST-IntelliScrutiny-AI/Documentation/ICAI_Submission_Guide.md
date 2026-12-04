# ICAI Capstone Submission Guide – GST IntelliScrutiny AI
Participant: CA Sumit Notani · AICA Level 2 · Batch 113 · Individual Capstone Project

Source checked on 02-12-2026: the ICAI **AICA Level 2 reference document, Ver 7.0**
(https://ai.icai.org/assets/upload/attachment/AICA_L2.pdf, linked from https://ai.icai.org/aica_level2.php).
The Ver 1 document cited in the original project brief (AICA_Level2_Ver1.pdf) could not be retrieved. **Ver 7.0 is followed here.**

---

## 1. What changed from the original brief

| Item | Original brief (Ver 1) | Current ICAI document (Ver 7.0) – followed |
|---|---|---|
| Submission deadline | Within **7 days** of course completion | Within **10 days** of course/batch completion |
| Submission mechanism | Single ZIP package via the designated ICAI mechanism | **GitHub**: fork the ICAI repository, upload your project folder, open a **pull request**, then fill in the **ICAI Google Form** |
| Video | YouTube Unlisted / Google Drive | Same. The link must be **accessible to anyone**, the video must show **your face and the technical content**, and the link goes in the Google Form |
| Marks | 30 (pass 15) | 30 (pass 15), individual basis |
| Required file list | Summary, prompts, examples, executables, ZIP | Not specified beyond the project folder (example `README.md`). Our package still includes everything as good practice |

## 2. Your deadline

| | Date |
|---|---|
| Course completion (Batch 113) | 25 November 2026 |
| 10-day limit | **5 December 2026 (Saturday)** |
| Recommended target | **4 December 2026**, one day early in case the counting method differs or the PR needs a fix |

> The document says no certificate is generated if the Capstone is not submitted within 10 days of batch completion. Pending activities can be completed later in another batch by informing **ai@icai.in**.

## 3. Step-by-step submission

### Step A – Record and upload the video (do this first, because the Form needs the link)
1. Follow `Video_Script.md` (about 6–7 minutes). Keep your webcam visible, for example as a picture-in-picture, together with the screen recording.
2. Before recording, clear the API key field or keep it masked. Use only synthetic data.
3. Upload the video:
   - **YouTube**: Upload → Visibility **Unlisted** → copy the link; or
   - **Google Drive**: Upload → Share → General access **"Anyone with the link" (Viewer)** → copy the link.
4. Open the link in a private/incognito window to confirm it plays without signing in.
5. Paste the link into `Documentation/Video_Link.txt`, replacing the pending line.

### Step B – Upload the project to GitHub (fork + pull request)
1. Sign in to https://github.com (create a free account if needed).
2. Open the ICAI repository: **https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2**  
   The document also names **aiinicai/AICA-Level-2-Projects** as the base repository. If the link above redirects or differs, use whichever the AICA WhatsApp group / ICAI confirms, or ask **ai@icai.in**.
3. Click **Fork** (top right) → keep the defaults → **Create fork**.
4. In **your fork**, click **Add file → Upload files**.
5. Drag in the **whole project folder**, not just its contents. Recommended folder name:  
   **`Batch113_Sumit_Notani_GST_IntelliScrutiny_AI`** (rename `GST_IntelliScrutiny_AI` to this before dragging).
   - Do **not** upload `Application/.venv` (created by install.bat) or any `__pycache__` folders.
   - The package has fewer than 100 files, which is within the document's suggested limit per upload.
   - Browser uploads can skip hidden items such as `.streamlit/` and `.gitignore`. That is harmless, because `run_app.bat` already sets the address and port.
6. Commit message: **`Add Sumit Notani - GST IntelliScrutiny AI project folder`** → keep **"Commit directly to the main branch"** → **Commit changes**.
7. Click **Contribute → Open pull request**, or the **Pull requests** tab → **New pull request**. Check that **base** = the ICAI repository (main) and **head** = your fork (main).
8. PR title: **`Add AICA Level 2 Project - Sumit Notani`**  
   PR description (paste):
   > GST IntelliScrutiny AI – AI-powered GST scrutiny, reconciliation and reply-drafting assistant for Chartered Accountants (AICA Level 2, Batch 113, individual Capstone). Streamlit app with a deterministic Decimal reconciliation engine, Gemini-based notice analysis and reply drafting, TF-IDF RAG over a curated GST knowledge base with financial-year filtering, and Word/Excel/PDF reports. Synthetic data only; no API keys included. Demo video: <your link>
9. Click **Create pull request**. Copy the PR URL for your records. ICAI reviews and merges it. If they comment, update the files in your fork and the PR updates automatically.

### Step C – Google Form
1. Open the ICAI Google Form: **https://forms.gle/cucnBGn34bVHFaxt9**
2. Fill in your details, the **GitHub PR / folder link**, and the **video link**, then submit.
3. Keep a screenshot of the confirmation.

## 4. Final checklist before you submit
- [ ] Application installed and tested on your Windows PC (see `Acceptance_Checklist.txt`)
- [ ] Live Gemini test done (notice analysis + reply), results recorded in the checklist
- [ ] Actual screenshots added to `Documentation/Screenshots/` (optional but recommended)
- [ ] No API key in any file (search the folder for "AIza" before uploading)
- [ ] Video recorded with face and technical content, link accessible to anyone
- [ ] `Video_Link.txt` updated
- [ ] Folder uploaded to your fork, pull request created
- [ ] Google Form submitted on or before **5 December 2026** (target 4 December)
