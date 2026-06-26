"""ML inference — XGBoost risk classifier, LSTM/RF restoration predictor (FR-06, FR-08)."""

from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np

from app.core.config import settings
from app.services.heuristic_service import compute_risk_level, predict_restoration_hours

_rf_model = None
_xgb_cause_model = None
_xgb_risk_model = None
_lstm_model = None
_le_district = None
_le_reason = None
_metadata = None

RISK_LABELS = {0: "low", 1: "medium", 2: "high"}
LSTM_FEATURES = [
    "time_of_day_hour", "reason_encoded", "is_peak_hour",
    "rainfall_intensity_mm_h", "wind_speed_kmh", "temperature_c", "report_count_6h",
]
XGB_RISK_FEATURES = [
    "report_count_1h", "report_count_6h", "time_of_day_hour", "day_of_week", "month",
    "is_weekend", "is_peak_hour", "rainfall_intensity_mm_h", "lightning_probability",
    "wind_speed_kmh", "temperature_c", "historical_outage_freq_30d",
    "historical_avg_duration_h", "district_encoded", "reason_encoded",
]


def _artifacts_dir() -> Path:
    return Path(settings.ml_artifacts_path)


def _load_artifacts():
    global _rf_model, _xgb_cause_model, _xgb_risk_model, _lstm_model
    global _le_district, _le_reason, _metadata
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


def _encode_district(district: str) -> int:
    _load_artifacts()
    if _le_district is None:
        districts = ["Gasabo", "Kicukiro", "Nyarugenge", "Gicumbi", "Musanze"]
        return districts.index(district) if district in districts else 0
    try:
        return int(_le_district.transform([district])[0])
    except ValueError:
        return 0


def _encode_reason(reason: str) -> int:
    _load_artifacts()
    reasons = ["Maintenance", "Extension", "Construction", "Upgrading", "Relocation", "Stringing", "Black Start Test", "Other"]
    if _le_reason is None:
        return reasons.index(reason) if reason in reasons else 0
    try:
        return int(_le_reason.transform([reason])[0])
    except ValueError:
        return 0


def features_to_risk_vector(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> np.ndarray:
    return np.array([[
        features.get("report_count_1h", 0),
        features.get("report_count_6h", 0),
        features.get("time_of_day_hour", 12),
        features.get("day_of_week", 0),
        features.get("month", 1),
        features.get("is_weekend", 0),
        features.get("is_peak_hour", 0),
        features.get("rainfall_intensity_mm_h", 0),
        features.get("lightning_probability", 0),
        features.get("wind_speed_kmh", 12),
        features.get("temperature_c", 19),
        features.get("historical_outage_freq_30d", 0),
        features.get("historical_avg_duration_h", 3.4),
        _encode_district(district),
        _encode_reason(reason),
    ]])


def features_to_lstm_sequence(features: dict, reason: str = "Maintenance") -> np.ndarray:
    row = [
        features.get("time_of_day_hour", 12),
        _encode_reason(reason),
        features.get("is_peak_hour", 0),
        features.get("rainfall_intensity_mm_h", 0),
        features.get("wind_speed_kmh", 12),
        features.get("temperature_c", 19),
        features.get("report_count_6h", 0),
    ]
    seq = np.tile(np.array(row, dtype=np.float32), (4, 1))
    return seq.reshape(1, 4, len(row))


def features_to_regression_vector(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> np.ndarray:
    now = datetime.now(timezone.utc)
    return np.array([[

        features.get("month", now.month),

        features.get("year", now.year),

        features.get("day_of_week", now.weekday()),

        features.get("is_weekend", 1 if now.weekday() >= 5 else 0),

        features.get("time_of_day_hour", now.hour),

        features.get("is_peak_hour", features.get("time_of_day_hour", now.hour) in (7, 8, 9, 17, 18, 19)),

        _encode_district(district),

        features.get("multi_district", 0),

        _encode_reason(reason),

    ]])





def features_to_classification_vector(features: dict, district: str = "Gasabo", duration: float = 3.0) -> np.ndarray:

    now = datetime.now(timezone.utc)

    return np.array([[

        features.get("month", now.month),

        features.get("year", now.year),

        features.get("day_of_week", now.weekday()),

        features.get("time_of_day_hour", now.hour),

        _encode_district(district),

        duration,

        features.get("multi_district", 0),

    ]])





def predict_risk(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> tuple[int, float, str]:

    _load_artifacts()

    if _xgb_risk_model is not None:

        X = features_to_risk_vector(features, district, reason)

        pred = int(_xgb_risk_model.predict(X)[0])

        proba = _xgb_risk_model.predict_proba(X)[0]

        return pred, float(max(proba)), RISK_LABELS.get(pred, "low")

    level, score, label = compute_risk_level(features)

    return level, score, label





def predict_risk_severity(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> float:

    """Continuous risk severity in [0, 1] used to rank sectors against each other.

    Uses the model's class probabilities when available (weighting higher classes

    more heavily), otherwise falls back to the heuristic's normalized score."""

    _load_artifacts()

    if _xgb_risk_model is not None:

        X = features_to_risk_vector(features, district, reason)

        proba = _xgb_risk_model.predict_proba(X)[0]

        # Weight classes: low=0, medium=0.5, high=1.0 (+ critical=1.0 if model has 4).

        weights = [0.0, 0.5, 1.0, 1.0][: len(proba)]

        return float(sum(p * w for p, w in zip(proba, weights)))

    _, score, _ = compute_risk_level(features)

    return float(score)


def predict_restoration(features: dict, district: str = "Gasabo", reason: str = "Maintenance") -> float:

    _load_artifacts()

    if _lstm_model is not None:

        X = features_to_lstm_sequence(features, reason)

        pred = float(_lstm_model.predict(X, verbose=0)[0][0])

        return round(max(0.5, pred), 2)

    if _rf_model is not None:

        X = features_to_regression_vector(features, district, reason)

        pred = float(_rf_model.predict(X)[0])

        return round(max(0.5, pred), 2)

    return predict_restoration_hours(features, reason)





def predict_cause(features: dict, district: str = "Gasabo", duration: float = 3.0) -> dict:

    _load_artifacts()

    if _xgb_cause_model is None or _le_reason is None:

        return {"cause": "Maintenance", "confidence": 0.0, "model": "heuristic"}



    X = features_to_classification_vector(features, district, duration)

    pred_idx = int(_xgb_cause_model.predict(X)[0])

    proba = _xgb_cause_model.predict_proba(X)[0]

    cause = _le_reason.inverse_transform([pred_idx])[0]

    return {

        "cause": cause,

        "confidence": float(max(proba)),

        "model": "xgboost_notebook",

        "all_probs": {cls: float(p) for cls, p in zip(_le_reason.classes_, proba)},

    }





def models_loaded() -> dict:

    _load_artifacts()

    ad = _artifacts_dir()

    return {

        "rf_regressor": _rf_model is not None,

        "xgboost_risk": _xgb_risk_model is not None,

        "xgboost_cause": _xgb_cause_model is not None,

        "lstm_restoration": _lstm_model is not None,

        "artifacts_path": str(ad),

        "files": [f.name for f in ad.glob("*")] if ad.exists() else [],

    }


