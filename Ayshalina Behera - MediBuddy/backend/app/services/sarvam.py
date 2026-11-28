import os
import uuid
import logging
import base64
import tempfile
from pathlib import Path
from typing import Tuple, Dict, Any, Optional

import httpx

from app.config import settings
from app.services.audio import (
    convert_to_whatsapp_ogg,
    create_mock_reminder_audio,
    get_audio_duration,
    save_base64_audio_to_file
)

logger = logging.getLogger(__name__)


def generate_regional_prompt(patient_name: str, medicine: str, instruction: str, language: str) -> str:
    """
    Constructs a respectful, culturally natural reminder message in the elder's preferred language.
    Supports all 11 languages provided by Sarvam AI Bulbul TTS.
    """
    lang = language.lower()
    if "mr" in lang:  # Marathi
        return f"Namaskar {patient_name}, MediBuddy kadun aathvan: tumchi {medicine} ghyaychi vel zali aahe. {instruction} ek goli ghya."
    elif "gu" in lang:  # Gujarati
        return f"Namaste {patient_name}, MediBuddy tarafthi yaad karavavanu chhe: tamari {medicine} levano samay thai gayo chhe. {instruction} dava lai lo."
    elif "bn" in lang:  # Bengali
        return f"Nomoshkar {patient_name}, MediBuddy theke mone koriye dichhi: apnar {medicine} khawar shomoy hoyeche. Doya kore {instruction} oshudh kheye nin."
    elif "ta" in lang:  # Tamil
        return f"Vanakkam {patient_name}, MediBuddy ninaivuttal: ungal {medicine} marunthai eduthukkollum neram vanthuvittathu. Thayavuseithu {instruction} marunthai eduthukkollungal."
    elif "te" in lang:  # Telugu
        return f"Namaskaram {patient_name}, MediBuddy reminder: mee {medicine} mandu teesukune samayam ayindi. Dayachesi {instruction} mandu teesukondi."
    elif "kn" in lang:  # Kannada
        return f"Namaskara {patient_name}, MediBuddy kadeyinda nenapole: nimma {medicine} thegedukolluva samayavagide. Dayavittu {instruction} aushadhi thegedukolli."
    elif "ml" in lang:  # Malayalam
        return f"Namaskaram {patient_name}, MediBuddy ormmapeduthal: ningalude {medicine} marunnu kazhikkanulla samayamayi. Dayavayi {instruction} marunnu kazhikkuka."
    elif "pa" in lang:  # Punjabi
        return f"Sat Sri Akal {patient_name}, MediBuddy vallon yaad: tuhadi {medicine} dawai lain da samaan ho gaya hai. Kirpa karke {instruction} dawai lai lavo."
    elif "od" in lang or "or" in lang:  # Odia
        return f"Namaskar {patient_name}, MediBuddy pakhye mone pakei diayauchi: aapananka {medicine} aushadha nebara samaya hoichi. Dayakari {instruction} aushadha niantu."
    elif "en" in lang:  # Indian English
        return f"Hello {patient_name}, this is a gentle reminder from MediBuddy: it is time to take your {medicine}. Please take it {instruction}."
    else:  # Default to Hindi (hi-IN)
        return f"Namaste {patient_name}, MediBuddy ki taraf se yaad dila rahe hain: aapki {medicine} lene ka waqt ho gaya hai. Kripya {instruction} dawa le lijiye."


class SarvamService:
    def __init__(self):
        self.api_key = settings.SARVAM_API_KEY
        self.tts_url = settings.SARVAM_TTS_URL
        self.stt_url = settings.SARVAM_STT_URL
        self.tts_model = settings.SARVAM_TTS_MODEL
        self.stt_model = settings.SARVAM_STT_MODEL

    async def generate_tts(
        self,
        text: str,
        language_code: str = "mr-IN",
        speaker: Optional[str] = None,
        pace: float = 1.0
    ) -> Tuple[str, str, float, bool]:
        """
        Synthesizes text to speech using Sarvam AI Bulbul TTS and converts to WhatsApp Opus OGG.
        Returns: (file_url, relative_filepath, duration_sec, is_mock)
        """
        filename_id = f"reminder_{uuid.uuid4().hex[:10]}"
        output_ogg_path = str(settings.media_path / "reminders" / f"{filename_id}.ogg")
        media_url = f"{settings.BACKEND_BASE_URL}/media/reminders/{filename_id}.ogg"

        if not settings.has_valid_sarvam_key:
            logger.info("Sarvam API key not set or mock mode active. Generating simulated reminder audio.")
            create_mock_reminder_audio(output_ogg_path, duration_sec=3)
            duration = get_audio_duration(output_ogg_path)
            return media_url, output_ogg_path, duration, True

        # Call Sarvam AI TTS API
        headers = {
            "api-subscription-key": self.api_key,
            "Content-Type": "application/json"
        }

        # Try standard inputs/target_language_code payload
        payload = {
            "inputs": [text],
            "target_language_code": language_code,
            "model": self.tts_model,
            "pace": pace,
            "speech_sample_rate": 16000
        }
        if speaker:
            payload["speaker"] = speaker

        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                response = await client.post(self.tts_url, json=payload, headers=headers)

                # Fallback to single 'text' parameter if inputs rejected
                if response.status_code == 422 or response.status_code == 400:
                    payload.pop("inputs", None)
                    payload["text"] = text
                    response = await client.post(self.tts_url, json=payload, headers=headers)

                response.raise_for_status()
                data = response.json()

                audios = data.get("audios", [])
                if not audios:
                    raise ValueError("No audio payload returned from Sarvam AI TTS")

                raw_audio_b64 = audios[0]

                # Save raw audio temporarily and transcode to WhatsApp-compatible OGG Opus
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
                    tmp_wav_path = tmp_file.name

                try:
                    save_base64_audio_to_file(raw_audio_b64, tmp_wav_path)
                    convert_success = convert_to_whatsapp_ogg(tmp_wav_path, output_ogg_path)
                    if not convert_success:
                        # Fallback: rename wav if ffmpeg fails
                        save_base64_audio_to_file(raw_audio_b64, output_ogg_path)
                finally:
                    if os.path.exists(tmp_wav_path):
                        os.unlink(tmp_wav_path)

                duration = get_audio_duration(output_ogg_path)
                return media_url, output_ogg_path, duration, False

        except Exception as e:
            logger.error(f"Sarvam AI TTS API call failed: {e}. Falling back to mock audio.")
            create_mock_reminder_audio(output_ogg_path, duration_sec=3)
            duration = get_audio_duration(output_ogg_path)
            return media_url, output_ogg_path, duration, True

    async def transcribe_audio(
        self,
        audio_path: str,
        language_code: Optional[str] = "unknown"
    ) -> Tuple[str, str, bool]:
        """
        Transcribes speech audio using Sarvam AI Saaras STT API.
        Returns: (transcript, detected_language, is_mock)
        """
        if not settings.has_valid_sarvam_key:
            logger.info("Sarvam API key not set or mock mode active. Returning mock transcript.")
            # Default realistic elder reply
            return "Haan aamhi goli ghetli aahe", language_code or "mr-IN", True

        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        headers = {
            "api-subscription-key": self.api_key
        }

        try:
            with open(audio_path, "rb") as f:
                file_bytes = f.read()

            filename = os.path.basename(audio_path)
            files = {
                "file": (filename, file_bytes, "audio/ogg")
            }
            data = {
                "model": self.stt_model,
                "mode": "transcribe"
            }
            if language_code and language_code != "unknown":
                data["language_code"] = language_code

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.stt_url,
                    headers=headers,
                    data=data,
                    files=files
                )
                response.raise_for_status()
                result = response.json()

                transcript = result.get("transcript", "").strip()
                detected_lang = result.get("language_code", language_code or "hi-IN")
                return transcript, detected_lang, False

        except Exception as e:
            logger.error(f"Sarvam AI STT API call failed: {e}. Falling back to mock transcript.")
            return "Haan dawa le li", language_code or "hi-IN", True


sarvam_service = SarvamService()
