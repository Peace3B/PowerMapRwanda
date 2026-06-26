from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.api import ScheduleResponse

router = APIRouter(prefix="/schedules", tags=["REG Schedules"])


def _timeframe(start: datetime, end: datetime, now: datetime) -> str:
    if end < now:
        return "past"
    if start > now:
        return "future"
    return "present"


@router.get("", response_model=list[ScheduleResponse])
async def list_public_schedules(db: AsyncSession = Depends(get_db)):
    """Public list of REG maintenance schedules grouped into past/present/future."""
    result = await db.execute(
        text("""
            SELECT id, title, description, reason_category, scheduled_start, scheduled_end,
                   affected_districts, affected_sectors, is_stale
            FROM reg_schedules
            ORDER BY scheduled_start DESC
            LIMIT 100
        """)
    )
    now = datetime.now(timezone.utc)
    out = []
    for r in result.fetchall():
        start = r.scheduled_start
        end = r.scheduled_end
        # Compare in a tz-aware way; DB returns aware timestamps for TIMESTAMPTZ.
        start_cmp = start if start.tzinfo else start.replace(tzinfo=timezone.utc)
        end_cmp = end if end.tzinfo else end.replace(tzinfo=timezone.utc)
        out.append(
            ScheduleResponse(
                id=r.id,
                title=r.title,
                description=r.description,
                reason_category=r.reason_category,
                scheduled_start=start,
                scheduled_end=end,
                affected_districts=r.affected_districts,
                affected_sectors=r.affected_sectors,
                is_stale=r.is_stale,
                timeframe=_timeframe(start_cmp, end_cmp, now),
            )
        )
    return out
