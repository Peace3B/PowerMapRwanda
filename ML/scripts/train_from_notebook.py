"""
Train models from Peace3B/powermap_rw notebook pipeline.
Place rwanda_power_interruptions.xlsx in data/ before running.

Source: https://github.com/Peace3B/powermap_rw
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import classification_report, mean_absolute_error, r2_score
from sklearn.model_selection import GridSearchCV, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

try:
    from xgboost import XGBClassifier
except ImportError:
    XGBClassifier = None

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
ARTIFACTS = ROOT / "ml" / "artifacts"

FEATURES_REGRESSION = [
    "Month", "Year", "DayOfWeek", "IsWeekend",
    "StartHour", "IsPeakHour", "District_Encoded",
    "Multi_District", "Reason_Cat_Encoded",
]
FEATURES_CLASSIFICATION = [
    "Month", "Year", "DayOfWeek", "StartHour",
    "District_Encoded", "Duration_Hours", "Multi_District",
]


def parse_duration(time_str):
    try:
        parts = str(time_str).split(" - ")
        if len(parts) != 2:
            return np.nan
        start = pd.to_datetime(parts[0].strip(), format="%I:%M %p")
        end = pd.to_datetime(parts[1].strip(), format="%I:%M %p")
        diff = (end - start).total_seconds() / 3600
        return diff + 24 if diff < 0 else diff
    except Exception:
        return np.nan


def parse_start_hour(time_str):
    try:
        return pd.to_datetime(str(time_str).split(" - ")[0].strip(), format="%I:%M %p").hour
    except Exception:
        return np.nan


def categorize_reason(reason):
    r = str(reason).lower()
    if "maintenance" in r:
        return "Maintenance"
    if "construction" in r:
        return "Construction"
    if "extension" in r:
        return "Extension"
    if "upgrading" in r or "upgrade" in r:
        return "Upgrading"
    if "relocation" in r:
        return "Relocation"
    if "stringing" in r:
        return "Stringing"
    if "black start" in r or "black test" in r:
        return "Black Start Test"
    return "Other"


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
    df["Duration_Hours"] = df["Time"].apply(parse_duration)
    df["Year"] = df["Date"].dt.year
    df["Month"] = df["Date"].dt.month
    df["DayOfWeek"] = df["Date"].dt.dayofweek
    df["IsWeekend"] = df["DayOfWeek"].isin([5, 6]).astype(int)
    df["StartHour"] = df["Time"].apply(parse_start_hour)
    df["IsPeakHour"] = df["StartHour"].apply(
        lambda h: 1 if pd.notna(h) and (7 <= h <= 9 or 17 <= h <= 19) else 0
    )
    df["District_Primary"] = df["District Affected"].str.split(",").str[0].str.strip()
    df["District_Primary"] = df["District_Primary"].str.split("&").str[0].str.strip()
    df["Multi_District"] = df["District Affected"].str.contains(",|&", na=False).astype(int)
    df["Reason_Category"] = df["Reason"].apply(categorize_reason)

    le_district = LabelEncoder()
    le_reason = LabelEncoder()
    df["District_Encoded"] = le_district.fit_transform(df["District_Primary"].fillna("Unknown"))
    df["Reason_Cat_Encoded"] = le_reason.fit_transform(df["Reason_Category"])
    return df, le_district, le_reason


def load_data() -> tuple[pd.DataFrame, LabelEncoder, LabelEncoder]:
    xlsx = DATA / "rwanda_power_interruptions.xlsx"
    csv = DATA / "rwanda_power_engineered.csv"

    if xlsx.exists():
        df, le_district, le_reason = engineer_features(pd.read_excel(xlsx))
        ARTIFACTS.mkdir(parents=True, exist_ok=True)
        df.to_csv(csv, index=False)
        print(f"Engineered {len(df)} rows from {xlsx.name}")
        return df, le_district, le_reason

    if csv.exists():
        df = pd.read_csv(csv)
        le_district = LabelEncoder().fit(df["District_Primary"].fillna("Unknown"))
        le_reason = LabelEncoder().fit(df["Reason_Category"])
        print(f"Loaded {len(df)} rows from {csv.name}")
        return df, le_district, le_reason

    raise FileNotFoundError(
        f"Place rwanda_power_interruptions.xlsx in {DATA} (from your Colab notebook upload)"
    )


def train():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    df, le_district, le_reason = load_data()
    df = df.dropna(subset=["Duration_Hours", "Reason_Cat_Encoded", "District_Encoded"])
    print(f"Training on {len(df)} rows")

    X_reg = df[FEATURES_REGRESSION]
    y_reg = df["Duration_Hours"]
    X_cls = df[FEATURES_CLASSIFICATION]
    y_cls = df["Reason_Cat_Encoded"]

    X_reg_train, X_reg_test, y_reg_train, y_reg_test = train_test_split(X_reg, y_reg, test_size=0.2, random_state=42)
    X_cls_train, X_cls_test, y_cls_train, y_cls_test = train_test_split(
        X_cls, y_cls, test_size=0.2, random_state=42, stratify=y_cls
    )

    rf_pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("rf", RandomForestRegressor(n_estimators=200, max_depth=10, min_samples_leaf=2, random_state=42, n_jobs=-1)),
    ])
    gs = GridSearchCV(
        rf_pipeline,
        {"rf__n_estimators": [100, 200], "rf__max_depth": [5, 10, None]},
        cv=5,
        scoring="neg_root_mean_squared_error",
        n_jobs=-1,
    )
    gs.fit(X_reg_train, y_reg_train)
    best_rf = gs.best_estimator_
    preds = best_rf.predict(X_reg_test)
    reg_metrics = {
        "r2": float(r2_score(y_reg_test, preds)),
        "mae": float(mean_absolute_error(y_reg_test, preds)),
        "rmse": float(np.sqrt(((y_reg_test - preds) ** 2).mean())),
        "best_params": gs.best_params_,
    }
    joblib.dump(best_rf, ARTIFACTS / "model_rf_regressor.pkl")
    print(f"RF Regressor saved — R²={reg_metrics['r2']:.3f}, RMSE={reg_metrics['rmse']:.2f}h")

    cls_metrics = {}
    if XGBClassifier:
        sample_weights = compute_sample_weight("balanced", y_cls_train)
        xgb_model = XGBClassifier(
            n_estimators=150, max_depth=6, learning_rate=0.1,
            objective="multi:softmax", num_class=y_cls.nunique(),
            random_state=42, n_jobs=-1,
        )
        xgb_model.fit(X_cls_train, y_cls_train, sample_weight=sample_weights, verbose=False)
        cls_preds = xgb_model.predict(X_cls_test)
        cls_metrics = {"report": classification_report(y_cls_test, cls_preds, output_dict=True)}
        joblib.dump(xgb_model, ARTIFACTS / "model_xgb_classifier.pkl")
        print("XGBoost Classifier saved")

    joblib.dump(le_district, ARTIFACTS / "le_district.pkl")
    joblib.dump(le_reason, ARTIFACTS / "le_reason.pkl")
    joblib.dump({
        "features_regression": FEATURES_REGRESSION,
        "features_classification": FEATURES_CLASSIFICATION,
        "reason_classes": list(le_reason.classes_),
        "district_classes": list(le_district.classes_),
    }, ARTIFACTS / "model_metadata.pkl")

    import json
    with open(ARTIFACTS / "training_metrics.json", "w") as f:
        json.dump({"regression": reg_metrics, "classification": cls_metrics}, f, indent=2, default=str)

    # Also copy engineered CSV to data for seeding
    df.to_csv(DATA / "rwanda_power_engineered.csv", index=False)
    df.to_csv(DATA / "historical_outages.csv", index=False)
    print(f"Artifacts saved to {ARTIFACTS}")


if __name__ == "__main__":
    train()
