"""Background jobs with APScheduler (CLAUDE.md section 2).

  daily_reminders  - staff reminder emails at the reminder time (Phase 8)
  daily_backup     - copy of the database to the Google Drive folder at the backup time (Phase 9)
  inbox_check      - email-to-task: look for TASK mails every 5 minutes (Phase 9)
  licence_check    - re-check the licence just after midnight (Phase 10)
  Reminders and email-to-task pause while the licence is not valid; backups always run.

- start_scheduler() is called ONCE, from run.py - never from create_app(), because Flask's
  development auto-reload creates the app twice and we must not do everything twice.
- Missed runs (PC switched on late): reminders are sent if the app starts within 3 hours after the
  reminder time; the backup is made if the app starts any time later that day.
  Both jobs themselves refuse to run twice on the same day.
- Tests never start the scheduler.
"""
import atexit
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

DAILY_REMINDERS = "daily_reminders"
DAILY_BACKUP = "daily_backup"
INBOX_CHECK = "inbox_check"
LICENCE_CHECK = "licence_check"
CATCH_UP_HOURS = 3
INBOX_MINUTES = 5

_scheduler = None


def _now():
    """Current time. A separate function so tests can pretend it is another time."""
    return datetime.now()


def _trigger(time_text):
    hour, minute = (int(x) for x in time_text.split(":"))
    return CronTrigger(hour=hour, minute=minute)


def _today_at(now, time_text):
    hour, minute = (int(x) for x in time_text.split(":"))
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def should_catch_up(now, time_text):
    """Reminders: True if 'now' is between the reminder time and 3 hours after it."""
    start = _today_at(now, time_text)
    return start <= now < start + timedelta(hours=CATCH_UP_HOURS)


def backup_is_late(now, time_text):
    """Backup: True if today's backup time has already passed."""
    return now >= _today_at(now, time_text)


def _run(app, job, needs_licence=True):
    """Run one job in its own app context. A failed run must never stop the scheduler.
    Jobs that do work for the firm pause while the licence is not valid; backups never pause."""
    from .licensing import licence_ok
    with app.app_context():
        try:
            if needs_licence and not licence_ok():
                app.logger.info("%s: paused - licence not valid", job.__name__)
                return
            app.logger.info("%s: %s", job.__name__, job())
        except Exception:
            app.logger.exception("Scheduled job %s failed", job.__name__)


def _daily_reminders(app):
    from .reminders import send_reminders
    _run(app, send_reminders)


def _daily_backup(app):
    from .backup import run_backup
    _run(app, run_backup, needs_licence=False)     # data is always protected, licence or not


def _inbox_check(app):
    from .email_tasks import check_inbox
    _run(app, check_inbox)          # does nothing while email-to-task is switched off


def _licence_check(app):
    """Re-check the licence a few minutes after midnight (it is also re-checked on the first click of a new day)."""
    from .licensing import current_status

    def licence_check():
        return current_status(force=True).reason
    _run(app, licence_check, needs_licence=False)


def start_scheduler(app):
    """Start the background jobs (once). Returns the scheduler."""
    global _scheduler
    if _scheduler is not None:
        return _scheduler
    from .backup import backup_settings
    from .reminders import reminder_settings
    with app.app_context():
        _on, reminder_time, _days = reminder_settings()
        _on, _folder, backup_time = backup_settings()

    scheduler = BackgroundScheduler(job_defaults={
        "coalesce": True,            # if several runs were missed, run only once
        "max_instances": 1,          # never two copies of the same job at once
        "misfire_grace_time": 3600,  # a run up to 1 hour late still happens
    })
    scheduler.add_job(_daily_reminders, _trigger(reminder_time), id=DAILY_REMINDERS, args=[app])
    scheduler.add_job(_daily_backup, _trigger(backup_time), id=DAILY_BACKUP, args=[app])
    scheduler.add_job(_inbox_check, IntervalTrigger(minutes=INBOX_MINUTES), id=INBOX_CHECK, args=[app])
    scheduler.add_job(_licence_check, CronTrigger(hour=0, minute=5), id=LICENCE_CHECK, args=[app])
    now = _now()
    if should_catch_up(now, reminder_time):
        scheduler.add_job(_daily_reminders, id="catch_up_reminders", args=[app])   # runs straight away
    if backup_is_late(now, backup_time):
        scheduler.add_job(_daily_backup, id="catch_up_backup", args=[app])
    scheduler.start()
    atexit.register(_shutdown, scheduler)          # stop the background thread when the program closes
    _scheduler = scheduler
    return scheduler


def _shutdown(scheduler):
    if scheduler.running:                          # it may already have been stopped
        scheduler.shutdown(wait=False)


def reschedule(time_text, job_id=DAILY_REMINDERS):
    """Called when an Admin changes a time in Settings - takes effect without a restart."""
    if _scheduler is not None:
        _scheduler.reschedule_job(job_id, trigger=_trigger(time_text))


def stop_scheduler():
    """Used by tests."""
    global _scheduler
    if _scheduler is not None:
        _shutdown(_scheduler)
        _scheduler = None
