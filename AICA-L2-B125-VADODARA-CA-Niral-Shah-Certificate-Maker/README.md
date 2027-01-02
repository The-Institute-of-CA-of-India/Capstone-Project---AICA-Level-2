# Certificate Maker

**AICA Level 2 Capstone Project**

An app for Chartered Accountants. It reads the client's papers, compares the figures and prepares four certificates in Word and PDF. The CA checks every figure before a certificate is made.

| | |
|---|---|
| **Submitted by** | CA Niral Anilkumar Shah |
| **Membership No.** | 157443 |
| **Batch** | AICA-L2-B125-VADODARA |

The presentation is in the `PRESENTATION` folder (PowerPoint and PDF).

## The problem

For each certificate a CA opens every paper, finds the figure, types it again and compares it by eye. The work is repeated, and one typing mistake goes out with the CA's signature.

## What it does

| Certificate | Papers it reads | What it compares |
|---|---|---|
| Visa | Passport, bank, gold, property, ITR | Bank figures with words, values with the valuer's total |
| Net worth | Bank, property, gold, fixed deposit, loan | Bank figures with words, values with the valuer's total |
| Turnover | Profit and loss account, GST returns | Turnover in the accounts with turnover in GST returns |
| Income | ITR and computation of income | Total income in the ITR with the computation |

## How it works

1. **Upload** a PDF or photo of the papers.
2. **Read:** the form fills itself. Blurred papers can be typed by hand.
3. **Compare:** each pair shows a match or the difference.
4. **Confirm:** the CA checks the figures and ticks the box.
5. **Certificate:** Word and PDF files are saved in the client's folder.
6. **Sign:** choose signing by hand (blank space on the print) or a digital signature with a USB token.
7. **Email** the PDF from the same screen, if needed.

![Papers read and compared](SCREENSHOTS/1_Papers_read_and_compared.png)

![GST does not match](SCREENSHOTS/2_GST_does_not_match.png)

![How do you want to sign](SCREENSHOTS/3_How_do_you_want_to_sign.png)

## How to run it

You need Windows, Python from [python.org](https://www.python.org/downloads/) and Microsoft Word (for the PDF copy).

1. Download `Certificate_Maker.py` and the `INPUT` folder.
2. Double-click `Certificate_Maker.py`.
3. The first time, keep the internet on. It installs the libraries it needs by itself.
4. The app opens in the browser at `http://127.0.0.1:8772`. Keep the black window open while you use it.

## Try it with the sample papers

| File in INPUT | Expected result |
|---|---|
| `1_Visa.pdf` | 4 of 4 match. Grand total Rs. 1,31,15,850.25 |
| `2_Net_Worth.pdf` | 3 of 3 match. Net worth Rs. 1,08,60,600.25 |
| `3_Turnover.pdf` | 6 of 6 match. Average Rs. 4,87,43,610.17 |
| `4_Income.pdf` | 6 of 6 match. F.Y. 2025-26 Rs. 8,01,620.00 |
| `5_Turnover_GST_does_not_match.pdf` | 1 of 6 does not match. Difference Rs. 11,24,980.00 |
| `6_Net_Worth_SCANNED.pdf` | Same net worth as file 2, read from a scan |
| `7_Blurred_Photo_type_by_hand.jpg` | Cannot be read, so the details are typed by hand |

Finished samples are in the `OUTPUT` folder.

## Privacy

- Papers are read on the user's own computer.
- A paper goes to Claude AI only if the user presses a button for that file and has added an API key. This is optional.
- The exchange rate lookup sends only the currency code.
- An email goes out only when the user presses Send.

## Built with

| Library | Use |
|---|---|
| RapidOCR | Reads text from scans and photos, offline |
| OpenVINO | Runs the scan reader 3 to 4 times faster in our test |
| ONNX Runtime | Backup engine if OpenVINO cannot run |
| NumPy | Helps turn and straighten crooked pages |
| Flask | Shows the app screen in the browser |
| PyMuPDF | Opens PDFs and reads clear text |
| python-docx, lxml | Write the certificate in Word |
| pyHanko, cryptography | Add the digital signature to the PDF |
| anthropic | Claude AI, only when the user presses the button |

The code was written with Claude (Anthropic). I gave the certificate formats, the rules, the test papers and the corrections.

## How it was prepared

1. Listed the four certificates, their papers and their formats.
2. Explained the rules in plain words to Claude AI.
3. Claude wrote the code as one Python file.
4. Made seven sample papers: clear, scanned, blurred and one with a wrong figure.
5. Tested each result and corrected reading, layout and wording.
6. Added signing and email.

## Limits

- The CA must compare every figure before signing. Scanned papers need a closer look.
- Gujarati, Hindi and blurred papers may need typing by hand.
- The app does not generate the UDIN. The CA generates it on the UDIN portal.
- The digital signature was tested with a demo signature, not yet with a real USB token.
- Email was tested with a test mail server, not yet with a live Gmail account.

## Sample data

The firm, CAs, clients, papers and figures are made up for this demo. Every sample certificate is marked SPECIMEN and is not valid. No real client data is included.
