import os
import hmac
import hashlib
import secrets
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple, Dict, Any
import httpx

from app.config import settings

logger = logging.getLogger(__name__)

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "medibuddy_secret_jwt_key_eldercare_2026")


def hash_password(password: str) -> str:
    """Hash password using PBKDF2 HMAC SHA-256 with a random salt."""
    salt = secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
    ).hex()
    return f"{salt}:{pw_hash}"


def verify_password(password: str, hashed: str) -> bool:
    """Verify password against salt:hash format."""
    try:
        salt, pw_hash = hashed.split(":", 1)
        test_hash = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
        ).hex()
        return hmac.compare_digest(pw_hash, test_hash)
    except Exception:
        return False


def generate_otp_code() -> str:
    """Generate a secure 6-digit OTP."""
    return f"{secrets.randbelow(900000) + 100000}"


async def send_whatsapp_otp(whatsapp_number: str, otp_code: str) -> Tuple[bool, Optional[str]]:
    """
    Sends WhatsApp OTP message via WAHA HTTP API gateway.
    Returns: (success: bool, error_message: Optional[str])
    """
    clean_number = "".join(c for c in whatsapp_number if c.isdigit())
    if len(clean_number) == 10:
        clean_number = f"91{clean_number}"

    chat_id = f"{clean_number}@c.us"
    message_text = (
        f"🔐 *MediBuddy Verification Code*\n\n"
        f"Your verification OTP is: *{otp_code}*\n\n"
        f"Valid for 10 minutes. Please do not share this code with anyone.\n"
        f"— MediBuddy Caregiver Portal"
    )

    waha_url = f"{settings.WAHA_URL}/api/sendText"
    # Try local or docker service endpoint
    urls_to_try = [
        waha_url,
        "http://waha:3000/api/sendText",
        "http://localhost:3000/api/sendText",
        "http://127.0.0.1:3000/api/sendText"
    ]

    headers = {"Content-Type": "application/json"}
    if settings.WAHA_API_KEY:
        headers["X-Api-Key"] = settings.WAHA_API_KEY

    payload = {
        "session": "default",
        "chatId": chat_id,
        "text": message_text
    }

    for url in urls_to_try:
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                if res.status_code in (200, 201):
                    logger.info(f"WhatsApp OTP sent successfully via {url} to {chat_id}")
                    return True, None
        except Exception as e:
            logger.debug(f"Could not reach WAHA at {url}: {e}")

    logger.warning(f"Could not dispatch WhatsApp message via WAHA. OTP generated: {otp_code}")
    return False, "WAHA service unreachable or session not started. In test mode, use the dev_otp provided."


def create_session_token(user_id: str, whatsapp_number: str) -> str:
    """Creates a signed session token."""
    expires = int((datetime.now(timezone.utc) + timedelta(days=7)).timestamp())
    payload = f"{user_id}:{whatsapp_number}:{expires}"
    signature = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{signature}"


def verify_session_token(token: str) -> Optional[Dict[str, Any]]:
    """Verifies a signed session token and checks expiry."""
    try:
        parts = token.split(":")
        if len(parts) != 4:
            return None
        user_id, phone, expires_str, signature = parts
        payload = f"{user_id}:{phone}:{expires_str}"
        expected_sig = hmac.new(SECRET_KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            return None
        expires = int(expires_str)
        if datetime.now(timezone.utc).timestamp() > expires:
            return None
        return {"user_id": user_id, "whatsapp_number": phone}
    except Exception:
        return None
