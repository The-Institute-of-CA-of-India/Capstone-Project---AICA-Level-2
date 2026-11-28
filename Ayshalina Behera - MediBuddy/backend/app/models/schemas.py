from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


# -------------------------------------------------------------
# User & Authentication Schemas
# -------------------------------------------------------------
class UserResponse(BaseModel):
    id: str
    name: str
    whatsapp_number: str
    is_verified: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SendOTPRequest(BaseModel):
    whatsapp_number: str = Field(..., description="WhatsApp number e.g. 9198XXXXXXXX")
    purpose: str = Field("SIGNUP", description="'SIGNUP' or 'LOGIN'")


class SendOTPResponse(BaseModel):
    status: str
    message: str
    whatsapp_number: str
    expires_in_minutes: int = 10


class SignupWithOTPRequest(BaseModel):
    name: str = Field(..., description="Caregiver full name")
    whatsapp_number: str = Field(..., description="Caregiver WhatsApp number")
    otp_code: str = Field(..., description="6-digit OTP code received on WhatsApp")
    password: Optional[str] = Field(None, description="Optional password for password-based login")


class LoginPasswordRequest(BaseModel):
    whatsapp_number: str
    password: str


class LoginOTPRequest(BaseModel):
    whatsapp_number: str
    otp_code: str


class AuthResponse(BaseModel):
    status: str
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# -------------------------------------------------------------
# TTS Schemas
# -------------------------------------------------------------
class TTSGenerateReminderRequest(BaseModel):
    patientName: str = Field(..., description="Name of the elder, e.g. 'Aaji'")
    medicine: str = Field(..., description="Medicine name, e.g. 'BP Tablet (Amlodipine)'")
    instruction: str = Field(..., description="Instructions, e.g. 'nashta zalyavar' or 'after breakfast'")
    language: str = Field(default="mr-IN", description="Preferred language code")
    customPrompt: Optional[str] = Field(None, description="Optional custom prompt override")
    speaker: Optional[str] = Field(None, description="Voice persona identifier")
    pace: Optional[float] = Field(1.0, ge=0.5, le=2.0, description="Speech rate multiplier")


class TTSGenerateReminderResponse(BaseModel):
    status: str
    prompt: str
    audio_url: str
    audio_base64: Optional[str] = None
    format: str = "ogg/opus"
    duration_seconds: float
    is_mock: bool = False
    message: Optional[str] = None


# -------------------------------------------------------------
# STT & Intent Schemas
# -------------------------------------------------------------
class CheckSenderRequest(BaseModel):
    sender_number: Optional[str] = Field(None, description="Incoming sender phone number or JID")
    alt_number: Optional[str] = Field(None, description="Secondary or alternate phone number e.g. from remoteJidAlt")
    chat_id: Optional[str] = Field(None, description="WhatsApp chat ID e.g. 9198XXXX@c.us or @lid")


class CheckSenderResponse(BaseModel):
    status: str = "success"
    sender_type: str  # "PATIENT", "CAREGIVER", "UNREGISTERED"
    patient_id: Optional[str] = None
    patient_name: Optional[str] = None
    preferred_language: Optional[str] = None
    reply_text: Optional[str] = None
    chat_id: Optional[str] = None


class STTProcessReplyRequest(BaseModel):
    audio_url: Optional[str] = Field(None, description="Direct URL of audio file from WAHA or CDN")
    audio_base64: Optional[str] = Field(None, description="Base64 encoded audio string")
    text: Optional[str] = Field(None, description="Optional text message from patient")
    sender_number: Optional[str] = Field(None, description="WhatsApp number of elder e.g. 9198XXXXXXXX")
    schedule_id: Optional[str] = Field(None, description="Optional schedule ID being replied to")
    patient_id: Optional[str] = Field(None, description="Optional patient ID")
    language_code: Optional[str] = Field("unknown", description="Language hint or 'unknown'")


class STTProcessReplyResponse(BaseModel):
    status: str
    transcript: str
    intent: str  # TAKEN, SNOOZE, HELP, UNKNOWN, CAREGIVER, UNREGISTERED
    confidence: float
    action: str  # e.g., "MARK_COMPLETED", "SCHEDULE_RETRY_15M", "ESCALATE_CAREGIVER", "MANUAL_REVIEW", "CAREGIVER_PORTAL_INFO", "UNREGISTERED_WELCOME"
    patient_name: Optional[str] = None
    patient_id: Optional[str] = None
    caregiver_whatsapp: Optional[str] = None
    detected_language: Optional[str] = None
    log_id: Optional[str] = None
    chatId: Optional[str] = None
    reply_text: Optional[str] = None
    sender_type: Optional[str] = "PATIENT"
    is_mock: bool = False


# -------------------------------------------------------------
# Patient & Schedule CRUD Schemas
# -------------------------------------------------------------
class PatientCreate(BaseModel):
    name: str
    whatsapp_number: str
    preferred_language: str = "hi-IN"
    caregiver_whatsapp: str  # Single or comma-separated caretaker numbers


class PatientResponse(BaseModel):
    id: str
    user_id: Optional[str] = None
    name: str
    whatsapp_number: str
    preferred_language: str
    caregiver_whatsapp: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ScheduleCreate(BaseModel):
    patient_id: str
    medicine_name: str
    dosage_instruction: str
    reminder_time: Optional[str] = None  # Single time, e.g. "09:00:00"
    reminder_times: Optional[List[str]] = None  # Multiple times per day, e.g. ["08:00:00", "14:00:00", "20:00:00"]
    frequency_times_per_day: Optional[int] = 1
    interval_hours: Optional[int] = None
    is_active: bool = True


class ScheduleResponse(BaseModel):
    id: str
    patient_id: str
    medicine_name: str
    dosage_instruction: str
    reminder_time: str
    frequency_times_per_day: Optional[int] = 1
    interval_hours: Optional[int] = None
    is_active: bool
    created_at: datetime
    patient: Optional[PatientResponse] = None

    model_config = ConfigDict(from_attributes=True)


class ReminderLogResponse(BaseModel):
    id: str
    schedule_id: str
    scheduled_for: datetime
    status: str
    raw_transcript: Optional[str] = None
    audio_reply_url: Optional[str] = None
    updated_at: datetime

    # Enriched fields for Caregiver Dashboard
    patient_name: Optional[str] = "Elder"
    patient_phone: Optional[str] = None
    medicine_name: Optional[str] = "Prescription Dose"
    dosage_instruction: Optional[str] = None
    reminder_time: Optional[str] = None
    caregiver_whatsapp: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
