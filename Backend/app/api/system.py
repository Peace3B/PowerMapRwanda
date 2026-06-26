from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_technician
from app.core.database import get_db
from app.models.entities import User
from app.services.notification_service import process_pending_notifications, send_inactive_reminders
from app.services.risk_service import refresh_all_sector_risks
from app.services.scraper_service import scrape_reg_schedules
from app.services.trust_service import run_trust_validation

router = APIRouter(prefix="/system", tags=["System Jobs"])


@router.post("/run-scraper")
async def run_scraper(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    result = await scrape_reg_schedules(db)
    return result


@router.post("/refresh-risk")
async def refresh_risk(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    count = await refresh_all_sector_risks(db)
    return {"sectors_updated": count}


@router.post("/run-trust-validation")
async def run_trust(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    result = await run_trust_validation(db)
    return result


@router.post("/process-notifications")
async def run_notifications(user: User = Depends(require_technician), db: AsyncSession = Depends(get_db)):
    reminders = await send_inactive_reminders(db)
    sent = await process_pending_notifications(db)
    return {"reminders_queued": reminders, **sent}
