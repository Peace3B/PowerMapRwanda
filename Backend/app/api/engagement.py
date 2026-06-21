from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import Badge, User, UserBadge
from app.schemas.api import LeaderboardEntry, UserProfileResponse
from app.services.gamification_service import get_leaderboard
from app.services.geo_utils import find_nearest_sector

router = APIRouter(prefix="/engagement", tags=["Community Engagement"])


@router.get("/profile", response_model=UserProfileResponse)
async def get_profile(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    badges = await db.execute(
        select(Badge.name)
        .join(UserBadge, UserBadge.badge_id == Badge.id)
        .where(UserBadge.user_id == user.id)
    )
    sector_name = None
    if user.home_latitude is not None and user.home_longitude is not None:
        sector_id = await find_nearest_sector(db, user.home_latitude, user.home_longitude)
        if sector_id:
            row = await db.execute(
                text("SELECT sector_name FROM sectors WHERE id = :id"),
                {"id": sector_id},
            )
            found = row.fetchone()
            if found:
                sector_name = found.sector_name

    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    return UserProfileResponse(
        id=user.id,
        display_name=user.display_name,
        role=role,
        district=user.district,
        sector_name=sector_name,
        home_latitude=user.home_latitude,
        home_longitude=user.home_longitude,
        points=user.points,
        streak_days=user.streak_days,
        badges=[b[0] for b in badges.fetchall()],
        language=user.language,
    )


@router.get("/leaderboard", response_model=list[LeaderboardEntry])
async def leaderboard(district: str | None = None, db: AsyncSession = Depends(get_db)):
    entries = await get_leaderboard(db, district)
    return [LeaderboardEntry(**e) for e in entries]


@router.get("/district-leaderboard")
async def district_leaderboard(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT district, total_points, report_count, updated_at
            FROM district_leaderboard
            ORDER BY total_points DESC
            LIMIT 30
        """)
    )
    return [dict(r._mapping) for r in result.fetchall()]


class PushTokenBody(BaseModel):
    token: str


class LanguageBody(BaseModel):
    language: str


@router.post("/language")
async def set_language(body: LanguageBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if body.language in ("en", "rw"):
        user.language = body.language
    return {"language": user.language}


@router.post("/push-token")
async def register_push_token(body: PushTokenBody, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    user.push_token = body.token
    return {"status": "registered"}