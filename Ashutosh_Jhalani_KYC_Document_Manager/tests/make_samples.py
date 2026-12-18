"""Create fake (synthetic) KYC document images for testing OCR and detection.

All names and numbers are invented.  Run:  python tests/make_samples.py <out_dir>
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

def _font(*cands):
    for c in cands:
        if Path(c).exists():
            return c
    return cands[0]


FONT = _font("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", r"C:\Windows\Fonts\arial.ttf")
BOLD = _font("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", r"C:\Windows\Fonts\arialbd.ttf")

_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
      [2, 3, 4, 0, 1, 7, 8, 9, 5, 6], [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
      [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
      [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
      [8, 7, 6, 5, 9, 3, 2, 1, 0, 4], [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
      [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
      [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
      [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]
_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_complete(first11: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(first11)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return first11 + str(_INV[c])


def card(lines: list[tuple[str, int, bool]], size=(1400, 880)) -> Image.Image:
    img = Image.new("RGB", size, (245, 245, 240))
    d = ImageDraw.Draw(img)
    y = 50
    for text, pt, bold in lines:
        font = ImageFont.truetype(BOLD if bold else FONT, pt)
        d.text((60, y), text, fill=(20, 20, 20), font=font)
        y += int(pt * 1.7)
    return img


def make(out: Path) -> dict[str, Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    pan = card([
        ("INCOME TAX DEPARTMENT     GOVT. OF INDIA", 40, True),
        ("Permanent Account Number Card", 34, False),
        ("ABCPS1234K", 46, True),
        ("Name", 28, False),
        ("RAHUL KUMAR SHARMA", 40, True),
        ("Father's Name", 28, False),
        ("SURESH SHARMA", 40, True),
        ("Date of Birth", 28, False),
        ("15/08/1985", 40, True),
    ])
    files["pan"] = out / "scan_pan.jpg"
    pan.save(files["pan"], quality=92)

    pan2 = card([
        ("INCOME TAX DEPARTMENT     GOVT. OF INDIA", 40, True),
        ("Permanent Account Number Card", 34, False),
        ("BXZPS5678L", 46, True),
        ("Name", 28, False),
        ("RAHUL KUMAR SHARMA", 40, True),
        ("Father's Name", 28, False),
        ("MAHESH SHARMA", 40, True),
        ("Date of Birth", 28, False),
        ("02/01/1990", 40, True),
    ])
    files["pan2"] = out / "scan_pan_same_name.png"
    pan2.save(files["pan2"])

    aad = verhoeff_complete("23456789012")
    files["aadhaar_no"] = aad
    front = card([
        ("GOVERNMENT OF INDIA", 40, True),
        ("Rahul Kumar Sharma", 40, True),
        ("DOB: 15/08/1985", 36, False),
        ("MALE", 36, False),
        (f"{aad[:4]} {aad[4:8]} {aad[8:]}", 50, True),
        ("Aadhaar - Aam Aadmi ka Adhikar", 30, False),
    ])
    files["aadhaar_front"] = out / "scan_aadhaar_front.jpg"
    front.save(files["aadhaar_front"], quality=92)

    back = card([
        ("UNIQUE IDENTIFICATION AUTHORITY OF INDIA", 34, True),
        ("Address:", 34, True),
        ("S/O Suresh Sharma, 13 Jyoti Nagar,", 34, False),
        ("Jaipur, Rajasthan - 302015", 34, False),
        (f"{aad[:4]} {aad[4:8]} {aad[8:]}", 50, True),
    ])
    files["aadhaar_back"] = out / "scan_aadhaar_back.png"
    back.save(files["aadhaar_back"])

    aad_w = verhoeff_complete("34567890123")
    files["aadhaar_w_no"] = aad_w
    wife = card([
        ("UNIQUE IDENTIFICATION AUTHORITY OF INDIA", 34, True),
        ("Priya Sharma", 40, True),
        ("DOB: 10/03/1988", 36, False),
        ("FEMALE", 36, False),
        ("Address:", 34, True),
        ("W/O Rahul Kumar Sharma, 13 Jyoti Nagar, Jaipur", 32, False),
        (f"{aad_w[:4]} {aad_w[4:8]} {aad_w[8:]}", 50, True),
    ])
    files["aadhaar_wife"] = out / "scan_aadhaar_wife.png"
    wife.save(files["aadhaar_wife"])

    voter = card([
        ("ELECTION COMMISSION OF INDIA", 40, True),
        ("ELECTOR PHOTO IDENTITY CARD", 34, False),
        ("RJX1234567", 46, True),
        ("Elector's Name : Rahul Kumar Sharma", 34, False),
        ("Father's Name : Suresh Sharma", 34, False),
    ])
    files["voter"] = out / "scan_voter.png"
    voter.save(files["voter"])

    dl = card([
        ("UNION OF INDIA", 36, True),
        ("DRIVING LICENCE", 40, True),
        ("RJ14 20150012345", 44, True),
        ("Name: RAHUL KUMAR SHARMA", 34, False),
        ("Issue Date: 05/06/2015", 34, False),
        ("Valid Till: 04/06/2035", 34, False),
    ])
    files["dl"] = out / "scan_dl.jpg"
    dl.save(files["dl"], quality=92)

    gst = card([
        ("Government of India", 34, False),
        ("Form GST REG-06", 40, True),
        ("Registration Certificate", 36, True),
        ("Registration Number: 08ABCPS1234K1Z5", 36, True),
        ("Legal Name: RAHUL KUMAR SHARMA", 32, False),
        ("Trade Name, if any: SHARMA TRADERS", 32, False),
        ("Date of Liability 01/07/2017", 32, False),
    ])
    files["gst_png"] = out / "scan_gst.png"
    gst.save(files["gst_png"])
    files["gst"] = out / "scan_gst.pdf"
    gst.save(files["gst"], "PDF", resolution=150)
    return files


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "samples")
    for k, v in make(target).items():
        print(k, v)
