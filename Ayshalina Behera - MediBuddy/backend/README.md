# MediBuddy Python Backend Service

FastAPI-powered backend microservice for **MediBuddy** — Multilingual Voice Healthcare Assistant for the elderly.

## Features
- **Regional Text-to-Speech (TTS):** Generates warm, culturally respectful medication reminders in native Indian languages (Marathi, Hindi, Gujarati, English) using Sarvam AI Bulbul models.
- **WhatsApp Voice Note (PTT) Encoding:** Uses FFmpeg to transcode synthesized audio into WhatsApp-compliant Opus OGG (`libopus`, 16kHz mono, `.ogg`).
- **Regional Speech-to-Text (STT):** Transcribes elder voice notes via Sarvam AI Saaras models.
- **Multi-lingual Intent Classification:** Accurately classifies voice replies into `TAKEN`, `SNOOZE`, and `HELP` with confidence scores and automated workflow actions.
- **Offline Mock Fallback:** Seamlessly simulates audio generation and speech-to-text when `SARVAM_API_KEY` is not provided, allowing zero-friction local development and automated testing.
- **Database Persistence:** Supports PostgreSQL (Docker) and SQLite (Local development) for `patients`, `schedules`, and `reminder_logs`.
- **Clean Slate Data Reset:** Set `CLEAN_DATA_ON_START=true` to automatically clean up database records and cached audio files on startup for a fresh start.

---

## Directory Structure

```text
backend/
├── app/
│   ├── config.py             # App configuration & Sarvam AI settings
│   ├── database.py           # SQLAlchemy engine & session management
│   ├── main.py               # FastAPI application entrypoint
│   ├── models/
│   │   ├── db_models.py      # SQLAlchemy database schema
│   │   └── schemas.py        # Pydantic request & response models
│   ├── routes/
│   │   ├── health.py         # Service & connectivity health checks
│   │   ├── tts.py            # POST /api/tts/generate-reminder
│   │   ├── stt.py            # POST /api/stt/process-reply
│   │   ├── patients.py       # Patient and schedule management
│   │   └── logs.py           # Adherence logs
│   └── services/
│       ├── audio.py          # FFmpeg Opus/OGG audio conversion utilities
│       ├── intent.py         # Multi-lingual intent classifier
│       └── sarvam.py         # Sarvam AI REST API client & mock fallbacks
├── tests/
│   └── test_api.py           # Comprehensive pytest suite
├── Dockerfile                # Production container definition
├── requirements.txt
└── README.md
```

---

## Quickstart

### 1. Running via Docker Compose (Recommended)
From project root:
```bash
cp .env.example .env
docker compose up -d backend
```

### 2. Running Locally (Direct Python)
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive API documentation will be available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

---

## Key API Endpoints

### 1. `POST /api/tts/generate-reminder`
Generate WhatsApp audio note in the patient's language.

**Request:**
```json
{
  "patientName": "Aaji",
  "medicine": "BP chi goli",
  "instruction": "nashta zalyavar",
  "language": "mr-IN"
}
```

**Response:**
```json
{
  "status": "success",
  "prompt": "Namaskar Aaji, MediBuddy kadun aathvan: tumchi BP chi goli ghyaychi vel zali aahe. nashta zalyavar ek goli ghya.",
  "audio_url": "http://localhost:8000/media/reminders/reminder_ab12cd34.ogg",
  "audio_base64": "<base64_data>",
  "format": "ogg/opus",
  "duration_seconds": 3.5,
  "is_mock": false
}
```

### 2. `POST /api/stt/process-reply`
Process elder's WhatsApp voice note reply.

**Request:**
```json
{
  "audio_url": "http://waha:3000/api/files/voice_note.ogg",
  "sender_number": "9198XXXXXXXX",
  "language_code": "mr-IN"
}
```

**Response:**
```json
{
  "status": "success",
  "transcript": "Haan aaji ne goli ghetli",
  "intent": "TAKEN",
  "confidence": 0.9,
  "action": "MARK_COMPLETED",
  "patient_name": "Aaji",
  "detected_language": "mr-IN",
  "log_id": "a90df23e-...",
  "is_mock": false
}
```

---

## Running Tests
```bash
pytest tests/ -v
```
