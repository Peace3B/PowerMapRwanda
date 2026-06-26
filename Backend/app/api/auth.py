from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.api import (
    LocationResolveResponse, OTPRequest, OTPVerify, PhoneCheckResponse, TokenResponse,
)
from app.services.auth_service import check_phone, request_otp, resolve_location, verify_otp

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/request-otp")
async def auth_request_otp(body: OTPRequest, db: AsyncSession = Depends(get_db)):
    return await request_otp(body.phone, db)


@router.get("/check-phone", response_model=PhoneCheckResponse)
async def auth_check_phone(phone: str = Query(..., example="+250788123456"), db: AsyncSession = Depends(get_db)):
    return PhoneCheckResponse(**await check_phone(db, phone))


@router.get("/resolve-location", response_model=LocationResolveResponse)
async def auth_resolve_location(
    latitude: float = Query(...),
    longitude: float = Query(...),
    db: AsyncSession = Depends(get_db),
):
    return LocationResolveResponse(**await resolve_location(db, latitude, longitude))


@router.post("/verify-otp", response_model=TokenResponse)
async def auth_verify_otp(body: OTPVerify, db: AsyncSession = Depends(get_db)):
    try:
        result = await verify_otp(
            db,
            body.phone,
            body.otp,
            display_name=body.display_name,
            role=body.role,
            latitude=body.latitude,
            longitude=body.longitude,
            district=body.district,
            registration_code=body.registration_code,
            national_id=body.national_id,
            profile_picture=body.profile_picture,
        )
        return TokenResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
