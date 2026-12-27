# CAERPPRO: Office ERP for a CA Firm

AICA Level 2 Capstone Project

| | |
| --- | --- |
| Participant | CA P.RAJA |
| Membership No. | 230330 |
| Batch and branch | B124-CHENGALPATTU |
| Video | https://youtu.be/YKJxlzagzNQ |
| Program | Full source code in `04_Source_Code` (see "Try it") |

## What it does

CAERPPRO brings a CA firm's due dates, documents, review, billing, Tally files, attendance and tax updates into one program. It runs on one office computer and opens in Google Chrome. Client data stays on that computer.

## Try it

The finished program is about 97 MB, which is too large for a GitHub web upload, so it is made from the source code in one step:

1. Install Node.js 26 or later from https://nodejs.org (needed only to make the program).
2. Download this repository (**Code > Download ZIP**) and extract it.
3. Open a terminal in the `04_Source_Code` folder and run:

   ```
   node build.mjs CAERPPRO.exe
   ```

4. Move `CAERPPRO.exe` to a new, empty folder and double-click it. Chrome opens by itself. If Windows warns that the program is not code-signed, choose **More info**, then **Run anyway**.
5. On the page that opens, fill in the boxes marked **Mandatory** and press **Next**.
6. Choose **Yes, load test data**, then follow `How_To_Test.docx` in the `Test_Data` folder that appears beside the program.

Windows only. Once made, `CAERPPRO.exe` runs on its own without Node.js. PDFs need Microsoft Edge or Google Chrome.

## Folders

| Folder | Contents |
| --- | --- |
| `01_Project_Summary` | Problem, solution, screens, use of AI, testing and limits |
| `02_Prompts` | Prompts given to the AI, in order |
| `03_Example_Files` | Register, import template, invoice, receipt and Tally files made with fictional data |
| `04_Source_Code` | Full source code, tests, and the `Test_Data` files with the testing guide |
| `05_Supporting_Documents` | User guide |

## For developers

There is nothing to install with npm. To run the automatic tests:

```
cd 04_Source_Code
node --test tests/
```

## Use of AI

The program was specified, directed and checked by the participant. The code was generated with Claude Code from the participant's instructions. CAERPPRO itself sends no data to any AI service.

## Data

Everything here is fictional. No real client, firm or staff data is included.

## Not yet tested in real use

Sending through a real email account, importing into a live Tally company, location on a phone, and using ver 2.2 from another computer in the office.
