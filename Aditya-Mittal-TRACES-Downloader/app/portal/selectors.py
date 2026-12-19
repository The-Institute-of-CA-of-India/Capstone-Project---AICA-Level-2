"""Editable locator configuration for the TRACES website.

TRACES changes its pages from time to time. Every locator the automation uses
lives here and is written to ``config/selectors.json`` on first start; edit
that JSON (Settings > Portal selectors) instead of the Python code when the
site changes. Each key holds a list of candidate Playwright selectors tried in
order - the first visible match wins. ``text=`` / ``role=`` engines and CSS
are all accepted. ``{form}`` / ``{fy}`` placeholders are filled at runtime.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from .. import paths

SELECTORS_VERSION = 13  # bump when defaults change; older selectors.json files are replaced

DEFAULT_SELECTORS: dict = {
    "_version": SELECTORS_VERSION,
    "login": {
        # New TRACES portal (traces.tdscpc.gov.in, Flutter) first, legacy portal after.
        "user_id": ["input[aria-label*='User ID' i]", "input[aria-label*='UserID' i]", "#userId",
                    "input[name*='userId' i]"],
        "password": ["input[type='password']", "#psw"],
        "tan": ["#tanpan"],
        "captcha_image": ["#captchaImg", "img[id*='captcha' i]", "img[src*='captcha' i]"],
        "captcha_near_buttons": ["refresh captcha", "read aloud"],
        "captcha_input": ["input[aria-label*='Verification Code' i]", "input[aria-label*='captcha' i]",
                          "#captcha", "input[id*='captcha' i]"],
        "submit": ["flt-semantics[role='button']:text-is('Login')", "#clickLogin", "button:has-text('Login')",
                   "input[value='Login']"],
        "pre_login_steps": ["flt-semantics[role='button']:has-text('Deductor tab not selected')"],
        "login_url_markers": ["/auth/login", "login.xhtml"],
        "success_markers": ["flt-semantics:text-is('Logout')", "flt-semantics:text-is('Log out')",
                            "text=Logout", "a:has-text('Logout')"],
        "error_markers": ["flt-semantics[role='alert']", "flt-semantics[aria-live]", ".ui-messages-error",
                          "#errorMsg"],
        "captcha_error_words": ["valid verification code", "valid captcha", "captcha mismatch",
                                "verification code does not match", "verification code mismatch",
                                "captcha has expired", "captcha expired", "verification code has expired",
                                "invalid verification code", "incorrect verification code",
                                "verification code is invalid", "verification code is incorrect",
                                "invalid captcha", "incorrect captcha", "captcha is invalid",
                                "captcha is incorrect", "wrong captcha", "invalid code"],
        # "You've initiated login in another tab/browser window. Click Continue to close the previous session"
        "duplicate_session_words": ["initiated login in another tab", "login in another tab",
                                    "close the previous session", "already logged in"],
        "duplicate_session_button": "^Continue$",
        # "Your password is set to expire on ... Kindly update it to keep your account active." - a notice,
        # NOT a rejected login: dismiss it (never Update / Change Password) and carry on
        "password_notice_words": ["password is set to expire", "password will expire", "password has expired soon",
                                  "kindly update it to keep your account active", "update your password",
                                  "change your password"],
        "password_notice_dismiss": "^(Skip|Later|Remind me later|Update later|Not now|OK|Okay|Close|Continue|Proceed|X|×)$",
        "credential_hint_words": ["password", "user id", "userid", "credential", "locked", "deactivat",
                                  "not registered", "attempt", "does not exist"],
        "credential_error_words": ["is incorrect", "are incorrect", "wrong password", "invalid user id",
                                   "account has been locked", "account is locked", "remaining attempt","invalid user", "invalid password", "incorrect password",
                                   "incorrect user", "account is locked", "account locked",
                                   "deactivated", "not registered", "does not exist", "invalid credentials"],
    },
    # New TRACES portal (Flutter). Values are regular expressions matched against the
    # accessible text of buttons/options (verified on the live portal, Dec 2026).
    "new_site": {
        "dashboard_url_part": "/auth/deductor-dashboard",
        "cert_url": "https://traces.tdscpc.gov.in/auth/generateDownloadForm16Traces/generateDownloadForm16",
        "cert_url_part": "generateDownloadForm16",
        "menu_downloads": "^Downloads,?\\s*(Submenu|menu)",
        "menu_certificate": "^Download TDS/TCS Certificate",
        "menu_old_site": "^Compliance under Income-tax Act, 1961",
        "old_site_url_regex": "^https?://(www\\.)?tdscpc\\.gov\\.in/(app|.*\\.xhtml)",
        "combo_form": "Form Type\\s*,\\s*is required",
        "combo_year": "Tax year\\s*,\\s*is required",
        "combo_quarter": "Quarter\\s*,\\s*is required",
        # drop-down options read "2026-27 not selected 1 of 1" - never match plain card text like "2026-27"
        "option_form": "^Form No\\. {form}\\s+(not\\s+)?selected\\b(?!.*combo box)",
        "option_year": "^{year}\\s+(not\\s+)?selected\\b(?!.*combo box)",
        "option_quarter": "^{quarter}\\s+(not\\s+)?selected\\b(?!.*combo box)",
        "radio_all_pans": "^All PANs$",
        "initiate": "^Initiate Request$",
        "reset": "^Reset$",
        "confirm": "^(Proceed|Confirm|Yes|OK|Continue|Submit)$",
        "view_all_requests": "^View All Initiated Requests",
        # 'All Initiated Requests' dialog: each request is a card whose aria-label reads e.g.
        # "Tax Year Tax Year 2026-27 2026-27 Download Form Form 131 131 Quarter Quarter Q1 Q1 Date of Request
        #  ... Status Status Ready for Download | Link Valid till 16-Dec-2026"
        "card_regex": "Tax Year.*Form.*Quarter.*Status",
        "card_form": "Form\\s+(?:Form\\s+)?(\\d{3})\\b",
        "card_year": "Tax Year\\s+(?:Tax Year\\s+)?(\\d{4}-\\d{2})",
        "card_quarter": "Quarter\\s+(?:Quarter\\s+)?(Q[1-4])\\b",
        "card_status": "Status\\s+(?:Status\\s+)?(.+?)(?:\\s+\\1)?$",
        "next_page": "^Next$",
        "refresh_card": "^Refresh$",
        # messages TRACES shows (often right after choosing the quarter) when nothing can be generated.
        # These phrases never appear on the normal page, so the whole page text is checked for them.
        "no_data_alerts": ["no statement is available for the selected period", "choose a valid period",
                           "no statement is available", "no statement available", "no data available",
                           "return not filed", "statement not filed", "statement has not been filed",
                           "no certificate available", "no record found", "no records found"],
        "no_data_words": ["no data available", "no data found", "return not filed", "statement not filed",
                          "statement has not been filed", "not filed", "no statement", "no record found",
                          "no records found", "no deductee", "no certificate available", "not processed",
                          "data not available", "no pan"],
        "close_dialog": "^(Cancel|Close)$",
        "close_alert": "^(close|close button|Close alert|Dismiss|×|x)$",
        "already_words": ["already initiated", "already been initiated", "already requested", "already exists",
                          "request is already", "already available", "duplicate request"],
        "first_page": "^1$",
        "status_regex": "\\b(Downloaded on [0-9A-Za-z-]+|Downloaded|Ready for Download|Request Initaited|Request Initiated|Available|Submitted|In Progress|Under Process(?:ing)?|Processing|Initiated|Generated|Failed|Expired|Not Available)\\b",
        "download_button": "^(Download|HTTP Download|Download File)\\b",
        "success_words": ["request initiated for", "successfully", "request has been initiated", "request initiated", "has been submitted"],
        "profile_menu": "^Profile,\\s*(Dropdown|menu)",
        "logout": "^(Logout|Log out|Sign out)\\b",
        "logout_confirm": "^(Yes|Logout|Confirm|OK)$",
    },
    "logout": ["a:has-text('Logout')", "text=Logout"],
    "menu": {
        "downloads": ["a:has-text('Downloads')", "text=Downloads"],
        "form_link": ["a:has-text('{form}')"],
        "requested_downloads": ["a:has-text('Requested Downloads')", "text=Requested Downloads"],
    },
    "direct_urls": {
        "Form 16": "",
        "Form 16A": "",
        "Form 130": "",
        "Form 131": "",
        "requested_downloads": "",
    },
    "request": {
        "bulk_option": ["text=Bulk PAN", "label:has-text('Bulk')"],
        "year_select": ["select[id*='fy' i]", "select[id*='financialYear' i]", "select[id*='taxYear' i]",
                        "select[name*='year' i]"],
        "quarter_select": ["select[id*='quarter' i]", "select[name*='quarter' i]", "select[id*='qrtr' i]"],
        "form_type_select": ["select[id*='formType' i]", "select[name*='formType' i]", "select[id*='form' i]"],
        "go": ["button:has-text('Go')", "input[value='Go']", "button:has-text('Submit')", "input[value='Submit']"],
        "kyc_marker": ["flt-semantics:has-text('Token Number')", "input[aria-label*='Token' i]", "text=Token Number", "text=KYC", "text=Authentication Code"],
        "no_data_words": ["no record", "no data", "not filed", "no statement", "not processed",
                          "no deductee", "does not exist"],
    },
    "kyc": {
        "token": ["input[aria-label*='Token' i]", "input[id*='token' i]", "input[name*='token' i]"],
        "bsr": ["input[aria-label*='BSR' i]", "input[id*='bsr' i]", "input[name*='bsr' i]"],
        "challan_date": ["input[aria-label*='Date' i]", "input[id*='date' i][id*='challan' i]", "input[id*='dtOfTax' i]",
                         "input[id*='depositDate' i]", "input[id*='date' i]"],
        "challan_serial": ["input[aria-label*='Serial' i]", "input[id*='serial' i]", "input[id*='csn' i]", "input[name*='serial' i]"],
        "challan_amount": ["input[aria-label*='Challan Amount' i]", "input[aria-label*='Amount of Challan' i]", "input[id*='amount' i][id*='challan' i]", "input[id*='challanAmt' i]",
                           "input[id*='tdsDeposited' i]"],
        "pan_inputs": ["input[id*='pan' i]:not([id*='amt' i]):not([id*='amount' i])"],
        "pan_amount_inputs": ["input[id*='panAmt' i]", "input[id*='amt' i][id*='pan' i]",
                              "input[id*='amount' i][id*='pan' i]"],
        "submit": ["button:has-text('Proceed')", "input[value='Proceed']", "button:has-text('Submit')",
                   "input[value='Submit']", "button:has-text('Validate')"],
        "no_challan_checkbox": ["text=no challan", "label:has-text('NIL')"],
    },
    "success": {
        "request_no_regex": [r"request\s*(?:number|no\.?)\s*(?:is)?\s*[:\-]?\s*(\d{5,})",
                             r"request\s*id\s*[:\-]?\s*(\d{5,})"],
        "already_requested_words": ["already", "previous request"],
    },
    "requested_downloads": {
        "view_all": ["text=View All", "label:has-text('View All')", "input[value='viewall' i]"],
        "go": ["button:has-text('Go')", "input[value='Go']", "button:has-text('View')"],
        "table_rows": ["table[id*='download' i] tbody tr", "table tbody tr"],
        "request_no_column_header": ["Request Number", "Request No"],
        "status_column_header": ["Status", "Request Status"],
        "row_select": ["input[type='radio']", "input[type='checkbox']", "td"],
        "http_download": ["button:has-text('HTTP Download')", "input[value='HTTP Download']",
                          "a:has-text('HTTP Download')", "button:has-text('Download')"],
        "next_page": ["a.ui-paginator-next:not(.ui-state-disabled)", "a:has-text('Next')"],
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: Path | None = None) -> dict:
    path = Path(path or paths.SELECTORS_PATH)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_SELECTORS, indent=2), encoding="utf-8")
        return copy.deepcopy(DEFAULT_SELECTORS)
    try:
        user = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return copy.deepcopy(DEFAULT_SELECTORS)
    if int(user.get("_version", 1)) < SELECTORS_VERSION:
        # defaults changed (e.g. TRACES moved to its new portal): keep a backup, write new defaults
        backup = path.with_name(f"selectors_v{user.get('_version', 1)}_backup.json")
        try:
            path.replace(backup)
        except OSError:
            pass
        path.write_text(json.dumps(DEFAULT_SELECTORS, indent=2), encoding="utf-8")
        return copy.deepcopy(DEFAULT_SELECTORS)
    return _merge(DEFAULT_SELECTORS, user)
