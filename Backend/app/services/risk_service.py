"""Predictive Risk Mapping — 6-hour rolling sector risk scores (heuristic)."""

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Sector
from app.services.geo_utils import haversine_km
from app.services.ml_service import predict_risk_severity

async def _nearest_station_km(db: AsyncSession, lat: float, lon: float) -> float:
    result = await db.execute(text("SELECT latitude, longitude FROM reg_stations"))
    rows = result.fetchall()
    if not rows:
        return 10.0
    return min(haversine_km(lat, lon, r.latitude, r.longitude) for r in rows)


async def _sector_schedule_match(db: AsyncSession, district: str, now: datetime) -> bool:
    result = await db.execute(
        text("""
            SELECT COUNT(*) FROM reg_schedules
            WHERE scheduled_start <= :now AND scheduled_end >= :now
              AND is_stale = false AND :district = ANY(affected_districts)
        """),
        {"now": now, "district": district},
    )
    return (result.scalar() or 0) > 0


async def _cluster_stats(db: AsyncSession, sector_id: int) -> tuple[int, float]:
    result = await db.execute(
        text("""
            SELECT COALESCE(MAX(cluster_size), 0), COALESCE(MAX(cluster_radius_km), 0)
            FROM outage_clusters
            WHERE sector_id = :sid AND restored_at IS NULL
        """),
        {"sid": sector_id},
    )
    row = result.fetchone()
    return (row[0] or 0, row[1] or 0.0) if row else (0, 0.0)


async def compute_sector_features(db: AsyncSession, sector_id: int) -> dict:
    now = datetime.now(timezone.utc)
    one_hour_ago = now - timedelta(hours=1)
    six_hours_ago = now - timedelta(hours=6)
    thirty_days_ago = now - timedelta(days=30)

    sector = (await db.execute(select(Sector).where(Sector.id == sector_id))).scalar_one_or_none()
    if not sector:
        return {}

    r1h = await db.execute(
        text("SELECT COUNT(*) FROM outage_reports WHERE sector_id = :sid AND reported_at >= :since"),
        {"sid": sector_id, "since": one_hour_ago},
    )
    r6h = await db.execute(
        text("SELECT COUNT(*) FROM outage_reports WHERE sector_id = :sid AND reported_at >= :since"),
        {"sid": sector_id, "since": six_hours_ago},
    )
    hist = await db.execute(
        text("""
            SELECT COUNT(*), COALESCE(AVG(duration_hours), 3.4)
            FROM historical_outages
            WHERE sector_id = :sid AND start_time >= :since
        """),
        {"sid": sector_id, "since": thirty_days_ago},
    )
    hist_row = hist.fetchone()
    weather = await db.execute(
        text("""
            SELECT rainfall_intensity_mm_h, lightning_probability, wind_speed_kmh, temperature_c
            FROM synthetic_weather WHERE sector_id = :sid ORDER BY timestamp DESC LIMIT 1
        """),
        {"sid": sector_id},
    )
    w = weather.fetchone()
    cluster_size, cluster_radius = await _cluster_stats(db, sector_id)
    nearest_km = await _nearest_station_km(db, sector.centroid_lat or -1.94, sector.centroid_lon or 29.87)
    schedule_match = await _sector_schedule_match(db, sector.district, now)
    hour = now.hour

    urban_map = {"urban": 0.8, "peri-urban": 0.6, "rural": 0.4}
    return {
        "report_count_1h": r1h.scalar() or 0,
        "report_count_6h": r6h.scalar() or 0,
        "dbscan_cluster_size": cluster_size,
        "dbscan_cluster_radius_km": cluster_radius,
        "schedule_match": 1 if schedule_match else 0,
        "time_of_day_hour": hour,
        "day_of_week": now.weekday(),
        "month": now.month,
        "is_weekend": 1 if now.weekday() >= 5 else 0,
        "is_peak_hour": 1 if 17 <= hour <= 21 else 0,
        "rainfall_intensity_mm_h": w.rainfall_intensity_mm_h if w else 0.0,
        "lightning_probability": w.lightning_probability if w else 0.0,
        "wind_speed_kmh": w.wind_speed_kmh if w else 12.0,
        "temperature_c": w.temperature_c if w else 19.0,
        "historical_outage_freq_30d": hist_row[0] if hist_row else 0,
        "historical_avg_duration_h": hist_row[1] if hist_row else 3.4,
        "infrastructure_age_score": urban_map.get(sector.urban_rural_class, 0.5),
        "feeder_load_index": 0.6 if sector.district in ("Gasabo", "Kicukiro", "Nyarugenge") else 0.4,
        "nearest_station_distance_km": nearest_km,
        "elevation_m": sector.elevation_m or 1500.0,
        "urban_rural_class": sector.urban_rural_class or "rural",
    }


def _tier_from_severity(severity: float, low_cut: float, high_cut: float) -> str:
    """Map a continuous severity to low/medium/high using relative cut points."""
    if severity >= high_cut:
        return "high"
    if severity >= low_cut:
        return "medium"
    return "low"


async def refresh_all_sector_risks(db: AsyncSession) -> int:
    from app.services.ml_service import models_loaded

    sector_ids = [row[0] for row in (await db.execute(select(Sector.id))).fetchall()]
    now = datetime.now(timezone.utc)
    valid_until = now + timedelta(hours=6)

    # Pass 1: compute features + a continuous severity for every sector.
    computed: list[dict] = []
    for sid in sector_ids:
        features = await compute_sector_features(db, sid)
        if not features:
            continue
        sector_row = await db.execute(text("SELECT district FROM sectors WHERE id = :sid"), {"sid": sid})
        drow = sector_row.fetchone()
        district_name = drow.district if drow else "Gasabo"
        severity = predict_risk_severity(features, district_name)
        computed.append({"sid": sid, "features": features, "severity": severity})

    if not computed:
        return 0

    # Spread sectors across the three tiers by relative severity (terciles), so the
    # map always shows a meaningful green/yellow/red distribution instead of one
    # flat colour. Absolute high severity still pushes a sector to "high".
    severities = sorted(c["severity"] for c in computed)
    n = len(severities)
    low_cut = severities[int(n / 3)]
    high_cut = severities[int(2 * n / 3)]
    # Guard against degenerate cuts when many sectors share the same severity.
    if high_cut <= low_cut:
        high_cut = low_cut + 1e-6

    model_version = "xgboost_risk_v1" if models_loaded()["xgboost_risk"] else "heuristic_v1"

    # Pass 2: persist each sector's tier + score.
    for c in computed:
        severity = c["severity"]
        features = c["features"]
        risk_label = _tier_from_severity(severity, low_cut, high_cut)
        # Absolute override: a genuinely high heuristic signal is always high risk.
        if severity >= 0.66:
            risk_label = "high"
        await db.execute(
            text("""
                INSERT INTO sector_risk_scores
                    (sector_id, risk_level, risk_score, report_count_1h, report_count_6h,
                     model_version, features, valid_until)
                VALUES (:sid, CAST(:level AS risk_level), :score, :r1, :r6,
                        :model, :features, :valid)
            """),
            {
                "sid": c["sid"], "level": risk_label, "score": round(severity, 4),
                "r1": features["report_count_1h"], "r6": features["report_count_6h"],
                "model": model_version,
                "features": json.dumps(features),
                "valid": valid_until,
            },
        )
    return len(computed)
