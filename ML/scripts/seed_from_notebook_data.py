"""Seed historical outages from notebook engineered CSV into PostgreSQL."""
import asyncio
import csv
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = "postgresql+asyncpg://postgres:123456@localhost:5432/powermap_rwanda"
DATA = Path(__file__).resolve().parents[2] / "data"
CSV = DATA / "rwanda_power_engineered.csv"


async def seed():
    if not CSV.exists():
        print(f"Skip: {CSV} not found. Run train_from_notebook.py first.")
        return

    engine = create_async_engine(DATABASE_URL)
    session_factory = async_sessionmaker(engine, class_=AsyncSession)

    async with session_factory() as db:
        district_map = {
            r.district: r.id
            for r in (await db.execute(text("SELECT id, district FROM sectors"))).fetchall()
        }

        with open(CSV, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                district = row.get("District_Primary") or row.get("district", "Gasabo")
                sector_id = district_map.get(district)
                if not sector_id:
                    match = await db.execute(
                        text("SELECT id FROM sectors WHERE district ILIKE :d LIMIT 1"),
                        {"d": f"%{district}%"},
                    )
                    m = match.fetchone()
                    sector_id = m.id if m else None

                start = row.get("Date") or row.get("start_time")
                try:
                    start_dt = datetime.fromisoformat(str(start)[:19]) if start else datetime.now()
                except ValueError:
                    start_dt = datetime.now()

                await db.execute(
                    text("""
                        INSERT INTO historical_outages
                            (sector_id, district, reason_category, start_time, duration_hours, multi_district)
                        VALUES (:sid, :district, :reason, :start, :dur, :multi)
                    """),
                    {
                        "sid": sector_id,
                        "district": district,
                        "reason": row.get("Reason_Category") or row.get("reason_category", "Maintenance"),
                        "start": start_dt,
                        "dur": float(row.get("Duration_Hours") or row.get("duration_hours") or 3.0),
                        "multi": str(row.get("Multi_District", "0")) in ("1", "True", "true"),
                    },
                )
        await db.commit()
    print(f"Seeded historical outages from {CSV.name}")


if __name__ == "__main__":
    asyncio.run(seed())
