"""Client master (CLAUDE.md section 8, item 5).

Who can do what:
- Admin / Manager: see all clients, add, edit, deactivate, import.
- Staff: see only the clients assigned to them, read-only.
- Partner (view only): no access (dashboards and reports only).

Clients are never deleted - they are marked inactive, so their history and tasks are kept.
The checks in check_client() are shared with the bulk import (client_import.py).
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import duedates as dd
from . import validators as v
from .audit import audit
from .auth import roles_required
from .db import get_db, get_setting
from .duedates import PRESETS
from .email_screen import recent_emails
from .notices import client_notices
from .tasks import quarter_end

bp = Blueprint("clients", __name__, url_prefix="/clients")

CLIENT_TYPES = {"individual": "Individual", "HUF": "HUF", "firm": "Firm",
                "LLP": "LLP", "company": "Company", "trust": "Trust"}
CLIENT_FIELDS = ["name", "type", "pan", "gstin", "email", "mobile", "contact_person", "assigned_user_id"]
MANAGE_ROLES = ("admin", "manager")
VIEW_ROLES = ("admin", "manager", "staff")
PER_PAGE = 50

# What the 4th letter of a PAN usually means (used in warnings).
PAN_LETTER_MEANING = {"P": "an individual", "H": "a HUF", "F": "a firm or LLP", "C": "a company",
                      "T": "a trust", "A": "an AOP", "B": "a BOI", "G": "a government body",
                      "J": "an artificial juridical person", "L": "a local authority"}

# Fixed queries for the duplicate check (column names are never built from user input).
CLASH_SQL = {
    "pan": "SELECT name FROM clients WHERE pan = ? AND id != ?",
    "gstin": "SELECT name FROM clients WHERE gstin = ? AND id != ?",
}


# ============================================================================
# Look-ups
# ============================================================================

def active_rules():
    """All active compliance rules with their dashboard box name and colour."""
    return get_db().execute(
        "SELECT r.id, r.name, r.applies_to, r.frequency, m.id AS module_id, m.name AS module_name, "
        "m.colour, m.text_colour FROM compliance_rules r JOIN modules m ON m.id = r.module_id "
        "WHERE r.active = 1 ORDER BY m.sort_order, r.id"
    ).fetchall()


def group_by_module(rules):
    """[(box name, colour, text colour, [rules]), ...] for showing the checklist in groups."""
    groups = {}
    for r in rules:
        groups.setdefault(r["module_id"], (r["module_name"], r["colour"], r["text_colour"], []))[3].append(r)
    return list(groups.values())


def preset_rule_ids(rules):
    """PRESETS with rule names turned into rule ids: {"gst_monthly": {"label":..., "ids": [1, 4, 6]}}."""
    id_by_name = {r["name"]: r["id"] for r in rules}
    return {key: {"label": p["label"], "ids": [id_by_name[n] for n in p["rules"] if n in id_by_name]}
            for key, p in PRESETS.items()}


def assignable_users():
    """People a client can be assigned to (partners are view-only, so they are not offered)."""
    return get_db().execute(
        "SELECT id, name, email, role FROM users WHERE active = 1 AND role != 'partner' ORDER BY name COLLATE NOCASE"
    ).fetchall()


def client_rule_ids(client_id):
    rows = get_db().execute("SELECT rule_id FROM client_compliances WHERE client_id = ?", (client_id,))
    return sorted(r["rule_id"] for r in rows)


def get_client_or_404(client_id):
    """Load a client; staff may only open their own (others look 'not found' to them)."""
    client = get_db().execute(
        "SELECT c.*, u.name AS staff_name FROM clients c LEFT JOIN users u ON u.id = c.assigned_user_id "
        "WHERE c.id = ?", (client_id,)
    ).fetchone()
    if client is None or (g.user["role"] == "staff" and client["assigned_user_id"] != g.user["id"]):
        abort(404)
    return client


def db_clash_finder(exclude_id=None):
    """Returns a function that tells whether another client already uses a PAN/GSTIN."""
    def find(field, value):
        row = get_db().execute(CLASH_SQL[field], (value, exclude_id or 0)).fetchone()
        return row["name"] if row else None
    return find


# ============================================================================
# Checking and saving (shared with the bulk import)
# ============================================================================

def check_client(data, rule_ids, find_clash, rules_by_id, valid_user_ids):
    """Check one client. Returns (errors, warnings): errors stop the save, warnings do not."""
    errors, warnings = [], []
    name, ctype, pan, gstin = data["name"], data["type"], data["pan"], data["gstin"]

    if not name:
        errors.append("Client name is required.")
    elif len(name) > 200:
        errors.append("Client name is too long (200 characters at most).")
    if ctype not in CLIENT_TYPES:
        errors.append("Choose the client type (Individual, HUF, Firm, LLP, Company or Trust).")

    if pan and not v.is_valid_pan(pan):
        errors.append(f"PAN '{pan}' is not valid - it should look like AAAAA9999A.")
    if gstin and not v.is_valid_gstin(gstin):
        errors.append(f"GSTIN '{gstin}' is not valid - check all 15 characters (the last is a check digit).")
    elif gstin and pan and not v.gstin_matches_pan(gstin, pan):
        errors.append(f"GSTIN {gstin} does not contain the PAN {pan} (characters 3 to 12 should be the PAN).")
    for field, label in (("pan", "PAN"), ("gstin", "GSTIN")):
        other = data[field] and find_clash(field, data[field])
        if other:
            errors.append(f"{label} {data[field]} is already used by '{other}'.")

    if data["email"] and not v.is_valid_email(data["email"]):
        errors.append(f"Email '{data['email']}' is not a valid address.")
    if not data["email"]:
        warnings.append("No email address - you will not be able to email this client.")
    if data["mobile"] and not v.normalise_mobile(data["mobile"]):
        errors.append("Mobile number should be 10 digits (country code optional).")

    if v.is_valid_pan(pan) and ctype in CLIENT_TYPES and not v.pan_matches_type(pan, ctype):
        meaning = PAN_LETTER_MEANING.get(pan[3], "a different type")
        warnings.append(f"The PAN's 4th letter is '{pan[3]}', which usually means {meaning}, "
                        f"not {CLIENT_TYPES[ctype].lower()}. Please check the type.")

    if data["assigned_user_id"] is not None and data["assigned_user_id"] not in valid_user_ids:
        errors.append("Choose a valid staff member to assign.")

    for rule_id in rule_ids:
        rule = rules_by_id.get(rule_id)
        if rule is None:
            errors.append("An unknown compliance was selected - please reload the page.")
        elif ctype in CLIENT_TYPES and ctype not in rule["applies_to"].split(","):
            errors.append(f"'{rule['name']}' does not apply to a {CLIENT_TYPES[ctype].lower()}.")
    return errors, warnings


def save_client(db, data, rule_ids, client_id=None):
    """Insert or update a client and its compliance list. The caller commits."""
    values = (data["name"], data["type"], data["pan"] or None, data["gstin"] or None,
              data["email"] or None,
              v.with_country_code(data["mobile"], get_setting("whatsapp_country_code", "91")) or None,
              data["contact_person"] or None, data["assigned_user_id"])
    if client_id is None:
        cursor = db.execute(
            "INSERT INTO clients (name, type, pan, gstin, email, mobile, contact_person, assigned_user_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", values)
        client_id = cursor.lastrowid
    else:
        db.execute(
            "UPDATE clients SET name = ?, type = ?, pan = ?, gstin = ?, email = ?, mobile = ?, "
            "contact_person = ?, assigned_user_id = ? WHERE id = ?", values + (client_id,))
    # Replace the compliance list with exactly what was ticked.
    db.execute("DELETE FROM client_compliances WHERE client_id = ?", (client_id,))
    db.executemany("INSERT INTO client_compliances (client_id, rule_id) VALUES (?, ?)",
                   [(client_id, r) for r in rule_ids])
    return client_id


def read_client_form(form):
    data = {f: v.clean(form.get(f)) for f in CLIENT_FIELDS}
    data["pan"], data["gstin"] = data["pan"].upper(), data["gstin"].upper()
    data["email"] = data["email"].lower()
    data["assigned_user_id"] = int(data["assigned_user_id"]) if data["assigned_user_id"].isdigit() else None
    rule_ids = sorted({int(r) for r in form.getlist("rule_ids") if r.isdigit()})
    return data, rule_ids


def fill_pan_from_gstin(data):
    """If only a GSTIN is given, its characters 3-12 are the PAN. Returns True if filled in."""
    if not data["pan"] and v.is_valid_gstin(data["gstin"]):
        data["pan"] = data["gstin"][2:12]
        return True
    return False


def _describe_changes(old, new, old_rules, new_rules, rule_names):
    """Short text for the activity log, e.g. "email: - -> a@b.test; compliances +2 -1"."""
    labels = {"assigned_user_id": "assigned staff id", "contact_person": "contact person"}
    changes = [f"{labels.get(f, f)}: {old[f] or '-'} -> {new[f] or '-'}"
               for f in CLIENT_FIELDS if f != "mobile" and str(old[f] or "") != str(new[f] or "")]
    added = [rule_names[r] for r in set(new_rules) - set(old_rules)]
    removed = [rule_names[r] for r in set(old_rules) - set(new_rules)]
    if added:
        changes.append("added " + ", ".join(sorted(added)))
    if removed:
        changes.append("removed " + ", ".join(sorted(removed)))
    return "; ".join(changes) or "no changes"


# ============================================================================
# Pages
# ============================================================================

@bp.get("")
@roles_required(*VIEW_ROLES)
def clients_list():
    args = request.args
    search = v.clean(args.get("q"))
    ctype = args.get("type", "")
    staff = args.get("staff", "")
    status = args.get("status", "active")
    page = max(1, int(args.get("page", "1"))) if args.get("page", "1").isdigit() else 1

    # Build the WHERE clause from fixed pieces; every value goes in as a '?' parameter.
    where, params = [], []
    if g.user["role"] == "staff":
        where.append("c.assigned_user_id = ?")
        params.append(g.user["id"])
    elif staff == "none":
        where.append("c.assigned_user_id IS NULL")
    elif staff.isdigit():
        where.append("c.assigned_user_id = ?")
        params.append(int(staff))
    if search:
        like = f"%{search}%"
        where.append("(c.name LIKE ? OR c.pan LIKE ? OR c.gstin LIKE ?)")
        params += [like, like, like]
    if ctype in CLIENT_TYPES:
        where.append("c.type = ?")
        params.append(ctype)
    if status in ("active", "inactive"):
        where.append("c.active = ?")
        params.append(1 if status == "active" else 0)
    where_sql = " AND ".join(where) or "1 = 1"

    db = get_db()
    total = db.execute(f"SELECT COUNT(*) FROM clients c WHERE {where_sql}", params).fetchone()[0]
    pages = max(1, -(-total // PER_PAGE))       # round up
    page = min(page, pages)
    clients = db.execute(
        f"SELECT c.*, u.name AS staff_name FROM clients c LEFT JOIN users u ON u.id = c.assigned_user_id "
        f"WHERE {where_sql} ORDER BY c.name COLLATE NOCASE LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE],
    ).fetchall()

    return render_template(
        "clients/list.html", clients=clients, boxes=_boxes_for(clients), total=total,
        page=page, pages=pages, filters={"q": search, "type": ctype, "staff": staff, "status": status},
        types=CLIENT_TYPES, users=assignable_users(), can_manage=g.user["role"] in MANAGE_ROLES,
    )


def _boxes_for(clients):
    """{client_id: [dashboard boxes used by that client]} - shown as small coloured pills."""
    ids = [c["id"] for c in clients]
    if not ids:
        return {}
    placeholders = ",".join("?" * len(ids))      # just '?,?,?' - the ids themselves are parameters
    rows = get_db().execute(
        "SELECT DISTINCT cc.client_id, m.name, m.colour, m.text_colour, m.sort_order "
        "FROM client_compliances cc JOIN compliance_rules r ON r.id = cc.rule_id "
        f"JOIN modules m ON m.id = r.module_id WHERE cc.client_id IN ({placeholders}) "
        "ORDER BY m.sort_order", ids,
    ).fetchall()
    boxes = {}
    for r in rows:
        boxes.setdefault(r["client_id"], []).append(r)
    return boxes


@bp.get("/<int:client_id>")
@roles_required(*VIEW_ROLES)
def client_view(client_id):
    client = get_client_or_404(client_id)
    chosen = set(client_rule_ids(client_id))
    rules = [r for r in active_rules() if r["id"] in chosen]
    return render_template("clients/view.html", client=client, groups=group_by_module(rules),
                           types=CLIENT_TYPES, can_manage=g.user["role"] in MANAGE_ROLES,
                           tasks=_open_tasks(client_id), today=dd.today().isoformat(),
                           notices=client_notices(client_id), emails=recent_emails(client_id),
                           show_revised=get_setting("show_revised_dates", "1") == "1")


UPCOMING_LIMIT = 25


def _open_tasks(client_id):
    """The client's open tasks up to the end of this quarter (or already started), soonest first -
    the same rule as the dashboard: deadlines after this quarter stay out of view until it begins.
    Effective due date = revised date if any, else original."""
    placeholders = ",".join("?" * len(dd.OPEN_STATUSES))
    return get_db().execute(
        "SELECT t.*, COALESCE(t.revised_due, t.original_due) AS due, u.name AS staff_name, "
        "m.colour, m.text_colour, m.name AS module_name FROM tasks t "
        "LEFT JOIN users u ON u.id = t.assigned_to LEFT JOIN modules m ON m.id = t.module_id "
        f"WHERE t.client_id = ? AND t.status IN ({placeholders}) "
        "AND (t.status != 'Pending' OR COALESCE(t.revised_due, t.original_due) <= ?) ORDER BY due, t.id LIMIT ?",
        (client_id, *dd.OPEN_STATUSES, quarter_end(), UPCOMING_LIMIT),
    ).fetchall()


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def client_new():
    return _client_form(None)


@bp.route("/<int:client_id>/edit", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def client_edit(client_id):
    return _client_form(get_client_or_404(client_id))


def _task_summary(created, removed):
    """' 12 upcoming deadlines created.' - added to the 'Saved' message."""
    parts = []
    if created:
        parts.append(f"{created} upcoming deadline{'' if created == 1 else 's'} created")
    if removed:
        parts.append(f"{removed} pending task{'' if removed == 1 else 's'} removed for unticked compliances")
    return (" " + "; ".join(parts) + ".") if parts else ""


def _client_form(client):
    """Shared add/edit page. 'client' is None when adding."""
    rules = active_rules()
    rules_by_id = {r["id"]: r for r in rules}
    users = assignable_users()
    errors, warnings = [], []

    if request.method == "POST":
        data, rule_ids = read_client_form(request.form)
        filled = fill_pan_from_gstin(data)
        valid_users = {u["id"] for u in users} | ({client["assigned_user_id"]} if client else set())
        errors, warnings = check_client(data, rule_ids, db_clash_finder(client["id"] if client else None),
                                        rules_by_id, valid_users)
        if not errors:
            db = get_db()
            if client is None:
                client_id = save_client(db, data, rule_ids)
                audit("create", "clients", client_id,
                      f"Added client '{data['name']}' ({CLIENT_TYPES[data['type']]}) with {len(rule_ids)} compliances")
            else:
                old_rules = client_rule_ids(client["id"])
                client_id = save_client(db, data, rule_ids, client["id"])
                names = {r["id"]: r["name"] for r in rules}
                audit("update", "clients", client_id, _describe_changes(client, data, old_rules, rule_ids, names))
                if data["assigned_user_id"] != client["assigned_user_id"]:
                    dd.reassign_open_tasks(db, client_id, data["assigned_user_id"])
            # Create the client's upcoming deadlines (and drop Pending ones for unticked compliances).
            created, removed = dd.sync_client_tasks(db, client_id, g.user["id"])
            db.commit()
            flash(f"Saved {data['name']}." + _task_summary(created, removed), "success")
            if filled:
                flash("The PAN was filled in from the GSTIN.", "info")
            for w in warnings:
                flash(w, "warning")
            return redirect(url_for(".client_view", client_id=client_id))
    elif client:
        data, rule_ids = dict(client), client_rule_ids(client["id"])
    else:
        data, rule_ids = dict.fromkeys(CLIENT_FIELDS, "") | {"type": "individual", "assigned_user_id": None}, []

    return render_template(
        "clients/form.html", client=client, data=data, rule_ids=rule_ids, errors=errors,
        groups=group_by_module(rules), presets=preset_rule_ids(rules), users=users, types=CLIENT_TYPES,
    )


@bp.post("/<int:client_id>/active")
@roles_required(*MANAGE_ROLES)
def client_toggle_active(client_id):
    """Deactivate (or reactivate) a client. Nothing is deleted."""
    client = get_client_or_404(client_id)
    new_state = 0 if client["active"] else 1
    db = get_db()
    db.execute("UPDATE clients SET active = ? WHERE id = ?", (new_state, client_id))
    audit("reactivate" if new_state else "deactivate", "clients", client_id,
          f"{'Reactivated' if new_state else 'Deactivated'} client '{client['name']}'")
    db.commit()
    flash(f"{client['name']} is now {'active' if new_state else 'inactive'}.", "success")
    return redirect(url_for(".client_view", client_id=client_id))
