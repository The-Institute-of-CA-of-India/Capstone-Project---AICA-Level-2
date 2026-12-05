# WhatsApp Compliance Reminder

**Developed by CA Neelam Vindurani (MRN 405043)**

A browser extension for Chartered Accountants and compliance teams. It finds tax due dates, prepares
reminders, and sends them from **your own WhatsApp Web**, only after you approve each one. There is no
server: the extension runs in your browser and keeps your data encrypted on your computer.

**AI is optional.** Finding dates, matching rules and sending are plain code. AI only helps with wording,
reading a pasted notice and drafting a rule, and only when you ask. See [Where AI is used](#where-ai-is-used).

**New user?** Open the [picture guide (PowerPoint)](docs/guide/WhatsApp-Compliance-Reminder-Guide.pptx):
34 slides in simple English with numbered screens.

![CA India and WhatsApp](docs/readme-images/00-cover.png)

<!--
DEMO VIDEO (optional): when you have a video, delete this comment's first and last line and put your link.

## Demo video

▶ **[Watch the demo](PASTE-VIDEO-LINK-HERE)**
-->

## Screenshots

| | |
| --- | --- |
| ![01-reminders](docs/readme-images/01-reminders.png) | ![02-review-and-send](docs/readme-images/02-review-and-send.png) |
| **Reminders.** Each message waits for your decision. Test it first, then send. | **Review before sending.** You see the name and the full message, and tick a box. |
| ![03-find-deadlines](docs/readme-images/03-find-deadlines.png) | ![04-extended-date](docs/readme-images/04-extended-date.png) |
| **Find due dates.** Search public government pages and tick the dates you want. | **Extended dates.** The new date is shown, with the earlier one under it. |
| ![05-whatsapp-own-chat](docs/readme-images/05-whatsapp-own-chat.png) | ![06-group-message](docs/readme-images/06-group-message.png) |
| **Your own chat.** Test messages on real WhatsApp Web. Other chats are blurred. | **A group.** One message to a chosen test group. |
| ![07-draft-choices](docs/readme-images/07-draft-choices.png) | ![08-recipients](docs/readme-images/08-recipients.png) |
| **Your draft is safe.** If you were typing something, you choose what happens. | **Recipients.** People one by one, or one group chat. |
| ![09-rules](docs/readme-images/09-rules.png) | ![10-ai-setup](docs/readme-images/10-ai-setup.png) |
| **Rules.** For each type of filing: who is reminded, with which message. | **AI connection (optional).** Choose a provider, test a model, then use it. |

## Features

- **Due dates from public pages:** GST portal, Income Tax portal, Reserve Bank of India and SEBI, with a
  look-ahead and look-back you choose. Extended dates are recognised. RBI and SEBI pages rarely carry
  due dates.
- **Paste a notice:** a date within the next 7 days that matches one of your rules becomes a reminder.
- **Recipients and rules:** send to each person separately or to one group; read the members of an open
  group; message templates with `{{category}}`, `{{dueDate}}` and `{{daysRemaining}}`.
- **Test without sending:** opens the chat, types the message, checks the Send button, removes the text.
- **Careful sending:** the open chat's name must match exactly; at least 8.5 seconds between messages;
  at most 150 a day; an unclear result is never retried automatically.
- **Choices instead of dead ends:** two chats with the same name, a draft in the message box, or several
  WhatsApp tabs each open a short list of options.
- **History:** what happened and when; deleted sets, rules and reminders can be restored.
- **Encrypted vault:** AES-256-GCM, key derived from your passphrase (PBKDF2-SHA-256, 600,000 rounds).
  It locks when the computer is idle for 15 minutes or the screen locks.

## Where AI is used

| Where | What the AI does | Safeguards |
| --- | --- | --- |
| **Improve with AI** | Rewrites a message or template: fix wording, Hinglish, formal, shorter. | You see before and after. A rewrite that drops or adds a `{{placeholder}}` is refused. |
| **Ask AI to read it** | Reads a pasted notice and points to the due date. | The date is accepted only if the words it quotes from your notice show it. |
| **Draft with AI** | Writes a rule from your description. | It only fills the form. Nothing is saved until you press **Save rule**. |
| **Connection test** | Loads the model list and sends a tiny "ping". | AI features work only after the chosen model has answered. |

**What is sent to the AI provider:** only the text you choose to send, shown to you first, with the rule
guide where needed. Recipient lists and chats are not sent. **Improve with AI** and **Ask AI to read it**
refuse text with a number of 10 or more digits. Do not put client data in a rule request. The API key is
stored encrypted in the vault.

**Providers:** Kado (OpenAI-compatible), OpenAI and Anthropic.

## Quick start

You need [Node.js](https://nodejs.org) to build from source.

```sh
npm ci
npm run build
```

Then load the extension:

- **Chrome / Brave / Edge:** open `chrome://extensions` (or `brave://extensions`), turn on
  **Developer mode**, click **Load unpacked**, select the folder `dist/chrome`.
- **Firefox (115+):** open `about:debugging#/runtime/this-firefox`, click **Load Temporary Add-on…**,
  select `dist/firefox/manifest.json`.

Open `web.whatsapp.com`, log in, then open the extension and create a passphrase. **Nobody can recover a
forgotten passphrase.** Make your first test with the recipient `You` (your own chat).

After you rebuild, press **Reload** on the extensions page.

## Using it as an AI tool

A small [Model Context Protocol](https://modelcontextprotocol.io) server runs over stdio:

```sh
npm run build
npm run mcp
```

| Tool | What it does |
| --- | --- |
| `refresh_and_find_deadlines` | Reads the official GST and Income Tax sources and returns unsent deadlines in the next 7 days. |
| `mark_deadline_sent` | Records a deadline as sent so that it is not offered again. |

It does not send WhatsApp messages.

## Privacy and permissions

- At install, the extension has access only to `web.whatsapp.com` and the three AI provider addresses. Government sites are read only after you press **Allow**.
- The content security policy limits network connections to: `gst.gov.in`, `incometax.gov.in`,
  `rbi.org.in`, `sebi.gov.in`, `api.kado.so`, `api.openai.com` and `api.anthropic.com`.
- Government pages are read without cookies. There is no telemetry.
- To pick the correct chat, the extension reads chat names on screen. It reads a chat's preview line only
  to help you choose between chats with the same name, and does not store it.

## Testing

```sh
npm run verify
```

This runs the type check, lint, offline tests, the build and the build checks.

An end-to-end test loads the built extension in a browser against a **practice** WhatsApp page
(needs Python with Playwright). The AI checks run only when `E2E_AI_KEY` holds a Kado key:

```sh
npm run build
python scripts/e2e/run_e2e.py
```

On 5 December 2026, sending was also checked by hand on the real WhatsApp Web, with the developer's own
chat and one test group in a Chromium browser. Firefox has not been tested by hand.

## Project layout

| Path | What it is |
| --- | --- |
| `src/popup/` | The screens you see |
| `src/background/` | Queue, checks, portal reading |
| `src/whatsapp/` | Reads and types on WhatsApp Web, checks the chat name |
| `src/analyzer/` | Finds dates and filing types in text |
| `src/crypto/`, `src/storage/` | The encrypted vault |
| `src/deadline-watcher/` | Reads a portal page you allowed |
| `src/mcp/` | The MCP server |
| `src/shared/` | Types and checks used everywhere |
| `tests/` | Offline tests |
| `docs/guide/` | The picture guide and screenshots |

## Important

- **WhatsApp can restrict a number that uses automation.** Send only useful messages to people who expect
  them, and start small.
- WhatsApp Web changes its pages from time to time. If something stops working, use **Test without
  sending** first.
- Check every due date against the official notice. This tool does not file returns or pay tax.

## Licence

No licence has been chosen yet. All rights remain with the developer.
