"""Trust Validation Layer — DBSCAN clustering + REG schedule cross-reference."""

import math

import numpy as np
from sklearn.cluster import DBSCAN
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import RegSchedule, ReportStatus
from app.services.geo_utils import find_nearest_sector, haversine_km
from app.services.ml_service import predict_restoration
from app.services.risk_service import compute_sector_features


async def get_report_coords(db: AsyncSession) -> list[tuple]:
    result = await db.execute(
        text("SELECT id, latitude AS lat, longitude AS lon FROM outage_reports WHERE status = 'pending'")
    )
    return [(row.id, row.lat, row.lon) for row in result.fetchall()]


async def check_schedule_match(db: AsyncSession, lat: float, lon: float) -> bool:
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(RegSchedule).where(
            RegSchedule.scheduled_start <= now,
            RegSchedule.scheduled_end >= now,
            RegSchedule.is_stale == False,  # noqa: E712
        )
    )
    schedules = result.scalars().all()
    if not schedules:
        return False

    sector_id = await find_nearest_sector(db, lat, lon)
    if not sector_id:
        return False
    sector_result = await db.execute(
        text("SELECT district, sector_code FROM sectors WHERE id = :sid"),
        {"sid": sector_id},
    )
    row = sector_result.fetchone()
    if not row:
        return False
    for sch in schedules:
        if row.district in (sch.affected_districts or []):
            return True
        if sch.affected_sectors and row.sector_code in sch.affected_sectors:
            return True
    return False


async def run_trust_validation(db: AsyncSession, eps_km: float = 2.0, min_samples: int = 2) -> dict:
    # Reports that are not yet corroborated by nearby reports stay "pending"
    # (the "noise" status has been removed from the product). Migrate any legacy
    # noise rows back to pending so they can be re-clustered.
    await db.execute(text("UPDATE outage_reports SET status = 'pending' WHERE status = 'noise'"))

    coords = await get_report_coords(db)
    if not coords:
        return {"clusters_created": 0, "verified": 0, "unverified": 0, "pending": 0}

    ids = [c[0] for c in coords]
    points = np.array([[c[1], c[2]] for c in coords])

    kms_per_radian = 6371.0
    eps_rad = eps_km / kms_per_radian
    coords_rad = np.radians(points)
    dbscan = DBSCAN(eps=eps_rad, min_samples=min_samples, metric="haversine")
    labels = dbscan.fit_predict(coords_rad)

    stats = {"clusters_created": 0, "verified": 0, "unverified": 0, "pending": 0}
    unique_labels = set(labels)

    for label in unique_labels:
        mask = labels == label
        cluster_ids = [ids[i] for i, m in enumerate(mask) if m]
        cluster_points = points[mask]

        if label == -1:
            # Outliers remain pending until enough nearby reports corroborate them.
            stats["pending"] += len(cluster_ids)
            continue

        centroid_lat = float(cluster_points[:, 0].mean())
        centroid_lon = float(cluster_points[:, 1].mean())
        radius_km = max(haversine_km(centroid_lat, centroid_lon, p[0], p[1]) for p in cluster_points)
        schedule_match = await check_schedule_match(db, centroid_lat, centroid_lon)
        sector_id = await find_nearest_sector(db, centroid_lat, centroid_lon)

        if schedule_match or len(cluster_ids) >= 3:
            status = ReportStatus.verified
            stats["verified"] += len(cluster_ids)
        else:
            status = ReportStatus.unverified
            stats["unverified"] += len(cluster_ids)

        cluster_result = await db.execute(
            text("""
                INSERT INTO outage_clusters (latitude, longitude, sector_id, cluster_size, cluster_radius_km, status, schedule_match)
                VALUES (:lat, :lon, :sid, :size, :radius, :status, :match)
                RETURNING id
            """),
            {
                "lat": centroid_lat, "lon": centroid_lon, "sid": sector_id,
                "size": len(cluster_ids), "radius": radius_km,
                "status": status.value, "match": schedule_match,
            },
        )
        cluster_id = cluster_result.fetchone().id

        reason = "Maintenance" if schedule_match else "Other"
        features = await compute_sector_features(db, sector_id or 1)
        features["dbscan_cluster_size"] = len(cluster_ids)
        features["dbscan_cluster_radius_km"] = radius_km
        district_row = await db.execute(text("SELECT district FROM sectors WHERE id = :sid"), {"sid": sector_id})
        district = district_row.fetchone()
        district_name = district.district if district else "Gasabo"
        eta = predict_restoration(features, district_name, reason)

        await db.execute(
            text("""
                UPDATE outage_clusters SET predicted_restoration_hours = :eta, sector_id = :sid
                WHERE id = :cid
            """),
            {"eta": eta, "sid": sector_id, "cid": cluster_id},
        )

        if status == ReportStatus.verified:
            await db.execute(
                text("INSERT INTO outage_tickets (cluster_id, status) VALUES (:cid, 'open')"),
                {"cid": cluster_id},
            )

        for report_id in cluster_ids:
            await db.execute(
                text("UPDATE outage_reports SET status = :status, cluster_id = :cid WHERE id = :id"),
                {"status": status.value, "cid": cluster_id, "id": report_id},
            )

        stats["clusters_created"] += 1

    return stats
