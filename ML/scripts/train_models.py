"""
Train Model A (XGBoost Risk Classifier) and Model B (LSTM Restoration Predictor).
Uses historical outage patterns from your trained model charts.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.metrics import f1_score, mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import LabelEncoder
import xgboost as xgb

ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts"
DATA = Path(__file__).resolve().parents[2] / "data"


def load_or_generate_training_data() -> pd.DataFrame:
    csv_path = DATA / "historical_outages.csv"
    if csv_path.exists():
        return pd.read_csv(csv_path)

    # Synthetic training data calibrated to your dashboard charts
    np.random.seed(42)
    n = 300
    reasons = ["Maintenance", "Extension", "Construction", "Upgrading", "Relocation", "Stringing", "Black Start Test", "Other"]
    reason_weights = [0.59, 0.216, 0.086, 0.036, 0.032, 0.007, 0.022, 0.011]
    districts = ["Gasabo", "Kicukiro", "Nyarugenge", "Gicumbi", "Musanze", "Nyamasheke", "Rubavu", "Kirehe", "Karongi", "Gisagara"]

    records = []
    for i in range(n):
        reason = np.random.choice(reasons, p=reason_weights)
        duration_map = {
            "Stringing": 10.0, "Construction": 8.6, "Upgrading": 6.4,
            "Relocation": 2.9, "Maintenance": 2.8, "Other": 2.5,
            "Black Start Test": 2.0, "Extension": 1.8,
        }
        base_dur = duration_map[reason] + np.random.normal(0, 0.8)
        hour = np.random.randint(0, 24)
        records.append({
            "Duration_Hours": max(0.5, base_dur),
            "Month": np.random.randint(1, 13),
            "Year": np.random.randint(2021, 2027),
            "DayOfWeek": np.random.randint(0, 7),
            "IsWeekend": int(np.random.randint(0, 7) >= 5),
            "StartHour": hour,
            "IsPeakHour": int(17 <= hour <= 21),
            "Multi_District": int(np.random.random() < 0.1),
            "District_Encoded": districts.index(np.random.choice(districts[:3], p=[0.35, 0.35, 0.30])),
            "Reason_Cat_Encoded": reasons.index(reason),
            "reason_category": reason,
            "district": np.random.choice(districts),
            "report_count_1h": np.random.poisson(1),
            "report_count_6h": np.random.poisson(3),
            "rainfall_intensity_mm_h": np.random.exponential(1.5),
            "lightning_probability": np.random.uniform(0, 0.5),
            "wind_speed_kmh": np.random.weibull(2) * 12,
            "temperature_c": 19 + np.random.normal(0, 2),
            "historical_outage_freq_30d": np.random.poisson(2),
            "historical_avg_duration_h": base_dur,
        })

    df = pd.DataFrame(records)
    # 3-tier risk: 0=low, 1=medium, 2=high
    df["risk_level"] = pd.cut(
        df["report_count_6h"] + df["historical_outage_freq_30d"] + df["rainfall_intensity_mm_h"],
        bins=[-1, 3, 7, 100],
        labels=[0, 1, 2],
    ).astype(int)
    df.to_csv(csv_path, index=False)
    return df


def train_xgboost_risk(df: pd.DataFrame) -> dict:
    feature_cols = [
        "report_count_1h", "report_count_6h", "StartHour", "DayOfWeek", "Month",
        "IsWeekend", "IsPeakHour", "rainfall_intensity_mm_h", "lightning_probability",
        "wind_speed_kmh", "temperature_c", "historical_outage_freq_30d",
        "historical_avg_duration_h", "District_Encoded", "Reason_Cat_Encoded",
    ]
    X = df[feature_cols].values
    # Clip to 3-tier (0=low, 1=medium, 2=high) in case an older 4-class CSV is reused.
    y = df["risk_level"].clip(0, 2).values

    model = xgb.XGBClassifier(
        n_estimators=200, max_depth=5, learning_rate=0.1,
        objective="multi:softmax", num_class=3, eval_metric="mlogloss",
    )
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    scores = cross_val_score(model, X, y, cv=cv, scoring="f1_macro")
    model.fit(X, y)

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    model.save_model(str(ARTIFACTS / "xgboost_risk_model.json"))

    metrics = {"macro_f1_cv_mean": float(scores.mean()), "macro_f1_cv_std": float(scores.std())}
    with open(ARTIFACTS / "xgboost_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)
    return metrics


def train_lstm_restoration(df: pd.DataFrame) -> dict:
    try:
        from tensorflow import keras
        from tensorflow.keras import layers
    except ImportError:
        return {"error": "tensorflow not available"}

    feature_cols = ["StartHour", "Reason_Cat_Encoded", "IsPeakHour", "rainfall_intensity_mm_h",
                      "wind_speed_kmh", "temperature_c", "report_count_6h"]
    X = df[feature_cols].values
    y = df["Duration_Hours"].values

    # Reshape for LSTM: (samples, timesteps=4, features)
    timesteps = 4
    n_features = len(feature_cols)
    X_seq = np.tile(X[:, np.newaxis, :], (1, timesteps, 1))

    split = int(0.7 * len(X))
    X_train, X_test = X_seq[:split], X_seq[split:]
    y_train, y_test = y[:split], y[split:]

    model = keras.Sequential([
        layers.LSTM(64, return_sequences=True, input_shape=(timesteps, n_features)),
        layers.LSTM(64),
        layers.Dense(32, activation="relu"),
        layers.Dense(1),
    ])
    model.compile(optimizer="adam", loss="mse", metrics=["mae"])
    model.fit(X_train, y_train, epochs=30, batch_size=16, validation_split=0.15, verbose=0)

    preds = model.predict(X_test, verbose=0).flatten()
    metrics = {
        "r2": float(r2_score(y_test, preds)),
        "rmse": float(np.sqrt(mean_squared_error(y_test, preds))),
        "mae": float(mean_absolute_error(y_test, preds)),
    }
    model.save(str(ARTIFACTS / "lstm_restoration_model.keras"))
    with open(ARTIFACTS / "lstm_metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)
    return metrics


if __name__ == "__main__":
    df = load_or_generate_training_data()
    print("Training XGBoost Risk Classifier...")
    xgb_metrics = train_xgboost_risk(df)
    print(f"XGBoost: {xgb_metrics}")
    print("Training LSTM Restoration Predictor...")
    lstm_metrics = train_lstm_restoration(df)
    print(f"LSTM: {lstm_metrics}")
