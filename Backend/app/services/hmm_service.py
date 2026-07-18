"""HMM-based outage-pressure inference (No-REG Gaussian HMM from capstone notebook)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import joblib
import numpy as np

from app.core.config import settings
from app.services.hmm_numpy import GaussianHmmParams

_hmm_model = None
_hmm_scaler = None
_hmm_metadata: dict | None = None

NO_REG_FEATURES = [
    "temperature_2m_mean",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "rain_sum",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
    "weather_code",
    "weather_pressure_score",
    "sim_report_count",
    "sim_cluster_count",
    "sim_max_cluster_size",
    "sim_report_density_6h",
    "month_sin",
    "month_cos",
    "dow_sin",
    "dow_cos",
    "is_weekend",
]

RISK_LABELS = {0: "low", 1: "medium", 2: "high"}
STATE_CAUSES = {
    0: "Maintenance",
    1: "Extension",
    2: "Construction",
    3: "Upgrading",
}


def _artifacts_dir() -> Path:
    configured = Path(settings.ml_artifacts_path)
    if configured.exists():
        return configured
    root = Path(__file__).resolve().parents[3]
    for name in ("ML", "ml"):
        candidate = root / name / "artifacts"
        if candidate.exists():
            return candidate
    return configured


def _load_hmm():
    global _hmm_model, _hmm_scaler, _hmm_metadata
    if _hmm_model is not None:
        return
    ad = _artifacts_dir()
    params_path = ad / "hmm_params.json"
    scaler_path = ad / "hmm_scaler.pkl"
    meta_path = ad / "hmm_metadata.json"
    if not params_path.exists() or not scaler_path.exists() or not meta_path.exists():
        return
    _hmm_model = GaussianHmmParams.from_json_path(params_path)
    _hmm_scaler = joblib.load(scaler_path)
    _hmm_metadata = json.loads(meta_path.read_text(encoding="utf-8"))


def hmm_available() -> bool:
    _load_hmm()
    return _hmm_model is not None and _hmm_scaler is not None and _hmm_metadata is not None


def features_to_hmm_vector(features: dict) -> np.ndarray:
    """Map live sector features (from risk_service) to the notebook observation vector."""
    temp = float(features.get("temperature_c", 19.0))
    rain_h = float(features.get("rainfall_intensity_mm_h", 0.0))
    wind = float(features.get("wind_speed_kmh", 12.0))
    reports_6h = int(features.get("report_count_6h", 0))
    cluster_size = int(features.get("dbscan_cluster_size", 0))
    clusters = cluster_size or (max(1, math.ceil(reports_6h / 3)) if reports_6h else 0)

    month = int(features.get("month", 1))
    dow = int(features.get("day_of_week", 0))
    is_weekend = int(features.get("is_weekend", 0))

    precip = rain_h * 24.0
    heavy_rain = 1 if rain_h >= 2.0 else 0
    high_wind = 1 if wind >= 20.0 else 0
    high_gust = 1 if wind >= 25.0 else 0
    weather_pressure = heavy_rain + high_wind + high_gust

    row = {
        "temperature_2m_mean": temp,
        "temperature_2m_max": temp + 1.5,
        "temperature_2m_min": temp - 1.5,
        "precipitation_sum": precip,
        "rain_sum": precip,
        "wind_speed_10m_max": wind,
        "wind_gusts_10m_max": wind * 1.2,
        "weather_code": 0.0,
        "weather_pressure_score": float(weather_pressure),
        "sim_report_count": float(reports_6h),
        "sim_cluster_count": float(clusters),
        "sim_max_cluster_size": float(max(cluster_size, reports_6h)),
        "sim_report_density_6h": reports_6h / 6.0,
        "month_sin": math.sin(2 * math.pi * month / 12),
        "month_cos": math.cos(2 * math.pi * month / 12),
        "dow_sin": math.sin(2 * math.pi * dow / 7),
        "dow_cos": math.cos(2 * math.pi * dow / 7),
        "is_weekend": float(is_weekend),
    }
    return np.array([[row[name] for name in NO_REG_FEATURES]], dtype=float)


def _state_rate(state: int) -> float:
    assert _hmm_metadata is not None
    rates = _hmm_metadata.get("state_reg_rates", {})
    global_rate = float(_hmm_metadata.get("global_reg_rate", 0.05))
    return float(rates.get(str(state), rates.get(state, global_rate)))


def _normalized_severity(raw_score: float) -> float:
    """Map rare-event REG rates (~0–0.05) onto a 0–1 map severity scale."""
    assert _hmm_metadata is not None
    rates = [float(v) for v in _hmm_metadata.get("state_reg_rates", {}).values()]
    max_rate = max(rates) if rates else 1.0
    threshold = float(_hmm_metadata.get("score_threshold", max_rate))
    denom = max(max_rate, threshold, 1e-9)
    return float(min(max(raw_score / denom, 0.0), 1.0))


def _score_to_risk(raw_score: float, state: int) -> tuple[int, str, float]:
    """Tier using the final evaluation threshold / state ranking (not 0.66/0.33)."""
    assert _hmm_metadata is not None
    threshold = float(_hmm_metadata.get("score_threshold", 0.0))
    rates = {int(k): float(v) for k, v in _hmm_metadata.get("state_reg_rates", {}).items()}
    if not rates:
        severity = _normalized_severity(raw_score)
        if severity >= 0.66:
            return 2, "high", severity
        if severity >= 0.33:
            return 1, "medium", severity
        return 0, "low", severity

    ranked = sorted(rates.items(), key=lambda kv: kv[1])
    high_state = ranked[-1][0]
    mid_states = {s for s, _ in ranked[1:-1]} if len(ranked) > 2 else set()
    severity = _normalized_severity(raw_score)

    # Final evaluation: score >= threshold predicts a REG-notice pressure day.
    if raw_score >= threshold or state == high_state:
        return 2, "high", max(severity, 0.85)
    if state in mid_states or raw_score >= float(np.median(list(rates.values()))):
        return 1, "medium", max(severity, 0.45)
    return 0, "low", severity


def predict_hmm(features: dict) -> dict | None:
    """Infer hidden outage-pressure state and score for one district-day observation."""
    _load_hmm()
    if not hmm_available():
        return None

    assert _hmm_metadata is not None
    X = features_to_hmm_vector(features)
    X_scaled = _hmm_scaler.transform(X)

    state = int(_hmm_model.predict(X_scaled, [1])[0])
    raw_score = _state_rate(state)
    risk_idx, risk_label, severity = _score_to_risk(raw_score, state)

    durations: dict = _hmm_metadata.get("state_duration_hours", {})
    duration = float(durations.get(str(state), durations.get(state, 0.0)))
    # District-day table stores 0h on most non-notice days; fall back to live history.
    hist = float(features.get("historical_avg_duration_h", 3.4) or 3.4)
    if duration < 0.5:
        duration = hist if risk_label != "high" else max(hist, 3.4)

    cause = STATE_CAUSES.get(state % len(STATE_CAUSES), "Maintenance")

    return {
        "hmm_state": state,
        "score": severity,
        "raw_reg_rate": raw_score,
        "risk_index": risk_idx,
        "risk_label": risk_label,
        "restoration_hours": round(max(0.5, duration), 2),
        "cause": cause,
        "confidence": severity,
        "model": "hmm_no_reg_v1",
        "evaluation_rows": _hmm_metadata.get("evaluation_rows"),
    }


def hmm_status() -> dict:
    _load_hmm()
    ad = _artifacts_dir()
    return {
        "hmm_no_reg": hmm_available(),
        "artifacts_path": str(ad),
        "metadata": _hmm_metadata,
        "files": [f.name for f in ad.glob("*")] if ad.exists() else [],
        "matches_final_evaluation": bool((_hmm_metadata or {}).get("matches_final_evaluation_table")),
        "evaluation_rows": (_hmm_metadata or {}).get("evaluation_rows"),
    }
