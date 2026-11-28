import pytest
from pathlib import Path
from app.config import Settings
from app.database import SessionLocal, init_db, reset_db, cleanup_media_storage, engine, Base
from app.models.db_models import User, Patient, Schedule, ReminderLog, WhatsAppOTP


def test_settings_cleanup_flags(monkeypatch):
    # Default is False when not specified in env
    s_default = Settings(_env_file=None)
    assert s_default.CLEAN_DATA_ON_START is False
    assert s_default.should_clean_data is False

    # Test CLEAN_DATA_ON_START=true
    monkeypatch.setenv("CLEAN_DATA_ON_START", "true")
    s_clean = Settings()
    assert s_clean.CLEAN_DATA_ON_START is True
    assert s_clean.should_clean_data is True

    # Test CLEAN_SLATE=true
    monkeypatch.setenv("CLEAN_DATA_ON_START", "false")
    monkeypatch.setenv("CLEAN_SLATE", "true")
    s_slate = Settings()
    assert s_slate.CLEAN_SLATE is True
    assert s_slate.should_clean_data is True

    # Test RESET_DATA_ON_START=true
    monkeypatch.setenv("CLEAN_SLATE", "false")
    monkeypatch.setenv("RESET_DATA_ON_START", "true")
    s_reset = Settings()
    assert s_reset.RESET_DATA_ON_START is True
    assert s_reset.should_clean_data is True


def test_cleanup_media_storage_and_preserve_dotfiles(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))

    reminders_dir = tmp_path / "reminders"
    incoming_dir = tmp_path / "incoming"
    reminders_dir.mkdir(parents=True, exist_ok=True)
    incoming_dir.mkdir(parents=True, exist_ok=True)

    # Create dummy files
    dummy_audio = reminders_dir / "sample_audio.ogg"
    dummy_audio.write_text("audio data")
    dot_file = reminders_dir / ".gitkeep"
    dot_file.write_text("")

    dummy_incoming = incoming_dir / "incoming_audio.ogg"
    dummy_incoming.write_text("incoming voice note")

    assert dummy_audio.exists()
    assert dot_file.exists()
    assert dummy_incoming.exists()

    # Run cleanup
    cleanup_media_storage()

    # Audio files should be removed, dotfile should be preserved
    assert not dummy_audio.exists()
    assert not dummy_incoming.exists()
    assert dot_file.exists()


def test_clean_slate_wipes_database_and_recreates_tables(tmp_path, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))

    # Ensure fresh DB tables
    init_db(clean_data=True)

    # Insert test data
    db = SessionLocal()
    user = User(name="Temporary User", whatsapp_number="918888777766")
    db.add(user)
    db.commit()
    db.refresh(user)

    patient = Patient(name="Elder A", whatsapp_number="917777666655", caregiver_whatsapp="918888777766", user_id=user.id)
    db.add(patient)
    db.commit()
    db.refresh(patient)

    schedule = Schedule(patient_id=patient.id, medicine_name="Metformin", dosage_instruction="After lunch", reminder_time="14:00")
    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    log = ReminderLog(schedule_id=schedule.id, status="PENDING")
    db.add(log)
    db.commit()

    otp = WhatsAppOTP(whatsapp_number="918888777766", otp_code="123456", expires_at=user.created_at)
    db.add(otp)
    db.commit()
    db.close()

    # Verify data exists
    db = SessionLocal()
    assert db.query(User).filter(User.whatsapp_number == "918888777766").count() == 1
    assert db.query(Patient).filter(Patient.whatsapp_number == "917777666655").count() == 1
    assert db.query(Schedule).count() >= 1
    assert db.query(ReminderLog).count() >= 1
    assert db.query(WhatsAppOTP).count() >= 1
    db.close()

    # Now run init_db with clean_data=True
    init_db(clean_data=True)

    # Verify all tables are completely empty (clean slate)
    db = SessionLocal()
    assert db.query(User).count() == 0
    assert db.query(Patient).count() == 0
    assert db.query(Schedule).count() == 0
    assert db.query(ReminderLog).count() == 0
    assert db.query(WhatsAppOTP).count() == 0

    # Verify tables are recreated and accept new data immediately
    new_user = User(name="Fresh User", whatsapp_number="910000000000")
    db.add(new_user)
    db.commit()
    assert db.query(User).count() == 1
    db.close()
