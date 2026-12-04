"""Start OmniBooks from source (developer / portable mode).
    python run.py            -> real data (data\\books.db)
    python run.py --demo     -> demo data (data_demo\\demo.db), add --rebuild to regenerate it"""
import os
import sys
import threading
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from app import brand  # noqa: E402

ENV = brand.APP_ID.upper()
PORT = int(os.environ.get(f"{ENV}_PORT", "5000"))

if "--demo" in sys.argv:
    dd = os.path.join(ROOT, "data_demo")
    db = os.path.join(dd, "demo.db")
    if not os.path.exists(db) or "--rebuild" in sys.argv:
        from app.demo import build
        print("Building demo data ...")
        build(db, dd)
    os.environ[f"{ENV}_DATA"], os.environ[f"{ENV}_DB"] = dd, db

from app import create_app  # noqa: E402

app = create_app()
url = f"http://127.0.0.1:{PORT}"
print(f"\n  {brand.PRODUCT} v{brand.VERSION}  |  designed & developed by {brand.DEVELOPER}  |  {brand.EMAIL}"
      f"\n\n  {brand.PRODUCT} is running at {url}\n  Database: {app.config['DB_PATH']}\n"
      "  Keep this window open while using the program. Close it to stop.\n")
threading.Timer(1.5, lambda: webbrowser.open(url)).start()
try:
    from waitress import serve
    serve(app, host="127.0.0.1", port=PORT, threads=4)
except ImportError:
    app.run(host="127.0.0.1", port=PORT)
