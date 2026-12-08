"""Create an Excel file of FICTIONAL clients for testing the bulk import.

    python tools\\make_dummy_clients.py            -> data\\dummy_clients.xlsx (25 good rows + 4 problem rows)
    python tools\\make_dummy_clients.py --clean    -> only the 25 good rows

Why the data is obviously fake:
- Every name starts with "Demo".
- Every PAN starts with "ZZZ"; GSTINs contain those PANs (check digits are still correct,
  so they pass validation).
- Emails use example.com, a domain reserved for examples - mail sent there goes nowhere.
- Mobile numbers start with 555, which is not a real Indian mobile prefix.
"""
import argparse
import random
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from app.validators import gstin_check_char  # noqa: E402  (needs the path line above)

HEADERS = ["Name", "Type", "PAN", "GSTIN", "Email", "Mobile", "Contact person", "Assigned staff",
           "GST", "TDS", "TCS", "Advance tax", "Tax audit", "ITR"]
WORDS = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota", "Kappa",
         "Lambda", "Mu", "Nu", "Xi", "Omicron", "Pi", "Rho", "Sigma", "Tau", "Upsilon",
         "Phi", "Chi", "Psi", "Omega", "Nova"]
# (type, how many, PAN 4th letter, name pattern)
MIX = [
    ("Individual", 8, "P", "Demo {w} Kumar"),
    ("HUF", 2, "H", "Demo {w} HUF"),
    ("Firm", 4, "F", "Demo {w} Traders"),
    ("LLP", 3, "F", "Demo {w} Advisors LLP"),
    ("Company", 6, "C", "Demo {w} Infra Pvt Ltd"),
    ("Trust", 2, "T", "Demo {w} Charitable Trust"),
]
STATE_CODES = ["27", "29", "24", "07", "33"]   # Maharashtra, Karnataka, Gujarat, Delhi, Tamil Nadu


def fake_pan(rng, letter, used):
    """ZZZ + status letter + a letter + 4 digits + a letter, never repeated."""
    while True:
        pan = (f"ZZZ{letter}{rng.choice('ABCDEFGHJKLMNPRSTUVW')}"
               f"{rng.randint(1000, 9999)}{rng.choice('ABCDEFGHJKLMNPRSTUVWXYZ')}")
        if pan not in used:
            used.add(pan)
            return pan


def fake_gstin(rng, pan):
    first14 = f"{rng.choice(STATE_CODES)}{pan}1Z"
    return first14 + gstin_check_char(first14)


def good_rows(rng):
    """25 valid fictional clients with realistic compliance choices for their type."""
    rows, used_pans, words = [], set(), iter(WORDS)
    for ctype, count, letter, pattern in MIX:
        for _ in range(count):
            word = next(words)
            pan = fake_pan(rng, letter, used_pans)
            business = ctype != "Individual" or rng.random() < 0.4
            has_gst = business and rng.random() < 0.8
            gst = rng.choice(["Monthly", "QRMP"]) if has_gst else ""
            company = ctype == "Company"
            audit = company or (business and rng.random() < 0.3)
            if company or audit:
                itr = "Audit"
            elif ctype in ("Individual", "HUF"):
                itr = "ITR-3/4" if business else "ITR-1/2"
            else:
                itr = "ITR-3/4"
            rows.append([
                pattern.format(w=word), ctype, pan,
                fake_gstin(rng, pan) if has_gst else "",
                f"demo.{word.lower()}@example.com",
                f"555{rng.randint(1000000, 9999999)}",
                f"Demo Contact {word}",
                "",                                            # assigned staff: fill in your own staff names
                gst,
                "Yes" if business and rng.random() < 0.6 else "No",
                "Yes" if company and rng.random() < 0.3 else "No",
                "Yes" if rng.random() < 0.5 else "No",
                "Yes" if audit else "No",
                itr,
            ])
    return rows


def problem_rows(rng, good):
    """4 rows that the import preview must flag (3 errors and 1 warning)."""
    first = good[0]
    bad_gstin = fake_gstin(rng, "ZZZCZ9999Z")
    bad_gstin = bad_gstin[:-1] + ("0" if bad_gstin[-1] != "0" else "1")   # wrong check digit
    return [
        ["Demo Broken PAN Traders", "Firm", "ZZZF12345", "", "demo.broken@example.com", "", "", "",
         "", "No", "No", "No", "No", "ITR-3/4"],                                     # error: bad PAN
        ["Demo Duplicate Kumar", "Individual", first[2], "", "demo.duplicate@example.com", "", "", "",
         "", "No", "No", "No", "No", "ITR-1/2"],                                     # error: same PAN as row 2
        ["Demo No Email Pvt Ltd", "Company", "ZZZCY4321Q", "", "", "", "", "",
         "", "No", "No", "No", "Yes", "Audit"],                                      # warning: no email
        ["Demo Wrong GSTIN Pvt Ltd", "Company", "ZZZCZ9999Z", bad_gstin, "demo.wronggstin@example.com",
         "", "", "", "Monthly", "No", "No", "No", "Yes", "Audit"],                    # error: bad check digit
    ]


def build_rows(clean=False, seed=2026):
    rng = random.Random(seed)      # fixed seed: the same file every time
    rows = good_rows(rng)
    return rows if clean else rows + problem_rows(rng, rows)


def write_workbook(path, clean=False):
    wb = Workbook()
    ws = wb.active
    ws.title = "Clients"
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
    for row in build_rows(clean):
        ws.append(row)
    for col, width in zip("ABCDEFGHIJKLMN", (32, 12, 14, 18, 30, 14, 22, 16, 10, 7, 7, 12, 10, 9)):
        ws.column_dimensions[col].width = width
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def main():
    parser = argparse.ArgumentParser(description="Create an Excel file of fictional clients.")
    parser.add_argument("--clean", action="store_true", help="leave out the 4 problem rows")
    parser.add_argument("--output", default=str(PROJECT / "data" / "dummy_clients.xlsx"))
    args = parser.parse_args()
    path = write_workbook(args.output, clean=args.clean)
    count = 25 if args.clean else 29
    print(f"Created {path} with {count} fictional clients"
          f"{'' if args.clean else ' (25 good + 4 problem rows to test the preview)'}.")


if __name__ == "__main__":
    main()
