"""Settings -> Server (Admin only).

Compliance Desk.exe runs WITHOUT a window, so this page shows what the window used to show
(the address other office PCs use, where the data and logs are) and has a button to stop the program.

Stopping: the launcher puts its stop function in app.config["STOP_FUNCTION"]. The page answers first,
then the program stops a moment later. Everything already saved stays saved (SQLite writes each change
when it is made). When run from source (python run.py / tests) there is no stop function, and the
page says to use Ctrl+C in the terminal instead.
"""
import socket
import threading
from datetime import datetime
from pathlib import Path

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for

from .audit import audit
from .auth import roles_required


bp = Blueprint("server", __name__, url_prefix="/settings/server")

STARTED_AT = datetime.now()
STOP_DELAY_SECONDS = 2        # time for the "stopping" page to reach the browser first


def lan_addresses():
    """This PC's addresses on the office network (e.g. 192.168.29.10), for other PCs to use."""
    found = []
    try:
        # Asking which address would be used to reach the internet sends NO data; it only picks a route.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return [ip for ip in dict.fromkeys(found) if not ip.startswith("127.")]


@bp.get("")
@roles_required("admin")
def server_page():
    port = current_app.config.get("PORT", 5000)
    data = Path(current_app.config["DATABASE"]).parent
    return render_template(
        "admin/server.html", port=port, addresses=lan_addresses(), started=STARTED_AT,
        data_folder=data, logs_folder=data / "logs", can_stop=callable(current_app.config.get("STOP_FUNCTION")),
    )


@bp.post("/stop")
@roles_required("admin")
def stop():
    stop_function = current_app.config.get("STOP_FUNCTION")
    if not callable(stop_function):
        flash("This copy was started from source (python run.py). Stop it with Ctrl + C in its terminal.", "info")
        return redirect(url_for(".server_page"))
    if request.form.get("confirm") != "1":
        flash("Tick the box to confirm that everyone has finished, then click Stop again.", "error")
        return redirect(url_for(".server_page"))
    audit("server_stop", None, None, "Stopped Compliance Desk from Settings > Server", commit=True)
    threading.Timer(STOP_DELAY_SECONDS, stop_function).start()
    return render_template("admin/server_stopped.html")
