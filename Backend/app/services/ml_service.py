"""ML inference — HMM outage-pressure model (primary) with heuristic fallback."""

from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np

from app.core.config import settings
from app.services.heuristic_service import compute_risk_level, predict_restoration_hours
from app.services.hmm_service import hmm_available, hmm_status, predict_hmm

_rf_model = None
_xgb_cause_model = None
_xgb_risk_model = None
_lstm_model = None
_le_district = None
_le_reason = None
_metadata = None

RISK_LABELS = {0: "low", 1: "medium", 2: "high"}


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


def _load_legacy_artifacts():
    """Load legacy XGBoost/LSTM artifacts only when HMM is unavailable."""
    global _rf_model, _xgb_cause_model, _xgb_risk_model, _lstm_model
    global _le_district, _le_reason, _metadata
    if hmm_available():
        return
    ad = _artifacts_dir()
    if _rf_model is None and (ad / "model_rf_regressor.pkl").exists():
        _rf_model = joblib.load(ad / "model_rf_regressor.pkl")
    if _xgb_cause_model is None and (ad / "model_xgb_classifier.pkl").exists():
        _xgb_cause_model = joblib.load(ad / "model_xgb_classifier.pkl")
    if _xgb_risk_model is None and (ad / "xgboost_risk_model.json").exists():
        import xgboost as xgb
        model = xgb.XGBClassifier()
        model.load_model(str(ad / "xgboost_risk_model.json"))
        _xgb_risk_model = model
    if _lstm_model is None and (ad / "lstm_restoration_model.keras").exists():
        try:
            from tensorflow import keras
            _lstm_model = keras.models.load_model(str(ad / "lstm_restoration_model.keras"))
        except Exception:
            _lstm_model = None
    if _le_district is None and (ad / "le_district.pkl").exists():
        _le_district = joblib.load(ad / "le_district.pkl")
    if _le_reason is None and (ad / "le_reason.pkl").exists():
        _le_reason = joblib.load(ad / "le_reason.pkl")
    if _metadata is None and (ad / "model_metadata.pkl").exists():
        _metadata = joblib.load(ad / "model_metadata.pkl")


def predict_risk(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> tuple[int, float, str]:
    hmm = predict_hmm(features)
    if hmm:
        return hmm["risk_index"], hmm["score"], hmm["risk_label"]
    level, score, label = compute_risk_level(features)
    return level, score, label


def predict_risk_severity(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> float:
    hmm = predict_hmm(features)
    if hmm:
        return hmm["score"]
    _, score, _ = compute_risk_level(features)
    return float(score)


def predict_restoration(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> float:
    hmm = predict_hmm(features)
    if hmm:
        return hmm["restoration_hours"]
    return predict_restoration_hours(features, reason)


def predict_cause(features: dict, district: str = "Gasabo", duration: float = 3.0) -> dict:
    hmm = predict_hmm(features)
    if hmm:
        return {
            "cause": hmm["cause"],
            "confidence": hmm["confidence"],
            "model": hmm["model"],
            "hmm_state": hmm["hmm_state"],
        }
    return {"cause": "Maintenance", "confidence": 0.0, "model": "heuristic"}


def models_loaded() -> dict:
    status = hmm_status()
    if status["hmm_no_reg"]:
        meta = status.get("metadata") or {}
        return {
            "hmm_no_reg": True,
            "model_family": "hmm_no_reg_v1",
            "n_states": meta.get("n_states"),
            "evaluation_rows": meta.get("evaluation_rows"),
            "matches_final_evaluation": bool(meta.get("matches_final_evaluation_table")),
            "test_f1": (meta.get("test_metrics") or {}).get("f1"),
            "source": meta.get("source"),
            "artifacts_path": status["artifacts_path"],
            "files": status["files"],
        }
    _load_legacy_artifacts()
    ad = _artifacts_dir()
    return {
        "hmm_no_reg": False,
        "model_family": "legacy_xgboost_lstm",
        "rf_regressor": _rf_model is not None,
        "xgboost_risk": _xgb_risk_model is not None,
        "xgboost_cause": _xgb_cause_model is not None,
        "lstm_restoration": _lstm_model is not None,
        "artifacts_path": str(ad),
        "files": [f.name for f in ad.glob("*")] if ad.exists() else [],
    }
