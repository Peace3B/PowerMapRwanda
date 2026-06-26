import math


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


async def find_nearest_sector(db, lat: float, lon: float) -> int | None:
    from sqlalchemy import text
    result = await db.execute(text("SELECT id, centroid_lat, centroid_lon FROM sectors WHERE centroid_lat IS NOT NULL"))
    rows = result.fetchall()
    if not rows:
        return None
    best_id, best_dist = None, float("inf")
    for row in rows:
        d = haversine_km(lat, lon, row.centroid_lat, row.centroid_lon)
        if d < best_dist:
            best_dist = d
            best_id = row.id
    return best_id if best_dist < 15 else best_id
