# MediBuddy — Multilingual Elderly Medicine & Care Voice Assistant

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB.svg?logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Next.js: 14](https://img.shields.io/badge/Next.js-14-black.svg?logo=next.js&logoColor=white)](https://nextjs.org)
[![Sarvam AI](https://img.shields.io/badge/Speech_AI-Sarvam_AI-orange.svg)](https://sarvam.ai)
[![WhatsApp: WAHA](https://img.shields.io/badge/WhatsApp-WAHA-25D366.svg?logo=whatsapp&logoColor=white)](https://waha.devlike.pro)
[![n8n: Workflow](https://img.shields.io/badge/Workflow-n8n-EA4B71.svg?logo=n8n&logoColor=white)](https://n8n.io)
[![Docker](https://img.shields.io/badge/Containerized-Docker_Compose-2496ED.svg?logo=docker&logoColor=white)](https://docker.com)

**MediBuddy** is an end-to-end, voice-first WhatsApp healthcare companion designed specifically for elderly family members. Rather than forcing seniors to navigate complex mobile apps or decipher small English text, MediBuddy delivers automated medication reminders as warm, natural-sounding **regional voice notes** in Indian languages (Marathi, Hindi, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi, Odia, and Indian English) directly to their WhatsApp and intelligently understands their spoken voice replies.

---

## Table of Contents
- [1. Architecture Overview](#1-architecture-overview)
- [2. Technologies Used](#2-technologies-used)
- [3. Key Features](#3-key-features)
- [4. Project Structure](#4-project-structure)
- [5. Prerequisites](#5-prerequisites)
- [6. Environment Setup (.env)](#6-environment-setup-env)
- [7. Complete Installation & How to Run](#7-complete-installation--how-to-run)
  - [Method A: One-Command Docker Compose (Recommended)](#method-a-one-command-docker-compose-recommended)
  - [Method B: Manual Local Development (Direct Python & Node)](#method-b-manual-local-development-direct-python--node)
- [8. Linking WhatsApp (WAHA QR Code)](#8-linking-whatsapp-waha-qr-code)
- [9. Importing n8n Automation Workflows](#9-importing-n8n-automation-workflows)
- [10. Clean Slate Mode (Data Reset)](#10-clean-slate-mode-data-reset)
- [11. Running Automated Tests](#11-running-automated-tests)
- [12. Key API Endpoints & Interactive Docs](#12-key-api-endpoints--interactive-docs)
- [13. Troubleshooting & FAQ](#13-troubleshooting--faq)

---

## 1. Architecture Overview

MediBuddy connects family caregivers, seniors on WhatsApp, regional voice synthesis, speech recognition, and workflow orchestration into a seamless loop:

```mermaid
flowchart TD
    Caregiver["Caregiver (Web Portal)"] -->|1. Setup Schedule| Backend["FastAPI Backend Service"]
    Backend -->|Stores in DB| DB[("PostgreSQL / SQLite")]
    
    n8n["n8n Automation Engine"] -->|2. Cron Check Every 15 min| Backend
    Backend -->|3. Generate Voice Reminder| SarvamTTS["Sarvam AI Bulbul TTS"]
    SarvamTTS -->|Raw Audio| FFmpeg["FFmpeg (Opus/OGG Transcoder)"]
    FFmpeg -->|WhatsApp PTT Voice Note| WAHA["WAHA (WhatsApp Gateway)"]
    WAHA -->|4. Delivers Voice Note| Elder["Elderly Loved One (WhatsApp)"]
    
    Elder -->|5. Voice Reply 'Haan le li'| WAHA
    WAHA -->|Webhook Incoming Voice| n8n
    n8n -->|6. Forward Audio| Backend
    Backend -->|7. Speech-to-Text| SarvamSTT["Sarvam AI Saaras STT"]
    SarvamSTT -->|Transcript| IntentParser["Multilingual Intent Classifier"]
    
    IntentParser -->|TAKEN| Adherence["Update Log: TAKEN (Adherence Recorded)"]
    IntentParser -->|SNOOZE| Snooze["Retry in 15 Minutes"]
    IntentParser -->|HELP / Unwell| Alert["🚨 Immediate Emergency Alert to Caregiver"]
```

---

## 2. Technologies Used

MediBuddy leverages a modern, production-grade technology stack organized across seven functional pillars:

### 2.1 Backend & API Services
* **[FastAPI](https://fastapi.tiangolo.com/):** High-performance Python 3.11+ asynchronous web framework for RESTful microservices, automatic OpenAPI / Swagger generation, and dependency injection.
* **[Uvicorn](https://www.uvicorn.org/):** Lightning-fast ASGI web server implementation for Python.
* **[Pydantic v2](https://docs.pydantic.dev/):** Robust data validation, strict typing, and declarative schema models.
* **[Pydantic Settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/):** Environment-driven settings management with automated `.env` loading.
* **[SQLAlchemy 2.0](https://www.sqlalchemy.org/):** Modern Python SQL toolkit and Object-Relational Mapper (ORM).
* **[HTTPX](https://www.python-httpx.org/):** Next-generation async HTTP client for external API requests (Sarvam AI and WAHA).

### 2.2 Frontend & Caregiver Web Dashboard
* **[Next.js 14](https://nextjs.org/):** React framework with modern App Router, Server Components, and optimized client bundling.
* **[React 18](https://react.dev/):** Declarative component-driven user interface.
* **[TypeScript](https://www.typescriptlang.org/):** Strongly-typed JavaScript for safety and developer ergonomics.
* **[Tailwind CSS](https://tailwindcss.com/):** Utility-first responsive CSS styling with clean custom component styling.
* **[Lucide React](https://lucide.dev/):** Clean, accessible icon system for dashboard navigation and metrics.

### 2.3 Regional Speech & Artificial Intelligence
* **[Sarvam AI Bulbul (`bulbul:v3` / `bulbul:v4-flash`)](https://sarvam.ai/):** State-of-the-art regional Indian text-to-speech engine generating culturally natural reminders across 11 Indian languages.
* **[Sarvam AI Saaras (`saaras:v4`)](https://sarvam.ai/):** High-accuracy regional Indian speech-to-text model built to transcribe spoken audio across dialects, code-mixed Hinglish/Marathish, and noisy elderly home environments.
* **Rule-based & Phonetic Intent Classifier:** Multi-tier natural language classifier supporting native Devanagari, Gujarati, Bengali, Tamil, Telugu, Kannada, Malayalam, Punjabi, Odia, and Romanized script.

### 2.4 Audio Transcoding & WhatsApp PTT Encoding
* **[FFmpeg](https://ffmpeg.org/):** Cross-platform multimedia framework.
* **[libopus](https://opus-codec.org/):** High-efficiency interactive speech audio codec used to convert standard audio to WhatsApp Voice Note standard (`16000Hz mono`, `.ogg` container, `32kbps`, `voip` application mode).

### 2.5 WhatsApp Messaging Gateway
* **[WAHA (WhatsApp HTTP API)](https://waha.devlike.pro/):** Self-hosted WhatsApp REST gateway running on Chromium / NOWEB engine. Allows sending WhatsApp voice notes, media, and receiving real-time incoming voice webhooks.

### 2.6 Workflow Orchestration & Automation
* **[n8n](https://n8n.io/):** Self-hosted workflow automation platform running scheduled cron triggers (every 15 minutes), incoming webhook processing, and conditional notification routing.

### 2.7 Database, Storage & DevOps
* **[PostgreSQL 15](https://www.postgresql.org/):** Production relational database for users, elders, schedules, and reminder logs.
* **[SQLite 3](https://www.sqlite.org/):** Embedded, zero-configuration database option for frictionless local development.
* **[Docker](https://www.docker.com/) & [Docker Compose](https://docs.docker.com/compose/):** Containerized multi-service orchestration for reproducible one-command deployment.
* **[Pytest](https://docs.pytest.org/) & [Pytest-Asyncio](https://pytest-asyncio.readthedocs.io/):** Comprehensive automated testing suite with async client coverage.

---

## 3. Key Features

- **Culturally Natural Regional Reminders:** Respectful address (*Namaskar*, *Aaji*, *Dadi*, *Baa*) across 11 Indian languages.
- **Genuine WhatsApp Voice Notes (PTT):** Reminders arrive as playable WhatsApp voice notes, not plain text or audio attachments.
- **Spoken Voice Reply Understanding:** Elders simply press the WhatsApp microphone button and speak in their mother tongue (*"Haan aaji ne goli ghetli"*, *"Baad mein lunga"*, *"Chakkar aa rahe hain"*).
- **Three-Tier Intent Engine:**
  - `TAKEN`: Logs adherence, calculates daily score, and updates dashboard.
  - `SNOOZE`: Reschedules reminder for 15 minutes later.
  - `HELP`: Detects distress/pain and alerts caregivers immediately.
- **Real-Time Caregiver Web Portal:** Monitor daily adherence percentages, view voice transcripts, listen to audio replies, and configure multi-dose daily schedules.
- **Offline Mock Fallback:** Works without an active Sarvam AI key by simulating audio tones and mock transcripts for local testing.
- **Clean Slate Reset Mode:** Easily wipe all tables and audio storage on startup via `CLEAN_DATA_ON_START=true`.

---

## 4. Project Structure

```text
MediBuddy/
├── docker-compose.yml          # Multi-container orchestration (5 services)
├── render.yaml                 # Production Render deployment configuration
├── start.sh                    # One-command startup script
├── .env.example                # Template for environment variables
├── .env                        # Local active environment variables (git-ignored)
├── PROMPT_DOCUMENTATION.md     # Voice agent prompt architecture & dialogue guides
├── backend/                    # FastAPI Backend Service
│   ├── app/
│   │   ├── config.py           # Pydantic Settings & environment config
│   │   ├── database.py         # SQLAlchemy engine, session & clean slate logic
│   │   ├── main.py             # FastAPI entrypoint, CORS, lifespan & static mounts
│   │   ├── models/
│   │   │   ├── db_models.py    # Database models (User, Patient, Schedule, Logs)
│   │   │   └── schemas.py      # Pydantic request & response schemas
│   │   ├── routes/
│   │   │   ├── auth.py         # Caregiver WhatsApp OTP signup & login
│   │   │   ├── health.py       # Service & database health checks
│   │   │   ├── tts.py          # Voice reminder generation endpoint
│   │   │   ├── stt.py          # Voice note processing & intent classification
│   │   │   ├── patients.py     # Patient registration & medication schedules
│   │   │   └── logs.py         # Live adherence logs & emergency status
│   │   └── services/
│   │       ├── audio.py        # FFmpeg Opus/OGG encoding utilities
│   │       ├── intent.py       # Multilingual intent classification engine
│   │       ├── sarvam.py       # Sarvam AI Bulbul/Saaras client & mock fallbacks
│   │       └── auth.py         # JWT tokens and password hashing
│   ├── tests/                  # Pytest test suite (28 comprehensive tests)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                   # Next.js 14 Caregiver Web Portal
│   ├── src/
│   │   ├── app/                # Next.js App Router (Dashboard, Schedules, Login)
│   │   ├── components/         # Reusable navigation, forms & modal cards
│   │   └── lib/api.ts          # REST client communicating with FastAPI backend
│   ├── Dockerfile
│   └── package.json
└── n8n-workflows/              # Pre-configured automation workflows
    ├── 01_send_reminders.json  # Cron (15m) -> Fetch Due Schedules -> Send Voice
    ├── 02_process_replies.json # WAHA Voice Webhook -> STT -> Intent Classification
    └── 03_escalation_alert.json# Escalate missed doses & emergency alerts to Caregiver
```

---

## 5. Prerequisites

Before installing, ensure your host machine has the following tools installed:

### If using Docker (Recommended):
* **Docker Desktop** (version 24.0+ recommended) or **Docker Engine + Docker Compose v2**.
* Memory: Minimum **4 GB RAM** allocated to Docker.
* Operating System: macOS (Apple Silicon M-series or Intel), Linux (Ubuntu/Debian/Arch), or Windows 10/11 with WSL2.

### If running manually (Without Docker):
* **Python:** Version `3.10`, `3.11`, or `3.12`.
* **Node.js:** Version `18.x` or `20.x` (LTS) & `npm`.
* **FFmpeg:** Installed on your system PATH (`ffmpeg` and `ffprobe`).
  * On macOS: `brew install ffmpeg`
  * On Ubuntu/Debian: `sudo apt-get install -y ffmpeg`
  * On Windows: `winget install Gyan.FFmpeg`
* **PostgreSQL** (optional; SQLite works out of the box).

---

## 6. Environment Setup (.env)

Create your local `.env` configuration file from the template:

```bash
cp .env.example .env
```

### Environment Variables Reference

| Variable | Default Value | Description |
|---|---|---|
| `SARVAM_API_KEY` | *(blank)* | API key from [sarvam.ai](https://sarvam.ai). If blank or `mock`, backend automatically runs in mock mode. |
| `SARVAM_TTS_MODEL` | `bulbul:v3` | Sarvam TTS model name (`bulbul:v3` or `bulbul:v4-flash`). |
| `SARVAM_STT_MODEL` | `saaras:v4` | Sarvam STT model name (`saaras:v4`). |
| `WAHA_IMAGE` | `devlikeapro/waha:arm` | Docker image for WAHA. Use `:arm` for Apple Silicon (M1–M4) or `:latest` for AMD64/x86. |
| `WAHA_URL` | `http://localhost:3000` | URL of the WhatsApp HTTP API gateway. |
| `WAHA_API_KEY` | `medibuddy_secure_waha_api_key_2026` | API authentication key for WAHA. |
| `BACKEND_HOST` | `0.0.0.0` | Host interface for FastAPI backend. |
| `BACKEND_PORT` | `8000` | Port for FastAPI backend. |
| `BACKEND_BASE_URL` | `http://localhost:8000` | Base URL used to construct publicly accessible audio media links. |
| `DATABASE_URL` | `sqlite:///./medibuddy.db` | SQLAlchemy connection string (`sqlite:///./medibuddy.db` or PostgreSQL connection). |
| `MEDIA_DIR` | `./media` | Path to persistent directory for audio reminders and incoming voice notes. |
| `CLEAN_DATA_ON_START` | `false` | **Set to `true` to wipe database tables and media files on startup for a fresh clean slate.** |
| `N8N_PORT` | `5678` | Port for the n8n automation dashboard. |
| `N8N_ENCRYPTION_KEY` | `medibuddy_n8n_secret...` | 32-character secret key for n8n credentials encryption. |

---

## 7. Complete Installation & How to Run

### Method A: One-Command Docker Compose (Recommended)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/your-username/MediBuddy.git
   cd MediBuddy
   ```

2. **Initialize Environment:**
   ```bash
   cp .env.example .env
   ```
   *(Optional: Open `.env` and paste your `SARVAM_API_KEY` if you have one).*

3. **Start the complete stack:**
   ```bash
   ./start.sh
   ```
   *(Alternatively, run `docker compose up --build -d`)*

4. **Verify running services:**
   ```bash
   docker compose ps
   ```
   All 5 containers should show `Up` status:
   * **Caregiver Web Portal:** [http://localhost:3001](http://localhost:3001)
   * **FastAPI Backend & Swagger Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)
   * **Backend Health Check:** [http://localhost:8000/api/health](http://localhost:8000/api/health)
   * **WhatsApp Gateway (WAHA):** [http://localhost:3000](http://localhost:3000)
   * **n8n Automation Engine:** [http://localhost:5678](http://localhost:5678)

5. **Stop services when finished:**
   ```bash
   docker compose down
   ```

---

### Method B: Manual Local Development (Direct Python & Node)

If you prefer running services directly on your host machine without Docker:

#### Step 1: Start Backend (FastAPI)
```bash
cd backend

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate       # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Start FastAPI with live reload
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
The backend will automatically create SQLite database `medibuddy.db` and initialize directories `./media/reminders` and `./media/incoming`.

#### Step 2: Start Frontend (Next.js)
Open a new terminal:
```bash
cd frontend

# Install Node dependencies
npm install

# Start development server
npm run dev
```
Open [http://localhost:3000](http://localhost:3000) to view the Caregiver Dashboard.

#### Step 3: Run WAHA (WhatsApp Gateway) via Docker
Even for local dev, running WAHA in Docker is the simplest method:
```bash
docker run -d --name medibuddy-waha \
  -p 3000:3000 \
  -e WAHA_DASHBOARD_ENABLED=True \
  -e WAHA_DASHBOARD_USERNAME=admin \
  -e WAHA_DASHBOARD_PASSWORD=admin123 \
  -e WAHA_API_KEY=medibuddy_secure_waha_api_key_2026 \
  devlikeapro/waha:latest
```

---

## 8. Linking WhatsApp (WAHA QR Code)

To allow MediBuddy to send voice notes and receive replies on WhatsApp:

1. Open your browser and navigate to **[http://localhost:3000/dashboard](http://localhost:3000/dashboard)**.
2. Log in using the credentials from `.env` (Default: Username: `admin`, Password: `admin123`).
3. Click on **Start Session** (or use the `default` session).
4. Click **Scan QR Code**.
5. On your phone (the phone hosting the bot's WhatsApp number), open WhatsApp:
   * **Android:** Tap the three dots (⋮) in the top-right → **Linked Devices** → **Link a Device**.
   * **iOS:** Go to **Settings** → **Linked Devices** → **Link a Device**.
6. Scan the QR code displayed on the screen.
7. Once connected, the status will show **WORKING** with a green badge. MediBuddy is now connected to WhatsApp!

---

## 9. Importing n8n Automation Workflows

MediBuddy includes three pre-built n8n workflows located in `/n8n-workflows`:

1. Open n8n in your browser: **[http://localhost:5678](http://localhost:5678)**.
2. Complete the initial free account creation (first-time only).
3. In the left navigation, click **Workflows** → click the **Add Workflow** button (or three dots `⋮` at the top right) → select **Import from File**.
4. Import each of the three workflows:
   * **`01_send_reminders.json`**: Scheduled Cron Trigger (runs every 15 minutes). Checks database for schedules due now, requests Sarvam TTS voice notes, and dispatches them via WAHA to the elder's WhatsApp.
   * **`02_process_replies.json`**: Webhook Trigger listening to incoming WhatsApp voice notes from WAHA. Calls `/api/stt/process-reply` to transcribe and classify intent (`TAKEN`, `SNOOZE`, `HELP`).
   * **`03_escalation_alert.json`**: Escalation Cron Trigger. Detects unconfirmed medications (> 30 minutes) or distress emergencies and alerts the caregiver via WhatsApp.
5. In each workflow, toggle the switch from **Inactive** to **Active** (in the top-right corner).

---

## 10. Clean Slate Mode (Data Reset)

To reset test data, remove old logs, and start fresh with an empty database:

### Option 1: Via `.env`
Set `CLEAN_DATA_ON_START=true` in `.env`:
```ini
CLEAN_DATA_ON_START=true
```
Then restart the backend:
```bash
docker compose up -d --build backend
```
The backend automatically drops all existing tables, clears cached audio files in `media/`, recreates all database tables, and starts clean.

### Option 2: CLI On-The-Fly Reset
```bash
CLEAN_DATA_ON_START=true uvicorn app.main:app
```

---

## 11. Running Automated Tests

MediBuddy includes a comprehensive suite of unit, integration, and feature tests covering authentication, intent classification, regional prompt generation, multi-dose scheduling, and clean-slate resets.

To run tests:
```bash
# Using local virtualenv
cd backend
source .venv/bin/activate
pytest tests/ -v
```

Expected output:
```text
backend/tests/test_api.py::test_health_endpoint PASSED
backend/tests/test_api.py::test_intent_classification_hindi PASSED
backend/tests/test_api.py::test_intent_classification_marathi PASSED
backend/tests/test_api.py::test_intent_classification_english PASSED
backend/tests/test_api.py::test_regional_prompt_generation PASSED
backend/tests/test_api.py::test_tts_generate_reminder_mock PASSED
backend/tests/test_api.py::test_stt_process_reply_mock PASSED
backend/tests/test_clean_slate.py::test_settings_cleanup_flags PASSED
backend/tests/test_clean_slate.py::test_cleanup_media_storage_and_preserve_dotfiles PASSED
backend/tests/test_clean_slate.py::test_clean_slate_wipes_database_and_recreates_tables PASSED
backend/tests/test_features.py::test_auth_signup_and_login_flow PASSED
...
======================== 28 passed in 1.15s =========================
```

---

## 12. Key API Endpoints & Interactive Docs

Interactive API documentation and schema explorer are available at:
* **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)

### Primary Endpoints Overview

#### 1. Generate Voice Reminder (TTS)
* **Endpoint:** `POST /api/tts/generate-reminder`
* **Request:**
  ```json
  {
    "patientName": "Aaji",
    "medicine": "Amlodipine (BP Tablet)",
    "instruction": "nashta zalyavar",
    "language": "mr-IN"
  }
  ```
* **Response:**
  ```json
  {
    "status": "success",
    "prompt": "Namaskar Aaji, MediBuddy kadun aathvan: tumchi Amlodipine (BP Tablet) ghyaychi vel zali aahe. nashta zalyavar ek goli ghya.",
    "audio_url": "http://localhost:8000/media/reminders/reminder_7e4654293a.ogg",
    "format": "ogg/opus",
    "duration_seconds": 3.8,
    "is_mock": false
  }
  ```

#### 2. Process Elder Voice Reply (STT & Intent)
* **Endpoint:** `POST /api/stt/process-reply`
* **Request:**
  ```json
  {
    "audio_url": "http://waha:3000/api/files/voice_reply.ogg",
    "sender_number": "919876543210",
    "language_code": "mr-IN"
  }
  ```
* **Response:**
  ```json
  {
    "status": "success",
    "transcript": "Haan aaji ne goli ghetli",
    "intent": "TAKEN",
    "confidence": 0.95,
    "action": "MARK_COMPLETED",
    "patient_name": "Aaji",
    "log_id": "8f31c26b-...",
    "is_mock": false
  }
  ```

#### 3. Health & System Check
* **Endpoint:** `GET /api/health`
* **Response:**
  ```json
  {
    "status": "healthy",
    "service": "MediBuddy Backend Service",
    "version": "1.0.0",
    "database_connected": true,
    "ffmpeg_available": true,
    "sarvam_ai_configured": true
  }
  ```

---

## 13. Troubleshooting & FAQ

### Q1: My WhatsApp audio sends as an audio file instead of a voice note (PTT)?
Ensure FFmpeg is installed and the backend generates Opus `.ogg` with mono 16kHz audio. MediBuddy's built-in `convert_to_whatsapp_ogg()` utility automatically formats audio to meet WhatsApp PTT specifications.

### Q2: I don't have a Sarvam AI API Key. Can I still test the system?
**Yes!** MediBuddy includes an automatic offline mock mode. If `SARVAM_API_KEY` is not provided or set to `mock`, the backend generates simulated pleasant audio tones and mock transcripts so you can test end-to-end workflows and UI dashboards.

### Q3: WAHA QR code won't show or shows connection errors?
* Make sure port `3000` is free on your host.
* If using an Apple Silicon Mac (M1/M2/M3/M4), ensure `WAHA_IMAGE=devlikeapro/waha:arm` in your `.env`.
* If using an Intel/AMD machine, set `WAHA_IMAGE=devlikeapro/waha:latest`.

### Q4: Port conflicts (e.g. 5432 or 3000 already in use)?
Change the respective ports in `.env` (e.g. `DB_PORT=5433`, `WAHA_PORT=3005`, `FRONTEND_PORT=3002`). Docker Compose reads all port mappings directly from your `.env` file.

---

## License

This project is licensed under the [MIT License](LICENSE).
