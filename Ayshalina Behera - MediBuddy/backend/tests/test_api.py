import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import init_db
from app.services.intent import classify_intent
from app.services.sarvam import generate_regional_prompt

from app.services.auth import create_session_token
from app.database import SessionLocal
from app.models.db_models import User

# Ensure database tables are created for tests
init_db()

# Create test caregiver for authenticated tests
db = SessionLocal()
test_user = db.query(User).filter(User.whatsapp_number == "919999000000").first()
if not test_user:
    test_user = User(
        name="Test Caregiver",
        whatsapp_number="919999000000",
        is_verified=True
    )
    db.add(test_user)
    db.commit()
    db.refresh(test_user)
db.close()

test_token = create_session_token(test_user.id, test_user.whatsapp_number)
auth_headers = {"Authorization": f"Bearer {test_token}"}

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "database_connected" in data
    assert data["database_connected"] is True


def test_intent_classification_hindi():
    # TAKEN
    assert classify_intent("Haan dawa le li hai")["intent"] == "TAKEN"
    assert classify_intent("Maine goli kha li")["intent"] == "TAKEN"
    assert classify_intent("Ho gaya beta")["intent"] == "TAKEN"

    # SNOOZE
    assert classify_intent("Baad mein lunga 15 minute baad")["intent"] == "SNOOZE"
    assert classify_intent("Abhi nahi thodi der me")["intent"] == "SNOOZE"

    # HELP
    assert classify_intent("Mujhe bohot chakkar aa rahe hain")["intent"] == "HELP"
    assert classify_intent("Tabiyat theek nahi lag rahi doctor ko bulao")["intent"] == "HELP"


def test_intent_classification_marathi():
    # TAKEN
    assert classify_intent("Haan aaji ne goli ghetli")["intent"] == "TAKEN"
    assert classify_intent("Aata ghetli me")["intent"] == "TAKEN"

    # SNOOZE
    assert classify_intent("Nantar ghein 15 minit thoda thamb")["intent"] == "SNOOZE"

    # HELP
    assert classify_intent("Mala tras hoto ahe doctorna phone kara")["intent"] == "HELP"


def test_intent_classification_english():
    assert classify_intent("Yes, already taken it")["intent"] == "TAKEN"
    assert classify_intent("Remind me later please")["intent"] == "SNOOZE"
    assert classify_intent("Help me please chest pain")["intent"] == "HELP"


def test_regional_prompt_generation():
    mr_prompt = generate_regional_prompt("Aaji", "BP chi goli", "nashta zalyavar", "mr-IN")
    assert "Aaji" in mr_prompt
    assert "BP chi goli" in mr_prompt
    assert "nashta zalyavar" in mr_prompt
    assert "Namaskar" in mr_prompt

    hi_prompt = generate_regional_prompt("Dadi", "Sugar ki goli", "khana khane ke baad", "hi-IN")
    assert "Dadi" in hi_prompt
    assert "Namaste" in hi_prompt


def test_tts_generate_reminder_mock():
    payload = {
        "patientName": "Aaji",
        "medicine": "BP Tablet (Amlodipine)",
        "instruction": "nashta zalyavar",
        "language": "mr-IN"
    }
    response = client.post("/api/tts/generate-reminder", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "audio_url" in data
    assert "audio_base64" in data
    assert data["format"] == "ogg/opus"
    assert "is_mock" in data  # True if SARVAM_API_KEY is unset, False if live key provided


def test_stt_process_reply_mock():
    # Create patient first
    patient_res = client.post("/api/patients", json={
        "name": "Kanta Ben",
        "whatsapp_number": "919876543210",
        "preferred_language": "gu-IN",
        "caregiver_whatsapp": "919999999999"
    }, headers=auth_headers)
    assert patient_res.status_code in (201, 400)
    patient_data = patient_res.json()
    patient_id = patient_data["id"] if patient_res.status_code == 201 else None

    # If patient already existed from earlier run, fetch it
    if not patient_id:
        patients_list = client.get("/api/patients", headers=auth_headers).json()
        matching = [p["id"] for p in patients_list if p["whatsapp_number"] == "919876543210"]
        if matching:
            patient_id = matching[0]
        else:
            # Re-associate with test user if needed
            db = SessionLocal()
            from app.models.db_models import Patient
            p_rec = db.query(Patient).filter(Patient.whatsapp_number == "919876543210").first()
            if p_rec:
                p_rec.user_id = test_user.id
                db.commit()
                patient_id = p_rec.id
            db.close()

    # Create schedule
    sched_res = client.post("/api/schedules", json={
        "patient_id": patient_id,
        "medicine_name": "Thyronorm 50mcg",
        "dosage_instruction": "soke uthne ke baad khali pet",
        "reminder_time": "08:00:00"
    }, headers=auth_headers)
    assert sched_res.status_code == 201

    # Process voice reply
    reply_payload = {
        "audio_base64": "ZHVtbXlhdWRpb2Jhc2U2NA==",
        "sender_number": "919876543210",
        "language_code": "gu-IN"
    }
    response = client.post("/api/stt/process-reply", json=reply_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert "intent" in data
    assert "transcript" in data
    assert data["patient_name"] == "Kanta Ben"
    assert data["log_id"] is not None

    # Verify logs can be retrieved
    logs_res = client.get("/api/reminders/logs", headers=auth_headers)
    assert logs_res.status_code == 200
    logs = logs_res.json()
    assert len(logs) > 0
    assert any(log["id"] == data["log_id"] for log in logs)
