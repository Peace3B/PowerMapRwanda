"""Cloud-friendly database bootstrap.

On first boot against an empty database (e.g. a fresh Render PostgreSQL instance)
this creates the schema from database/init_local.sql and seeds demo data so the
deployed app is immediately usable. It is idempotent: if the schema/data already
exist, it does nothing.
"""

import csv
import hashlib
import logging
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

import app.models.entities  # noqa: F401  (register all ORM tables on Base.metadata)
from app.core.database import Base, engine
from app.core.security import encrypt_pii, hash_phone

logger = logging.getLogger("powermap.init_db")

# Tables that exist in the SQL schema but are not ORM-mapped models. Created
# explicitly so seeding (synthetic weather, leaderboard) works on a fresh DB.
_EXTRA_TABLES = (
    """
    CREATE TABLE IF NOT EXISTS synthetic_weather (
        id BIGSERIAL PRIMARY KEY,
        sector_id INTEGER REFERENCES sectors(id),
        timestamp TIMESTAMPTZ NOT NULL,
        rainfall_intensity_mm_h FLOAT,
        lightning_probability FLOAT,
        wind_speed_kmh FLOAT,
        temperature_c FLOAT,
        UNIQUE (sector_id, timestamp)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS district_leaderboard (
        district VARCHAR(100) PRIMARY KEY,
        total_points INTEGER DEFAULT 0,
        report_count INTEGER DEFAULT 0,
        updated_at TIMESTAMPTZ DEFAULT NOW()
    )
    """,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SCHEMA_FILE = _REPO_ROOT / "database" / "init_local.sql"


def _resolve_weather_csv() -> Path | None:
    for name in ("ML", "ml"):
        candidate = _REPO_ROOT / name / "artifacts" / "synthetic_weather.csv"
        if candidate.exists():
            return candidate
    return None

RWANDA_DISTRICTS = [
    ("Gasabo", -1.95, 30.10, 1580, "urban"),
    ("Kicukiro", -1.99, 30.10, 1550, "urban"),
    ("Nyarugenge", -1.98, 30.05, 1480, "urban"),
    ("Gicumbi", -1.58, 30.07, 1850, "rural"),
    ("Musanze", -1.50, 29.63, 1850, "peri-urban"),
    ("Nyamasheke", -2.38, 29.12, 1900, "rural"),
    ("Rubavu", -1.69, 29.26, 1480, "peri-urban"),
    ("Kirehe", -2.52, 30.65, 1520, "rural"),
    ("Karongi", -2.06, 29.35, 1750, "rural"),
    ("Gisagara", -2.58, 29.79, 1600, "rural"),
    ("Huye", -2.60, 29.74, 1750, "peri-urban"),
    ("Muhanga", -2.08, 29.75, 1820, "peri-urban"),
    ("Rwamagana", -1.95, 30.43, 1520, "peri-urban"),
    ("Burera", -1.50, 29.75, 2100, "rural"),
    ("Gakenke", -1.70, 29.85, 1950, "rural"),
    ("Rulindo", -1.80, 30.05, 1900, "rural"),
    ("Kayonza", -1.95, 30.55, 1580, "rural"),
    ("Ngoma", -2.18, 30.55, 1550, "rural"),
    ("Bugesera", -2.16, 30.15, 1400, "rural"),
    ("Kamonyi", -2.00, 29.88, 1650, "rural"),
]

REASONS = [
    ("Maintenance", 0.59, 2.8),
    ("Extension", 0.216, 1.8),
    ("Construction", 0.086, 8.6),
    ("Upgrading", 0.036, 6.4),
    ("Relocation", 0.032, 2.9),
    ("Black Start Test", 0.022, 2.0),
    ("Other", 0.011, 2.5),
]

STATIONS = [
    ("Kigali GS", "generation", 15.0, -1.94, 30.06),
    ("Ntaruka Hydro", "generation", 11.25, -1.45, 30.12),
    ("Birembo TS", "transmission", None, -1.85, 30.15),
    ("Remera DS", "distribution", None, -1.96, 30.13),
    ("Gisenyi DS", "distribution", None, -1.69, 29.26),
    ("Musanze DS", "distribution", None, -1.50, 29.63),
    ("Huye DS", "distribution", None, -2.60, 29.74),
]


# Drop order is reverse-dependency; CASCADE handles any stragglers. Includes
# the SQLAlchemy default enum names (no underscore) so a previously broken
# create_all run is cleaned up before rebuilding with the correct names.
_ALL_TABLES = (
    "notification_queue", "engagement_logs", "user_badges", "badges",
    "district_leaderboard", "outage_tickets", "sector_risk_scores",
    "outage_clusters", "outage_reports", "synthetic_weather",
    "historical_outages", "reg_schedules", "reg_stations", "sectors", "users",
)
_ALL_ENUM_TYPES = (
    "user_role", "report_status", "risk_level", "station_type", "ticket_status",
    "userrole", "reportstatus", "risklevel", "stationtype", "ticketstatus",
)


async def _table_exists(db: AsyncSession, table: str) -> bool:
    result = await db.execute(text("SELECT to_regclass(:t)"), {"t": f"public.{table}"})
    return result.scalar() is not None


async def _schema_is_correct(db: AsyncSession) -> bool:
    """Detect whether the live schema is fully correct.

    The raw SQL inserts used throughout the app omit defaulted columns (e.g.
    users.language) and cast to named enum types (e.g. user_role). The schema is
    only correct if the users.language column carries a DB-level default — which
    is true exclusively for the fully-fixed schema. A missing table or a column
    without a default (an earlier create_all that used Python-only defaults)
    triggers a one-time clean rebuild.
    """
    result = await db.execute(text("""
        SELECT column_default
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = 'users'
          AND column_name = 'language'
    """))
    row = result.fetchone()
    return row is not None and row[0] is not None


async def _drop_existing(db: AsyncSession) -> None:
    for table in _ALL_TABLES:
        try:
            await db.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.warning("Drop table %s skipped (%s)", table, exc)
    for enum_type in _ALL_ENUM_TYPES:
        try:
            await db.execute(text(f"DROP TYPE IF EXISTS {enum_type} CASCADE"))
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.warning("Drop type %s skipped (%s)", enum_type, exc)


async def _create_schema(db: AsyncSession) -> None:
    """Build the schema from the ORM models with correctly named enum types.

    Robust on managed cloud databases: no dependency on a .sql file path and no
    uuid-ossp extension (UUID PKs use a gen_random_uuid() server default). Any
    partially/incorrectly created schema is dropped first so enum type names
    match the raw SQL used elsewhere (e.g. CAST(:role AS user_role)).
    """
    await _drop_existing(db)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    for stmt in _EXTRA_TABLES:
        try:
            await db.execute(text(stmt))
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.warning("Extra table creation skipped (%s)", exc)
    logger.info("Database schema rebuilt from ORM metadata (+%d extra tables).", len(_EXTRA_TABLES))


async def _seed(db: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    random.seed(42)

    for i, (district, lat, lon, elev, urban) in enumerate(RWANDA_DISTRICTS):
        for j in range(2):
            code = f"{district[:3].upper()}{i + 1:02d}{j + 1}"
            await db.execute(
                text("""
                    INSERT INTO sectors (sector_code, sector_name, district, elevation_m,
                        centroid_lat, centroid_lon, urban_rural_class, province)
                    VALUES (:code, :name, :district, :elev, :lat, :lon, :urban, 'Unknown')
                    ON CONFLICT (sector_code) DO NOTHING
                """),
                {
                    "code": code,
                    "name": f"{district} Sector {j + 1}",
                    "district": district,
                    "lat": lat + random.uniform(-0.05, 0.05),
                    "lon": lon + random.uniform(-0.05, 0.05),
                    "elev": elev,
                    "urban": urban,
                },
            )
    await db.commit()

    sector_ids = [r[0] for r in (await db.execute(text("SELECT id FROM sectors ORDER BY id"))).fetchall()]

    for name, stype, cap, lat, lon in STATIONS:
        exists = await db.execute(text("SELECT 1 FROM reg_stations WHERE name = :name"), {"name": name})
        if exists.fetchone():
            continue
        await db.execute(
            text("""
                INSERT INTO reg_stations (name, station_type, capacity_mw, latitude, longitude)
                VALUES (:name, CAST(:stype AS station_type), :cap, :lat, :lon)
            """),
            {"name": name, "stype": stype, "cap": cap, "lat": lat, "lon": lon},
        )
    await db.commit()

    for _ in range(150):
        reason, _w, dur = random.choices(REASONS, weights=[r[1] for r in REASONS], k=1)[0]
        sid = random.choice(sector_ids)
        district_row = await db.execute(text("SELECT district FROM sectors WHERE id = :id"), {"id": sid})
        district = district_row.fetchone().district
        days_ago = random.randint(1, 90)
        await db.execute(
            text("""
                INSERT INTO historical_outages (sector_id, district, reason_category, start_time, duration_hours)
                VALUES (:sid, :district, :reason, :start, :dur)
            """),
            {
                "sid": sid,
                "district": district,
                "reason": reason,
                "start": now - timedelta(days=days_ago),
                "dur": dur + random.uniform(-0.5, 1.5),
            },
        )
    await db.commit()

    if sector_ids:
        await _seed_sector_weather(db, sector_ids, now)

    demos = [
        ("Planned maintenance — Gasabo feeders", "Maintenance", ["Gasabo"], 6),
        ("Line extension — Kicukiro", "Extension", ["Kicukiro"], 3),
        ("Substation upgrading — Nyarugenge", "Upgrading", ["Nyarugenge"], 8),
        ("Construction work — Musanze", "Construction", ["Musanze"], 10),
    ]
    for title, reason, districts, hours in demos:
        h = hashlib.sha256(title.encode()).hexdigest()
        exists = await db.execute(text("SELECT 1 FROM reg_schedules WHERE description = :h"), {"h": h})
        if exists.fetchone():
            continue
        await db.execute(
            text("""
                INSERT INTO reg_schedules (title, description, reason_category,
                    scheduled_start, scheduled_end, affected_districts, source_url)
                VALUES (:title, :desc, :reason, :start, :end, :districts, 'demo')
            """),
            {
                "title": title, "desc": h, "reason": reason,
                "start": now, "end": now + timedelta(hours=hours),
                "districts": districts,
            },
        )
    await db.commit()

    # Default REG technician account for demos
    phone = "+250788000001"
    await db.execute(
        text("""
            INSERT INTO users (phone_encrypted, phone_hash, display_name, role)
            VALUES (:enc, :hash, 'REG Technician', 'technician')
            ON CONFLICT (phone_hash) DO NOTHING
        """),
        {"enc": encrypt_pii(phone), "hash": hash_phone(phone)},
    )
    await db.commit()

    logger.info("Seed complete: %d sectors, %d stations, 150 historical outages.",
                len(sector_ids), len(STATIONS))


def _load_weather_samples() -> list[dict]:
    csv_path = _resolve_weather_csv()
    if not csv_path:
        return []
    samples: list[dict] = []
    with open(csv_path, encoding="utf-8") as f:
        for i, row in enumerate(csv.DictReader(f)):
            if i >= 2000:
                break
            samples.append(row)
    return samples


async def _seed_sector_weather(db: AsyncSession, sector_ids: list[int], now: datetime) -> None:
    """Insert a recent weather reading for every sector (map overlay coverage)."""
    samples = _load_weather_samples()

    for idx, sid in enumerate(sector_ids):
        sample = samples[idx % len(samples)] if samples else None
        if sample:
            rain = float(sample["rainfall_intensity_mm_h"])
            light = float(sample["lightning_probability"])
            wind = float(sample["wind_speed_kmh"])
            temp = float(sample["temperature_c"])
        else:
            rain = random.uniform(0.1, 5.5)
            light = random.uniform(0.02, 0.35)
            wind = random.uniform(4.0, 22.0)
            temp = random.uniform(16.0, 26.0)

        await db.execute(
            text("""
                INSERT INTO synthetic_weather (sector_id, timestamp, rainfall_intensity_mm_h,
                    lightning_probability, wind_speed_kmh, temperature_c)
                VALUES (:sid, :ts, :rain, :light, :wind, :temp)
                ON CONFLICT (sector_id, timestamp) DO NOTHING
            """),
            {
                "sid": sid,
                "ts": now - timedelta(minutes=idx),
                "rain": rain,
                "light": light,
                "wind": wind,
                "temp": temp,
            },
        )
    await db.commit()


async def ensure_map_layers(db: AsyncSession) -> None:
    """Backfill weather + risk scores so the map is populated on first load."""
    sector_rows = (await db.execute(text("SELECT id FROM sectors ORDER BY id"))).fetchall()
    if not sector_rows:
        return

    sector_ids = [r[0] for r in sector_rows]
    covered = (await db.execute(
        text("SELECT COUNT(DISTINCT sector_id) FROM synthetic_weather")
    )).scalar() or 0

    if covered < len(sector_ids):
        logger.info("Weather overlay incomplete (%d/%d sectors) — seeding.", covered, len(sector_ids))
        await _seed_sector_weather(db, sector_ids, datetime.now(timezone.utc))

    risk_covered = (await db.execute(
        text("SELECT COUNT(DISTINCT sector_id) FROM sector_risk_scores")
    )).scalar() or 0

    if risk_covered < len(sector_ids):
        from app.services.risk_service import refresh_all_sector_risks

        logger.info("Risk zones empty (%d/%d sectors) — computing HMM scores.", risk_covered, len(sector_ids))
        await refresh_all_sector_risks(db)
        await db.commit()


async def ensure_schema_and_seed(db: AsyncSession) -> None:
    """Idempotently create schema + seed demo data on an empty database."""
    try:
        if not await _schema_is_correct(db):
            logger.info("Schema missing or incorrect — (re)building database.")
            await _create_schema(db)

        count = (await db.execute(text("SELECT COUNT(*) FROM sectors"))).scalar() or 0
        if count == 0:
            logger.info("No sectors found — seeding demo data.")
            await _seed(db)

        await ensure_map_layers(db)
    except Exception:
        logger.exception("Database bootstrap failed")
        await db.rollback()
