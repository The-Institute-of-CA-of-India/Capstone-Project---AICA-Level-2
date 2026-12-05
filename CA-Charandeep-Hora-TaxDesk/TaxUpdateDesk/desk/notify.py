"""Internal alerts and digests by email. Recipients are team members only, never clients."""
import json, threading, time, traceback
from datetime import datetime, timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.db import close_old_connections
from django.utils import timezone
from . import backup, mailer
from .models import SendLog, Source, Update

SEND_AT = (18, 30)  # 6:30 PM India time
SATURDAY = 5
RETRY = timedelta(minutes=30)
RECENT = timedelta(days=15)  # older items never raise an instant alert

def load():
    try:
        return json.loads((settings.DATA_DIR / "notify.json").read_text())
    except (OSError, ValueError):
        return {}

def store(state):
    (settings.DATA_DIR / "notify.json").write_text(json.dumps(state))

def team():
    return list(User.objects.filter(is_active=True).exclude(email="").order_by("username"))

def last_slot(now, weekday=None):
    """The most recent 6:30 PM (on the given weekday, if any) that has passed."""
    slot = timezone.localtime(now).replace(hour=SEND_AT[0], minute=SEND_AT[1], second=0, microsecond=0)
    while slot > now or (weekday is not None and slot.weekday() != weekday):
        slot -= timedelta(days=1)
    return slot

def line(u):
    s = u.summary
    status = "Approved" if s.approved else "Pending review"
    return (f"[{s.impact}] {u.authority} {u.type} {u.number} dated {u.issue_date:%d-%m-%Y}\n"
            f"{s.subject_line}\n{status}")

def digest_body(heading, updates):
    parts = [heading]
    parts += [line(u) for u in updates[:100]] or ["No new updates."]
    if len(updates) > 100:
        parts.append(f"...and {len(updates) - 100} more. See the dashboard.")
    problems = [f"{s.name}: {s.message}" for s in Source.objects.filter(automated=True) if s.alert or s.failed]
    if problems:
        parts.append("NEEDS ATTENTION\n" + "\n".join(problems))
    parts.append("Internal message for the team of C S Hora & Co. Not for forwarding to clients.")
    return "\n\n".join(parts)

def deliver(subject, body, updates, people, by=None):
    with mailer.connection() as send:
        for person in people:
            send(person.email, subject, body)
            log = SendLog.objects.create(recipient=person.username, channel="email", subject=subject[:200],
                                         body=body, by=by, result="Sent (team alert)")
            log.updates.set(updates)

def high_items(now):
    return list(Update.objects.select_related("summary").filter(
        is_sample=False, summary__impact="High", issue_date__gte=(now - RECENT).date()))

def digest(kind, since, now, people, by=None):
    updates = list(Update.objects.select_related("summary").filter(is_sample=False, captured__gt=since)
                   .order_by("-issue_date", "-id"))
    heading = f"{kind} digest: {len(updates)} update(s) added since {timezone.localtime(since):%d-%m-%Y %H:%M}"
    body = digest_body(heading, updates)
    if updates or "NEEDS ATTENTION" in body or by:
        deliver(f"Tax Update Desk: {heading}", body, updates[:100], people, by)
    return len(updates)

def run(now=None):
    """Sends whatever is due. Safe to call every minute."""
    now = now or timezone.now()
    if not mailer.config():
        return
    state = load()
    if "daily_from" not in state:  # first run: start from now, so old items do not flood the team
        state = {"daily_from": now.isoformat(), "weekly_from": now.isoformat(),
                 "alerted": [u.pk for u in high_items(now)]}
        store(state)
        return
    if state.get("retry_after") and now < datetime.fromisoformat(state["retry_after"]):
        return
    people = team()
    try:
        fresh = [u for u in high_items(now) if u.pk not in state["alerted"]]
        if fresh:
            if not people:
                raise mailer.MailError("No team member has an email address. Add one on the Team page.")
            deliver(f"Tax Update Desk: {len(fresh)} high-impact update(s)",
                    digest_body("High-impact update(s)", fresh), fresh, people)
            state["alerted"] += [u.pk for u in fresh]
            store(state)
        for key, kind, weekday in [("daily_from", "Daily", None), ("weekly_from", "Weekly", SATURDAY)]:
            since = datetime.fromisoformat(state[key])
            slot = last_slot(now, weekday)
            if since < slot:
                if not people:
                    raise mailer.MailError("No team member has an email address. Add one on the Team page.")
                digest(kind, since, now, people)
                state[key] = now.isoformat()
                store(state)
        state.pop("error", None)
        state.pop("retry_after", None)
    except mailer.MailError as e:
        state["error"] = f"{timezone.localtime(now):%d-%m-%Y %H:%M} {e}"
        state["retry_after"] = (now + RETRY).isoformat()
    store(state)

def loop():
    while True:
        try:
            close_old_connections()
            backup.auto(settings.DATA_DIR)
            run()
        except Exception:
            traceback.print_exc()
        time.sleep(60)

def start():
    threading.Thread(target=loop, daemon=True).start()
