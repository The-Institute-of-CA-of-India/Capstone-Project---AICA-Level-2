# Demonstration video script

The course requires a recorded video showing the capstone project, carrying both
your face and the technical content. Upload it to YouTube as **unlisted**, or to
Google Drive as an `.mp4` with sharing set to **anyone with the link can view**,
then put the link in the README and in the Google form.

Target length is eight to ten minutes. Record with the webcam on in a corner,
screen share for the demonstration. Keep the demo company on screen, never a
client's live data.

---

## Before you hit record

- [ ] `python tools/make_sample_data.py` has been run
- [ ] The engine has been run once, so `output/` and `web/data/` are populated
- [ ] `python -m http.server 8000` is running in the `web` folder, and the
      dashboard opens at `http://localhost:8000`
- [ ] A terminal is open in the project folder, font size raised to about 16pt
- [ ] The editor is open on `src/ledgerlens/rules.py`
- [ ] n8n is open on the imported workflow, if you intend to show it
- [ ] TallyPrime is open with the practice company, if you intend to show MCP
- [ ] Notifications are silenced and other windows are closed

---

## 1. Who you are and what the problem is (60 seconds, camera on you)

> I am Praveen P K, a Chartered Accountant in practice, membership number 272896,
> and this is my capstone project for AICA Level 2.
>
> Every audit and every monthly review starts the same way. Somebody exports the
> day book, opens it in Excel and hunts for the entries that look wrong. On a file
> of thirty thousand vouchers that hunt takes two days of a qualified person's
> time, and it is never the same twice, because it depends on which sort order
> happened to be tried.
>
> But the entries we are looking for are not random. Cash paid above the forty A
> three ceiling. Payments split to stay under a limit. An invoice paid twice. A
> party crossing a TDS threshold with no deduction behind it. Each of those is a
> rule that can be written down once and applied to every client file. That is
> what I have built.

## 2. What it is, in one picture (45 seconds, show the README)

Scroll to the architecture section or open `docs/ARCHITECTURE.md`.

> Four layers. Python reads the ledger and applies the rules. The findings go into
> one JSON file. A dashboard reads that file, and so does an n8n workflow. The AI
> layer drafts the correspondence. Every layer works without the others, and the
> JSON file is the only thing they share.

## 3. The engine running (2 minutes, terminal)

Run it live. Do not pre-run it off camera.

```bash
PYTHONPATH=src python -m ledgerlens.cli --client "Demo Manufacturing Pvt Ltd"
```

Talk over the output as it scrolls.

> Three hundred and seventy five entries read. Ten rules applied. You can see each
> one as it fires, with the severity, the entry count and the value involved.
>
> Ninety entries where a TDS threshold has been crossed with no deduction traced
> against the party. Sixty one cash payments above ten thousand rupees, which is a
> straight disallowance under section forty A three. Seven journals passed in the
> last week of March. Two payments to the same party for the same amount four days
> apart, which is almost always one invoice paid twice.
>
> Then the Benford first digit test, and a risk score of forty nine out of a
> hundred, which reads as moderate, with a suggested audit response against it.

Open `output/scrutiny_report.md` briefly.

> And that is the scrutiny report for the audit file, with the statutory reference
> and the suggested procedure against every observation.

## 4. The rules, in the code (90 seconds, editor on `rules.py`)

Scroll to the constants at the top, then to one rule.

> Here is why the thresholds sit at the top of the file. The cash limit, the TDS
> aggregates, the materiality floor. On a real engagement I set the materiality
> floor from the performance materiality rather than leaving it at the default.
>
> And here is the rule for splitting. It looks for three or more payments to the
> same party on the same day, each sitting in the ten per cent band just below the
> cash ceiling. One payment of nine thousand five hundred is nothing. Six of them
> to the same party on the same day is one payment of fifty seven thousand broken
> up, and the limit applies to the aggregate paid in a day, so splitting does not
> save the disallowance.
>
> A new rule is one function and one line added to this list. That is the whole
> extension mechanism.

## 5. The dashboard (2 minutes, browser)

Open `http://localhost:8000`.

> The risk score and the audit response at the top. The file at a glance. Where
> the value sits across the months and across the parties.
>
> Then the observations. Open one. The statutory reference, why it matters, the
> procedure suggested, and the largest entries under that observation with the
> voucher number, so the article clerk can pull those vouchers without going back
> to Excel at all.

Click **Show data tables**, then **Dark mode**, then **Print or save as PDF**.

> A data table view behind every chart, for anyone using a screen reader or
> printing in monochrome. Light and dark. And print to PDF for the audit file.
>
> There is no external library in this page and no build step. It is one HTML
> file, one stylesheet and one script, with the charts drawn as inline SVG, so it
> opens at a client's office with no internet at all. It installs as a progressive
> web app from the browser.

Show the install prompt if the browser offers one.

## 6. The AI layer (90 seconds)

Open `output/ai/management_note.prompt.txt`.

> The engine does not form a conclusion, and the AI layer does not either. What it
> does is draft the note to management and the audit query list, which normally
> take an hour to write.
>
> Two things to notice in the prompt. Only the aggregated findings go in, never the
> ledger, so no client data leaves the machine. And the instruction says not to
> call anything fraud or a disallowance as settled fact, because the engine has
> seen the entries and nothing else.

If you have LM Studio running, set the two environment variables and re-run to
show the note being written locally.

> This is pointed at a model running on this laptop through LM Studio, so for
> client work nothing leaves the machine at all. With no endpoint configured it
> writes the prompt out instead, ready to paste into the ICAI AI Agent.

## 7. Automation and MCP (90 seconds)

Show the n8n workflow.

> On the second of every month this runs the engine, reads the findings, and gates
> on the risk score. Below thirty it logs a quiet month and stops. Thirty or above
> it drafts the partner note and mails it. One copy per client, and only the
> engagement settings node changes between them. The partner hears from it only
> for the files that need attention.

If Tally MCP is connected, switch to Claude and ask the practice company for a
trial balance or for bills outstanding beyond ninety days.

> And this is Tally connected to Claude through the MCP extension, reading from
> the practice company. The engine is better at scanning every voucher. The chat
> is better at the follow up question about the vouchers the engine has flagged.

## 8. What it cannot do (45 seconds, camera on you)

Do not skip this. It is what separates a professional tool from a demo.

> One thing I want to be clear about. This reads the data placed before it and it
> cannot confirm that the data is complete. It does not read the supporting
> documents, so it cannot tell a genuine round figure from a made up one. A rule
> that fires is a question, not an answer, and a rule that stays silent is not
> assurance.
>
> The tool narrows a day book of thirty thousand vouchers down to a working
> sample of a few dozen. The judgement on every one of them stays with me, and the
> report says so on its face.

## 9. Close (20 seconds)

> The code is on GitHub at the link in the description, with the architecture
> note, the Tally MCP setup and the prompt library. Thank you.

---

## Checks before you upload

- [ ] Your face is visible for the opening and the closing at least
- [ ] Your name and membership number are spoken in the first minute
- [ ] The engine was run live on camera, not pre-run
- [ ] Only demonstration data appears on screen, never a client's live company
- [ ] No API key, password or client name is visible in any terminal or editor
- [ ] Audio is clear and the screen text is readable at the recorded resolution
- [ ] The file is `.mp4` if you are using Google Drive
- [ ] Sharing is set to unlisted on YouTube, or anyone with the link on Drive
- [ ] You have opened the link in a private browser window to confirm it plays
