"""Command line: serve the app, manage users, back up the database."""

from __future__ import annotations

import argparse
import getpass
import logging
import logging.handlers
import sys
import threading
import time
import webbrowser
from pathlib import Path

from .auth import Auth, AuthError
from .config import Settings
from .db import Database


def setup_logging(settings: Settings) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(
            settings.data_dir / "caoffice.log", maxBytes=2_000_000, backupCount=5,
            encoding="utf-8"),
    ]
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")


def serve(settings: Settings, open_browser: bool) -> int:
    import uvicorn

    from .app import create_app

    setup_logging(settings)
    app = create_app(settings)
    scheme = "https" if settings.ssl_cert else "http"
    shown = "127.0.0.1" if settings.host in ("0.0.0.0", "::") else settings.host
    url = f"{scheme}://{shown}:{settings.port}/"
    log = logging.getLogger("caoffice")
    log.info("CA Office running at %s (data in %s)", url, settings.data_dir)
    if settings.host not in ("127.0.0.1", "localhost", "::1") and not settings.ssl_cert:
        log.warning("Reachable over the network WITHOUT HTTPS: passwords and client data "
                    "travel unencrypted. Set CAOFFICE_SSL_CERT/KEY or use an HTTPS proxy.")
    if open_browser:
        threading.Thread(target=lambda: (time.sleep(1), webbrowser.open(url)), daemon=True).start()
    uvicorn.run(app, host=settings.host, port=settings.port, log_config=None,
                proxy_headers=False, server_header=False,
                ssl_certfile=settings.ssl_cert, ssl_keyfile=settings.ssl_key)
    return 0


def ask_password() -> str:
    first = getpass.getpass("New password: ")
    if first != getpass.getpass("Repeat password: "):
        raise AuthError("Passwords do not match")
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="caoffice", description="CA Office management software")
    commands = parser.add_subparsers(dest="command")
    run = commands.add_parser("serve", help="start the web application (default)")
    run.add_argument("--open", action="store_true", help="open the browser")
    for name, text in (("create-user", "add a user"), ("reset-password", "change a password"),
                       ("delete-user", "remove a user")):
        commands.add_parser(name, help=text).add_argument("username")
    commands.add_parser("list-users", help="list user names")
    backup = commands.add_parser("backup", help="copy the database to a file")
    backup.add_argument("target", type=Path)
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if args.command in (None, "serve"):
        return serve(settings, getattr(args, "open", False))

    database = Database(settings.db_path)
    database.init()
    auth = Auth(database, settings.session_hours)
    try:
        if args.command == "create-user":
            auth.create_user(args.username, ask_password())
        elif args.command == "reset-password":
            auth.set_password(args.username, ask_password())
        elif args.command == "delete-user":
            auth.delete_user(args.username)
        elif args.command == "list-users":
            print("\n".join(auth.usernames()) or "(no users yet)")
            return 0
        elif args.command == "backup":
            if args.target.exists():
                print(f"Error: {args.target} already exists", file=sys.stderr)
                return 1
            database.backup_to(args.target)
    except AuthError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print("Done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
