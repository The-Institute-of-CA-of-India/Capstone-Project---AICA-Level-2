#!/usr/bin/env python3
"""Start the application or run maintenance commands.  See README.md."""
import argparse
import getpass
import logging

from app import create_app, start_scheduler
from app.util import AppError


def main():
    p = argparse.ArgumentParser(description="CA Office Fee Management")
    p.add_argument("command", nargs="?", default="serve",
                   choices=["serve", "create-admin", "send-reminders", "backup"])
    p.add_argument("--demo", action="store_true", help="use the separate demo database with sample data")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--data-dir", default="data")
    p.add_argument("--https", action="store_true", help="set when served behind HTTPS (secure cookies)")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.demo and args.host not in ("127.0.0.1", "localhost"):
        p.error("demo mode has a published password and may only run on this computer")
    app = create_app(args.data_dir, args.demo, args.https)
    if args.demo:
        from app.demo import seed
        seed(app)

    if args.command == "create-admin":
        from app.auth import create_user
        from app.db import tx
        username = input("Username: ").strip()
        name = input("Full name: ").strip()
        password = getpass.getpass("Password (min 10 characters): ")
        with app.app_context(), tx():
            try:
                create_user(username, name, password, "admin")
            except AppError as exc:
                raise SystemExit(exc.message)
        print("Super Admin created.")
    elif args.command == "send-reminders":
        from app.reminders import run_due
        with app.app_context():
            print(run_due()["message"])
    elif args.command == "backup":
        from app.admin import auto_backup
        with app.app_context():
            auto_backup()
        print("Backup saved in the data/backups folder.")
    else:
        start_scheduler(app)
        print(f"{'DEMO' if args.demo else 'LIVE'} mode: open http://{args.host}:{args.port}")
        try:
            from waitress import serve
        except ImportError:
            print("Note: install 'waitress' for production use; using the built-in server.")
            app.run(host=args.host, port=args.port, threaded=True)
        else:
            serve(app, host=args.host, port=args.port, threads=8)


if __name__ == "__main__":
    main()
