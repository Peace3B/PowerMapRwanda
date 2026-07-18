"""
Train the No-REG Gaussian HMM from the final capstone evaluation dataset.

Uses data/powermap_observation_table.csv from the supervisor's final review
package (51,630 district-day rows) when available — the same table used for
the evaluated No-REG HMM metrics.

Produces artifacts consumed by Backend/app/services/hmm_service.py:
  - hmm_params.json      (portable params; preferred at runtime)
  - hmm_scaler.pkl
  - hmm_metadata.json
  - hmm_eval_metrics.json
  - hmm_no_reg_model.pkl (optional, if hmmlearn is installed)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
ARTIFACTS = ROOT / "ML" / "artifacts"
ARTIFACTS.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT / "Backend"))

try:
    from hmmlearn.hmm import GaussianHMM as _HmmImpl

    USING_HMMLEARN = True
except ImportError:
    from app.services.hmm_numpy import GaussianHmmModel as _HmmImpl

    USING_HMMLEARN = False

RANDOM_SEED = 42
N_HMM_STATES = 4
TEST_START_FRACTION = 0.80
EXPECTED_EVAL_ROWS = 51630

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


def sequence_lengths_by_district(df: pd.DataFrame) -> list[int]:
    return df.sort_values(["district", "date"]).groupby("district").size().tolist()


def prepare_sequence_matrix(df: pd.DataFrame, features: list[str], scaler=None, fit_scaler=False):
    ordered = df.sort_values(["district", "date"]).copy()
    X = ordered[features].astype(float).values
    if scaler is None:
        scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X) if fit_scaler else scaler.transform(X)
    lengths = sequence_lengths_by_district(ordered)
    return X_scaled, lengths, ordered, scaler


def optimize_threshold(y_true, scores, metric="f1") -> tuple[float, float]:
    y_true = np.asarray(y_true).astype(int)
    scores = np.asarray(scores).astype(float)
    thresholds = np.unique(np.quantile(scores, np.linspace(0, 1, 101)))
    best_t, best_score = float(thresholds[0]), -1.0
    for t in thresholds:
        pred = (scores >= t).astype(int)
        s = f1_score(y_true, pred, zero_division=0)
        if s > best_score:
            best_score = s
            best_t = float(t)
    return best_t, best_score


def classification_metrics(name: str, y_true, y_pred) -> dict:
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "model": name,
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "false_alarm_rate": float(fp / (fp + tn)) if (fp + tn) > 0 else None,
        "miss_rate": float(fn / (fn + tp)) if (fn + tp) > 0 else None,
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def train_hmm_model(train_df: pd.DataFrame, features: list[str]):
    X_train, lengths_train, train_ordered, scaler = prepare_sequence_matrix(
        train_df, features, scaler=None, fit_scaler=True
    )
    kwargs = dict(
        n_components=N_HMM_STATES,
        covariance_type="diag",
        n_iter=300,
        random_state=RANDOM_SEED,
        min_covar=1e-3,
    )
    model = _HmmImpl(**kwargs)
    model.fit(X_train, lengths_train)
    train_states = model.predict(X_train, lengths_train)
    train_ordered = train_ordered.copy()
    train_ordered["hmm_state"] = train_states
    return model, scaler, train_ordered


def predict_hmm_states(model, scaler, df: pd.DataFrame, features: list[str]):
    X, lengths, ordered, _ = prepare_sequence_matrix(df, features, scaler=scaler, fit_scaler=False)
    states = model.predict(X, lengths)
    ordered = ordered.copy()
    ordered["hmm_state"] = states
    return ordered


def _cyclical_time(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["dow_sin"] = np.sin(2 * np.pi * df["day_of_week"] / 7)
    df["dow_cos"] = np.cos(2 * np.pi * df["day_of_week"] / 7)
    return df


def _weather_pressure(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in ["precipitation_sum", "wind_speed_10m_max", "wind_gusts_10m_max"]:
        if col not in df.columns:
            df[col] = 0.0
    q90_precip = df["precipitation_sum"].quantile(0.90) if len(df) else 1.0
    q90_wind = df["wind_speed_10m_max"].quantile(0.90) if len(df) else 1.0
    q90_gust = df["wind_gusts_10m_max"].quantile(0.90) if len(df) else 1.0
    df["heavy_rain_flag"] = (df["precipitation_sum"] >= q90_precip).astype(int)
    df["high_wind_flag"] = (df["wind_speed_10m_max"] >= q90_wind).astype(int)
    df["high_gust_flag"] = (df["wind_gusts_10m_max"] >= q90_gust).astype(int)
    df["weather_pressure_score"] = df[["heavy_rain_flag", "high_wind_flag", "high_gust_flag"]].sum(axis=1)
    return df


def build_obs_from_historical_csv() -> pd.DataFrame:
    """Fallback when the final evaluation observation table is missing."""
    csv_path = DATA / "historical_outages.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing training data: {csv_path}")

    raw = pd.read_csv(csv_path)
    rows: list[dict] = []
    start = pd.Timestamp("2022-01-01")

    for district in sorted(raw["district"].dropna().unique()):
        sub = raw[raw["district"] == district].reset_index(drop=True)
        for i, row in sub.iterrows():
            date = start + pd.Timedelta(days=int(i))
            temp = float(row.get("temperature_c", 19.0))
            rain_h = float(row.get("rainfall_intensity_mm_h", 0.0))
            wind = float(row.get("wind_speed_kmh", 12.0))
            reports_6h = int(row.get("report_count_6h", 0))
            clusters = max(0, int(math.ceil(reports_6h / 3))) if reports_6h else 0
            month = int(row.get("Month", date.month))
            dow = int(row.get("DayOfWeek", date.dayofweek))
            is_weekend = int(row.get("IsWeekend", 1 if dow >= 5 else 0))
            duration = float(row.get("Duration_Hours", row.get("historical_avg_duration_h", 3.0)))
            risk = int(row.get("risk_level", 0))
            reg_notice = 1 if risk >= 2 or duration >= 4.0 else 0

            rows.append({
                "date": date,
                "district": district,
                "reg_notice": reg_notice,
                "temperature_2m_mean": temp,
                "temperature_2m_max": temp + 1.5,
                "temperature_2m_min": temp - 1.5,
                "precipitation_sum": rain_h * 24.0,
                "rain_sum": rain_h * 24.0,
                "wind_speed_10m_max": wind,
                "wind_gusts_10m_max": wind * 1.2,
                "weather_code": 0.0,
                "sim_report_count": reports_6h,
                "sim_cluster_count": clusters,
                "sim_max_cluster_size": max(clusters, reports_6h),
                "sim_report_density_6h": reports_6h / 6.0,
                "month": month,
                "day_of_week": dow,
                "is_weekend": is_weekend,
                "mean_duration_hours": duration,
            })

    obs = pd.DataFrame(rows)
    obs = _cyclical_time(obs)
    obs = _weather_pressure(obs)
    return obs


def load_observation_table() -> pd.DataFrame:
    obs_csv = DATA / "powermap_observation_table.csv"
    if obs_csv.exists():
        obs = pd.read_csv(obs_csv)
        obs["date"] = pd.to_datetime(obs["date"], errors="coerce")
        print(f"[OK] Loaded final evaluation observation table: {obs.shape}")
        if len(obs) != EXPECTED_EVAL_ROWS:
            print(
                f"[WARN] Expected {EXPECTED_EVAL_ROWS} rows (final review package), "
                f"got {len(obs)}. Training will continue with available rows."
            )
        return obs
    print("[WARN] Final observation table missing — falling back to historical_outages.csv")
    return build_obs_from_historical_csv()


def state_duration_map(train_states: pd.DataFrame) -> dict[int, float]:
    if "mean_duration_hours" not in train_states.columns:
        return {i: 3.4 for i in range(N_HMM_STATES)}
    return (
        train_states.groupby("hmm_state")["mean_duration_hours"]
        .mean()
        .to_dict()
    )


def model_to_params(model) -> dict:
    if hasattr(model, "to_dict"):
        return model.to_dict()
    return {
        "n_components": int(model.n_components),
        "covariance_type": "diag",
        "startprob": model.startprob_.tolist(),
        "transmat": model.transmat_.tolist(),
        "means": model.means_.tolist(),
        "covars": np.asarray(model.covars_).tolist(),
    }


def main():
    np.random.seed(RANDOM_SEED)
    print(f"[OK] HMM backend: {'hmmlearn' if USING_HMMLEARN else 'numpy-portable'}")

    obs_df = load_observation_table()
    for col in NO_REG_FEATURES:
        if col not in obs_df.columns:
            obs_df[col] = 0.0
        obs_df[col] = pd.to_numeric(obs_df[col], errors="coerce").fillna(0.0)

    if "reg_notice" not in obs_df.columns:
        obs_df["reg_notice"] = 0

    obs_df = obs_df.sort_values(["date", "district"]).reset_index(drop=True)
    all_dates = sorted(obs_df["date"].dropna().unique())
    split_index = max(1, int(len(all_dates) * TEST_START_FRACTION))
    split_date = pd.Timestamp(all_dates[split_index])
    train_mask = obs_df["date"] < split_date
    test_mask = obs_df["date"] >= split_date

    train_df = obs_df.loc[train_mask].copy()
    test_df = obs_df.loc[test_mask].copy()
    print(f"[OK] Split date={split_date.date()} train={len(train_df)} test={len(test_df)}")

    model, scaler, train_states = train_hmm_model(train_df, NO_REG_FEATURES)
    test_states = predict_hmm_states(model, scaler, test_df, NO_REG_FEATURES)

    state_reg_rates = train_states.groupby("hmm_state")["reg_notice"].mean().to_dict()
    global_rate = float(train_df["reg_notice"].mean()) if len(train_df) else 0.05
    state_reg_rates = {int(k): float(v) for k, v in state_reg_rates.items()}

    train_states["hmm_no_reg_score"] = train_states["hmm_state"].map(state_reg_rates).fillna(global_rate)
    test_states["hmm_no_reg_score"] = test_states["hmm_state"].map(state_reg_rates).fillna(global_rate)

    threshold, train_f1 = optimize_threshold(train_states["reg_notice"], train_states["hmm_no_reg_score"])
    train_states["hmm_no_reg_pred"] = (train_states["hmm_no_reg_score"] >= threshold).astype(int)
    test_states["hmm_no_reg_pred"] = (test_states["hmm_no_reg_score"] >= threshold).astype(int)

    test_metrics = classification_metrics(
        "No-REG HMM",
        test_states["reg_notice"],
        test_states["hmm_no_reg_pred"],
    )
    state_durations = {int(k): float(v) for k, v in state_duration_map(train_states).items()}

    params = model_to_params(model)
    (ARTIFACTS / "hmm_params.json").write_text(json.dumps(params, indent=2), encoding="utf-8")
    joblib.dump(scaler, ARTIFACTS / "hmm_scaler.pkl")
    if USING_HMMLEARN:
        joblib.dump(model, ARTIFACTS / "hmm_no_reg_model.pkl")

    metadata = {
        "model_type": "gaussian_hmm_no_reg",
        "model_family": "hmm_no_reg_v1",
        "source": "final_capstone_evaluation",
        "evaluation_rows": int(len(obs_df)),
        "expected_evaluation_rows": EXPECTED_EVAL_ROWS,
        "matches_final_evaluation_table": int(len(obs_df)) == EXPECTED_EVAL_ROWS,
        "n_states": N_HMM_STATES,
        "features": NO_REG_FEATURES,
        "state_reg_rates": {str(k): v for k, v in state_reg_rates.items()},
        "global_reg_rate": global_rate,
        "score_threshold": threshold,
        "train_f1": float(train_f1),
        "test_metrics": test_metrics,
        "state_duration_hours": {str(k): v for k, v in state_durations.items()},
        "split_date": str(split_date.date()),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "hmm_backend": "hmmlearn" if USING_HMMLEARN else "numpy_portable",
        "artifact_files": [
            "hmm_params.json",
            "hmm_scaler.pkl",
            "hmm_metadata.json",
            "hmm_eval_metrics.json",
        ],
    }
    (ARTIFACTS / "hmm_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (ARTIFACTS / "hmm_eval_metrics.json").write_text(
        json.dumps({"no_reg_hmm_test": test_metrics, "train_f1": float(train_f1), "threshold": threshold}, indent=2),
        encoding="utf-8",
    )

    print(f"[OK] HMM trained — states={N_HMM_STATES}, threshold={threshold:.6f}, train F1={train_f1:.4f}")
    print(f"[OK] Test metrics: F1={test_metrics['f1']:.4f} recall={test_metrics['recall']:.4f} "
          f"bal_acc={test_metrics['balanced_accuracy']:.4f}")
    print(f"[OK] Artifacts saved to {ARTIFACTS}")
    print("State REG notice rates:", state_reg_rates)


if __name__ == "__main__":
    main()
