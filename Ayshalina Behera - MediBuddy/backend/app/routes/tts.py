from fastapi import APIRouter, HTTPException, status
from app.models.schemas import TTSGenerateReminderRequest, TTSGenerateReminderResponse
from app.services.sarvam import sarvam_service, generate_regional_prompt
from app.services.audio import file_to_base64

router = APIRouter(prefix="/api/tts", tags=["Text-to-Speech"])


@router.post("/generate-reminder", response_model=TTSGenerateReminderResponse)
async def generate_reminder(payload: TTSGenerateReminderRequest):
    """
    Generate regional voice reminder for an elderly patient:
    1. Generates warm, culturally respectful prompt in native language (Marathi, Hindi, Gujarati, etc.).
    2. Calls Sarvam AI TTS (Bulbul model) or mock fallback.
    3. Converts base64/wav into WhatsApp-compatible Opus OGG audio.
    4. Returns audio file URL, duration, and base64 payload.
    """
    try:
        # Determine prompt text
        prompt = payload.customPrompt or generate_regional_prompt(
            patient_name=payload.patientName,
            medicine=payload.medicine,
            instruction=payload.instruction,
            language=payload.language
        )

        audio_url, file_path, duration_sec, is_mock = await sarvam_service.generate_tts(
            text=prompt,
            language_code=payload.language,
            speaker=payload.speaker,
            pace=payload.pace or 1.0
        )

        audio_b64 = file_to_base64(file_path)

        return TTSGenerateReminderResponse(
            status="success",
            prompt=prompt,
            audio_url=audio_url,
            audio_base64=audio_b64,
            format="ogg/opus",
            duration_seconds=duration_sec,
            is_mock=is_mock,
            message="Mock audio generated (SARVAM_API_KEY missing or inactive)" if is_mock else "Generated successfully via Sarvam AI"
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate TTS reminder: {str(e)}"
        )
