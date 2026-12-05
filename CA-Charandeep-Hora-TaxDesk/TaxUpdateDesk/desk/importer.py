"""Imports the files saved by the firm's own download tool. Reads only this computer; makes no web requests."""
import csv, hashlib, json, re
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from . import collector, sharing
from .models import Source, Summary, Update

TYPES = {"notification": "Notification", "circular": "Circular", "instruction": "Instruction",
         "order": "Order", "press release": "Press release"}
LISTINGS = {"notifications": "/en/notifications", "circulars": "/circulars", "press_releases": "/press-release"}
STALE = timedelta(hours=48)

def folder():
    try:
        return Path(json.loads((settings.DATA_DIR / "import.json").read_text(encoding="utf-8-sig"))["folder"])
    except (OSError, ValueError, KeyError):
        return Path(settings.BASE_DIR).parent / "new tool" / "tax-update-desk" / "IncomeTaxNotifications"

def parse_number(kind, title):
    m = re.match(rf"\s*{kind}\s+(?:No\.?\s*)+([0-9]+[A-Za-z]?)\s*(?:/|\s+of\s+)\s*(\d{{4}})", title, re.I)
    number = f"{m.group(1)}/{m.group(2)}" if m else title[:80]
    subject = title.split(" : ", 1)[1] if " : " in title else title
    return number, subject.strip()[:250]

def pdf_bytes(root, name):
    path = (root / name.replace("\\", "/")).resolve()
    if not path.is_relative_to(root.resolve()) or path.stat().st_size > collector.MAX_BYTES:
        raise ValueError("file outside the folder or too large")
    data = path.read_bytes()
    if data[:5] != b"%PDF-":
        raise ValueError("not a PDF")
    return data

def attach(u, data):
    u.pdf_hash = hashlib.sha256(data).hexdigest()
    u.pdf_text, u.needs_manual_review = sharing.read_pdf(BytesIO(data))
    u.pdf.save(f"it-{u.pdf_hash[:16]}.pdf", ContentFile(data), save=False)

def store(row, root):
    """Returns ("added" | "changed" | None, update)."""
    kind = TYPES[row["type"].strip().lower()]
    issued = date.fromisoformat(row["date"])
    if issued < collector.START:
        return None, None
    data = pdf_bytes(root, row["file"])
    digest = hashlib.sha256(data).hexdigest()
    real = Update.objects.filter(authority="CBDT", is_sample=False)
    if real.filter(pdf_hash=digest).exists():
        return None, None
    title = " ".join(row["title"].split())
    number, subject = parse_number(kind, title)
    old = real.filter(type=kind, number=number, issue_date=issued, subject=subject).first()
    if old:  # the same item: entered earlier without a PDF, or the file has changed
        changed = bool(old.pdf)
        attach(old, data)
        if changed:
            old.state = "amended"
        old.save()
        Summary.objects.filter(update=old).update(approved=False, approved_by=None, approved_at=None)
        return ("changed" if changed else None), old
    base, n = number, 2
    while Update.objects.filter(authority="CBDT", type=kind, number=number, issue_date=issued).exists():
        number, n = f"{base[:74]} ({n})", n + 1
    link = row.get("pdf_url", "").strip()
    if not collector.official(link):
        link = collector.BASE + LISTINGS.get(row.get("source", ""), "")
    u = Update(head="IT", authority="CBDT", type=kind, number=number, subject=subject, act=collector.act_for(title),
               issue_date=issued, official_link=link[:500], collected=True)
    attach(u, data)
    u.save()
    Summary.objects.create(update=u, subject_line=u.subject, impact="Medium", impact_reason="Not yet assessed.")
    return "added", u

def run_once():
    """Returns (added updates, problems, note)."""
    collector.ensure_sources()
    source = Source.objects.get(name=collector.INCOME_TAX)
    root = folder()
    added, changed, errors, saved = [], 0, [], None
    try:
        manifest = root / "manifest.csv"
        saved = datetime.fromtimestamp(manifest.stat().st_mtime, tz=timezone.get_current_timezone())
        with manifest.open(newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    except (OSError, ValueError, csv.Error):
        rows = []
        errors.append(f"No readable manifest.csv in {root}")
    for row in rows:
        status = (row.get("status") or "").split(":")[0]
        if row.get("source") == "press_releases" and not row.get("file"):
            continue  # press releases are uploaded by hand; the dashboard says so where users look for them
        if status in ("Source failed", "Download failed", "Could not read publication date"):
            what = (row.get("source") or "some items").replace("_", " ")
            errors.append(f"Your download tool could not download all {what}.")
            continue
        if not row.get("file"):
            continue
        try:
            what, u = store(row, root)
        except (OSError, ValueError, KeyError) as e:
            errors.append(f"Not imported: {row.get('title', '')[:40]} ({str(e)[:60]})")
            continue
        if what == "added":
            added.append(u)
        elif what == "changed":
            changed += 1
    if saved and timezone.now() - saved > STALE:
        errors.append(f"The download tool was last run on {saved:%d-%m-%Y}. Run it again.")
    errors = list(dict.fromkeys(errors))
    note = f"{len(added)} new." + (f" {changed} changed." if changed else "")
    source.last_checked = saved
    source.failed = bool(errors)
    source.message = (" ".join(errors) if errors else note)[:200]
    source.save()
    return added, errors, note
