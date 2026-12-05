"""Reads the Income Tax Department's official RSS feeds, which the department publishes
for feed readers. The program identifies itself honestly. If the site refuses it
(401, 403 or 429), it stops asking and says so; it does not try another way in."""
import hashlib, html, json, re, ssl, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from io import BytesIO
from urllib.parse import quote, urljoin, urlsplit
from zoneinfo import ZoneInfo
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone
from . import sharing
from .models import NS, Source, Summary, Update

BASE = "https://www.incometaxindia.gov.in"
FEEDS = [("Notification", "notification"), ("Circular", "circular"), ("Press release", "press-release")]
AGENT = "TaxUpdateDesk/1.0 (RSS feed reader; C S Hora & Co Chartered Accountants)"
START = date(2026, 4, 1)
INCOME_TAX = "Income Tax"
METHOD = "Imported from the download tool"
PAUSE = 3  # seconds between requests, to be gentle with the government site
MAX_BYTES = 25 * 1024 * 1024

class CollectError(Exception):
    pass

class Refused(CollectError):
    pass

def feed_url(slug):
    return f"https://wm.incometaxindia.gov.in/{slug}-rss-feed/-/asset_publisher/bxhj/rss"

def official(url):
    host = urlsplit(url).hostname or ""
    return urlsplit(url).scheme == "https" and (host == "incometaxindia.gov.in" or host.endswith(".incometaxindia.gov.in"))

def secure_context():
    """Certificates are always verified. truststore asks Windows to do it, as the browser on this PC does."""
    try:
        import truststore
    except ImportError:
        return ssl.create_default_context()
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

def fetch(url):
    if not official(url):
        raise CollectError("A link outside the official website was ignored.")
    request = urllib.request.Request(quote(url, safe=":/?&=%.-_~()[]+,;@!$'*#"), headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=90, context=secure_context()) as response:
            return response.read(MAX_BYTES)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            raise Refused(f"The website refused the request (status {e.code}).")
        raise CollectError(f"The website returned status {e.code}.")
    except (OSError, ValueError) as e:
        raise CollectError(f"Could not reach the website: {str(e)[:200]}")

def refusals():
    try:
        return json.loads((settings.DATA_DIR / "refused.json").read_text())
    except (OSError, ValueError):
        return {}

def note_refusal(what, message):
    data = refusals()
    data[what] = f"{timezone.localtime():%d-%m-%Y %H:%M} {message}"
    (settings.DATA_DIR / "refused.json").write_text(json.dumps(data))

def parse_title(kind, title):
    m = re.match(rf"\s*{kind}\s+No\.?\s*([0-9]+[A-Za-z]?\s*/\s*\d{{4}})", title, re.I)
    number = re.sub(r"\s", "", m.group(1)) if m else title.strip()
    subject = title.split(" : ", 1)[1] if " : " in title else title
    return number[:80], subject.strip()[:250]

def act_for(title):
    old = bool(re.search(r"Act,?\s*\(?1961", title))
    new = bool(re.search(r"Act,?\s*\(?2025", title))
    if old and new:
        return "Both Income-tax Acts"
    return "Income-tax Act, 2025" if new else "Income-tax Act, 1961" if old else NS

def read_feed(kind, data):
    try:
        entries = ET.fromstring(data).findall("./channel/item")
    except ET.ParseError:
        raise CollectError("The feed was not in the expected format.")
    if not entries:
        raise CollectError("The feed held no items.")
    items = []
    for entry in entries:
        title = " ".join((entry.findtext("title") or "").split())
        link = (entry.findtext("link") or "").strip()
        try:
            published = parsedate_to_datetime(entry.findtext("pubDate")).astimezone(ZoneInfo("Asia/Kolkata")).date()
        except (TypeError, ValueError):
            raise CollectError("A publish date in the feed was not understood.")
        if not title or not official(link):
            raise CollectError("A feed item had no title or official link.")
        link = link.split("?redirect=")[0]
        if len(link) > 500:
            link = link.split("?")[0][:500]
        number, subject = parse_title(kind, title)
        items.append(dict(type=kind, number=number, subject=subject, title=title, issue_date=published,
                          url=link, data=None))
    return items

def pdf_link(page, base):
    """The address behind the 'Download PDF' button of a document page, if there is one."""
    m = re.search(r"<a\b([^>]*)>\s*Download PDF", page, re.I)
    href = m and re.search(r'href="([^"]+)"', m.group(1))
    return urljoin(base, html.unescape(href.group(1))) if href else None

def fetch_pdf(page_url):
    link = pdf_link(fetch(page_url).decode("utf-8", "replace"), page_url)
    if not link:
        return None
    time.sleep(PAUSE)
    data = fetch(link)
    return data if data[:5] == b"%PDF-" else None

def exists(item):
    rows = Update.objects.filter(authority="CBDT", type=item["type"])
    if rows.filter(official_link=item["url"]).exists():
        return True
    rows = rows.filter(number=item["number"])
    if item["type"] == "Press release":
        rows = rows.filter(issue_date=item["issue_date"])
    return rows.exists()

def store(item):
    if exists(item):
        return None
    data = item["data"]
    u = Update(head="IT", authority="CBDT", type=item["type"], number=item["number"], subject=item["subject"],
               act=act_for(item["title"]), issue_date=item["issue_date"], official_link=item["url"],
               collected=True, needs_manual_review=True)
    if data:
        u.pdf_hash = hashlib.sha256(data).hexdigest()
        u.pdf_text, u.needs_manual_review = sharing.read_pdf(BytesIO(data))
        u.pdf.save(f"it-{u.pdf_hash[:16]}.pdf", ContentFile(data), save=False)
    u.save()
    Summary.objects.create(update=u, subject_line=u.subject, impact="Medium", impact_reason="Not yet assessed.")
    return u

def attach_pdf(item):
    """Adds the PDF to a new item when the site allows it. Returns a problem to report, or None."""
    if "documents" in refusals():
        return None
    try:
        time.sleep(PAUSE)
        item["data"] = fetch_pdf(item["url"])
    except Refused as e:
        note_refusal("documents", str(e))
    except CollectError as e:
        return f"PDF not fetched for {item['number'][:30]}: {e}"

def recheck(limit=5):
    """Re-reads recently published documents once a day to detect amendments."""
    if "documents" in refusals():
        return
    now = timezone.now()
    rows = Update.objects.filter(collected=True, issue_date__gte=timezone.localdate() - timedelta(days=30)).exclude(pdf_hash="")
    rows = [u for u in rows if not u.rechecked or u.rechecked < now - timedelta(hours=24)][:limit]
    for u in rows:
        try:
            data = fetch_pdf(u.official_link)
        except Refused as e:
            note_refusal("documents", str(e))
            return
        except CollectError:
            data = None
        if not data:
            Source.objects.filter(name=INCOME_TAX).update(
                failed=True, message=f"Could not re-read {u.type} {u.number[:30]} to look for amendments.")
            continue
        u.rechecked = now
        digest = hashlib.sha256(data).hexdigest()
        if digest != u.pdf_hash:
            u.pdf_hash, u.state = digest, "amended"
            u.pdf_text, u.needs_manual_review = sharing.read_pdf(BytesIO(data))
            u.pdf.save(f"it-{digest[:16]}.pdf", ContentFile(data), save=False)
            Summary.objects.filter(update=u).update(approved=False, approved_by=None, approved_at=None)
        u.save()

def ensure_sources():
    rows = [(INCOME_TAX, BASE + "/en/notifications", True),
            ("CBIC", "https://taxinformation.cbic.gov.in/", False),
            ("GSTN", "https://www.gst.gov.in/", False),
            ("GST Council", "https://gstcouncil.gov.in/", False),
            ("e-Gazette", "https://egazette.gov.in/", False),
            ("PIB", "https://www.pib.gov.in/", False)]
    for name, url, automated in rows:
        s, _ = Source.objects.get_or_create(name=name, defaults={"url": url, "method": ""})
        method = METHOD if automated else "Manual upload"
        if s.method != method:  # discard check times left by an earlier method
            s.last_checked, s.failed, s.message = None, False, ""
        s.url, s.automated, s.method = url, automated, method
        if not automated:
            s.failed, s.message, s.last_checked = False, "Not automated. Check the site and upload manually.", None
        s.save()

def gather():
    """Returns (new items, problems). A refused feed is remembered and not asked again."""
    found, errors = [], []
    for kind, slug in FEEDS:
        if "feed " + slug in refusals():
            errors.append(f"{kind}s: feed refused earlier; automatic reading stopped.")
            continue
        print(f"{kind}s: reading the official feed...", flush=True)
        try:
            items = read_feed(kind, fetch(feed_url(slug)))
        except Refused as e:
            note_refusal("feed " + slug, str(e))
            errors.append(f"{kind}s: {e} Automatic reading stopped.")
            continue
        except CollectError as e:
            errors.append(f"{kind}s: {e}")
            continue
        new = [i for i in items if i["issue_date"] >= START and not exists(i)]
        print(f"{kind}s: feed read, {len(new)} new item(s).", flush=True)
        found += new
        time.sleep(PAUSE)
    return found, errors

def run_once():
    ensure_sources()
    found, errors = gather()
    added = []
    for item in sorted(found, key=lambda i: i["issue_date"]):
        problem = attach_pdf(item)
        if problem:
            print(problem, flush=True)
        u = store(item)
        if u:
            added.append(u)
            print(f"Added {u.type} {u.number[:40]}" + (" with PDF." if u.pdf else " (link only, no PDF)."), flush=True)
    source = Source.objects.get(name=INCOME_TAX)
    without = sum(1 for u in added if not u.pdf)
    note = f"{len(added)} new." + (f" {without} without PDF." if without else "")
    if "documents" in refusals():
        note += " The site refuses PDF downloads; open the official link to get them."
    source.failed = bool(errors)
    source.message = ("; ".join(errors) if errors else note)[:200]
    if not errors:
        source.last_checked = timezone.now()
    source.save()
    return added, errors, note
