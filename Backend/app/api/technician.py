from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_technician
from app.core.database import get_db
from app.models.entities import OutageCluster, OutageTicket, RegSchedule, TicketStatus, User
from app.schemas.api import (
    AnalyticsSummary, ComplaintResponse, ComplaintStatusUpdate, ScheduleCreate,
    TicketAcknowledge, TicketClose, TicketResponse,
)
from app.services.ml_service import models_loaded, predict_cause, predict_restoration
from app.services.notification_service import queue_notification
from app.services.risk_service import compute_sector_features

router = APIRouter(prefix="/technician", tags=["Technician Dashboard"])


@router.get("/schedules")
async def list_schedules(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT id, title, reason_category, scheduled_start, scheduled_end,
                   affected_districts, is_stale
            FROM reg_schedules ORDER BY scheduled_start DESC LIMIT 20
        """)
    )
    return [dict(r._mapping) for r in result.fetchall()]


@router.post("/schedules")
async def create_schedule(
    body: ScheduleCreate,
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    schedule = RegSchedule(
        title=body.title,
        description=body.description,
        reason_category=body.reason_category or "Maintenance",
        scheduled_start=body.scheduled_start,
        scheduled_end=body.scheduled_end,
        affected_districts=body.affected_districts or [],
        affected_sectors=body.affected_sectors or [],
        source_url="technician",
        is_stale=False,
    )
    db.add(schedule)
    await db.flush()

    # Notify citizens in affected districts so they can prepare for the maintenance.
    notified = 0
    if body.affected_districts:
        when = body.scheduled_start.strftime("%Y-%m-%d %H:%M")
        msg = (
            f"REG maintenance ({body.reason_category or 'Maintenance'}) on {when}: "
            f"{body.title}. Affected: {', '.join(body.affected_districts)}. Please prepare."
        )
        users = await db.execute(
            text("SELECT id FROM users WHERE role = 'citizen' AND district = ANY(:districts ::text[])"),
            {"districts": body.affected_districts},
        )
        for row in users.fetchall():
            await queue_notification(db, row.id, msg)
            notified += 1

    return {"id": schedule.id, "notified": notified}


_ALLOWED_REPORT_STATUS = {"pending", "verified", "unverified", "noise", "closed"}


@router.patch("/complaints/{report_id}/status", response_model=ComplaintResponse)
async def update_complaint_status(
    report_id: str,
    body: ComplaintStatusUpdate,
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    new_status = body.status.strip().lower()
    if new_status not in _ALLOWED_REPORT_STATUS:
        raise HTTPException(400, f"Invalid status. Allowed: {', '.join(sorted(_ALLOWED_REPORT_STATUS))}")

    result = await db.execute(
        text("""
            UPDATE outage_reports
            SET status = CAST(:status AS report_status)
            WHERE id = CAST(:id AS uuid)
            RETURNING id
        """),
        {"status": new_status, "id": report_id},
    )
    if result.fetchone() is None:
        raise HTTPException(404, "Report not found")

    row = await db.execute(
        text("""
            SELECT r.id, r.latitude, r.longitude, r.description, r.status::text AS status,
                   r.reported_at, s.sector_name, s.district
            FROM outage_reports r
            LEFT JOIN sectors s ON s.id = r.sector_id
            WHERE r.id = CAST(:id AS uuid)
        """),
        {"id": report_id},
    )
    r = row.fetchone()
    return ComplaintResponse(
        id=r.id, latitude=r.latitude, longitude=r.longitude,
        sector_name=r.sector_name, district=r.district,
        description=r.description, status=r.status, reported_at=r.reported_at,
    )


@router.get("/complaints", response_model=list[ComplaintResponse])
async def list_complaints(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT r.id, r.latitude, r.longitude, r.description, r.status::text AS status,
                   r.reported_at, s.sector_name, s.district
            FROM outage_reports r
            LEFT JOIN sectors s ON s.id = r.sector_id
            ORDER BY r.reported_at DESC
            LIMIT 100
        """)
    )
    return [
        ComplaintResponse(
            id=row.id,
            latitude=row.latitude,
            longitude=row.longitude,
            sector_name=row.sector_name,
            district=row.district,
            description=row.description,
            status=row.status,
            reported_at=row.reported_at,
        )
        for row in result.fetchall()
    ]


@router.get("/overview")
async def dashboard_overview(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    """High-level KPIs for the technician 'what happened' dashboard."""
    reports_total = (await db.execute(text("SELECT COUNT(*) FROM outage_reports"))).scalar() or 0
    reports_today = (await db.execute(
        text("SELECT COUNT(*) FROM outage_reports WHERE reported_at >= date_trunc('day', NOW())")
    )).scalar() or 0
    reports_24h = (await db.execute(
        text("SELECT COUNT(*) FROM outage_reports WHERE reported_at >= NOW() - INTERVAL '24 hours'")
    )).scalar() or 0
    pending = (await db.execute(
        text("SELECT COUNT(*) FROM outage_reports WHERE status = 'pending'")
    )).scalar() or 0
    resolved = (await db.execute(
        text("SELECT COUNT(*) FROM outage_reports WHERE status IN ('verified','closed')")
    )).scalar() or 0
    clusters_active = (await db.execute(
        text("SELECT COUNT(*) FROM outage_clusters WHERE restored_at IS NULL")
    )).scalar() or 0
    tickets_open = (await db.execute(
        text("SELECT COUNT(*) FROM outage_tickets WHERE status != 'closed'")
    )).scalar() or 0
    schedules_upcoming = (await db.execute(
        text("SELECT COUNT(*) FROM reg_schedules WHERE scheduled_start > NOW() AND is_stale = false")
    )).scalar() or 0
    high_risk = (await db.execute(
        text("""
            SELECT COUNT(*) FROM (
                SELECT DISTINCT ON (sector_id) risk_level
                FROM sector_risk_scores ORDER BY sector_id, computed_at DESC
            ) latest WHERE risk_level = 'high'
        """)
    )).scalar() or 0
    avg_restoration = (await db.execute(
        text("SELECT COALESCE(AVG(duration_hours), 3.4) FROM historical_outages")
    )).scalar() or 3.4

    status_rows = await db.execute(
        text("SELECT status::text AS status, COUNT(*) AS count FROM outage_reports GROUP BY status")
    )
    status_breakdown = [{"status": r.status, "count": r.count} for r in status_rows.fetchall()]

    return {
        "reports_total": reports_total,
        "reports_today": reports_today,
        "reports_24h": reports_24h,
        "reports_pending": pending,
        "reports_resolved": resolved,
        "clusters_active": clusters_active,
        "tickets_open": tickets_open,
        "schedules_upcoming": schedules_upcoming,
        "high_risk_sectors": high_risk,
        "avg_restoration_h": round(float(avg_restoration), 1),
        "status_breakdown": status_breakdown,
    }


@router.get("/clusters")
async def list_clusters_detail(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT c.id, c.latitude, c.longitude, c.cluster_size, c.status::text,
                   c.schedule_match, c.predicted_restoration_hours, c.opened_at,
                   s.sector_name, s.district
            FROM outage_clusters c
            LEFT JOIN sectors s ON s.id = c.sector_id
            WHERE c.restored_at IS NULL
            ORDER BY c.opened_at DESC
        """)
    )
    return [dict(r._mapping) for r in result.fetchall()]


@router.get("/tickets", response_model=list[TicketResponse])
async def list_tickets(
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(OutageTicket).where(OutageTicket.status != TicketStatus.closed).order_by(OutageTicket.created_at.desc())
    )
    tickets = result.scalars().all()
    return [
        TicketResponse(
            id=t.id, cluster_id=t.cluster_id, status=t.status.value,
            notes=t.notes, created_at=t.created_at,
            acknowledged_at=t.acknowledged_at, closed_at=t.closed_at,
        )
        for t in tickets
    ]


@router.post("/tickets/{ticket_id}/acknowledge", response_model=TicketResponse)
async def acknowledge_ticket(
    ticket_id: int,
    body: TicketAcknowledge,
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(OutageTicket).where(OutageTicket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(404, "Ticket not found")

    ticket.status = TicketStatus.acknowledged
    ticket.assigned_to = user.id
    ticket.acknowledged_at = datetime.now(timezone.utc)
    ticket.notes = body.notes
    return TicketResponse(
        id=ticket.id, cluster_id=ticket.cluster_id, status=ticket.status.value,
        notes=ticket.notes, created_at=ticket.created_at,
        acknowledged_at=ticket.acknowledged_at, closed_at=ticket.closed_at,
    )


@router.post("/tickets/{ticket_id}/close", response_model=TicketResponse)
async def close_ticket(
    ticket_id: int,
    body: TicketClose,
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(OutageTicket).where(OutageTicket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(404, "Ticket not found")

    ticket.status = TicketStatus.closed
    ticket.closed_at = datetime.now(timezone.utc)
    ticket.notes = body.notes

    cluster_result = await db.execute(select(OutageCluster).where(OutageCluster.id == ticket.cluster_id))
    cluster = cluster_result.scalar_one_or_none()
    if cluster:
        cluster.restored_at = datetime.now(timezone.utc)
        if body.actual_restoration_hours:
            cluster.actual_restoration_hours = body.actual_restoration_hours

    return TicketResponse(
        id=ticket.id, cluster_id=ticket.cluster_id, status=ticket.status.value,
        notes=ticket.notes, created_at=ticket.created_at,
        acknowledged_at=ticket.acknowledged_at, closed_at=ticket.closed_at,
    )


@router.post("/clusters/{cluster_id}/predict-eta")
async def predict_cluster_eta(
    cluster_id: int,
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(OutageCluster).where(OutageCluster.id == cluster_id))
    cluster = result.scalar_one_or_none()
    if not cluster:
        raise HTTPException(404, "Cluster not found")

    features = await compute_sector_features(db, cluster.sector_id or 1)
    sector = await db.execute(text("SELECT district FROM sectors WHERE id = :sid"), {"sid": cluster.sector_id})
    district = sector.fetchone()
    district_name = district.district if district else "Gasabo"
    eta = predict_restoration(features, district_name)
    cluster.predicted_restoration_hours = eta
    cause = predict_cause(features, district_name, eta)
    return {
        "cluster_id": cluster_id,
        "predicted_restoration_hours": eta,
        "predicted_cause": cause,
        "models": models_loaded(),
    }


@router.get("/ml-status")
async def ml_status(user: User = Depends(require_technician)):
    return models_loaded()


@router.get("/analytics", response_model=AnalyticsSummary)
async def get_analytics(
    user: User = Depends(require_technician),
    db: AsyncSession = Depends(get_db),
):
    total = (await db.execute(text("SELECT COUNT(*) FROM outage_reports"))).scalar()
    verified = (await db.execute(text("SELECT COUNT(*) FROM outage_clusters WHERE status = 'verified'"))).scalar()
    avg_dur = (await db.execute(text("SELECT COALESCE(AVG(duration_hours), 3.4) FROM historical_outages"))).scalar()

    top_districts = await db.execute(
        text("""
            SELECT district, COUNT(*) AS count FROM historical_outages
            GROUP BY district ORDER BY count DESC LIMIT 10
        """)
    )
    reasons = await db.execute(
        text("""
            SELECT reason_category, COUNT(*) AS count FROM historical_outages
            GROUP BY reason_category ORDER BY count DESC
        """)
    )

    return AnalyticsSummary(
        total_reports=total or 0,
        verified_clusters=verified or 0,
        avg_duration_hours=float(avg_dur or 3.4),
        top_districts=[{"district": r.district, "count": r.count} for r in top_districts.fetchall()],
        reason_distribution=[{"reason": r.reason_category, "count": r.count} for r in reasons.fetchall()],
    )
