"""Settings. Secrets live in data/secrets.json, created on first setup; none are in the code."""
import json, os, socket, sys
from pathlib import Path
from cryptography.fernet import Fernet
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("TAXDESK_DATA", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
_secrets = DATA_DIR / "secrets.json"
if not _secrets.exists():
    _secrets.write_text(json.dumps({"secret_key": get_random_secret_key(),
                                    "field_key": Fernet.generate_key().decode()}))
SECRETS = json.loads(_secrets.read_text())
SECRET_KEY = SECRETS["secret_key"]
FIELD_KEY = SECRETS["field_key"]
DEBUG = False
TWO_STEP = sys.argv[1:2] != ["test"]

OFFICE = os.environ.get("TAXDESK_OFFICE") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
if OFFICE:
    name = socket.gethostname()
    ALLOWED_HOSTS += [name, name.lower()]
    try:
        ALLOWED_HOSTS += socket.gethostbyname_ex(name)[2]
    except OSError:
        pass

INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes",
                  "django.contrib.sessions", "django.contrib.messages", "desk"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware",
              "django.contrib.sessions.middleware.SessionMiddleware",
              "django.middleware.common.CommonMiddleware",
              "django.middleware.csrf.CsrfViewMiddleware",
              "django.contrib.auth.middleware.AuthenticationMiddleware",
              "django.contrib.auth.middleware.LoginRequiredMiddleware",
              "django.contrib.messages.middleware.MessageMiddleware",
              "desk.two_step.TwoStepMiddleware",
              "django.middleware.clickjacking.XFrameOptionsMiddleware"]
ROOT_URLCONF = "taxdesk.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": [
                  "django.template.context_processors.request",
                  "django.contrib.auth.context_processors.auth",
                  "django.contrib.messages.context_processors.messages",
                  "desk.context.common"]}}]
WSGI_APPLICATION = "taxdesk.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": DATA_DIR / "taxdesk.sqlite3"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"}]
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_TZ = True
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"
SESSION_COOKIE_AGE = 8 * 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = OFFICE
MEDIA_ROOT = DATA_DIR / "files"
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
X_FRAME_OPTIONS = "SAMEORIGIN"
FIRM_NAME = "C S Hora & Co"
FIRM_LINE = "Chartered Accountants"
