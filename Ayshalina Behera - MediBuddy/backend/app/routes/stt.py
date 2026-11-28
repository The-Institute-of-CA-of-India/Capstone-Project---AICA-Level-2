import os
import re
import uuid
import logging
import zoneinfo
from datetime import datetime, timezone
from typing import Optional, Tuple

import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.db_models import Patient, Schedule, ReminderLog, User
from app.models.schemas import (
    STTProcessReplyRequest,
    STTProcessReplyResponse,
    CheckSenderRequest,
    CheckSenderResponse,
)
from app.services.sarvam import sarvam_service
from app.services.intent import classify_intent
from app.services.audio import save_base64_audio_to_file

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/stt", tags=["Speech-to-Text & Intent"])


async def download_audio_from_url(url: str, dest_path: str) -> bool:
    """Download audio file from WAHA or any remote URL."""
    try:
        # Rewrite localhost to waha service name within Docker network
        resolved_url = url.replace("http://localhost:3000", "http://waha:3000").replace("http://127.0.0.1:3000", "http://waha:3000")
        headers = {}
        if settings.WAHA_API_KEY:
            headers["X-Api-Key"] = settings.WAHA_API_KEY

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(resolved_url, headers=headers)
            resp.raise_for_status()
            with open(dest_path, "wb") as f:
                f.write(resp.content)
            return True
    except Exception as e:
        logger.error(f"Error downloading audio from URL {url}: {e}")
        return False


def check_single_number(num_str: Optional[str], db: Session) -> Tuple[str, Optional[Patient]]:
    if not num_str:
        return ("UNREGISTERED", None)

    clean_num = re.sub(r"\D", "", str(num_str))
    if not clean_num or len(clean_num) < 7:
        return ("UNREGISTERED", None)

    last_10 = clean_num[-10:] if len(clean_num) >= 10 else clean_num

    # 1. Check if Patient (elder)
    all_patients = db.query(Patient).all()
    for p in all_patients:
        p_clean = re.sub(r"\D", "", str(p.whatsapp_number or ""))
        p_last_10 = p_clean[-10:] if len(p_clean) >= 10 else p_clean
        if (clean_num == p_clean or 
            last_10 == p_last_10 or 
            (len(last_10) == 10 and last_10 in p_clean) or
            (len(p_last_10) == 10 and p_last_10 in clean_num)):
            return ("PATIENT", p)

    # 2. Check if Caregiver
    # A) Check registered Caregiver users in User table
    all_users = db.query(User).all()
    for u in all_users:
        u_clean = re.sub(r"\D", "", str(u.whatsapp_number or ""))
        u_last_10 = u_clean[-10:] if len(u_clean) >= 10 else u_clean
        if (clean_num == u_clean or 
            last_10 == u_last_10 or
            (len(last_10) == 10 and last_10 in u_clean) or
            (len(u_last_10) == 10 and u_last_10 in clean_num)):
            return ("CAREGIVER", None)

    # B) Check emergency caregiver contacts listed in any Patient record
    for p in all_patients:
        if not p.caregiver_whatsapp:
            continue
        raw_caretakers = re.split(r"[,;\s]+", p.caregiver_whatsapp)
        for ct in raw_caretakers:
            ct_clean = re.sub(r"\D", "", str(ct))
            if not ct_clean or len(ct_clean) < 7:
                continue
            ct_last_10 = ct_clean[-10:] if len(ct_clean) >= 10 else ct_clean
            if (clean_num == ct_clean or 
                last_10 == ct_last_10 or 
                (len(last_10) == 10 and last_10 in ct_clean) or
                (len(ct_last_10) == 10 and ct_last_10 in clean_num)):
                return ("CAREGIVER", None)

    # 3. Otherwise, Unregistered
    return ("UNREGISTERED", None)


def identify_sender(sender_number: Optional[str], db: Session, alt_number: Optional[str] = None) -> Tuple[str, Optional[Patient]]:
    """
    Identifies the sender category based on phone number or alternate number (e.g. from WAHA remoteJidAlt):
    Returns (sender_type, patient_obj) where sender_type is 'PATIENT', 'CAREGIVER', or 'UNREGISTERED'.
    """
    res_type, p = check_single_number(sender_number, db)
    if res_type != "UNREGISTERED":
        return (res_type, p)

    if alt_number:
        res_type2, p2 = check_single_number(alt_number, db)
        if res_type2 != "UNREGISTERED":
            return (res_type2, p2)

    return ("UNREGISTERED", None)


def find_target_schedule_and_log(
    patient: Patient,
    schedule_id: Optional[str],
    db: Session
) -> Tuple[Optional[Schedule], Optional[ReminderLog]]:
    """
    Finds the most relevant Schedule and optional existing ReminderLog (e.g. SENT/PENDING/SNOOZED/MISSED)
    for a patient replying via voice note or text.
    """
    kolkata_tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    now_ist = datetime.now(kolkata_tz)
    today_date = now_ist.date()
    day_start = datetime.combine(today_date, datetime.min.time(), tzinfo=kolkata_tz)
    day_end = datetime.combine(today_date, datetime.max.time(), tzinfo=kolkata_tz)

    # 1. Explicit schedule_id provided
    if schedule_id:
        schedule = db.query(Schedule).filter(
            Schedule.id == schedule_id,
            Schedule.patient_id == patient.id
        ).first()
        if schedule:
            existing_log = (
                db.query(ReminderLog)
                .filter(
                    ReminderLog.schedule_id == schedule.id,
                    ReminderLog.scheduled_for >= day_start,
                    ReminderLog.scheduled_for <= day_end,
                )
                .order_by(ReminderLog.scheduled_for.desc())
                .first()
            )
            return (schedule, existing_log)

    # 2. Get all active schedules for this patient
    active_schedules = (
        db.query(Schedule)
        .filter(Schedule.patient_id == patient.id, Schedule.is_active == True)
        .all()
    )
    if not active_schedules:
        fallback = db.query(Schedule).filter(Schedule.patient_id == patient.id).first()
        return (fallback, None)

    active_schedule_ids = [s.id for s in active_schedules]

    # 3. Check for any active reminder log waiting for a response today (SENT, PENDING, SNOOZED, or MISSED today)
    waiting_log = (
        db.query(ReminderLog)
        .filter(
            ReminderLog.schedule_id.in_(active_schedule_ids),
            ReminderLog.scheduled_for >= day_start,
            ReminderLog.scheduled_for <= day_end,
            ReminderLog.status.in_(["SENT", "PENDING", "SNOOZED", "MISSED"])
        )
        .order_by(ReminderLog.scheduled_for.desc())
        .first()
    )

    if waiting_log:
        matched_sched = next((s for s in active_schedules if s.id == waiting_log.schedule_id), None)
        if matched_sched:
            return (matched_sched, waiting_log)

    # 4. If no waiting log, find the active schedule whose reminder_time is closest to now_ist
    # Prioritize schedules that haven't been marked TAKEN today
    today_taken_schedule_ids = set(
        row[0] for row in db.query(ReminderLog.schedule_id)
        .filter(
            ReminderLog.schedule_id.in_(active_schedule_ids),
            ReminderLog.scheduled_for >= day_start,
            ReminderLog.scheduled_for <= day_end,
            ReminderLog.status == "TAKEN"
        )
        .all()
    )

    untaken_schedules = [s for s in active_schedules if s.id not in today_taken_schedule_ids]
    candidate_schedules = untaken_schedules if untaken_schedules else active_schedules

    def time_distance(sched: Schedule) -> float:
        try:
            parts = [int(p) for p in str(sched.reminder_time).split(":")[:2]]
            rem_time = datetime.min.time().replace(hour=parts[0], minute=parts[1])
            sched_dt = datetime.combine(today_date, rem_time, tzinfo=kolkata_tz)
            return abs((now_ist - sched_dt).total_seconds())
        except Exception:
            return float("inf")

    best_schedule = min(candidate_schedules, key=time_distance)

    existing_log = (
        db.query(ReminderLog)
        .filter(
            ReminderLog.schedule_id == best_schedule.id,
            ReminderLog.scheduled_for >= day_start,
            ReminderLog.scheduled_for <= day_end,
        )
        .order_by(ReminderLog.scheduled_for.desc())
        .first()
    )

    return (best_schedule, existing_log)


@router.post("/check-sender", response_model=CheckSenderResponse)
def check_sender_endpoint(payload: CheckSenderRequest, db: Session = Depends(get_db)):
    """
    Fast pre-check of sender phone number before invoking Sarvam AI STT/Intent classification.
    Returns:
    - PATIENT: Includes patient details so caller can run normal Sarvam STT flow.
    - CAREGIVER: Returns professional caregiver message immediately.
    - UNREGISTERED: Returns welcome & registration instructions immediately.
    """
    sender_type, patient = identify_sender(payload.sender_number, db, alt_number=payload.alt_number)

    if sender_type == "CAREGIVER":
        return CheckSenderResponse(
            status="success",
            sender_type="CAREGIVER",
            patient_id=None,
            patient_name=None,
            preferred_language=None,
            chat_id=payload.chat_id,
            reply_text=(
                "Namaste! 🙏 You are registered as a Caregiver on MediBuddy.\n\n"
                "To check your elder's live medication logs, daily adherence, and health reports, please log in to the Caregiver Portal:\n"
                "http://localhost:3001/\n\n"
                "If your elder requires immediate medical attention, please contact them directly."
            ),
        )

    if sender_type == "UNREGISTERED":
        return CheckSenderResponse(
            status="success",
            sender_type="UNREGISTERED",
            patient_id=None,
            patient_name=None,
            preferred_language=None,
            chat_id=payload.chat_id,
            reply_text=(
                "Namaste! 🙏 Welcome to MediBuddy Elder Care.\n\n"
                "This number is not registered with MediBuddy. If you are an elder or caregiver, please ask your family member or caregiver to register you at the MediBuddy portal:\n"
                "http://localhost:3001/\n\n"
                "Stay healthy and blessed!"
            ),
        )

    # Sender is a registered PATIENT
    return CheckSenderResponse(
        status="success",
        sender_type="PATIENT",
        patient_id=patient.id if patient else None,
        patient_name=patient.name if patient else "Elder",
        preferred_language=patient.preferred_language if patient else "hi-IN",
        chat_id=payload.chat_id,
        reply_text=None,
    )


@router.post("/process-reply", response_model=STTProcessReplyResponse)
async def process_voice_reply(
    payload: STTProcessReplyRequest,
    db: Session = Depends(get_db)
):
    """
    Process incoming WhatsApp voice note reply (JSON body):
    1. Identifies sender type: PATIENT, CAREGIVER, or UNREGISTERED.
    2. If CAREGIVER: returns professional portal login instructions (no log created).
    3. If UNREGISTERED: returns welcome & registration instructions (no log created).
    4. If PATIENT: downloads audio/text, transcribes with Sarvam STT, classifies intent,
       and updates reminder_logs under the patient's schedule.
    """
    clean_sender_digits = re.sub(r"\D", "", str(payload.sender_number or ""))
    sender_type, patient = identify_sender(payload.sender_number, db)

    # -------------------------------------------------------------
    # Case 1: Sender is a Caretaker
    # -------------------------------------------------------------
    if sender_type == "CAREGIVER":
        return STTProcessReplyResponse(
            status="success",
            transcript=payload.text or "",
            intent="CAREGIVER",
            confidence=1.0,
            action="CAREGIVER_PORTAL_INFO",
            patient_name=None,
            detected_language=None,
            log_id=None,
            chatId=f"{clean_sender_digits}@c.us" if clean_sender_digits else None,
            reply_text=(
                "Namaste! 🙏 You are registered as a Caregiver on MediBuddy.\n\n"
                "To check your elder's live medication logs, daily adherence, and health reports, please log in to the Caregiver Portal:\n"
                "http://localhost:3001/\n\n"
                "If your elder requires immediate medical attention, please contact them directly."
            ),
            sender_type="CAREGIVER",
            is_mock=False
        )

    # -------------------------------------------------------------
    # Case 2: Sender is NOT registered
    # -------------------------------------------------------------
    if sender_type == "UNREGISTERED":
        return STTProcessReplyResponse(
            status="success",
            transcript=payload.text or "",
            intent="UNREGISTERED",
            confidence=1.0,
            action="UNREGISTERED_WELCOME",
            patient_name=None,
            detected_language=None,
            log_id=None,
            chatId=f"{clean_sender_digits}@c.us" if clean_sender_digits else None,
            reply_text=(
                "Welcome to MediBuddy! 🙏\n\n"
                "Your WhatsApp number is not registered with our eldercare system.\n\n"
                "If you are an elder or family caregiver, please register on the MediBuddy Portal to set up regional voice reminders and health alerts:\n"
                "http://localhost:3001/"
            ),
            sender_type="UNREGISTERED",
            is_mock=False
        )

    # -------------------------------------------------------------
    # Case 3: Sender is a verified Patient (Elder)
    # -------------------------------------------------------------
    filename_id = f"incoming_{uuid.uuid4().hex[:10]}.ogg"
    local_audio_path = str(settings.media_path / "incoming" / filename_id)

    # A. Check if patient replied with text directly
    if payload.text and not payload.audio_url and not payload.audio_base64:
        transcript = payload.text
        detected_lang = payload.language_code or "hi-IN"
        is_mock = False
    else:
        # B. Obtain audio file
        if payload.audio_url:
            success = await download_audio_from_url(payload.audio_url, local_audio_path)
            if not success:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Could not download audio from provided URL: {payload.audio_url}"
                )
        elif payload.audio_base64:
            success = save_base64_audio_to_file(payload.audio_base64, local_audio_path)
            if not success:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid base64 audio payload provided"
                )
        else:
            if not settings.has_valid_sarvam_key:
                with open(local_audio_path, "w") as f:
                    f.write("mock_audio_content")
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Either 'text', 'audio_url', or 'audio_base64' is required"
                )

        transcript, detected_lang, is_mock = await sarvam_service.transcribe_audio(
            local_audio_path,
            language_code=payload.language_code
        )

    # C. Classify intent
    classification = classify_intent(transcript)
    intent = classification["intent"]
    confidence = classification["confidence"]
    action = classification["action"]

    # D. Lookup active Schedule strictly for this verified patient
    schedule, existing_log = find_target_schedule_and_log(patient, payload.schedule_id, db)
    if not schedule and patient:
        # Create an ad-hoc routine schedule so emergency/distress logs can be tracked
        schedule = Schedule(
            patient_id=patient.id,
            medicine_name="Elder General Health & Distress Alert",
            dosage_instruction="Emergency Voice Assistance",
            reminder_time="00:00:00",
            frequency_times_per_day=1,
            is_active=True
        )
        db.add(schedule)
        db.commit()
        db.refresh(schedule)

    # E. Update or Create ReminderLog
    log_id = None
    if schedule:
        status_map = {
            "TAKEN": "TAKEN",
            "SNOOZE": "SNOOZED",
            "HELP": "EMERGENCY",
            "UNKNOWN": "SENT"
        }
        db_status = status_map.get(intent, "SENT")

        reply_url = None
        if payload.audio_url:
            reply_url = payload.audio_url
        elif os.path.exists(local_audio_path) and os.path.getsize(local_audio_path) > 0:
            reply_url = f"{settings.BACKEND_BASE_URL}/media/incoming/{filename_id}"

        if existing_log and existing_log.status in ("SENT", "PENDING", "SNOOZED", "MISSED"):
            existing_log.status = db_status
            existing_log.raw_transcript = transcript
            if reply_url:
                existing_log.audio_reply_url = reply_url
            existing_log.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(existing_log)
            log_id = existing_log.id
        else:
            log = ReminderLog(
                schedule_id=schedule.id,
                scheduled_for=datetime.now(timezone.utc),
                status=db_status,
                raw_transcript=transcript,
                audio_reply_url=reply_url
            )
            db.add(log)
            db.commit()
            db.refresh(log)
            log_id = log.id

    patient_reply_texts = {
        "TAKEN": "🙏 Shukriya! Aapki dawa lene ki aathvan confirm ho gayi hai. MediBuddy aapke achhe swasthya ki kamna karta hai.",
        "SNOOZE": "⏰ Theek hai, MediBuddy aapko 15 minute baad dobara aathvan karwayega.",
        "HELP": "🚨 MediBuddy emergency distress alert triggered. Caregiver ko turant alert bheja gaya hai.",
        "UNKNOWN": "🙏 MediBuddy aapka sandesh poori tarah samajh nahi paaya. Kripya 'Haan' (dawai lene par) ya '15 minute' (der se lene par) bolkar ya likhkar bhejein."
    }

    return STTProcessReplyResponse(
        status="success",
        transcript=transcript,
        intent=intent,
        confidence=confidence,
        action=action,
        patient_name=patient.name if patient else None,
        patient_id=patient.id if patient else None,
        caregiver_whatsapp=patient.caregiver_whatsapp if patient else None,
        detected_language=detected_lang,
        log_id=log_id,
        chatId=f"{clean_sender_digits}@c.us" if clean_sender_digits else None,
        reply_text=patient_reply_texts.get(intent, ""),
        sender_type="PATIENT",
        is_mock=is_mock
    )


@router.post("/upload-reply", response_model=STTProcessReplyResponse)
async def upload_voice_reply(
    file: UploadFile = File(...),
    sender_number: Optional[str] = Form(None),
    schedule_id: Optional[str] = Form(None),
    language_code: Optional[str] = Form("unknown"),
    db: Session = Depends(get_db)
):
    """Multipart file upload alternative for direct audio testing."""
    clean_sender_digits = re.sub(r"\D", "", str(sender_number or ""))
    sender_type, patient = identify_sender(sender_number, db)

    if sender_type == "CAREGIVER":
        return STTProcessReplyResponse(
            status="success",
            transcript="",
            intent="CAREGIVER",
            confidence=1.0,
            action="CAREGIVER_PORTAL_INFO",
            patient_name=None,
            chatId=f"{clean_sender_digits}@c.us" if clean_sender_digits else None,
            reply_text=(
                "Namaste! 🙏 You are registered as a Caregiver on MediBuddy.\n\n"
                "To check your elder's live medication logs, daily adherence, and health reports, please log in to the Caregiver Portal:\n"
                "http://localhost:3001/\n\n"
                "If your elder requires immediate medical attention, please contact them directly."
            ),
            sender_type="CAREGIVER",
            is_mock=False
        )

    if sender_type == "UNREGISTERED":
        return STTProcessReplyResponse(
            status="success",
            transcript="",
            intent="UNREGISTERED",
            confidence=1.0,
            action="UNREGISTERED_WELCOME",
            patient_name=None,
            chatId=f"{clean_sender_digits}@c.us" if clean_sender_digits else None,
            reply_text=(
                "Welcome to MediBuddy! 🙏\n\n"
                "Your WhatsApp number is not registered with our eldercare system.\n\n"
                "If you are an elder or family caregiver, please register on the MediBuddy Portal to set up regional voice reminders and health alerts:\n"
                "http://localhost:3001/"
            ),
            sender_type="UNREGISTERED",
            is_mock=False
        )

    filename_id = f"incoming_{uuid.uuid4().hex[:10]}_{file.filename}"
    local_audio_path = str(settings.media_path / "incoming" / filename_id)

    with open(local_audio_path, "wb") as f:
        content = await file.read()
        f.write(content)

    transcript, detected_lang, is_mock = await sarvam_service.transcribe_audio(
        local_audio_path,
        language_code=language_code
    )
    classification = classify_intent(transcript)

    schedule, existing_log = find_target_schedule_and_log(patient, schedule_id, db)
    if not schedule and patient:
        # Create an ad-hoc routine schedule so emergency/distress logs can be tracked
        schedule = Schedule(
            patient_id=patient.id,
            medicine_name="Elder General Health & Distress Alert",
            dosage_instruction="Emergency Voice Assistance",
            reminder_time="00:00:00",
            frequency_times_per_day=1,
            is_active=True
        )
        db.add(schedule)
        db.commit()
        db.refresh(schedule)

    log_id = None
    if schedule:
        status_map = {
            "TAKEN": "TAKEN",
            "SNOOZE": "SNOOZED",
            "HELP": "EMERGENCY",
            "UNKNOWN": "SENT"
        }
        db_status = status_map.get(classification["intent"], "SENT")
        reply_url = f"{settings.BACKEND_BASE_URL}/media/incoming/{filename_id}"

        if existing_log and existing_log.status in ("SENT", "PENDING", "SNOOZED", "MISSED"):
            existing_log.status = db_status
            existing_log.raw_transcript = transcript
            existing_log.audio_reply_url = reply_url
            existing_log.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(existing_log)
            log_id = existing_log.id
        else:
            log = ReminderLog(
                schedule_id=schedule.id,
                scheduled_for=datetime.now(timezone.utc),
                status=db_status,
                raw_transcript=transcript,
                audio_reply_url=reply_url
            )
            db.add(log)
            db.commit()
            db.refresh(log)
            log_id = log.id

    patient_reply_texts = {
        "TAKEN": "🙏 Shukriya! Aapki dawa lene ki aathvan confirm ho gayi hai. MediBuddy aapke achhe swasthya ki kamna karta hai.",
        "SNOOZE": "⏰ Theek hai, MediBuddy aapko 15 minute baad dobara aathvan karwayega.",
        "HELP": "🚨 MediBuddy emergency distress alert triggered. Caregiver ko turant alert bheja gaya hai.",
        "UNKNOWN": "🙏 MediBuddy aapka sandesh poori tarah samajh nahi paaya. Kripya 'Haan' (dawai lene par) ya '15 minute' (der se lene par) bolkar ya likhkar bhejein."
    }

    return STTProcessReplyResponse(
        status="success",
        transcript=transcript,
        intent=classification["intent"],
        confidence=classification["confidence"],
        action=classification["action"],
        patient_name=patient.name if patient else None,
        patient_id=patient.id if patient else None,
        caregiver_whatsapp=patient.caregiver_whatsapp if patient else None,
        detected_language=detected_lang,
        log_id=log_id,
        chatId=f"{clean_sender_digits}@c.us" if clean_sender_digits else None,
        reply_text=patient_reply_texts.get(classification["intent"], ""),
        sender_type="PATIENT",
        is_mock=is_mock
    )
