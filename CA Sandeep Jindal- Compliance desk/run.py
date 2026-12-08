"""Start Compliance Desk.

    python run.py        -> office mode: Waitress server, reachable from other PCs on the LAN
    python run.py dev    -> development mode: Flask debug server, this PC only, auto-reloads code

Both modes also start the background jobs (daily reminders) exactly once.
"""
import os
import sys

from app import create_app
from app.scheduler import start_scheduler

HOST_LAN = "0.0.0.0"     # listen on every network card, so office PCs can connect
HOST_LOCAL = "127.0.0.1" # this PC only
PORT = 5000

app = create_app()

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dev":
        # The auto-reloader runs this file twice: a watcher and the real app. Only the real app
        # (marked by WERKZEUG_RUN_MAIN) starts the jobs, so reminders are never sent twice.
        if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
            start_scheduler(app)
        # The debug page can run Python commands, so it must never be reachable from the LAN.
        print(f"Development mode: open http://{HOST_LOCAL}:{PORT}")
        app.run(host=HOST_LOCAL, port=PORT, debug=True)
    else:
        from waitress import serve
        start_scheduler(app)
        print(f"Compliance Desk is running. On this PC open http://{HOST_LOCAL}:{PORT}")
        print(f"Other office PCs: http://<this PC's IP address>:{PORT}   (press Ctrl+C to stop)")
        serve(app, host=HOST_LAN, port=PORT, threads=8)
