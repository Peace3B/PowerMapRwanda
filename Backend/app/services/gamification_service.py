from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Badge, EngagementLog, OutageReport, User, UserBadge
from app.services.notification_service import queue_notification

POINTS_PER_REPORT = 10
STREAK_BONUS = 5


async def award_report_points(db: AsyncSession, user: User, report_id: str) -> dict:
    user.points += POINTS_PER_REPORT
    now = datetime.now(timezone.utc)

    if user.last_active_at and (now.date() - user.last_active_at.date()).days == 1:
        user.streak_days += 1
        user.points += STREAK_BONUS
    elif not user.last_active_at or (now.date() - user.last_active_at.date()).days > 1:
        user.streak_days = 1

    user.last_active_at = now
    db.add(EngagementLog(user_id=user.id, event_type="report_submitted", metadata_={"report_id": report_id}))

    badges_awarded = await _check_badges(db, user)
    total_earned = POINTS_PER_REPORT + (STREAK_BONUS if user.streak_days > 1 else 0)
    return {
        "points_earned": total_earned,
        "total_points": user.points,
        "streak_days": user.streak_days,
        "badges_awarded": badges_awarded,
    }


async def _check_badges(db: AsyncSession, user: User) -> list[str]:
    awarded = []
    badges = (await db.execute(select(Badge))).scalars().all()
    existing = {
        row.badge_id
        for row in (await db.execute(select(UserBadge).where(UserBadge.user_id == user.id))).scalars().all()
    }
    report_count = (
        await db.execute(select(func.count()).select_from(OutageReport).where(OutageReport.user_id == user.id))
    ).scalar()

    for badge in badges:
        if badge.id in existing:
            continue
        grant = False
        if badge.code == "first_report" and report_count >= 1:
            grant = True
        elif badge.code == "streak_7" and user.streak_days >= 7:
            grant = True
        elif badge.code == "streak_30" and user.streak_days >= 30:
            grant = True
        elif badge.code == "top_district" and user.points >= 200:
            grant = True

        if grant:
            db.add(UserBadge(user_id=user.id, badge_id=badge.id))
            awarded.append(badge.name)
            await queue_notification(db, user.id, f"Badge earned: {badge.name}!")

    return awarded


async def get_leaderboard(db: AsyncSession, district: str | None = None, limit: int = 20) -> list[dict]:
    query = """
        SELECT u.display_name,
               COALESCE(s.district, 'Unknown') AS district,
               u.points,
               (SELECT COUNT(*) FROM outage_reports r WHERE r.user_id = u.id) AS report_count
        FROM users u
        LEFT JOIN LATERAL (
            SELECT sec.district FROM outage_reports r2
            JOIN sectors sec ON sec.id = r2.sector_id
            WHERE r2.user_id = u.id LIMIT 1
        ) s ON true
        WHERE u.role = 'citizen'
    """
    params: dict = {"limit": limit}
    if district:
        query += " AND s.district = :district"
        params["district"] = district
    query += " ORDER BY u.points DESC LIMIT :limit"

    result = await db.execute(text(query), params)
    return [
        {"rank": i + 1, "display_name": r.display_name, "district": r.district, "points": r.points, "report_count": r.report_count}
        for i, r in enumerate(result.fetchall())
    ]


async def update_district_leaderboard(db: AsyncSession) -> None:
    await db.execute(text("""
        INSERT INTO district_leaderboard (district, total_points, report_count, updated_at)
        SELECT COALESCE(s.district, 'Unknown'), SUM(u.points), COUNT(r.id), NOW()
        FROM users u
        LEFT JOIN outage_reports r ON r.user_id = u.id
        LEFT JOIN sectors s ON s.id = r.sector_id
        WHERE u.role = 'citizen'
        GROUP BY s.district
        ON CONFLICT (district) DO UPDATE SET
            total_points = EXCLUDED.total_points,
            report_count = EXCLUDED.report_count,
            updated_at = NOW()
    """))
