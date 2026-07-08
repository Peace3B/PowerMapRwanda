import asyncio
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, engagement, events, map, reports, schedules, system, technician
from app.core.config import settings
from app.core.database import async_session
from app.core.init_db import ensure_schema_and_seed
from app.services.gamification_service import update_district_leaderboard
from app.services.notification_service import process_pending_notifications, send_inactive_reminders
from app.services.risk_service import refresh_all_sector_risks
from app.services.scraper_service import scrape_reg_schedules
from app.services.trust_service import run_trust_validation

scheduler = AsyncIOScheduler()


async def scheduled_scraper():
    async with async_session() as db:
        await scrape_reg_schedules(db)
        await db.commit()


async def scheduled_risk_refresh():
    async with async_session() as db:
        await refresh_all_sector_risks(db)
        await db.commit()


async def scheduled_trust_validation():
    async with async_session() as db:
        await run_trust_validation(db)
        await db.commit()


async def scheduled_notifications():
    async with async_session() as db:
        await send_inactive_reminders(db)
        await process_pending_notifications(db)
        await db.commit()


async def scheduled_leaderboard():
    async with async_session() as db:
        await update_district_leaderboard(db)
        await db.commit()


async def startup_jobs():
    from app.services.ml_service import models_loaded
    from app.services.auth_service import _ensure_user_location_columns
    import logging
    ml_status = models_loaded()
    logging.getLogger("powermap").info("ML models: %s", ml_status)

    async with async_session() as db:
        await _ensure_user_location_columns(db)
        await db.commit()
        await scrape_reg_schedules(db)
        await refresh_all_sector_risks(db)
        await run_trust_validation(db)
        await update_district_leaderboard(db)
        await db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Bootstrap schema + demo data on an empty (cloud) database. Must finish
    # before serving so tables exist; it is fast and idempotent.
    if settings.seed_on_startup:
        async with async_session() as db:
            await ensure_schema_and_seed(db)
            await db.commit()

    scheduler.add_job(scheduled_scraper, "interval", hours=settings.scraper_interval_hours, id="scraper")
    scheduler.add_job(scheduled_risk_refresh, "interval", hours=settings.risk_refresh_hours, id="risk")
    scheduler.add_job(scheduled_trust_validation, "interval", minutes=5, id="trust")
    scheduler.add_job(scheduled_notifications, "interval", hours=24, id="notifications")
    scheduler.add_job(scheduled_leaderboard, "interval", hours=6, id="leaderboard")
    scheduler.start()

    # Heavy first-run jobs (scraper, risk refresh) run in the background so the
    # web server binds its port immediately for the platform health check.
    asyncio.create_task(_deferred_startup())
    yield
    scheduler.shutdown()


async def _deferred_startup():
    try:
        await startup_jobs()
    except Exception:
        logging.getLogger("powermap").exception("Deferred startup jobs failed")


app = FastAPI(
    title="PowerMap Rwanda API",
    description="RESTful API for citizen outage reporting, trust validation, risk mapping, and technician operations.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")
app.include_router(map.router, prefix="/api/v1")
app.include_router(technician.router, prefix="/api/v1")
app.include_router(engagement.router, prefix="/api/v1")
app.include_router(schedules.router, prefix="/api/v1")
app.include_router(system.router, prefix="/api/v1")
app.include_router(events.router, prefix="/api/v1")


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception):
    # Log full detail server-side; return a generic message to clients.
    logging.getLogger("powermap").exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "powermap-rwanda"}
