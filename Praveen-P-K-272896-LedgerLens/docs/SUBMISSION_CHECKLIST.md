# Capstone submission checklist

Drawn from page 6 and Annexure D of the AICA Level 2 course document (Version 8.0).

## What the course requires

| Requirement | Source | Status |
| --- | --- | --- |
| Individual capstone project, based on the learning of all five days | Page 6, Module C | Ten rules in Python (Day 3), PWA dashboard (Day 4), n8n workflow (Day 5), MCP and offline LLM (Day 2), prompt engineering (Day 1) |
| Submitted within 10 days of batch completion | Page 6 | Diarise the date the day you finish Day 5 |
| Video showing both your face and the technical content | Page 6 | Script at `docs/VIDEO_SCRIPT.md` |
| Video on YouTube unlisted, or Drive as `.mp4`, anyone with the link | Page 6 | Test the link in a private browser window |
| Project folder uploaded to the ICAI GitHub repository | Page 6, Annexure D | Fork and pull request, steps below |
| Google form submitted | Annexure D, mandatory | https://forms.gle/cucnBGn34bVHFaxt9 |
| Passing mark 15 of 30 | Page 6 | |

Target repository:
https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2

---

## Before you upload

- [ ] Replace the batch number placeholder in `README.md`
- [ ] Paste the video link into `README.md`
- [ ] Run the engine once so `output/` holds a real report to show
- [ ] Open the dashboard and check it renders
- [ ] Search the whole folder for any API key, password or client name:
      `grep -ri "sk-\|api_key\|password" . --exclude-dir=.git`
- [ ] Confirm `data/` holds only the generated demonstration data, no client file
- [ ] Confirm no `.env` file is being committed
- [ ] Rename the folder to `Praveen-P-K-272896-LedgerLens` before uploading, so it
      is identifiable among several hundred in the ICAI repository

## Uploading, by the Annexure D route

1. **Fork.** Log in to GitHub, open the target repository above, click **Fork** at
   the top right, keep the default settings and click **Create fork**. You now
   have your own copy.

2. **Add your folder.** In *your fork*, click **Add file**, then **Upload files**.
   Open the parent of your project folder in File Explorer and drag the whole
   folder, not the files inside it, onto the upload area. Chrome and Edge keep the
   folder structure.

   If the drag does not work, click **Add file**, then **Create new file**, and
   type `Praveen-P-K-272896-LedgerLens/README.md` in the filename box. Typing the
   slash creates the folder. Commit that, open the folder, and upload the rest
   into it.

   The web uploader takes a hundred files at a time. This project has well under
   that, so one upload is enough.

3. **Commit.** Scroll to the commit box, write
   `Add Praveen P K - LedgerLens capstone project`, keep *Commit directly to the
   main branch* selected, and click **Commit changes**.

4. **Pull request.** On your fork's main page a banner says the branch is ahead of
   the original. Click **Contribute**, then **Open pull request**. Check the
   direction: the base must be the ICAI repository on `main`, and the head must be
   your fork on `main`. Title it
   `Add AICA Level 2 Capstone Project - Praveen P K - LedgerLens`, describe the
   project in two or three lines in the body, and click **Create pull request**.

5. **Google form.** Submit it. The upload alone is not the submission, and the
   form is mandatory. Keep the pull request URL to hand, as the form asks for the
   GitHub link.

6. **Wait for the merge.** ICAI reviews and merges. If review comments come back,
   push the fix to your fork and the pull request updates on its own.

## If you prefer the command line

```bash
cd Praveen-P-K-272896-LedgerLens
git init
git add .
git commit -m "LedgerLens: AI assisted ledger scrutiny for Chartered Accountants"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/LedgerLens.git
git push -u origin main
```

That publishes the project as a repository of your own, which is the better home
for it if you intend to keep developing it. For the ICAI submission you still need
the fork and pull request in step 1 to 4, because the project has to sit as a
folder inside their repository. Doing both is normal: your own repository is where
the work lives, and the ICAI folder is the submission.

## After the certificate

The tool is useful beyond the course. Worth doing next:

- Set the materiality floor per engagement rather than leaving the default
- Extend the ledger keyword groups in `ratios.py` for the charts of accounts you
  actually see
- Add the rules your own practice keeps finding, which is a function each
- Point the drafting at LM Studio permanently, so client work never leaves the
  laptop
- Put the n8n workflow on a small server with one copy per Virtual CFO client
