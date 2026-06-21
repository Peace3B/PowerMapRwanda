"""Rule-based risk and ETA scoring — no ML models required."""

from datetime import datetime, timezone

REASON_DURATION = {
    "Stringing": 10.0,
    "Construction": 8.6,
    "Upgrading": 6.4,
    "Relocation": 2.9,
    "Maintenance": 2.8,
    "Other": 2.5,
    "Black Start Test": 2.0,
    "Extension": 1.8,
}


def compute_risk_level(features: dict) -> tuple[int, float, str]:
    score = (
        features.get("report_count_1h", 0) * 0.5
        + features.get("report_count_6h", 0) * 0.35
        + features.get("dbscan_cluster_size", 0) * 0.4
        + features.get("historical_outage_freq_30d", 0) * 0.25
        + features.get("rainfall_intensity_mm_h", 0) * 0.15
        + features.get("lightning_probability", 0) * 2.0
        + features.get("schedule_match", 0) * 1.5
        + (1.0 if features.get("is_weekend") else 0)
    )
    if features.get("nearest_station_distance_km", 5) > 20:
        score += 0.5

    normalized = min(score / 12.0, 1.0)
    if score >= 8:
        return 3, normalized, "critical"
    if score >= 5:
        return 2, normalized, "high"
    if score >= 2:
        return 1, normalized, "medium"
    return 0, normalized, "low"


def predict_restoration_hours(features: dict, reason_category: str | None = None) -> float:
    base = features.get("historical_avg_duration_h", 3.4)
    if reason_category and reason_category in REASON_DURATION:
        base = (base + REASON_DURATION[reason_category]) / 2

    hour = features.get("time_of_day_hour", datetime.now(timezone.utc).hour)
    is_peak = features.get("is_peak_hour", 17 <= hour <= 21)
    hour_factor = 1.15 if is_peak else 1.0
    weather_factor = 1.0 + features.get("rainfall_intensity_mm_h", 0) * 0.06
    cluster_factor = 1.0 + min(features.get("dbscan_cluster_size", 0) * 0.05, 0.5)
    schedule_factor = 0.9 if features.get("schedule_match") else 1.0

    return round(base * hour_factor * weather_factor * cluster_factor * schedule_factor, 2)