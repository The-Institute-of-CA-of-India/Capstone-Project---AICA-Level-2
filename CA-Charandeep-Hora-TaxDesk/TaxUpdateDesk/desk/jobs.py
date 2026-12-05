import json, threading, traceback
from django.conf import settings
from django.db import close_old_connections
from . import ai, importer
from .models import Update

lock, wake = threading.Lock(), threading.Event()

def interval():
    path = settings.DATA_DIR / "config.json"
    try:
        return max(15, int(json.loads(path.read_text())["check_minutes"]))
    except (OSError, ValueError, KeyError):
        return 30

def cycle(max_drafts=10):
    if not lock.acquire(blocking=False):
        return
    try:
        added, errors, note = importer.run_once()
        print(f"Import finished: {note}" + (" Problem: " + "; ".join(errors) if errors else ""))
        if ai.config()["key"]:
            waiting = Update.objects.filter(collected=True, needs_manual_review=False, summary__drafted=False)
            for u in waiting[:max_drafts]:
                try:
                    ai.draft(u)
                except ai.AIError as e:
                    print(e)
                    if "limit" in str(e):
                        break
                wake.wait(5)
    finally:
        lock.release()

def loop():
    while True:
        wake.clear()
        try:
            close_old_connections()
            cycle()
        except Exception:
            traceback.print_exc()
        wake.wait(interval() * 60)

def start():
    threading.Thread(target=loop, daemon=True).start()
