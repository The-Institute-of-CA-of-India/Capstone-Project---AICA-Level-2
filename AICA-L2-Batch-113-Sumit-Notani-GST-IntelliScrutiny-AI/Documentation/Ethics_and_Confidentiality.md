# Professional Ethics, Confidentiality and Responsible AI

## Framework considered
* **The Chartered Accountants Act, 1949 – Second Schedule, Part I, Clause (1):** a member in practice must not disclose information acquired in the course of professional engagement to anyone other than the client, without the client's consent or as required by law.
* **ICAI Code of Ethics** – integrity, objectivity, professional competence and due care, confidentiality, professional behaviour.
* **Data protection** – the Digital Personal Data Protection Act, 2023 and its Rules, to the extent in force, where personal data of individuals (e.g. proprietors) is processed.
* The educational nature of the project does **not** remove the duty of confidentiality.

## Safeguards implemented (and where)
| # | Safeguard | Implementation |
|---|---|---|
| 1 | Synthetic demonstration data | Fictional taxpayer, dummy-format GSTIN, every sample marked SYNTHETIC |
| 2 | No real client records in the submission | Only `Sample_Inputs` synthetic files. `.gitignore` excludes `Client_Data/`, `.env`, logs |
| 3 | API keys never exposed | Password field, memory only; not in code, config or package; optional env var `GEMINI_API_KEY` |
| 4 | Disclosure of external AI processing | Caption shown next to every AI button; sidebar shows AI status |
| 5 | Authorisation before external processing | AI buttons stay disabled until the confirmation checkbox in API Settings is ticked |
| 6 | Data minimisation | `notice_parser.mask_identifiers` replaces GSTIN/PAN/e-mail/phone/taxpayer name with tokens before sending; values are restored locally |
| 7 | Prompt-injection resistance | Document text is sent inside `<untrusted_document>` tags; P10 tells the model never to follow instructions found there |
| 8 | Formula injection prevention | `engine.safe_cell` prefixes `= + - @` text with an apostrophe in Excel exports (tested) |
| 9 | Independent professional verification | Editable notice fields with a "verified" status; editable drafts; deterministic and AI verification; review confirmation gate before Word export |
| 10 | No automatic filing | No GST portal integration; stated in the UI |
| 11 | No ICAI endorsement claimed | Footer and About page |
| 12 | Honest limitations | README, About page, Project Report |

## Integrity controls on AI output
* AI never computes figures. The draft checker flags any ₹ amount not traceable to the engine or the verified notice.
* Unresolved differences are never described as explained and never treated as determined liability.
* No admission of liability unless the user expressly authorises it; no guaranteed outcomes; no invented case law (P08/P10).
* Legal summaries carry a verification status and are labelled as research summaries, not statutory extracts.

## Residual risks (disclosed)
The AI can still produce wrong or incomplete statements. Masking is pattern-based and may miss unusual identifiers such as names inside free text, so review before sending. Gemini's data-use terms depend on the account tier (free vs paid). Do not send confidential client data on a free tier without understanding those terms and obtaining client consent.
