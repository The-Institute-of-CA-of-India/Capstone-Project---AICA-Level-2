"""MSME Compliance Desk - drafts of reminders. This file never sends anything.

You do not need to open this file. Run app.py.
A draft is opened in your own e-mail program or WhatsApp only after a Reviewer approves it, and you press Send there.
"""
import re
from datetime import date
from urllib.parse import quote

import md_calc as calc
import md_vendors as ven
from md_checks import data_date
from md_db import DeskError, email_ok, fy_end, fy_label, fy_of, mobile, now, rupees, show_date

DUES, DATA, CERT, BALANCE = "Dues to pay", "Send the latest Tally data", "Ask for Udyam certificate", "Ask to confirm balance"
KINDS = {DUES: "client", DATA: "client", CERT: "vendor", BALANCE: "vendor"}
ABOUT = {DUES: "To the client: MSME bills overdue and due in the next 15 days.", DATA: "To the client: please send the entries after the last date in the app.",
         CERT: "To vendors whose MSME status is still pending.", BALANCE: "To vendors with an unpaid balance."}
MAIL, WHATSAPP = "E-mail", "WhatsApp"
LIMIT = 1800            # longer links are cut by Windows, so the text is copied instead


def people(client, kind, fy):
    """Who can get this reminder: [dict(vendor_id, name, email, phone, what, last)]."""
    p = client.profile()
    last = {(r["vendor_id"] or 0, r["kind"]): r["at"] for r in client.q("SELECT vendor_id, kind, MAX(opened_at) AS at FROM reminders WHERE opened_at IS NOT NULL GROUP BY vendor_id, kind")}
    if KINDS[kind] == "client":
        return [dict(vendor_id=0, name=p["contact"] or p["name"], email=p["email"] or "", phone=p["phone"] or "", what=p["name"], last=last.get((0, kind)))]
    out = []
    for v in ven.vendor_rows(client, fy):
        if kind == CERT and v["status"] == "Pending" or kind == BALANCE and v["open"] > 0:
            out.append(dict(vendor_id=v["id"], name=v["name"], email=v["email"] or "", phone=v["phone"] or "", what=f"Unpaid Rs. {rupees(v['open'])}" if v["open"] else "No unpaid bill", last=last.get((v["id"], kind)), open=v["open"]))
    return out


def text(client, kind, who, channel, firm, dues=(), rate=0, section="", show=15):
    """(subject, body) of a draft. show = the most bills listed under one heading."""
    p, upto, today = client.profile(), data_date(client), date.today().isoformat()
    sign = f"\n\nRegards,\n{firm}" if firm else "\n\nRegards,"
    hello = f"Dear {who['name']},\n\n"
    if kind == DATA:
        return (f"{p['name']}: latest Tally data needed",
                hello + f"Our records of {p['name']} are complete up to {show_date(upto)}. To check the time limits for paying MSME suppliers, please send the Tally Day Book and Masters (XML) "
                f"for the period after this date, up to today." + sign)
    if kind == CERT:
        return (f"Udyam (MSME) registration details for {p['name']}",
                hello + f"We write on behalf of {p['name']}, which buys from you. The law fixes a time limit for paying micro and small enterprises, so the company's records must show your status.\n\n"
                "Please reply with one of these:\n1. Your Udyam registration certificate (PDF), if you are registered.\n2. A signed letter saying that you are not registered as an MSME.\n\n"
                "Please also give your PAN and GSTIN." + sign)
    if kind == BALANCE:
        return (f"Balance confirmation for {p['name']}",
                hello + f"As per the books of {p['name']}, Rs. {rupees(who['open'])} is payable to you as on {show_date(upto)}.\n\nPlease reply to confirm this balance. If your books show a different amount, please send your statement of account." + sign)
    mine = [x for x in dues if x["r"]["cls"] in (calc.COUNTED, calc.OLD) and x["late"] is not None and x["late"] >= -15]
    late, soon = [x for x in mine if x["late"] > 0], [x for x in mine if x["late"] <= 0]
    if not mine:
        raise DeskError("No MSME bill is overdue or due in the next 15 days, so there is nothing to remind about.")
    parts = []
    for title, rows in (("Overdue", late), ("Due in the next 15 days", soon)):
        if rows:
            rows = sorted(rows, key=lambda x: x["due"])
            lines = [f"{i}. {x['b']['vendor']}, bill {x['b']['bill_no']}: Rs. {rupees(x['unpaid'])}, due {show_date(x['due'])}" for i, x in enumerate(rows[:show], 1)]
            if len(rows) > show:
                lines.append(f"and {len(rows) - show} more, Rs. {rupees(sum(x['unpaid'] for x in rows[show:]))}")
            parts.append(f"{title}: Rs. {rupees(sum(x['unpaid'] for x in rows))}\n" + "\n".join(lines))
    risk = sum(x["risk"] for x in dues if x["r"]["cls"] == calc.COUNTED)
    end = ""
    if risk:
        end = f"\n\nIf the bills of {fy_label(fy_of(today))} stay unpaid on {show_date(fy_end(fy_of(today)))} after their due date, about Rs. {rupees(risk)} of expense will be disallowed under section {section}."
        if rate:
            end += f" At a tax rate of {rate:g}%, that is about Rs. {rupees(round(risk * rate / 100))} of tax."
    if late:
        end += "\nInterest at three times the bank rate also runs on the overdue bills."
    subject = f"{p['name']}: payments due to MSME suppliers, {show_date(today)}"
    body = (hello + f"These payments to micro and small suppliers of {p['name']} need attention. They are from accounts data up to {show_date(upto)}. If any is already paid, please tell us the date.\n\n" + "\n\n".join(parts) + end + sign)
    if show > 2 and len(quote(subject + body.replace("\n", "\r\n"))) > LIMIT - 120:
        return text(client, kind, who, channel, firm, dues, rate, section, show - 1)       # short enough to open by itself
    return subject, body


def make(client, kind, people_, channel, user, firm, dues=(), rate=0, section=""):
    """Saves drafts. An old draft of the same kind for the same person is replaced."""
    if not people_:
        raise DeskError("Please select at least one name.")
    ids = []
    for who in people_:
        subject, body = text(client, kind, who, channel, firm, dues, rate, section)
        client.con.execute("DELETE FROM reminders WHERE vendor_id=? AND kind=? AND channel=? AND state='Draft'", (who["vendor_id"], kind, channel))
        ids.append(client.con.execute("INSERT INTO reminders(vendor_id,kind,channel,name,email,phone,subject,body,made_by,made_at,state) VALUES(?,?,?,?,?,?,?,?,?,?,'Draft')",
                                      (who["vendor_id"], kind, channel, who["name"], who["email"], who["phone"], subject, body, user, now())).lastrowid)
    client.log(user, f"{len(ids)} reminder draft(s) made: {kind}, {channel}")
    client.con.commit()
    return ids


def one(client, rid):
    r = client.one("SELECT * FROM reminders WHERE id=?", (rid,))
    if not r:
        raise DeskError("This draft is no longer there.")
    return dict(r)


def listed(client):
    return [dict(r) for r in client.q("SELECT * FROM reminders WHERE kind IS NOT NULL ORDER BY CASE state WHEN 'Draft' THEN 0 WHEN 'Approved' THEN 1 ELSE 2 END, id DESC")]


def save(client, rid, to, subject, body, user):
    """Any change to an approved reminder needs a new approval."""
    r = one(client, rid)
    if r["state"] in ("Opened", "Sent"):
        raise DeskError("This reminder was already opened for sending, so it is kept as it was. Make a new draft.")
    to, subject, body = (to or "").strip(), re.sub(r"\s+", " ", subject or "").strip(), (body or "").strip()
    if not body:
        raise DeskError("The message is empty.")
    field = "email" if r["channel"] == MAIL else "phone"
    if (to, subject, body) != (r[field] or "", r["subject"], r["body"]):
        client.con.execute(f"UPDATE reminders SET {field}=?, subject=?, body=?, state='Draft', approved_by=NULL, approved_at=NULL WHERE id=?", (to, subject, body, rid))
        client.con.commit()
    return one(client, rid)


def approve(client, rid, user, role):
    """Only a Reviewer can approve. Who approved, and when, is kept."""
    r = one(client, rid)
    if role != "Reviewer":
        raise DeskError("Only a user with the Reviewer role can approve a reminder.")
    if r["state"] in ("Opened", "Sent"):
        raise DeskError("This reminder was already opened for sending. Make a new draft to send it again.")
    address(r)
    client.con.execute("UPDATE reminders SET state='Approved', approved_by=?, approved_at=? WHERE id=?", (user, now(), rid))
    client.log(user, f"Reminder approved: {r['kind']} to {r['name']}, {r['channel']}")
    client.con.commit()


def address(r):
    if r["channel"] == MAIL:
        if not email_ok(r["email"]):
            raise DeskError(f"Please type the e-mail address of {r['name']}.")
        return r["email"].strip()
    n = mobile(r["phone"])
    if not n:
        raise DeskError(f"Please type the mobile number of {r['name']}, 10 digits.")
    return n


def link(r):
    """(link, was the message left out because it is too long). Only for an approved reminder."""
    if r["state"] != "Approved":
        raise DeskError("This reminder is not approved yet.")
    to = address(r)
    if r["channel"] == MAIL:
        head = f"mailto:{quote(to, safe='@')}?subject={quote(r['subject'])}"
        full = head + "&body=" + quote(r["body"].replace("\n", "\r\n"))
    else:
        head = f"https://wa.me/{to}"
        full = head + "?text=" + quote(r["body"])
    return (full, False) if len(full) <= LIMIT else (head, True)


def opened(client, rid, user):
    r = one(client, rid)
    client.con.execute("UPDATE reminders SET state='Opened', opened_by=?, opened_at=? WHERE id=?", (user, now(), rid))
    field = "email" if r["channel"] == MAIL else "phone"
    if r["vendor_id"]:          # an address typed here is kept for the next time, if the vendor had none
        client.con.execute(f"UPDATE vendors SET {field}=? WHERE id=? AND COALESCE({field},'')=''", (r[field], r["vendor_id"]))
    else:
        client.con.execute(f"UPDATE profile SET {field}=? WHERE COALESCE({field},'')=''", (r[field],))
    client.log(user, f"Reminder opened in {r['channel']}: {r['kind']} to {r['name']}")
    client.con.commit()


def sent(client, rid, yes, user):
    """The app cannot see whether Send was pressed, so the user says it."""
    r = one(client, rid)
    if r["state"] not in ("Opened", "Sent"):
        raise DeskError("This reminder was not opened for sending yet.")
    client.con.execute("UPDATE reminders SET state=? WHERE id=?", ("Sent" if yes else "Opened", rid))
    client.log(user, f"Reminder marked as {'sent' if yes else 'not sent'}: {r['kind']} to {r['name']}")
    client.con.commit()


def delete(client, rids, user):
    done = 0
    for rid in rids:
        if one(client, rid)["state"] in ("Draft", "Approved"):
            client.con.execute("DELETE FROM reminders WHERE id=?", (rid,))
            done += 1
    client.log(user, f"{done} reminder draft(s) deleted")
    client.con.commit()
    return done
