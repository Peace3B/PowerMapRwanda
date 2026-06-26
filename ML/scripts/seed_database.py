"""Seed sectors, stations, historical outages, and demo schedules."""
import asyncio
import base64
import csv
import hashlib
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = "postgresql+asyncpg://postgres:123456@localhost:5432/powermap_rwanda"
DATA = Path(__file__).resolve().parents[2] / "data"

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


async def seed():
    engine = create_async_engine(DATABASE_URL)
    session_factory = async_sessionmaker(engine, class_=AsyncSession)
    now = datetime.now(timezone.utc)

    async with session_factory() as db:
        for i, (district, lat, lon, elev, urban) in enumerate(RWANDA_DISTRICTS):
            for j in range(2):
                code = f"{district[:3].upper()}{i+1:02d}{j+1}"
                await db.execute(
                    text("""
                        INSERT INTO sectors (sector_code, sector_name, district, elevation_m,
                            centroid_lat, centroid_lon, urban_rural_class, province)
                        VALUES (:code, :name, :district, :elev, :lat, :lon, :urban, 'Unknown')
                        ON CONFLICT (sector_code) DO NOTHING
                    """),
                    {
                        "code": code,
                        "name": f"{district} Sector {j+1}",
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

        random.seed(42)
        for _ in range(150):
            reason, _, dur = random.choices(REASONS, weights=[r[1] for r in REASONS], k=1)[0]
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

        weather_csv = Path(__file__).resolve().parents[1] / "artifacts" / "synthetic_weather.csv"
        if weather_csv.exists() and sector_ids:
            with open(weather_csv) as f:
                for i, row in enumerate(csv.DictReader(f)):
                    if i >= 500:
                        break
                    await db.execute(
                        text("""
                            INSERT INTO synthetic_weather (sector_id, timestamp, rainfall_intensity_mm_h,
                                lightning_probability, wind_speed_kmh, temperature_c)
                            VALUES (:sid, :ts, :rain, :light, :wind, :temp)
                            ON CONFLICT (sector_id, timestamp) DO NOTHING
                        """),
                        {
                            "sid": sector_ids[i % len(sector_ids)],
                            "ts": datetime.fromisoformat(row["timestamp"]),
                            "rain": float(row["rainfall_intensity_mm_h"]),
                            "light": float(row["lightning_probability"]),
                            "wind": float(row["wind_speed_kmh"]),
                            "temp": float(row["temperature_c"]),
                        },
                    )
            await db.commit()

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

        key = hashlib.sha256(b"0123456789abcdef0123456789abcdef").digest()
        fernet = Fernet(base64.urlsafe_b64encode(key))
        phone = "+250788000001"
        await db.execute(
            text("""
                INSERT INTO users (phone_encrypted, phone_hash, display_name, role)
                VALUES (:enc, :hash, 'REG Technician', 'technician')
                ON CONFLICT (phone_hash) DO NOTHING
            """),
            {"enc": fernet.encrypt(phone.encode()), "hash": hashlib.sha256(phone.encode()).hexdigest()},
        )
        await db.commit()

    print(f"Database seeded: {len(RWANDA_DISTRICTS)*2} sectors, 150 historical outages, demo schedules.")


if __name__ == "__main__":
    asyncio.run(seed())
