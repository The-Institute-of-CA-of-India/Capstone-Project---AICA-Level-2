# Test results

Run on 29 Nov 2026 with `python -m pytest -q`: **50 passed, 0 failed** (about 100 seconds).

| Test file | Tests | What it proves |
|---|---|---|
| `test_acceptance.py` | 22 | Serial numbers, visibility by role, workflow versions, ageing and notifications, retention and legal hold, voiding, audit-chain tampering is detected, same data runs on another computer by settings only |
| `test_return_and_grn.py` | 6 | Return to earlier person; reject at verify; GRN scan compulsory; GRN amount check |
| `test_patch7.py` | 5 | Rejected documents routed and reassigned; leave Document control's list; Procurement visibility |
| `test_amount_routing.py` | 11 | Approval by amount: 320 / 500 / 500.01 / 1,000 / 1,000.01 / 9,800 route correctly; wrong approver refused; limits editable; open documents keep their version; invalid limits refused |
| `test_streamlit_app.py` | 5 | The Streamlit screens: every page opens for 8 kinds of user, wrong password refused, approval matrix shown, status board and audit trail, a document is completed through the screen |
| other | 1 | Optional ticks |

Tier boundary check (invoice amount to first approver after Document control):

| Amount (OMR) | Goes to |
|---|---|
| 320.000 and 500.000 | Accounts (no division approval) |
| 500.001 to 1,000.000 | Division coordinator |
| 1,000.001 and above | Division manager |

Packaging check: a PyInstaller build was started and the app served and signed in through a real browser
(Linux build of the same recipe). The Windows `.exe` must be built on Windows (`build_exe.bat`).
