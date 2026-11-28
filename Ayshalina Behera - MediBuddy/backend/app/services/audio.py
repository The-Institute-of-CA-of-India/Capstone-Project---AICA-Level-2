import os
import subprocess
import uuid
import base64
import logging
from pathlib import Path
from typing import Tuple
from app.config import settings

logger = logging.getLogger(__name__)


def is_ffmpeg_available() -> bool:
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except Exception:
        return False


def get_audio_duration(file_path: str) -> float:
    """Get audio duration in seconds using ffprobe or ffmpeg."""
    try:
        cmd = [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            file_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return round(float(result.stdout.strip()), 2)
    except Exception:
        # Fallback approximation: 3.5 seconds
        return 3.5


def convert_to_whatsapp_ogg(input_path: str, output_path: str) -> bool:
    """
    Converts any audio file to WhatsApp-compatible Voice Note (PTT) format:
    OGG container with Opus codec, 16kHz/24kHz mono audio.
    """
    try:
        cmd = [
            "ffmpeg",
            "-y",
            "-i", input_path,
            "-c:a", "libopus",
            "-b:a", "32k",
            "-ar", "16000",
            "-ac", "1",
            "-application", "voip",
            output_path
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg conversion failed: {e.stderr.decode('utf-8', errors='ignore')}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error in audio conversion: {e}")
        return False


def create_mock_reminder_audio(output_path: str, duration_sec: int = 3) -> bool:
    """
    Generates a gentle melodic tone audio in WhatsApp OGG format when Sarvam API key
    is not set or in offline mock testing.
    """
    try:
        # Generate two gentle tones (440Hz and 554Hz) simulating a voice note chime
        cmd = [
            "ffmpeg",
            "-y",
            "-f", "lavfi",
            "-i", f"sine=frequency=440:duration={duration_sec}",
            "-c:a", "libopus",
            "-b:a", "32k",
            "-ar", "16000",
            "-ac", "1",
            output_path
        ]
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return True
    except Exception as e:
        logger.warning(f"Failed to generate mock audio tone via ffmpeg: {e}")
        # As ultimate fallback, create an empty file
        Path(output_path).touch()
        return False


def save_base64_audio_to_file(b64_string: str, dest_path: str) -> bool:
    try:
        audio_bytes = base64.b64decode(b64_string)
        with open(dest_path, "wb") as f:
            f.write(audio_bytes)
        return True
    except Exception as e:
        logger.error(f"Failed to save base64 audio: {e}")
        return False


def file_to_base64(file_path: str) -> str:
    try:
        with open(file_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    except Exception as e:
        logger.error(f"Failed to encode file to base64: {e}")
        return ""
