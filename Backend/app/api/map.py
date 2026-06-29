from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.api import ClusterResponse, HeatmapPoint, RiskZoneResponse, StationResponse

router = APIRouter(prefix="/map", tags=["Map & Heatmap"])


@router.get("/stations", response_model=list[StationResponse])
async def get_stations(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("SELECT id, name, station_type::text, capacity_mw, latitude, longitude FROM reg_stations")
    )
    return [
        StationResponse(
            id=r.id, name=r.name, station_type=r.station_type,
            latitude=r.latitude, longitude=r.longitude, capacity_mw=r.capacity_mw,
        )
        for r in result.fetchall()
    ]


@router.get("/heatmap", response_model=list[HeatmapPoint])
async def get_heatmap(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT latitude, longitude,
                   CASE status
                       WHEN 'verified' THEN 1.0
                       WHEN 'unverified' THEN 0.6
                       ELSE 0.3
                   END AS intensity
            FROM outage_reports
            WHERE status IN ('verified', 'unverified', 'pending')
              AND reported_at >= NOW() - INTERVAL '24 hours'
        """)
    )
    return [HeatmapPoint(latitude=r.latitude, longitude=r.longitude, intensity=r.intensity) for r in result.fetchall()]


@router.get("/risk-zones", response_model=list[RiskZoneResponse])
async def get_risk_zones(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT DISTINCT ON (rs.sector_id)
                rs.sector_id, s.sector_name, s.district,
                rs.risk_level::text, rs.risk_score,
                s.centroid_lat AS lat, s.centroid_lon AS lon
            FROM sector_risk_scores rs
            JOIN sectors s ON s.id = rs.sector_id
            ORDER BY rs.sector_id, rs.computed_at DESC
        """)
    )
    return [
        RiskZoneResponse(
            sector_id=r.sector_id, sector_name=r.sector_name, district=r.district,
            risk_level=r.risk_level, risk_score=r.risk_score,
            latitude=r.lat, longitude=r.lon,
        )
        for r in result.fetchall()
    ]


@router.get("/clusters", response_model=list[ClusterResponse])
async def get_active_clusters(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        text("""
            SELECT id, cluster_size, status::text, schedule_match,
                   predicted_restoration_hours, opened_at, latitude, longitude
            FROM outage_clusters
            WHERE status IN ('verified', 'unverified') AND restored_at IS NULL
        """)
    )
    return [
        ClusterResponse(
            id=r.id, latitude=r.latitude, longitude=r.longitude,
            cluster_size=r.cluster_size, status=r.status,
            schedule_match=r.schedule_match,
            predicted_restoration_hours=r.predicted_restoration_hours,
            opened_at=r.opened_at,
        )
        for r in result.fetchall()
    ]


@router.get("/weather-overlay")
async def get_weather_overlay(db: AsyncSession = Depends(get_db)):
    # Latest reading per sector. Using a global MAX(timestamp) returns only the
    # single most-recent row (one dot on the map), so we take the newest row for
    # each sector instead — giving full weather coverage across Rwanda.
    result = await db.execute(
        text("""
            SELECT DISTINCT ON (w.sector_id)
                   s.sector_code, s.district, s.centroid_lat AS lat, s.centroid_lon AS lon,
                   w.rainfall_intensity_mm_h, w.lightning_probability,
                   w.wind_speed_kmh, w.temperature_c
            FROM synthetic_weather w
            JOIN sectors s ON s.id = w.sector_id
            ORDER BY w.sector_id, w.timestamp DESC
            LIMIT 500
        """)
    )
    return [dict(r._mapping) for r in result.fetchall()]
