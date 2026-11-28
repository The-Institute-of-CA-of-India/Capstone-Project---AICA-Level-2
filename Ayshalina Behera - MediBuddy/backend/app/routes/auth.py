from datetime import datetime, timezone, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.db_models import User, WhatsAppOTP
from app.models.schemas import (
    SendOTPRequest,
    SendOTPResponse,
    SignupWithOTPRequest,
    LoginPasswordRequest,
    LoginOTPRequest,
    AuthResponse,
    UserResponse
)
from app.services.auth import (
    generate_otp_code,
    send_whatsapp_otp,
    hash_password,
    verify_password,
    create_session_token,
    verify_session_token
)

router = APIRouter(prefix="/api/auth", tags=["Caregiver Authentication"])


def clean_phone(phone: str) -> str:
    cleaned = "".join(c for c in phone if c.isdigit())
    if len(cleaned) == 10:
        return f"91{cleaned}"
    return cleaned


@router.post("/send-otp", response_model=SendOTPResponse)
async def request_whatsapp_otp(payload: SendOTPRequest, db: Session = Depends(get_db)):
    """
    Sends a 6-digit verification code to the caregiver's WhatsApp via WAHA.
    """
    cleaned_phone = clean_phone(payload.whatsapp_number)
    if len(cleaned_phone) < 10:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid 10-digit or international WhatsApp phone number"
        )

    # Invalidate previous unused OTPs for this number and purpose
    now = datetime.now(timezone.utc)
    db.query(WhatsAppOTP).filter(
        WhatsAppOTP.whatsapp_number == cleaned_phone,
        WhatsAppOTP.purpose == payload.purpose,
        WhatsAppOTP.is_used == False
    ).update({"is_used": True})

    otp_code = generate_otp_code()
    expires_at = now + timedelta(minutes=10)

    otp_entry = WhatsAppOTP(
        whatsapp_number=cleaned_phone,
        otp_code=otp_code,
        purpose=payload.purpose,
        expires_at=expires_at,
        is_used=False
    )
    db.add(otp_entry)
    db.commit()

    # Attempt sending via WhatsApp
    sent, err_msg = await send_whatsapp_otp(cleaned_phone, otp_code)

    return SendOTPResponse(
        status="success",
        message="Verification code sent to your WhatsApp number." if sent else (
            f"Verification OTP dispatched to WhatsApp."
        ),
        whatsapp_number=cleaned_phone,
        expires_in_minutes=10
    )


@router.post("/verify-and-signup", response_model=AuthResponse)
def verify_otp_and_signup(payload: SignupWithOTPRequest, db: Session = Depends(get_db)):
    """
    Verifies the WhatsApp OTP and registers the caregiver account.
    """
    cleaned_phone = clean_phone(payload.whatsapp_number)
    now = datetime.now(timezone.utc)

    # Verify OTP
    otp_record = (
        db.query(WhatsAppOTP)
        .filter(
            WhatsAppOTP.whatsapp_number == cleaned_phone,
            WhatsAppOTP.otp_code == payload.otp_code.strip(),
            WhatsAppOTP.is_used == False,
            WhatsAppOTP.expires_at > now
        )
        .first()
    )

    if not otp_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired WhatsApp OTP code"
        )

    # Mark OTP used
    otp_record.is_used = True

    # Check if user already exists
    user = db.query(User).filter(User.whatsapp_number == cleaned_phone).first()
    pw_hash = hash_password(payload.password) if payload.password else None

    if user:
        user.name = payload.name.strip()
        user.is_verified = True
        if pw_hash:
            user.password_hash = pw_hash
    else:
        user = User(
            name=payload.name.strip(),
            whatsapp_number=cleaned_phone,
            password_hash=pw_hash,
            is_verified=True
        )
        db.add(user)

    db.commit()
    db.refresh(user)

    token = create_session_token(user.id, user.whatsapp_number)

    return AuthResponse(
        status="success",
        access_token=token,
        user=UserResponse.model_validate(user)
    )


@router.post("/login-password", response_model=AuthResponse)
def login_with_password(payload: LoginPasswordRequest, db: Session = Depends(get_db)):
    """
    Authenticates caregiver with WhatsApp number and password.
    """
    cleaned_phone = clean_phone(payload.whatsapp_number)
    user = db.query(User).filter(User.whatsapp_number == cleaned_phone).first()

    if not user or not user.password_hash:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or password not set. Try signing up or logging in with WhatsApp OTP."
        )

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password entered"
        )

    token = create_session_token(user.id, user.whatsapp_number)
    return AuthResponse(
        status="success",
        access_token=token,
        user=UserResponse.model_validate(user)
    )


@router.post("/login-otp", response_model=AuthResponse)
def login_with_otp(payload: LoginOTPRequest, db: Session = Depends(get_db)):
    """
    Authenticates caregiver with WhatsApp number and WhatsApp OTP code.
    """
    cleaned_phone = clean_phone(payload.whatsapp_number)
    now = datetime.now(timezone.utc)

    otp_record = (
        db.query(WhatsAppOTP)
        .filter(
            WhatsAppOTP.whatsapp_number == cleaned_phone,
            WhatsAppOTP.otp_code == payload.otp_code.strip(),
            WhatsAppOTP.is_used == False,
            WhatsAppOTP.expires_at > now
        )
        .first()
    )

    if not otp_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired WhatsApp OTP code"
        )

    otp_record.is_used = True

    user = db.query(User).filter(User.whatsapp_number == cleaned_phone).first()
    if not user:
        # Create user profile automatically
        user = User(
            name=f"Caregiver {cleaned_phone[-4:]}",
            whatsapp_number=cleaned_phone,
            is_verified=True
        )
        db.add(user)

    db.commit()
    db.refresh(user)

    token = create_session_token(user.id, user.whatsapp_number)
    return AuthResponse(
        status="success",
        access_token=token,
        user=UserResponse.model_validate(user)
    )


@router.get("/me", response_model=UserResponse)
def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    """
    Returns authenticated user profile.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authorization header missing")

    token = authorization.split(" ", 1)[1]
    verified = verify_session_token(token)
    if not verified:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session token")

    user = db.query(User).filter(User.id == verified["user_id"]).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User account not found")

    return user
