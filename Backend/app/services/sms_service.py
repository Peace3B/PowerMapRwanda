"""SMS delivery — Twilio when configured, mock logger in development (FR-11)."""

import logging

import httpx

from app.core.config import settings
from app.core.security import decrypt_pii

logger = logging.getLogger("powermap.sms")


async def send_sms(phone_encrypted: bytes, message: str) -> bool:
    phone = decrypt_pii(phone_encrypted)
    if settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
                    auth=(settings.twilio_account_sid, settings.twilio_auth_token),
                    data={"From": settings.twilio_phone_number, "To": phone, "Body": message},
                )
                resp.raise_for_status()
                return True
        except Exception as exc:
            logger.error("Twilio SMS failed for %s: %s", phone[-4:], exc)
            return False

    logger.info("SMS (mock) to %s: %s", phone, message)
    return True


async def send_otp_sms(phone: str, otp: str) -> bool:
    if settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_phone_number:
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
                    auth=(settings.twilio_account_sid, settings.twilio_auth_token),
                    data={
                        "From": settings.twilio_phone_number,
                        "To": phone,
                        "Body": f"PowerMap Rwanda OTP: {otp}. Valid for {settings.otp_expire_seconds // 60} minutes.",
                    },
                )
                resp.raise_for_status()
                return True
        except Exception as exc:
            logger.error("Twilio OTP SMS failed: %s", exc)
            return False
    return False
