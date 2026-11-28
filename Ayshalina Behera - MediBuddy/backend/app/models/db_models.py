import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, Text, Integer
from sqlalchemy.orm import relationship
from app.database import Base


def utc_now():
    return datetime.now(timezone.utc)


def generate_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(255), nullable=False)
    whatsapp_number = Column(String(50), nullable=False, unique=True, index=True)
    password_hash = Column(String(255), nullable=True)
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class WhatsAppOTP(Base):
    __tablename__ = "whatsapp_otps"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    whatsapp_number = Column(String(50), nullable=False, index=True)
    otp_code = Column(String(10), nullable=False)
    purpose = Column(String(30), nullable=False, default="SIGNUP")  # SIGNUP, LOGIN
    expires_at = Column(DateTime(timezone=True), nullable=False)
    is_used = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class Patient(Base):
    __tablename__ = "patients"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    whatsapp_number = Column(String(50), nullable=False, unique=True, index=True)
    preferred_language = Column(String(20), nullable=False, default="hi-IN")
    caregiver_whatsapp = Column(Text, nullable=False)  # Supports multiple comma-separated numbers
    created_at = Column(DateTime(timezone=True), default=utc_now)

    user = relationship("User", backref="patients")
    schedules = relationship("Schedule", back_populates="patient", cascade="all, delete-orphan")


class Schedule(Base):
    __tablename__ = "schedules"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    patient_id = Column(String(36), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    medicine_name = Column(String(255), nullable=False)
    dosage_instruction = Column(String(255), nullable=False)
    reminder_time = Column(String(20), nullable=False)  # HH:MM or HH:MM:SS format (e.g., "09:00:00")
    frequency_times_per_day = Column(Integer, default=1)
    interval_hours = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    patient = relationship("Patient", back_populates="schedules")
    logs = relationship("ReminderLog", back_populates="schedule", cascade="all, delete-orphan")


class ReminderLog(Base):
    __tablename__ = "reminder_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    schedule_id = Column(String(36), ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False, index=True)
    scheduled_for = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    status = Column(String(30), nullable=False, default="PENDING")  # PENDING, SENT, TAKEN, SNOOZED, MISSED, EMERGENCY
    raw_transcript = Column(Text, nullable=True)
    audio_reply_url = Column(String(500), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    schedule = relationship("Schedule", back_populates="logs")
