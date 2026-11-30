# Demo script (about 10 minutes)

**Message in one line:** *an invoice can no longer get lost, be paid unmatched, or be approved by the wrong person, and
management can see where every invoice is at any time.*

| Min | Do | Say |
|---|---|---|
| 0:00 | Open DocFlow, show the login and the Demo mode box | "Real company users in production; sample users for today." |
| 0:30 | Sign in as **Finance Head**, open **Status board** | "Management view: what is open, where, with whom, how long." |
| 1:30 | **Workflows** | "Approval limits are a setting, not code: up to 500, 500 to 1,000, above 1,000." |
| 2:30 | Sign out, sign in as **Document Controller 1**, **Register document**: type Supplier invoice, supplier *Al Noor Trading LLC*, division civil, amount **2500**, upload `sample_data/sample_invoice_2500_large.pdf` and a GRN, tick the checks, Register | "Serial number issued, scan fingerprinted." |
| 4:00 | **Action** tab, tick everything, Complete | "DC verifies. Because it is above 1,000 it goes to the Division manager." |
| 4:30 | Sign in as **Civil Coordinator**, open the document | "Coordinator cannot act: the limit routes it above him." |
| 5:00 | Sign in as **Civil Manager**, approve | "Manager approves." |
| 5:45 | Sign in as **Accountant 1**, choose *pending payment*, Complete; later **Unpaid**, Payment, key reference, Mark paid | "Payment closes the loop; reference and date recorded." |
| 7:00 | Register a **320** invoice (`sample_invoice_320_small.pdf`) and show the chips | "Small invoice skips both division tiers; shown struck through." |
| 8:00 | Register one more invoice with a GRN (any amount). As **Document Controller 2** open it, **Reject**, route to Procurement | "Responsibility moves out of DC to the right department." |
| 9:00 | **Audit trail** | "Every action is in a tamper-evident log; the integrity check passes." |
| 9:30 | Close with the screenshot of the Status board | "Built with Claude from plain-language requirements; 50 tests passing." |

## Tips
- Rehearse once with a **fresh data folder** (delete `DocFlow_Data`) so the screens match this script.
- Keep two browser windows: one for the person at the desk, one for the approver, to avoid signing in and out.
- Close other programs; the first start takes about 10 to 20 seconds.
- If the EXE is blocked by Windows SmartScreen: *More info*, then *Run anyway* (the program is unsigned).
- Have the screenshots in `docs/screenshots` as a fallback if the laptop misbehaves.
- Expect the question "how is this different from a shared folder?": answer with maker-checker, amount routing, ageing and the audit chain.
