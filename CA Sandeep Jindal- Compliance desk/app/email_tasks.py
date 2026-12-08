"""Email-to-task (CLAUDE.md section 9).

Every 5 minutes the firm's Gmail inbox is checked (IMAP) for UNREAD mails whose subject starts
with TASK, for example:   TASK @Neha Bank reco – Demo Alpha Traders – 11 Dec
                          TASK @who   title    – client (optional)  – due date

Safety rules:
- Only mails from ACTIVE Admin or Manager email addresses are used, and only if Gmail's own
  check (the top Authentication-Results header) says the mail really came from that address
  (DKIM / SPF / DMARC "pass"). Anyone can type a fake "From" address; they cannot fake that check.
- Mails from anyone else are ignored completely: no task, no reply, left unread.
- Each mail is marked read after it is handled, and its Message-ID is remembered, so it is never
  turned into a task twice.
The sender always gets a reply in the same thread: a confirmation, or a clear explanation.
"""
import difflib
import email
import imaplib
import json
import re
import threading
from datetime import date, datetime, timedelta
from email import policy
from email.utils import parseaddr

from flask import Blueprint, flash, redirect, render_template, url_for

from . import duedates as dd
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting
from .email_settings import gmail_details
from .emails import IMAP_HOST, TIMEOUT_SECONDS, EmailError, nice_long_date, send_email
from .setup_wizard import _set_setting

bp = Blueprint("email_tasks", __name__, url_prefix="/settings/email-to-task")

SEPARATORS = re.compile(r"\s+[–—-]\s+|\s*\|\s*")      # –  —  " - "  or |
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun",
                                      "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
REMEMBER_IDS = 200
NOTES_LIMIT = 1000
_check_lock = threading.Lock()

FORMAT_HELP = (
    "Please send it again with the subject in this format:\n"
    "  TASK @Name What to do – Client – Due date\n"
    "For example:\n"
    "  TASK @Neha Bank reconciliation – Demo Alpha Traders – 11 Dec\n"
    "The client is optional:  TASK @Neha Prepare MIS – Friday\n"
    "Dates can be written as 11 Dec, 11/12/2026, 2026-12-11, today, tomorrow or a weekday."
)


class TaskEmailError(Exception):
    """Something in the subject could not be understood; the message is sent back to the sender."""


# ============================================================================
# Reading the subject (pure functions - no database, easy to test)
# ============================================================================

def split_subject(subject):
    """'TASK @Neha Bank reco – Demo Alpha – 11 Dec' -> ('Neha', 'Bank reco', 'Demo Alpha', '11 Dec')."""
    match = re.match(r"^\s*task\b[:\s]*", subject or "", re.IGNORECASE)
    if not match:
        raise TaskEmailError("The subject must start with the word TASK.")
    parts = [p.strip() for p in SEPARATORS.split(subject[match.end():]) if p.strip()]
    first = re.match(r"^@(\S+)\s+(.+)$", parts[0]) if parts else None
    if not first:
        raise TaskEmailError("After TASK, write @ and the person's name, then what needs to be done.")
    token, title = first.group(1).strip(",:;"), first.group(2).strip()
    if len(parts) == 1:
        raise TaskEmailError("The due date is missing. Add it at the end, after a dash.")
    if len(parts) == 2:
        return token, title, None, parts[1]
    # 3 or more parts: the last is the date, the one before it the client; anything else is part of the title.
    title = " – ".join([title] + parts[1:-2])
    return token, title, parts[-2], parts[-1]


def _nearest_year(month, day, today):
    """No year written: pick the year that puts the date nearest to today."""
    options = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            options.append(date(year, month, day))
        except ValueError:
            pass
    if not options:
        raise TaskEmailError("That date does not exist.")
    return min(options, key=lambda d: abs((d - today).days))


def _make_date(year, month, day, today):
    if year is None:
        return _nearest_year(month, day, today)
    year = int(year)
    if year < 100:
        year += 2000
    try:
        return date(year, month, day)
    except ValueError:
        raise TaskEmailError("That date does not exist.") from None


def parse_due(text, today):
    """'11 Dec', '11 December 2026', 'Dec 11', '11/12/2026', '2026-12-11', 'today', 'tomorrow', 'Friday'."""
    t = text.strip().lower().rstrip(".")
    if t == "today":
        return today
    if t == "tomorrow":
        return today + timedelta(days=1)
    if t[:3] in WEEKDAYS and t.isalpha():
        ahead = (WEEKDAYS.index(t[:3]) - today.weekday()) % 7     # today counts if it is that weekday
        return today + timedelta(days=ahead)

    if m := re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t):
        return _make_date(m.group(1), int(m.group(2)), int(m.group(3)), today)
    if m := re.fullmatch(r"(\d{1,2})[/.](\d{1,2})(?:[/.](\d{2}|\d{4}))?", t):           # Indian order: day/month
        return _make_date(m.group(3), int(m.group(2)), int(m.group(1)), today)
    if m := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)\.?(?:,?\s+(\d{4}))?", t):
        if m.group(2)[:3] in MONTHS:
            return _make_date(m.group(3), MONTHS[m.group(2)[:3]], int(m.group(1)), today)
    if m := re.fullmatch(r"([a-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", t):
        if m.group(1)[:3] in MONTHS:
            return _make_date(m.group(3), MONTHS[m.group(1)[:3]], int(m.group(2)), today)
    raise TaskEmailError(f"Could not read the date '{text}'.")


def match_person(token, users):
    """@Neha -> the user whose first name, full name (no spaces) or email name is 'neha'."""
    key = token.lower()
    found = [u for u in users if key in (
        u["name"].split()[0].lower(), u["name"].replace(" ", "").lower(),
        u["email"].lower(), u["email"].split("@")[0].lower())]
    if len(found) == 1:
        return found[0]
    names = ", ".join(u["name"] for u in users)
    if found:
        options = ", ".join("@" + u["name"].replace(" ", "") for u in found)
        raise TaskEmailError(f"More than one person matches @{token}. Use the full name: {options}.")
    raise TaskEmailError(f"Could not find a person called @{token}. People you can assign to: {names}.")


def match_client(text, clients):
    """Loose match: exact name, then 'contains', then the closest spelling (difflib)."""
    wanted = text.lower().strip()
    names = {c["name"].lower(): c for c in clients}
    if wanted in names:
        return names[wanted]
    containing = [c for name, c in names.items() if wanted in name]
    if len(containing) == 1:
        return containing[0]
    if len(containing) > 1:
        raise TaskEmailError(f"'{text}' matches more than one client: "
                             + ", ".join(c["name"] for c in containing[:5]) + ". Write more of the name.")
    close = difflib.get_close_matches(wanted, list(names), n=1, cutoff=0.6)
    if close:
        return names[close[0]]
    hints = difflib.get_close_matches(wanted, list(names), n=3, cutoff=0.3)
    hint = (" Did you mean: " + ", ".join(names[h]["name"] for h in hints) + "?") if hints else ""
    raise TaskEmailError(f"Could not find a client called '{text}'.{hint}")


def sender_is_genuine(msg, sender):
    """Gmail adds its own 'Authentication-Results' header at the TOP. Only that first one is trusted
    (a sender could add a fake one lower down). It must say the mail really came from the sender's domain."""
    results = msg.get_all("Authentication-Results") or []
    if not results:
        return False
    top = str(results[0]).lower()
    domain = sender.split("@")[-1].lower()
    return bool(
        re.search(rf"dmarc=pass[^;]*header\.from={re.escape(domain)}", top)
        or re.search(rf"dkim=pass[^;]*header\.(?:i=@|d=){re.escape(domain)}", top)
        or re.search(rf"spf=pass[^;]*smtp\.mailfrom=[^;\s]*@{re.escape(domain)}", top)
    )


# ============================================================================
# Turning one mail into a task
# ============================================================================

def _people():
    return get_db().execute("SELECT * FROM users WHERE active = 1 AND role != 'partner' ORDER BY name").fetchall()


def create_task_from_mail(subject, body, sender_user):
    """Create the special task. Returns the reply text. Raises TaskEmailError if not understood."""
    today = dd.today()
    token, title, client_text, due_text = split_subject(subject)
    person = match_person(token, _people())
    client = None
    if client_text:
        clients = get_db().execute("SELECT id, name FROM clients WHERE active = 1").fetchall()
        client = match_client(client_text, clients)
    due = parse_due(due_text, today)

    db = get_db()
    cursor = db.execute(
        "INSERT INTO tasks (client_id, title, original_due, assigned_to, created_by, status, notes, is_special) "
        "VALUES (?, ?, ?, ?, ?, 'Pending', ?, 1)",
        (client["id"] if client else None, title, due.isoformat(), person["id"], sender_user["id"],
         (body or "").strip()[:NOTES_LIMIT] or None),
    )
    audit("email_task", "tasks", cursor.lastrowid,
          f"Task '{title}' for {person['name']} due {due.isoformat()} created from {sender_user['email']}'s email",
          user_id=sender_user["id"])
    db.commit()

    lines = ["Task created in Compliance Desk:", "", f"  {title}"]
    if client:
        lines.append(f"  Client: {client['name']}")
    lines += [f"  Assigned to: {person['name']}", f"  Due: {nice_long_date(due)}"]
    if due < today:
        lines.append("  Note: this date has already passed.")
    lines += ["", f"It is on the dashboard under Special tasks. To alert {person['name'].split()[0]} on WhatsApp, "
              "open the task in Compliance Desk.", "", "– Compliance Desk"]
    return "\n".join(lines)


def error_reply(problem):
    names = ", ".join(u["name"] for u in _people())
    return ("Sorry, a task could not be created from your email:\n\n"
            f"  {problem}\n\n{FORMAT_HELP}\n\nPeople you can assign to: {names}\n\n– Compliance Desk")


def _plain_body(msg):
    part = msg.get_body(preferencelist=("plain",))
    return part.get_content() if part else ""


# ============================================================================
# Checking the inbox
# ============================================================================

def _remembered():
    return json.loads(get_setting("email_task_seen_ids", "[]"))


def _remember(ids):
    _set_setting(get_db(), "email_task_seen_ids", json.dumps(ids[-REMEMBER_IDS:]))
    get_db().commit()


def check_inbox(force=False):
    """Look for TASK mails and handle them. Returns a short result in plain words."""
    with _check_lock:
        if not force and get_setting("email_tasks_enabled", "0") != "1":
            return "Email-to-task is switched off."
        address, password = gmail_details()
        if not (address and password):
            return _finish("Not checked: Gmail is not set up (Settings > Gmail).")

        allowed = {u["email"].lower(): u for u in get_db().execute(
            "SELECT * FROM users WHERE active = 1 AND role IN ('admin', 'manager')")}
        seen_ids = _remembered()
        created = failed = ignored = 0
        try:
            with imaplib.IMAP4_SSL(IMAP_HOST, timeout=TIMEOUT_SECONDS) as conn:
                conn.login(address, password)
                conn.select("INBOX")
                status, data = conn.search(None, '(UNSEEN SUBJECT "TASK")')
                for number in (data[0].split() if status == "OK" and data and data[0] else []):
                    # BODY.PEEK reads the mail WITHOUT marking it read (so ignored mails stay unread).
                    status, parts = conn.fetch(number, "(BODY.PEEK[])")
                    raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
                    if raw is None:
                        continue
                    msg = email.message_from_bytes(raw, policy=policy.default)
                    subject = str(msg["Subject"] or "").strip()
                    if not re.match(r"^\s*task\b", subject, re.IGNORECASE):
                        continue                                 # Gmail's search also finds "TASK" mid-subject
                    sender = parseaddr(str(msg["From"] or ""))[1].lower()
                    user = allowed.get(sender)
                    if user is None or not sender_is_genuine(msg, sender):
                        ignored += 1
                        continue
                    message_id = str(msg["Message-ID"] or f"{sender}|{subject}|{msg['Date']}")
                    if message_id not in seen_ids:
                        try:
                            reply = create_task_from_mail(subject, _plain_body(msg), user)
                            created += 1
                        except TaskEmailError as problem:
                            reply = error_reply(str(problem))
                            failed += 1
                        seen_ids.append(message_id)
                        _remember(seen_ids)                      # remembered BEFORE replying
                        _reply(address, password, sender, subject, message_id, reply)
                    conn.store(number, "+FLAGS", "\\Seen")
        except imaplib.IMAP4.error:
            return _finish("Not checked: Gmail rejected the login. Check the App Password and that IMAP is on.")
        except OSError:
            return _finish("Not checked: could not reach Gmail.")

        result = f"{created} task{'' if created == 1 else 's'} created"
        if failed:
            result += f", {failed} mail{'' if failed == 1 else 's'} could not be understood (sender told why)"
        if ignored:
            result += f", {ignored} ignored (not from an Admin or Manager)"
        return _finish(result)


def _reply(address, password, to, subject, message_id, body):
    """Reply in the same email thread. A failed reply does not undo the task."""
    headers = {"In-Reply-To": message_id, "References": message_id}
    reply_subject = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    try:
        send_email(address, password, to=to, subject=reply_subject, body=body, headers=headers)
    except EmailError:
        pass


def _finish(result):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    _set_setting(get_db(), "email_tasks_last_result", f"{now} - {result}")
    get_db().commit()
    return result


# ============================================================================
# Settings -> Email-to-task
# ============================================================================

@bp.get("")
@roles_required("admin")
def page():
    recent = get_db().execute(
        "SELECT a.*, u.name AS user_name FROM audit_log a LEFT JOIN users u ON u.id = a.user_id "
        "WHERE a.action = 'email_task' ORDER BY a.id DESC LIMIT 20").fetchall()
    senders = get_db().execute("SELECT name, email FROM users WHERE active = 1 AND role IN ('admin', 'manager') "
                               "ORDER BY name").fetchall()
    return render_template("admin/email_tasks.html", on=get_setting("email_tasks_enabled", "0") == "1",
                           last=get_setting("email_tasks_last_result", ""), recent=recent, senders=senders,
                           gmail=gmail_details()[0], gmail_ready=all(gmail_details()))


@bp.post("/toggle")
@roles_required("admin")
def toggle():
    on = get_setting("email_tasks_enabled", "0") != "1"
    db = get_db()
    _set_setting(db, "email_tasks_enabled", "1" if on else "0")
    audit("update", "settings", None, f"Email-to-task switched {'on' if on else 'off'}")
    db.commit()
    flash(f"Email-to-task is now {'ON – the inbox is checked every 5 minutes' if on else 'off'}.", "success")
    return redirect(url_for(".page"))


@bp.post("/check-now")
@roles_required("admin")
def check_now():
    flash(f"Inbox checked: {check_inbox(force=True)}", "success")
    return redirect(url_for(".page"))
