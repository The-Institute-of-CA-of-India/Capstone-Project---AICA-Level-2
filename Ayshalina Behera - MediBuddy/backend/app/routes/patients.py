import re
from typing import List, Optional, Set
from fastapi import APIRouter, Depends, HTTPException, Header, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.db_models import Patient, Schedule, User
from app.models.schemas import PatientCreate, PatientResponse, ScheduleCreate, ScheduleResponse
from app.services.auth import verify_session_token

router = APIRouter(prefix="/api", tags=["Patients & Schedules"])


def get_current_caregiver(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Returns the authenticated User if a valid Bearer token is provided.
    Returns None if no token is provided.
    Raises 401 if token is invalid or expired.
    """
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        verified = verify_session_token(token)
        if verified:
            user = db.query(User).filter(User.id == verified.get("user_id")).first()
            if user:
                return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid. Please log in again."
        )
    return None


def require_registered_caregiver(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db)
) -> User:
    """
    Enforces that only a registered, authenticated caregiver can perform
    modifying operations.
    """
    user = get_current_caregiver(authorization, db)
    if user:
        return user
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required: Only registered caregivers can manage elders and reminders. Please log in."
    )


def get_user_patient_ids(user: User, db: Session) -> Set[str]:
    """
    Returns the set of patient IDs belonging to the given caregiver.
    Matches either via direct patient.user_id FK or patient.caregiver_whatsapp matching phone.
    """
    clean_phone = re.sub(r"\D", "", user.whatsapp_number or "")
    last_10 = clean_phone[-10:] if len(clean_phone) >= 10 else clean_phone

    patients = db.query(Patient).all()
    accessible_ids = set()
    for p in patients:
        if p.user_id and p.user_id == user.id:
            accessible_ids.add(p.id)
            continue
        if p.caregiver_whatsapp and last_10:
            ct_digits = re.sub(r"\D", "", p.caregiver_whatsapp)
            if last_10 in ct_digits:
                accessible_ids.add(p.id)
    return accessible_ids


@router.post("/patients", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    clean_whatsapp = re.sub(r"\D", "", payload.whatsapp_number.strip())
    existing = db.query(Patient).filter(Patient.whatsapp_number == clean_whatsapp).first()
    if existing:
        raise HTTPException(status_code=400, detail="Patient with this WhatsApp number already exists")

    # Ensure registering caregiver's phone is included in caregiver_whatsapp
    caregiver_numbers = [c.strip() for c in payload.caregiver_whatsapp.split(",") if c.strip()]
    user_phone_clean = re.sub(r"\D", "", user.whatsapp_number)
    has_user_phone = any(user_phone_clean in re.sub(r"\D", "", c) for c in caregiver_numbers)
    if not has_user_phone:
        caregiver_numbers.append(user.whatsapp_number)
    final_caregiver_str = ", ".join(caregiver_numbers)

    patient = Patient(
        user_id=user.id,
        name=payload.name.strip(),
        whatsapp_number=clean_whatsapp,
        preferred_language=payload.preferred_language,
        caregiver_whatsapp=final_caregiver_str
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


@router.get("/patients", response_model=List[PatientResponse])
def list_patients(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_caregiver),
    x_internal_key: Optional[str] = Header(None)
):
    # 1. Caregiver is logged in -> return ONLY their elders
    if current_user:
        user_pids = get_user_patient_ids(current_user, db)
        return [p for p in db.query(Patient).all() if p.id in user_pids]

    # 2. Internal backend/n8n services (for emergency escalation and reminders)
    return db.query(Patient).all()


@router.get("/patients/{patient_id}", response_model=PatientResponse)
def get_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_caregiver)
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    if current_user:
        user_pids = get_user_patient_ids(current_user, db)
        if patient.id not in user_pids:
            raise HTTPException(status_code=403, detail="Not authorized to view this elder.")

    return patient


@router.delete("/patients/{patient_id}")
def delete_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    user_pids = get_user_patient_ids(user, db)
    if patient_id not in user_pids:
        raise HTTPException(status_code=403, detail="Not authorized to delete this elder.")

    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    db.delete(patient)
    db.commit()
    return {"status": "success", "message": f"Patient '{patient.name}' and all associated schedules deleted."}


@router.post("/schedules", response_model=ScheduleResponse, status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    user_pids = get_user_patient_ids(user, db)
    if payload.patient_id not in user_pids:
        raise HTTPException(status_code=403, detail="Not authorized to create a schedule for this elder.")

    patient = db.query(Patient).filter(Patient.id == payload.patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")

    times = []
    if payload.reminder_times and len(payload.reminder_times) > 0:
        times = [t if len(t) == 8 else (f"{t}:00" if len(t) == 5 else t) for t in payload.reminder_times]
    elif payload.reminder_time:
        t = payload.reminder_time
        times = [t if len(t) == 8 else (f"{t}:00" if len(t) == 5 else t)]
    else:
        times = ["09:00:00"]

    created_schedules = []
    total_doses = len(times)

    for time_str in times:
        schedule = Schedule(
            patient_id=payload.patient_id,
            medicine_name=payload.medicine_name.strip(),
            dosage_instruction=payload.dosage_instruction.strip(),
            reminder_time=time_str,
            frequency_times_per_day=total_doses,
            interval_hours=payload.interval_hours,
            is_active=payload.is_active
        )
        db.add(schedule)
        created_schedules.append(schedule)

    db.commit()
    for s in created_schedules:
        db.refresh(s)

    return created_schedules[0]


@router.get("/schedules", response_model=List[ScheduleResponse])
def list_schedules(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_caregiver),
    x_internal_key: Optional[str] = Header(None)
):
    # 1. Logged in caregiver -> return ONLY their elders' schedules
    if current_user:
        user_pids = get_user_patient_ids(current_user, db)
        return db.query(Schedule).filter(Schedule.is_active == True, Schedule.patient_id.in_(user_pids)).all()

    # 2. Internal services (n8n cron) or zero-user initial setup
    if x_internal_key == "medibuddy_internal" or db.query(User).count() == 0:
        return db.query(Schedule).filter(Schedule.is_active == True).all()

    # Background reminder dispatcher (n8n) needs all active schedules to send WhatsApp voice notes
    return db.query(Schedule).filter(Schedule.is_active == True).all()


@router.delete("/schedules-bulk")
def bulk_delete_schedules(
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    user_pids = get_user_patient_ids(user, db)
    user_schedules = db.query(Schedule).filter(Schedule.patient_id.in_(user_pids)).all()
    count = len(user_schedules)
    for s in user_schedules:
        db.delete(s)
    db.commit()
    return {"status": "success", "message": f"All {count} schedules for your elders deleted.", "deleted_count": count}


@router.delete("/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_registered_caregiver)
):
    schedule = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not schedule:
        raise HTTPException(status_code=404, detail="Schedule not found")

    user_pids = get_user_patient_ids(user, db)
    if schedule.patient_id not in user_pids:
        raise HTTPException(status_code=403, detail="Not authorized to delete this schedule.")

    db.delete(schedule)
    db.commit()
    return {"status": "success", "message": f"Schedule for '{schedule.medicine_name}' deleted."}
