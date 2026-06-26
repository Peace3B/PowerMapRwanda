from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.schemas.api import OutageReportCreate, OutageReportResponse
from app.services.gamification_service import award_report_points
from app.services.geo_utils import find_nearest_sector
from app.services.event_service import broadcast_map_update
from app.services.trust_service import run_trust_validation

router = APIRouter(prefix="/reports", tags=["Outage Reports"])


@router.post("", response_model=OutageReportResponse)
async def submit_report(
    body: OutageReportCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    reported_at = body.reported_at or datetime.now(timezone.utc)
    sector_id = await find_nearest_sector(db, body.latitude, body.longitude)

    result = await db.execute(
        text("""
            INSERT INTO outage_reports (user_id, latitude, longitude, sector_id, description, reported_at, offline_queued, synced_at)
            VALUES (:uid, :lat, :lon, :sid, :desc, :at, :offline, :synced)
            RETURNING id, reported_at, status, cluster_id
        """),
        {
            "uid": str(user.id),
            "lat": body.latitude,
            "lon": body.longitude,
            "sid": sector_id,
            "desc": body.description,
            "at": reported_at,
            "offline": body.offline_queued,
            "synced": datetime.now(timezone.utc) if body.offline_queued else None,
        },
    )
    row = result.fetchone()
    points_info = await award_report_points(db, user, str(row.id))
    trust_stats = await run_trust_validation(db)
    await broadcast_map_update("map_refresh", {"trust": trust_stats, "report_id": str(row.id)})

    return OutageReportResponse(
        id=row.id,
        latitude=body.latitude,
        longitude=body.longitude,
        description=body.description,
        reported_at=row.reported_at,
        status=row.status,
        cluster_id=row.cluster_id,
        points_earned=points_info["points_earned"],
        total_points=points_info["total_points"],
        badges_awarded=points_info["badges_awarded"],
    )


@router.post("/batch", response_model=list[OutageReportResponse])
async def submit_offline_batch(
    reports: list[OutageReportCreate],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    results = []
    for report in reports:
        report.offline_queued = True
        results.append(await submit_report(report, user, db))
    return results


@router.get("", response_model=list[OutageReportResponse])
async def list_reports(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        text("""
            SELECT id, latitude, longitude, description, reported_at, status, cluster_id
            FROM outage_reports WHERE user_id = :uid ORDER BY reported_at DESC LIMIT 50
        """),
        {"uid": str(user.id)},
    )
    return [
        OutageReportResponse(
            id=r.id, latitude=r.latitude, longitude=r.longitude,
            description=r.description, reported_at=r.reported_at,
            status=r.status, cluster_id=r.cluster_id,
        )
        for r in result.fetchall()
    ]
