import re
import logging
import zoneinfo
from datetime import datetime, timezone
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import desc

from app.config import settings
from app.database import get_db
from app.models.db_models import ReminderLog, Schedule, Patient, User
from app.models.schemas import ReminderLogResponse
from app.routes.patients import get_current_caregiver, get_user_patient_ids, require_registered_caregiver

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reminders", tags=["Reminder Logs"])


@router.get("/logs", response_model=List[ReminderLogResponse])
def get_recent_logs(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_caregiver)
):
    """
    Retrieve recent reminder logs enriched with patient and medicine details
    for the caregiver adherence dashboard. Filtered strictly to the logged-in caregiver.
    """
    all_logs = (
        db.query(ReminderLog)
        .options(
            joinedload(ReminderLog.schedule).joinedload(Schedule.patient)
        )
        .order_by(desc(ReminderLog.scheduled_for))
        .all()
    )

    if current_user:
        user_pids = get_user_patient_ids(current_user, db)
        logs = [l for l in all_logs if l.schedule and l.schedule.patient_id in user_pids][:limit]
    elif db.query(User).count() == 0:
        logs = all_logs[:limit]
    else:
        # Unauthenticated request when users exist -> empty list (no privacy leakage)
        return []

    enriched_logs = []
    for log in logs:
        patient_name = "Elder"
        patient_phone = None
        medicine_name = "Prescription Dose"
        dosage_instruction = None
        reminder_time = None
        caregiver_whatsapp = None

        if log.schedule:
            medicine_name = log.schedule.medicine_name or "Prescription Dose"
            dosage_instruction = log.schedule.dosage_instruction
            reminder_time = log.schedule.reminder_time

            if log.schedule.patient:
                patient_name = log.schedule.patient.name or "Elder"
                patient_phone = log.schedule.patient.whatsapp_number
                caregiver_whatsapp = log.schedule.patient.caregiver_whatsapp

        enriched_logs.append(
            ReminderLogResponse(
                id=log.id,
                schedule_id=log.schedule_id,
                scheduled_for=log.scheduled_for,
                status=log.status,
                raw_transcript=log.raw_transcript,
                audio_reply_url=log.audio_reply_url,
                updated_at=log.updated_at,
                patient_name=patient_name,
                patient_phone=patient_phone,
                medicine_name=medicine_name,
                dosage_instruction=dosage_instruction,
                reminder_time=reminder_time,
                caregiver_whatsapp=caregiver_whatsapp,
            )
        )

    return enriched_logs


@router.post("/log-sent")
def log_reminder_sent(
    payload: dict = Body(...),
    db: Session = Depends(get_db)
):
    """
    Log when a reminder voice note is dispatched via WAHA.
    Creates a ReminderLog with status 'SENT' if one does not exist for this schedule today.
    """
    schedule_id = payload.get("schedule_id")
    patient_id = payload.get("patient_id")

    kolkata_tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(kolkata_tz)
    today_date = now_ist.date()

    day_start = datetime.combine(today_date, datetime.min.time(), tzinfo=kolkata_tz)
    day_end = datetime.combine(today_date, datetime.max.time(), tzinfo=kolkata_tz)

    existing = (
        db.query(ReminderLog)
        .filter(
            ReminderLog.schedule_id == schedule_id,
            ReminderLog.scheduled_for >= day_start,
            ReminderLog.scheduled_for <= day_end,
        )
        .first()
    )

    if not existing and schedule_id:
        new_log = ReminderLog(
            schedule_id=schedule_id,
            scheduled_for=now_ist,
            status="SENT",
            raw_transcript="Voice reminder dispatched"
        )
        db.add(new_log)
        db.commit()
        db.refresh(new_log)
        return {"status": "success", "log_id": new_log.id}

    return {"status": "exists", "log_id": existing.id if existing else None}


@router.post("/check-missed")
async def check_missed_reminders(db: Session = Depends(get_db)):
    """
    Checks all active medication reminder schedules for today.
    If >= 30 minutes have elapsed since the scheduled reminder time,
    and no TAKEN confirmation log exists for today, mark/create as MISSED
    and send an escalation WhatsApp alert to the elder's caregiver(s).
    """
    kolkata_tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(kolkata_tz)
    today_date = now_ist.date()

    schedules = (
        db.query(Schedule)
        .options(joinedload(Schedule.patient))
        .filter(Schedule.is_active == True)
        .all()
    )

    day_start = datetime.combine(today_date, datetime.min.time(), tzinfo=kolkata_tz)
    day_end = datetime.combine(today_date, datetime.max.time(), tzinfo=kolkata_tz)

    escalations_sent = []

    for schedule in schedules:
        if not schedule.reminder_time or not schedule.patient:
            continue

        # Parse schedule time (supports HH:MM or HH:MM:SS)
        try:
            parts = [int(p) for p in schedule.reminder_time.split(":")[:2]]
            rem_time = datetime.min.time().replace(hour=parts[0], minute=parts[1])
        except Exception:
            continue

        scheduled_dt = datetime.combine(today_date, rem_time, tzinfo=kolkata_tz)
        elapsed_minutes = (now_ist - scheduled_dt).total_seconds() / 60.0

        # Only evaluate if 30 minutes or more have passed since scheduled dose today
        if elapsed_minutes < 30.0:
            continue

        # If the subscription was created today AFTER this dose time,
        # it was not active when the dose was due today. It will be triggered next day.
        if schedule.created_at:
            created_at_ist = schedule.created_at.astimezone(kolkata_tz)
            if created_at_ist.date() == today_date and scheduled_dt <= created_at_ist:
                continue

        # Fetch today's logs for this schedule
        today_logs = (
            db.query(ReminderLog)
            .filter(
                ReminderLog.schedule_id == schedule.id,
                ReminderLog.scheduled_for >= day_start,
                ReminderLog.scheduled_for <= day_end,
            )
            .all()
        )

        # If any log is already TAKEN, elder took the medicine!
        has_taken = any(log.status == "TAKEN" for log in today_logs)
        if has_taken:
            continue

        # If already escalated or marked MISSED today, don't spam
        has_missed = any(log.status == "MISSED" for log in today_logs)
        if has_missed:
            continue

        # Check if there is an existing PENDING, SENT, or SNOOZED log from today to update
        target_log = next((l for l in today_logs if l.status in ("PENDING", "SENT", "SNOOZED")), None)
        if target_log:
            target_log.status = "MISSED"
            target_log.raw_transcript = "Non-response after 30+ minutes"
            target_log.updated_at = now_ist
        else:
            target_log = ReminderLog(
                schedule_id=schedule.id,
                scheduled_for=scheduled_dt,
                status="MISSED",
                raw_transcript="Non-response after 30+ minutes",
                updated_at=now_ist,
            )
            db.add(target_log)
        db.commit()

        # Send escalation WhatsApp message to caregivers
        patient = schedule.patient
        raw_caregivers = patient.caregiver_whatsapp or ""
        caretakers = [
            re.sub(r"\D", "", c)
            for c in re.split(r"[,;\s]+", raw_caregivers)
            if len(re.sub(r"\D", "", c)) >= 10
        ]

        if not caretakers:
            caretakers = ["919460918400"]

        alert_text = (
            f"🚨 *URGENT MediBuddy Caregiver Alert*\n\n"
            f"*Patient:* {patient.name}\n"
            f"*Event:* Medication Missed (> 30 mins non-response)\n"
            f"*Medicine:* {schedule.medicine_name} ({schedule.dosage_instruction or ''})\n"
            f"*Scheduled Time:* {schedule.reminder_time} IST\n\n"
            f"Please call or check on {patient.name} immediately."
        )

        for ct in caretakers:
            clean_ct = ct if ct.startswith("91") or len(ct) > 10 else f"91{ct}"
            chat_id = f"{clean_ct}@c.us"
            try:
                headers = {}
                if settings.WAHA_API_KEY:
                    headers["X-Api-Key"] = settings.WAHA_API_KEY
                async with httpx.AsyncClient(timeout=10.0) as client:
                    await client.post(
                        f"{settings.WAHA_URL}/api/sendText",
                        json={"session": "default", "chatId": chat_id, "text": alert_text},
                        headers=headers,
                    )
            except Exception as e:
                logger.error(f"Failed to send caregiver escalation to {chat_id}: {e}")

        escalations_sent.append({
            "patient_name": patient.name,
            "schedule_id": schedule.id,
            "medicine_name": schedule.medicine_name,
            "scheduled_time": schedule.reminder_time,
            "elapsed_minutes": round(elapsed_minutes, 1),
            "caretakers": caretakers
        })

    return {"status": "success", "escalations_sent": escalations_sent, "count": len(escalations_sent)}


@router.post("/resolve-emergency/{log_id}")
def resolve_emergency(
    log_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    log = db.query(ReminderLog).filter(ReminderLog.id == log_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Reminder log not found")

    user_pids = get_user_patient_ids(user, db)
    if log.schedule and log.schedule.patient_id not in user_pids:
        raise HTTPException(status_code=403, detail="Not authorized to resolve this emergency alert.")

    log.status = "RESOLVED"
    log.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "success", "message": "Emergency alert marked as attended and resolved."}


@router.post("/resolve-emergencies")
def resolve_all_emergencies(
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    user_pids = get_user_patient_ids(user, db)
    active_emergencies = (
        db.query(ReminderLog)
        .join(Schedule)
        .filter(Schedule.patient_id.in_(user_pids), ReminderLog.status == "EMERGENCY")
        .all()
    )
    for log in active_emergencies:
        log.status = "RESOLVED"
        log.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "success", "resolved_count": len(active_emergencies)}

