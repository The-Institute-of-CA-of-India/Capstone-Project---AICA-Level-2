import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.services.intent import classify_intent
from app.services.sarvam import generate_regional_prompt

client = TestClient(app)


def test_auth_signup_and_login_flow():
    from app.database import SessionLocal
    from app.models.db_models import WhatsAppOTP
    test_phone = "919876500001"
    # 1. Request OTP
    otp_res = client.post("/api/auth/send-otp", json={
        "whatsapp_number": test_phone,
        "purpose": "SIGNUP"
    })
    assert otp_res.status_code == 200
    otp_data = otp_res.json()
    assert otp_data["status"] == "success"

    # Read OTP directly from DB for test verification (never exposed in API response)
    db = SessionLocal()
    otp_record = db.query(WhatsAppOTP).filter(
        WhatsAppOTP.whatsapp_number == test_phone,
        WhatsAppOTP.purpose == "SIGNUP",
        WhatsAppOTP.is_used == False
    ).order_by(WhatsAppOTP.created_at.desc()).first()
    otp_code = otp_record.otp_code
    db.close()
    assert len(otp_code) == 6

    # 2. Complete Signup with OTP and Password
    signup_res = client.post("/api/auth/verify-and-signup", json={
        "name": "Dr. Rohit Caregiver",
        "whatsapp_number": test_phone,
        "otp_code": otp_code,
        "password": "SecurePassword123!"
    })
    assert signup_res.status_code == 200
    auth_data = signup_res.json()
    assert "access_token" in auth_data
    assert auth_data["user"]["name"] == "Dr. Rohit Caregiver"
    assert auth_data["user"]["whatsapp_number"] == test_phone

    token = auth_data["access_token"]

    # 3. Test Protected Profile Endpoint
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["name"] == "Dr. Rohit Caregiver"

    # 4. Login with Password
    pw_res = client.post("/api/auth/login-password", json={
        "whatsapp_number": test_phone,
        "password": "SecurePassword123!"
    })
    assert pw_res.status_code == 200
    assert "access_token" in pw_res.json()

    # 5. Login with OTP
    login_otp_req = client.post("/api/auth/send-otp", json={
        "whatsapp_number": test_phone,
        "purpose": "LOGIN"
    })
    assert login_otp_req.status_code == 200

    db = SessionLocal()
    login_record = db.query(WhatsAppOTP).filter(
        WhatsAppOTP.whatsapp_number == test_phone,
        WhatsAppOTP.purpose == "LOGIN",
        WhatsAppOTP.is_used == False
    ).order_by(WhatsAppOTP.created_at.desc()).first()
    login_otp = login_record.otp_code
    db.close()

    login_otp_res = client.post("/api/auth/login-otp", json={
        "whatsapp_number": test_phone,
        "otp_code": login_otp
    })
    assert login_otp_res.status_code == 200
    assert "access_token" in login_otp_res.json()


def test_unauthenticated_cannot_create_schedule():
    # Attempting to create schedule without registered caregiver auth should fail with 401
    res = client.post("/api/schedules", json={
        "patient_id": "dummy_id",
        "medicine_name": "Test Medicine",
        "dosage_instruction": "Take 1 pill",
        "reminder_time": "09:00:00"
    })
    assert res.status_code == 401
    assert "registered caregivers" in res.json()["detail"].lower()


def test_multi_dose_schedule_creation():
    import uuid
    from app.services.auth import create_session_token
    from app.models.db_models import User
    from app.database import SessionLocal

    db = SessionLocal()
    user = db.query(User).filter(User.whatsapp_number == "919876500001").first()
    if not user:
        user = User(name="Test Auth Caregiver", whatsapp_number="919876500001", is_verified=True)
        db.add(user)
        db.commit()
        db.refresh(user)
    token = create_session_token(user.id, user.whatsapp_number)
    db.close()
    auth_header = {"Authorization": f"Bearer {token}"}

    # Register Patient with multiple caretakers
    phone = "919876500002"
    patient_res = client.post("/api/patients", json={
        "name": "Dada Ramesh",
        "whatsapp_number": phone,
        "preferred_language": "mr-IN",
        "caregiver_whatsapp": "919876500001, 919460918400, 919820099887"
    }, headers=auth_header)
    if patient_res.status_code == 201:
        p_id = patient_res.json()["id"]
    else:
        patients = client.get("/api/patients", headers=auth_header).json()
        matching = [p["id"] for p in patients if p["whatsapp_number"] == phone]
        if matching:
            p_id = matching[0]
        else:
            db_s = SessionLocal()
            from app.models.db_models import Patient
            p_rec = db_s.query(Patient).filter(Patient.whatsapp_number == phone).first()
            if p_rec:
                p_rec.user_id = user.id
                db_s.commit()
                p_id = p_rec.id
            db_s.close()

    unique_med = f"Metformin_{uuid.uuid4().hex[:6]}"
    # Create 3-times daily schedule
    sched_res = client.post("/api/schedules", json={
        "patient_id": p_id,
        "medicine_name": unique_med,
        "dosage_instruction": "jevan nantar ek goli",
        "reminder_times": ["08:00:00", "14:00:00", "20:00:00"],
        "frequency_times_per_day": 3,
        "interval_hours": 6
    }, headers=auth_header)
    assert sched_res.status_code == 201

    # Verify active schedules list contains all doses
    all_schedules = client.get("/api/schedules").json()
    ramesh_schedules = [s for s in all_schedules if s["patient_id"] == p_id and s["medicine_name"] == unique_med]
    assert len(ramesh_schedules) == 3
    times = [s["reminder_time"] for s in ramesh_schedules]
    assert "08:00:00" in times
    assert "14:00:00" in times
    assert "20:00:00" in times


def test_enriched_reminder_logs_has_patient_and_medicine():
    logs_res = client.get("/api/reminders/logs")
    assert logs_res.status_code == 200
    logs = logs_res.json()
    if len(logs) > 0:
        first_log = logs[0]
        assert "patient_name" in first_log
        assert "medicine_name" in first_log
        assert first_log["patient_name"] is not None
        assert first_log["medicine_name"] is not None


def test_all_11_sarvam_languages_prompt_generation():
    languages = [
        ("mr-IN", "Namaskar"),
        ("hi-IN", "Namaste"),
        ("gu-IN", "Namaste"),
        ("bn-IN", "Nomoshkar"),
        ("ta-IN", "Vanakkam"),
        ("te-IN", "Namaskaram"),
        ("kn-IN", "Namaskara"),
        ("ml-IN", "Namaskaram"),
        ("pa-IN", "Sat Sri Akal"),
        ("od-IN", "Namaskar"),
        ("en-IN", "Hello"),
    ]

    for lang_code, expected_greeting in languages:
        prompt = generate_regional_prompt("Elder Name", "BP Tablet", "after breakfast", lang_code)
        assert expected_greeting in prompt, f"Failed for {lang_code}"
        assert "Elder Name" in prompt
        assert "BP Tablet" in prompt


def test_intent_classification_multilingual_all():
    # Bengali
    assert classify_intent("আমি ওষুধ খেয়েছি")["intent"] == "TAKEN"
    assert classify_intent("একটু পরে খাব")["intent"] == "SNOOZE"
    assert classify_intent("শরীর খুব খারাপ লাগছে")["intent"] == "HELP"

    # Tamil
    assert classify_intent("மருந்து சாப்பிட்டேன்")["intent"] == "TAKEN"
    assert classify_intent("15 நிமிடம் கழித்து")["intent"] == "SNOOZE"
    assert classify_intent("உடம்பு சரியில்லை உதவி")["intent"] == "HELP"

    # Telugu
    assert classify_intent("మందు వేసుకున్నాను")["intent"] == "TAKEN"
    assert classify_intent("15 నిమిషాలు తర్వాత")["intent"] == "SNOOZE"
    assert classify_intent("ఆరోగ్యం బాగాలేదు సహాయం")["intent"] == "HELP"

    # Kannada
    assert classify_intent("ಔಷಧಿ ತಗೊಂಡೆ")["intent"] == "TAKEN"
    assert classify_intent("15 ನಿಮಿಷ ಆಮೇಲೆ")["intent"] == "SNOOZE"
    assert classify_intent("ತುಂಬಾ ಹುಷಾರಿಲ್ಲ ಸಹಾಯ")["intent"] == "HELP"

    # Malayalam
    assert classify_intent("മരുന്ന് കഴിച്ചു")["intent"] == "TAKEN"
    assert classify_intent("15 മിനിറ്റ് കഴിഞ്ഞ്")["intent"] == "SNOOZE"
    assert classify_intent("സുഖമില്ല സഹായം വേണം")["intent"] == "HELP"

    # Punjabi
    assert classify_intent("ਦਵਾਈ ਲੈ ਲਈ ਹੈ")["intent"] == "TAKEN"
    assert classify_intent("15 ਮਿੰਟ ਬਾਅਦ ਲਵਾਂਗੇ")["intent"] == "SNOOZE"
    assert classify_intent("ਤਬੀਅਤ ਬਹੁਤ ਖ਼ਰਾਬ ਹੈ ਮਦਦ")["intent"] == "HELP"


def test_bulk_delete_schedules():
    from app.services.auth import create_session_token
    from app.models.db_models import User
    from app.database import SessionLocal

    db = SessionLocal()
    user = db.query(User).filter(User.whatsapp_number == "919876500001").first()
    if not user:
        user = User(name="Test Auth Caregiver", whatsapp_number="919876500001", is_verified=True)
        db.add(user)
        db.commit()
        db.refresh(user)
    token = create_session_token(user.id, user.whatsapp_number)
    db.close()
    auth_headers = {"Authorization": f"Bearer {token}"}

    # Create patient
    p_res = client.post("/api/patients", json={
        "name": "Bulk Elder",
        "whatsapp_number": "919876599001",
        "preferred_language": "hi-IN",
        "caregiver_whatsapp": "919876500001"
    }, headers=auth_headers)
    assert p_res.status_code in (201, 400)
    p_id = p_res.json().get("id") or "p1"

    # Create 2 schedules
    client.post("/api/schedules", json={
        "patient_id": p_id,
        "medicine_name": "Bulk Med 1",
        "dosage_instruction": "after food",
        "reminder_time": "10:00:00",
        "frequency_times_per_day": 1
    }, headers=auth_headers)

    client.post("/api/schedules", json={
        "patient_id": p_id,
        "medicine_name": "Bulk Med 2",
        "dosage_instruction": "at night",
        "reminder_time": "22:00:00",
        "frequency_times_per_day": 1
    }, headers=auth_headers)

    # Bulk delete
    del_res = client.delete("/api/schedules-bulk", headers=auth_headers)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "success"

    # Verify 0 active schedules remain for this caregiver
    list_res = client.get("/api/schedules", headers=auth_headers)
    assert len(list_res.json()) == 0


def test_sender_identification_patient_vs_caretaker_vs_unregistered():
    from app.models.db_models import User, Patient, Schedule, ReminderLog
    from app.database import SessionLocal

    caretaker_number = "919460918999"
    patient_number = "919820011999"
    unregistered_number = "919111223344"

    db = SessionLocal()
    # Ensure caregiver user exists
    user = db.query(User).filter(User.whatsapp_number == caretaker_number).first()
    if not user:
        user = User(name="Test Caregiver Pro", whatsapp_number=caretaker_number, is_verified=True)
        db.add(user)
        db.commit()

    # Ensure patient exists with caretaker listed
    patient = db.query(Patient).filter(Patient.whatsapp_number == patient_number).first()
    if not patient:
        patient = Patient(
            name="Test Elder Sushila",
            whatsapp_number=patient_number,
            preferred_language="hi-IN",
            caregiver_whatsapp=caretaker_number
        )
        db.add(patient)
        db.commit()
        db.refresh(patient)

    # Ensure patient has an active schedule
    sched = db.query(Schedule).filter(Schedule.patient_id == patient.id).first()
    if not sched:
        sched = Schedule(
            patient_id=patient.id,
            medicine_name="BP Tablet",
            dosage_instruction="take 1 pill",
            reminder_time="09:00:00",
            is_active=True
        )
        db.add(sched)
        db.commit()

    init_logs_count = db.query(ReminderLog).count()
    db.close()

    # 1. Non-patient, unregistered number replies
    unreg_res = client.post("/api/stt/process-reply", json={
        "sender_number": unregistered_number,
        "text": "Hello who is this?"
    })
    assert unreg_res.status_code == 200
    unreg_data = unreg_res.json()
    assert unreg_data["intent"] == "UNREGISTERED"
    assert unreg_data["sender_type"] == "UNREGISTERED"
    assert unreg_data["log_id"] is None
    assert "not registered" in unreg_data["reply_text"].lower()

    # Verify no log was created
    db = SessionLocal()
    assert db.query(ReminderLog).count() == init_logs_count
    db.close()

    # 2. Caretaker number replies
    caretaker_res = client.post("/api/stt/process-reply", json={
        "sender_number": caretaker_number,
        "text": "How is my mother doing?"
    })
    assert caretaker_res.status_code == 200
    ct_data = caretaker_res.json()
    assert ct_data["intent"] == "CAREGIVER"
    assert ct_data["sender_type"] == "CAREGIVER"
    assert ct_data["log_id"] is None
    assert "portal" in ct_data["reply_text"].lower()

    # Verify no log was created
    db = SessionLocal()
    assert db.query(ReminderLog).count() == init_logs_count
    db.close()

    # 3. Patient replies
    patient_res = client.post("/api/stt/process-reply", json={
        "sender_number": patient_number,
        "text": "Haan maine dawai le li"
    })
    assert patient_res.status_code == 200
    pt_data = patient_res.json()
    assert pt_data["intent"] == "TAKEN"
    assert pt_data["sender_type"] == "PATIENT"
    assert pt_data["patient_name"] == "Test Elder Sushila"
    assert pt_data["log_id"] is not None

    # Verify patient log was created
    db = SessionLocal()
    assert db.query(ReminderLog).count() == init_logs_count + 1
    db.close()


def test_check_sender_endpoint_precheck():
    """
    Test the pre-check sender endpoint to ensure caretaker and unregistered numbers
    are recognized immediately without calling Sarvam STT.
    """
    client = TestClient(app)

    # 1. Unregistered number
    unreg_res = client.post("/api/stt/check-sender", json={
        "sender_number": "917777777777"
    })
    assert unreg_res.status_code == 200
    assert unreg_res.json()["sender_type"] == "UNREGISTERED"
    assert "not registered" in unreg_res.json()["reply_text"].lower()

    # 2. Caretaker number (including when LID is primary and phone is alt_number)
    ct_res = client.post("/api/stt/check-sender", json={
        "sender_number": "53652899237914",
        "alt_number": "919460918999"
    })
    assert ct_res.status_code == 200
    assert ct_res.json()["sender_type"] == "CAREGIVER"
    assert "portal" in ct_res.json()["reply_text"].lower()

    # 3. Patient number
    pt_res = client.post("/api/stt/check-sender", json={
        "sender_number": "919820011999"
    })
    assert pt_res.status_code == 200
    assert pt_res.json()["sender_type"] == "PATIENT"
    assert pt_res.json()["reply_text"] is None


def test_check_missed_reminders_escalation():
    """
    Test check-missed endpoint: detects an overdue schedule without TAKEN log,
    marks as MISSED, and records escalation.
    """
    from app.database import SessionLocal
    from app.models.db_models import Patient, Schedule, ReminderLog
    client = TestClient(app)
    db = SessionLocal()

    p = db.query(Patient).filter(Patient.whatsapp_number == "919820011999").first()
    assert p is not None

    # Create schedule in the past
    import zoneinfo
    from unittest.mock import patch
    from datetime import datetime, timezone
    kolkata_tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    simulated_now = datetime(2026, 11, 23, 10, 0, 0, tzinfo=kolkata_tz)
    s = Schedule(
        patient_id=p.id,
        medicine_name="Heart Pill",
        dosage_instruction="Take with warm water",
        reminder_time="08:00:00",
        created_at=datetime(2026, 11, 22, 10, 0, 0, tzinfo=timezone.utc),
        is_active=True
    )
    db.add(s)
    db.commit()
    sched_id = s.id
    db.close()

    # Call check-missed with simulated time
    with patch("app.routes.logs.datetime") as mock_dt:
        mock_dt.now.side_effect = lambda tz=None: simulated_now if tz else simulated_now.astimezone(timezone.utc)
        mock_dt.combine = datetime.combine
        mock_dt.min = datetime.min
        mock_dt.max = datetime.max
        res = client.post("/api/reminders/check-missed")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"

    # Verify a MISSED log exists for this schedule
    db = SessionLocal()
    missed_log = db.query(ReminderLog).filter(
        ReminderLog.schedule_id == sched_id,
        ReminderLog.status == "MISSED"
    ).first()
    assert missed_log is not None

    # Clean up test schedule
    s_to_del = db.query(Schedule).filter(Schedule.id == sched_id).first()
    if s_to_del:
        db.delete(s_to_del)
        db.commit()
    db.close()


def test_multi_tenant_caregiver_isolation():
    """
    Test that every caregiver only sees their own patients, schedules, and logs.
    A new caregiver must NOT see other caregivers' elders or subscriptions.
    """
    import uuid
    from app.services.auth import create_session_token
    from app.models.db_models import User, Patient, Schedule, ReminderLog
    from app.database import SessionLocal

    db = SessionLocal()

    # 1. Setup Caregiver A
    user_a = User(name="Caregiver A", whatsapp_number=f"91{uuid.uuid4().hex[:10]}", is_verified=True)
    db.add(user_a)
    db.commit()
    db.refresh(user_a)
    token_a = create_session_token(user_a.id, user_a.whatsapp_number)
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # Caregiver A creates an Elder
    elder_a_phone = f"91{uuid.uuid4().hex[:10]}"
    p_a_res = client.post("/api/patients", json={
        "name": "Elder of Caregiver A",
        "whatsapp_number": elder_a_phone,
        "preferred_language": "hi-IN",
        "caregiver_whatsapp": user_a.whatsapp_number
    }, headers=headers_a)
    assert p_a_res.status_code == 201
    p_a_id = p_a_res.json()["id"]

    # Caregiver A creates a Schedule
    s_a_res = client.post("/api/schedules", json={
        "patient_id": p_a_id,
        "medicine_name": "Blood Pressure Med",
        "dosage_instruction": "Morning with breakfast",
        "reminder_time": "08:30:00",
        "frequency_times_per_day": 1
    }, headers=headers_a)
    assert s_a_res.status_code == 201
    s_a_id = s_a_res.json()["id"]

    # Caregiver A creates a log
    log_a = ReminderLog(
        schedule_id=s_a_id,
        status="TAKEN",
        raw_transcript="Taken on time"
    )
    db.add(log_a)
    db.commit()

    # 2. Setup brand new Caregiver B
    user_b = User(name="Caregiver B New", whatsapp_number=f"91{uuid.uuid4().hex[:10]}", is_verified=True)
    db.add(user_b)
    db.commit()
    db.refresh(user_b)
    token_b = create_session_token(user_b.id, user_b.whatsapp_number)
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Verify Caregiver B sees 0 patients, 0 schedules, and 0 logs!
    p_b_list = client.get("/api/patients", headers=headers_b).json()
    assert not any(p["id"] == p_a_id for p in p_b_list)

    s_b_list = client.get("/api/schedules", headers=headers_b).json()
    assert not any(s["id"] == s_a_id for s in s_b_list)

    logs_b_list = client.get("/api/reminders/logs", headers=headers_b).json()
    assert not any(l["schedule_id"] == s_a_id for l in logs_b_list)

    # Verify Caregiver B cannot delete Caregiver A's elder
    del_p_res = client.delete(f"/api/patients/{p_a_id}", headers=headers_b)
    assert del_p_res.status_code == 403

    # Verify Caregiver B cannot delete Caregiver A's schedule
    del_s_res = client.delete(f"/api/schedules/{s_a_id}", headers=headers_b)
    assert del_s_res.status_code == 403

    # Verify Caregiver B calling bulk delete does NOT delete Caregiver A's schedule
    bulk_del_res = client.delete("/api/schedules-bulk", headers=headers_b)
    assert bulk_del_res.status_code == 200
    assert bulk_del_res.json()["deleted_count"] == 0

    # Ensure Caregiver A's schedule is still active and safe
    s_check = db.query(Schedule).filter(Schedule.id == s_a_id).first()
    assert s_check is not None

    # Cleanup Caregiver A data
    p_check = db.query(Patient).filter(Patient.id == p_a_id).first()
    if p_check:
        db.delete(p_check)
        db.commit()
    db.delete(user_a)
    db.delete(user_b)
    db.commit()
    db.close()


