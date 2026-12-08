"""CSRF protection (CLAUDE.md section 11).

Why: if a staff member is logged in and visits a malicious website, that site could try to
submit a form to Compliance Desk in their name. To stop this, every form we render carries
a secret random code (the "CSRF token") that only our own pages know. Any form submission
without the matching code is refused.

Usage in templates:  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
JavaScript fetch():  send the same value in an "X-CSRF-Token" header.
"""
import hmac
import secrets

from flask import abort, request, session

SESSION_KEY = "_csrf_token"
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def get_token():
    """Return this browser session's token, creating it the first time."""
    if SESSION_KEY not in session:
        session[SESSION_KEY] = secrets.token_urlsafe(32)
    return session[SESSION_KEY]


def check_token():
    """Runs before every request: refuse form submissions without the right token."""
    if request.method not in UNSAFE_METHODS:
        return
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token") or ""
    expected = session.get(SESSION_KEY, "")
    # compare_digest takes the same time whether the codes match or not (prevents guessing by timing)
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, description="This form has expired or was not sent from Compliance Desk. "
                               "Please go back, refresh the page and try again.")


def init_app(app):
    app.before_request(check_token)
    app.jinja_env.globals["csrf_token"] = get_token
