"""Email-to-task: reading subjects, matching people/clients/dates, the sender check, and a pretend
Gmail inbox. Today is pretended to be Monday 7 December 2026. No real email is sent or read."""
from datetime import date
from email.message import EmailMessage

import pytest

from app import duedates as dd
from app import email_tasks as et
from tests.conftest import CSRF, add_user, run_sql

TODAY = date(2026, 12, 7)
GMAIL = "demo.firm@gmail.com"


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dd, "today", lambda: TODAY)


# ---------------------------------------------------------------- reading the subject

def test_split_subject():
    assert et.split_subject("TASK @Neha Bank reco – Demo Alpha Traders – 11 Dec") == \
        ("Neha", "Bank reco", "Demo Alpha Traders", "11 Dec")
    assert et.split_subject("task: @neha Prepare MIS - Friday") == ("neha", "Prepare MIS", None, "Friday")
    assert et.split_subject("TASK @Neha Bank reco | Demo Alpha | 11 Dec") == ("Neha", "Bank reco", "Demo Alpha", "11 Dec")
    assert et.split_subject("TASK @Neha Reco – part 2 – Demo Alpha – 11 Dec") == \
        ("Neha", "Reco – part 2", "Demo Alpha", "11 Dec")


@pytest.mark.parametrize("subject, problem", [
    ("Bank reco for Neha", "must start with the word TASK"),
    ("TASK Bank reco – 11 Dec", "write @ and the person's name"),
    ("TASK @Neha Bank reco", "due date is missing"),
])
def test_split_subject_problems(subject, problem):
    with pytest.raises(et.TaskEmailError, match=problem):
        et.split_subject(subject)


@pytest.mark.parametrize("text, expected", [
    ("11 Dec", date(2026, 12, 11)), ("11th December", date(2026, 12, 11)), ("Dec 11", date(2026, 12, 11)),
    ("11 Dec 2027", date(2027, 12, 11)), ("11/12/2026", date(2026, 12, 11)), ("11/12", date(2026, 12, 11)),
    ("11.12.26", date(2026, 12, 11)), ("2026-12-11", date(2026, 12, 11)), ("today", TODAY),
    ("Tomorrow", date(2026, 12, 8)), ("Friday", date(2026, 12, 11)), ("monday", TODAY),
    ("4 Jan", date(2027, 1, 4)),            # no year: the nearest 4 January is next month
    ("30 Nov", date(2026, 11, 30)),         # ...and the nearest 30 November was last week
])
def test_parse_due(text, expected):
    assert et.parse_due(text, TODAY) == expected


@pytest.mark.parametrize("text", ["31 Feb", "soon", "13/13/2026"])
def test_parse_due_problems(text):
    with pytest.raises(et.TaskEmailError):
        et.parse_due(text, TODAY)


PEOPLE = [{"name": "Neha Test", "email": "neha.t@demo-firm.test"},
          {"name": "Neha Sharma", "email": "nsharma@demo-firm.test"},
          {"name": "Ravi Kumar", "email": "ravi@demo-firm.test"}]


def test_match_person():
    assert et.match_person("Ravi", PEOPLE)["name"] == "Ravi Kumar"
    assert et.match_person("NehaSharma", PEOPLE)["name"] == "Neha Sharma"
    assert et.match_person("neha.t", PEOPLE)["name"] == "Neha Test"
    with pytest.raises(et.TaskEmailError, match="More than one person matches @Neha. Use the full name: @NehaTest, @NehaSharma"):
        et.match_person("Neha", PEOPLE)
    with pytest.raises(et.TaskEmailError, match="Could not find a person called @Priya. People you can assign to"):
        et.match_person("Priya", PEOPLE)


CLIENTS = [{"id": 1, "name": "Demo Mehta Textiles Pvt Ltd"}, {"id": 2, "name": "Demo Alpha Traders"},
           {"id": 3, "name": "Demo Alpha Advisors LLP"}]


def test_match_client():
    assert et.match_client("demo alpha traders", CLIENTS)["id"] == 2
    assert et.match_client("Mehta Tex", CLIENTS)["id"] == 1                       # part of the name
    assert et.match_client("Demo Mehta Textile Pvt Ltd", CLIENTS)["id"] == 1      # close spelling
    with pytest.raises(et.TaskEmailError, match="matches more than one client"):
        et.match_client("Alpha", CLIENTS)
    with pytest.raises(et.TaskEmailError, match="Could not find a client called 'Zeta Corp'"):
        et.match_client("Zeta Corp", CLIENTS)


# ---------------------------------------------------------------- the sender check

def mail(sender, subject, body="Please finish by Friday.", auth="dkim=pass header.i=@{domain}", extra_auth=None,
         message_id=None):
    msg = EmailMessage()
    domain = sender.split("@")[1]
    if auth:
        msg["Authentication-Results"] = "mx.google.com; " + auth.format(domain=domain)
    if extra_auth:
        msg["Authentication-Results"] = extra_auth
    msg["From"] = f"Someone <{sender}>"
    msg["To"] = GMAIL
    msg["Subject"] = subject
    msg["Message-ID"] = message_id or f"<{abs(hash((sender, subject)))}@mail.example>"
    msg.set_content(body)
    return msg


def test_sender_check():
    assert et.sender_is_genuine(mail("asha@gmail.com", "x"), "asha@gmail.com")
    assert et.sender_is_genuine(mail("asha@firm.example", "x", auth="spf=pass (ok) smtp.mailfrom=asha@firm.example"),
                                "asha@firm.example")
    assert not et.sender_is_genuine(mail("asha@gmail.com", "x", auth="dkim=fail header.i=@gmail.com"), "asha@gmail.com")
    assert not et.sender_is_genuine(mail("asha@gmail.com", "x", auth=None), "asha@gmail.com")
    # A forger adds a "pass" header BELOW Gmail's real "fail" one - only the top one counts.
    forged = mail("asha@gmail.com", "x", auth="dkim=fail header.i=@gmail.com",
                  extra_auth="mx.google.com; dkim=pass header.i=@gmail.com")
    assert not et.sender_is_genuine(forged, "asha@gmail.com")


# ---------------------------------------------------------------- the pretend inbox

class FakeInbox:
    """Stands in for imaplib.IMAP4_SSL: holds messages, reports UNSEEN ones, records \\Seen flags."""
    messages = {}

    def __init__(self, host, timeout=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        return "OK", []

    def select(self, box):
        return "OK", []

    def search(self, charset, criteria):
        nums = [n for n, m in FakeInbox.messages.items()
                if "\\Seen" not in m["flags"] and "task" in str(m["msg"]["Subject"]).lower()]
        return "OK", [b" ".join(nums)]

    def fetch(self, number, what):
        return "OK", [(number + b" (BODY[] {1}", FakeInbox.messages[number]["msg"].as_bytes()), b")"]

    def store(self, number, op, flag):
        FakeInbox.messages[number]["flags"].add(flag)
        return "OK", []


@pytest.fixture
def inbox(app, login_as, monkeypatch):
    monkeypatch.setenv("GMAIL_ADDRESS", GMAIL)
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "abcdefghijklmnop")
    monkeypatch.setattr(et.imaplib, "IMAP4_SSL", FakeInbox)
    replies = []
    monkeypatch.setattr(et, "send_email", lambda *a, **k: replies.append(k))
    login_as("admin", name="Asha Admin", email="asha@gmail.com")
    add_user(app, "manager", name="Meera Manager", email="meera@gmail.com")
    neha = add_user(app, "staff", name="Neha Test", email="neha@demo-firm.test")
    run_sql(app, "INSERT INTO clients (name, type) VALUES ('Demo Alpha Traders', 'firm')")
    FakeInbox.messages = {}

    def deliver(*mails):
        for m in mails:
            FakeInbox.messages[str(len(FakeInbox.messages) + 1).encode()] = {"msg": m, "flags": set()}
    return {"deliver": deliver, "replies": replies, "neha": neha}


def test_inbox_turns_good_mails_into_tasks_and_ignores_others(inbox, app):
    inbox["deliver"](
        mail("asha@gmail.com", "TASK @Neha Bank reco – Demo Alpha – 11 Dec", body="Use the HDFC statements."),
        mail("meera@gmail.com", "TASK @Nehaa GST data – 12 Dec"),                           # unknown person
        mail("stranger@gmail.com", "TASK @Neha Pay me – 11 Dec"),                          # not Admin/Manager
        mail("asha@gmail.com", "TASK @Neha Fake – 11 Dec", auth="dkim=fail header.i=@gmail.com"),  # forged
        mail("asha@gmail.com", "Re: about the TASK list"),                                 # not starting with TASK
    )
    with app.app_context():
        result = et.check_inbox(force=True)
    assert result == "1 task created, 1 mail could not be understood (sender told why), 2 ignored (not from an Admin or Manager)"

    task = run_sql(app, "SELECT * FROM tasks")[0]
    assert (task["title"], task["original_due"], task["assigned_to"], task["is_special"]) == \
        ("Bank reco", "2026-12-11", inbox["neha"], 1)
    assert task["notes"].strip() == "Use the HDFC statements." and task["client_id"] is not None
    assert run_sql(app, "SELECT action FROM audit_log WHERE action = 'email_task'")

    replies = {r["to"]: r for r in inbox["replies"]}
    assert set(replies) == {"asha@gmail.com", "meera@gmail.com"}                     # never the stranger
    ok = replies["asha@gmail.com"]
    assert ok["subject"] == "Re: TASK @Neha Bank reco – Demo Alpha – 11 Dec"
    assert "Assigned to: Neha Test" in ok["body"] and "Due: Friday, 11 December 2026" in ok["body"]
    assert ok["headers"]["In-Reply-To"].startswith("<")                              # stays in the same thread
    assert "Could not find a person called @Nehaa" in replies["meera@gmail.com"]["body"]

    flags = {n: m["flags"] for n, m in FakeInbox.messages.items()}
    assert "\\Seen" in flags[b"1"] and "\\Seen" in flags[b"2"]                        # handled -> read
    assert not flags[b"3"] and not flags[b"4"]                                        # ignored -> left unread


def test_same_mail_never_makes_two_tasks(inbox, app):
    message = mail("asha@gmail.com", "TASK @Neha Bank reco – 11 Dec", message_id="<one@mail.example>")
    inbox["deliver"](message)
    with app.app_context():
        et.check_inbox(force=True)
        FakeInbox.messages[b"1"]["flags"].clear()        # as if marking it read had failed
        et.check_inbox(force=True)
    assert run_sql(app, "SELECT COUNT(*) FROM tasks")[0][0] == 1
    assert len(inbox["replies"]) == 1


def test_switched_off_by_default(inbox, app):
    inbox["deliver"](mail("asha@gmail.com", "TASK @Neha Bank reco – 11 Dec"))
    with app.app_context():
        assert et.check_inbox() == "Email-to-task is switched off."
    assert run_sql(app, "SELECT COUNT(*) FROM tasks")[0][0] == 0


def test_settings_page_toggle_and_check_now(inbox, app, client):
    client.post("/settings/email-to-task/toggle", data={"csrf_token": CSRF})
    assert run_sql(app, "SELECT value FROM settings WHERE key = 'email_tasks_enabled'")[0][0] == "1"
    inbox["deliver"](mail("asha@gmail.com", "TASK @Neha Bank reco – 11 Dec"))
    page = client.post("/settings/email-to-task/check-now", data={"csrf_token": CSRF}, follow_redirects=True)
    assert "Inbox checked: 1 task created" in page.get_data(as_text=True)


def test_only_admin_opens_email_to_task_settings(app, client, login_as):
    login_as("manager")
    assert client.get("/settings/email-to-task").status_code == 403
