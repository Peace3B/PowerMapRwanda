import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    create_access_token, encrypt_pii, generate_otp, hash_phone,
)
from app.models.entities import User, UserRole
from app.services.geo_utils import find_nearest_sector


async def _ensure_otp_table(db: AsyncSession) -> None:
    await db.execute(text("""
        CREATE TABLE IF NOT EXISTS otp_codes (
            phone_hash VARCHAR(64) PRIMARY KEY,
            otp VARCHAR(6) NOT NULL,
            expires_at TIMESTAMPTZ NOT NULL
        )
    """))


async def _ensure_user_location_columns(db: AsyncSession) -> None:
    for stmt in (
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS district VARCHAR(100)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS home_latitude DOUBLE PRECISION",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS home_longitude DOUBLE PRECISION",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS national_id VARCHAR(32)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS profile_picture TEXT",
    ):
        await db.execute(text(stmt))


def normalize_phone(phone: str) -> str:
    phone = phone.strip().replace(" ", "").replace("-", "")
    if phone.startswith("0") and len(phone) == 10:
        phone = "+250" + phone[1:]
    elif phone.startswith("7") and len(phone) == 9:
        phone = "+250" + phone
    elif phone.startswith("250") and not phone.startswith("+"):
        phone = "+" + phone
    return phone


async def _store_otp_db(db: AsyncSession, phone: str, otp: str) -> None:
    await _ensure_otp_table(db)
    expires = datetime.now(timezone.utc) + timedelta(seconds=settings.otp_expire_seconds)
    await db.execute(
        text("""
            INSERT INTO otp_codes (phone_hash, otp, expires_at)
            VALUES (:hash, :otp, :expires)
            ON CONFLICT (phone_hash) DO UPDATE SET otp = :otp, expires_at = :expires
        """),
        {"hash": hash_phone(phone), "otp": otp, "expires": expires},
    )


async def _get_otp_db(db: AsyncSession, phone: str) -> str | None:
    await _ensure_otp_table(db)
    result = await db.execute(
        text("SELECT otp, expires_at FROM otp_codes WHERE phone_hash = :hash"),
        {"hash": hash_phone(phone)},
    )
    row = result.fetchone()
    if not row:
        return None
    if row.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        await db.execute(text("DELETE FROM otp_codes WHERE phone_hash = :hash"), {"hash": hash_phone(phone)})
        return None
    return row.otp


async def _delete_otp_db(db: AsyncSession, phone: str) -> None:
    await db.execute(
        text("DELETE FROM otp_codes WHERE phone_hash = :hash"),
        {"hash": hash_phone(phone)},
    )


async def resolve_location(db: AsyncSession, latitude: float, longitude: float) -> dict:
    sector_id = await find_nearest_sector(db, latitude, longitude)
    district = None
    sector_name = None
    if sector_id:
        result = await db.execute(
            text("SELECT sector_name, district FROM sectors WHERE id = :id"),
            {"id": sector_id},
        )
        row = result.fetchone()
        if row:
            district = row.district
            sector_name = row.sector_name
    return {
        "district": district,
        "sector_name": sector_name,
        "sector_id": sector_id,
        "latitude": latitude,
        "longitude": longitude,
    }


async def check_phone(db: AsyncSession, phone: str) -> dict:
    await _ensure_user_location_columns(db)
    phone = normalize_phone(phone)
    result = await db.execute(select(User).where(User.phone_hash == hash_phone(phone)))
    user = result.scalar_one_or_none()
    if not user:
        return {"exists": False, "role": None}
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    return {"exists": True, "role": role}


async def request_otp(phone: str, db: AsyncSession) -> dict:
    from app.services.sms_service import send_otp_sms

    phone = normalize_phone(phone)
    otp = generate_otp()
    await _store_otp_db(db, phone, otp)
    response = {"message": "OTP sent", "expires_in": settings.otp_expire_seconds}
    if settings.otp_mock_mode:
        response["mock_otp"] = otp
    else:
        sms_sent = await send_otp_sms(phone, otp)
        if not sms_sent:
            response["mock_otp"] = otp
            response["sms_fallback"] = True
    return response


async def verify_otp(
    db: AsyncSession,
    phone: str,
    otp: str | None = None,
    display_name: str | None = None,
    role: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    district: str | None = None,
    registration_code: str | None = None,
    national_id: str | None = None,
    profile_picture: str | None = None,
) -> dict:
    # OTP has been removed: this is now a register-or-login call keyed on phone.
    phone = normalize_phone(phone)

    await _ensure_user_location_columns(db)
    phone_h = hash_phone(phone)
    result = await db.execute(select(User).where(User.phone_hash == phone_h))
    user = result.scalar_one_or_none()
    is_new_user = user is None

    if is_new_user:
        if not display_name or not display_name.strip():
            raise ValueError("Display name is required for new accounts")
        if role not in ("citizen", "technician", "admin"):
            raise ValueError("Account type must be citizen, technician or admin")

        if role == "technician" and settings.technician_registration_code:
            if registration_code != settings.technician_registration_code:
                raise ValueError("Invalid technician registration code")

        if role == "admin":
            if registration_code != settings.admin_registration_code:
                raise ValueError("Invalid admin registration code")

        resolved_district = district
        if role == "citizen":
            if latitude is None or longitude is None:
                raise ValueError("Location is required for citizen accounts — enable GPS")
            loc = await resolve_location(db, latitude, longitude)
            resolved_district = loc["district"] or district

        user_id = uuid.uuid4()
        await db.execute(
            text("""
                INSERT INTO users (
                    id, phone_encrypted, phone_hash, display_name, role,
                    district, home_latitude, home_longitude, national_id, profile_picture
                )
                VALUES (
                    :id, :enc, :hash, :name, CAST(:role AS user_role),
                    :district, :lat, :lon, :national_id, :profile_picture
                )
            """),
            {
                "id": str(user_id),
                "enc": encrypt_pii(phone),
                "hash": phone_h,
                "name": display_name.strip(),
                "role": role,
                "district": resolved_district,
                "lat": latitude if role == "citizen" else None,
                "lon": longitude if role == "citizen" else None,
                "national_id": national_id.strip() if national_id else None,
                "profile_picture": profile_picture or None,
            },
        )
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one()
    elif role and role != (user.role.value if hasattr(user.role, "value") else str(user.role)):
        raise ValueError("This phone number is registered with a different account type")

    user_role = user.role.value if hasattr(user.role, "value") else str(user.role)
    token = create_access_token(str(user.id), user_role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": str(user.id),
        "role": user_role,
        "display_name": user.display_name,
        "is_new_user": is_new_user,
    }
