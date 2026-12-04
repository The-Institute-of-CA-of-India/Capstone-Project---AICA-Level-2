"""Product and vendor branding. Everything that names the product lives here so a rename is a one-file change.

The customer's own name, logo and VAT details live in the database (company table, Setup wizard) and are
shown on screens and documents; this file is about the software vendor only.
Tax invoices issued to the customer's clients never carry the vendor credit."""
PRODUCT = "OmniBooks"                      # working name - change here (and the folder/EXE names in packaging\)
VERSION = "2.0"
APP_ID = "OmniBooks"                       # %LOCALAPPDATA% folder, registry key, mutex and env-var prefix
TAGLINE = "Bookkeeping, VAT & P&L for small businesses in Oman"
DESCRIPTION = ("Double-entry books, Oman VAT return working, POS import, purchases, payroll, assets, bank "
               "reconciliation and audit-grade controls - all on your own computer.")

DEVELOPER = "CA Noor"                      # text-only places (console, exe properties, Excel print footer)
DEVELOPER_NAME = "Noor"                    # shown next to the CA (ICAI) logo in the app and on PDF/Excel footers
DEVELOPER_FULL = "CA Md Noor Alam Rizwi"
EMAIL = "noor36399@gmail.com"
WEBSITE = ""                               # e.g. "https://omnibooks.example" (blank = not shown)

# ---- licensing / commercial -------------------------------------------------------------------------
TRIAL_DAYS = 30                            # free trial from first run
TRIAL_MAX_USERS = 5                        # active login accounts allowed during the trial
GRACE_DAYS = 7                             # after a paid licence expires the program still works this long (with warnings)
PRICE_TEXT = ""                            # e.g. "OMR 4 per authorised user per month, billed yearly". Blank = "contact us"
DEFAULT_PASSWORD = "welcome123"            # initial password for new users (must be changed at first login)

# ---- colours used by exports (hex without #) ---------------------------------------------------------
PRIMARY = "1E4E8C"
ACCENT = "19A974"

CREDIT = f"{PRODUCT} v{VERSION} - designed & developed by {DEVELOPER} ({EMAIL})"
CREDIT_BEFORE = f"{PRODUCT} v{VERSION}  ·  Designed & developed by"
CREDIT_AFTER = f"{DEVELOPER_NAME}  ·  {EMAIL}"
