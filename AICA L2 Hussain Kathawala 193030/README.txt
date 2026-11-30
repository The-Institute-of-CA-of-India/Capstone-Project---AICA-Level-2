SEND TO TALLY (this PC) - one-time setup
1. Install Python 3 from python.org (tick "Add Python to PATH"). Check: open Command Prompt, type python --version
2. Put tally_bridge.py and Start_Tally_Helper.bat in one folder on the PC that runs TallyPrime.
3. TallyPrime: open Kathawala Bullion Traders. Press F1 (Help) > Settings > Connectivity > Client/Server configuration:
   set "TallyPrime acts as" = Server (or Both), Port = 9000. Accept.
4. Double-click Start_Tally_Helper.bat and keep that window open.
5. In the web app (open it in Chrome or Edge on the SAME PC): leave Settings > Tally URL at its default.
   Open an approved invoice > click "Send to Tally (this PC)".
Result: the invoice becomes Posted only when Tally replies that the voucher was created.
Requirements: stock-item units in Tally must match the app (e.g. Grams); ledgers and customers must exist in Tally.
Security: the helper listens on this PC only (127.0.0.1).
