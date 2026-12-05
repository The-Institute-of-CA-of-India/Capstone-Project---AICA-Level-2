"""Starts the dashboard. 'python run.py office' also opens it to the office network."""
import os, socket, sys, webbrowser
office = "office" in sys.argv
if office:
    os.environ["TAXDESK_OFFICE"] = "1"
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "taxdesk.settings")
from waitress import serve
from taxdesk.wsgi import application
from django.core.management import call_command
call_command("migrate", verbosity=0)
from desk import jobs
from desk.models import Source
from desk import mailer, notify
notify.start()
print("Team email alerts: " + ("on" if mailer.config() else "off until SET-GMAIL.bat is run"))
if Source.objects.filter(automated=True).exists():
    jobs.start()
    print(f"Importing from your download tool folder every {jobs.interval()} minutes.")
else:
    print("Live collection is off. Run GO-LIVE.bat to switch it on.")
local = "https://localhost:8443" if office else "http://127.0.0.1:8000"
print("On this computer: " + local)
if office:
    from cheroot.ssl.builtin import BuiltinSSLAdapter
    from cheroot.wsgi import Server
    from django.conf import settings
    from desk import https
    names = https.addresses()
    cert, key, install, new = https.ensure(settings.DATA_DIR / "https", names)
    for name in names:
        if name not in ("localhost", "127.0.0.1"):
            print(f"On other office computers: https://{name}:8443")
    if new:
        print(f"NEW CERTIFICATE. Install this file on each office computer (see the manual):\n  {install}")
print("Keep this window open. Close it to stop the dashboard.")
if "nobrowser" not in sys.argv:
    webbrowser.open(local)
if office:
    server = Server(("0.0.0.0", 8443), application, numthreads=10)
    server.ssl_adapter = BuiltinSSLAdapter(str(cert), str(key))
    try:
        server.start()
    except KeyboardInterrupt:
        server.stop()
else:
    serve(application, host="127.0.0.1", port=8000)
