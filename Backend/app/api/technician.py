from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_technician
from app.core.database import get_db
from app.models.entities import OutageCluster, OutageTicket, TicketStatus, User
from app.schemas.api import AnalyticsSummary, TicketAcknowledge, TicketClose, TicketResponse
from app.services.ml_service import models_loaded, predict_cause, predict_restoration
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