"""
Train the No-REG Gaussian HMM from the capstone methodology notebook.

Produces artifacts consumed by Backend/app/services/hmm_service.py:
  - hmm_no_reg_model.pkl
  - hmm_scaler.pkl
  - hmm_metadata.json

If data/rwanda_power_interruptions.xlsx is present, the full notebook pipeline is used.
Otherwise a district-day table is built from data/historical_outages.csv.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
import sys

sys.path.insert(0, str(ROOT / "Backend"))
from app.services.hmm_numpy import GaussianHmmModel
DATA = ROOT / "data"
ARTIFACTS = ROOT / "ML" / "artifacts"
ARTIFACTS.mkdir(parents=True, exist_ok=True)

RANDOM_SEED = 42
N_HMM_STATES = 4
TEST_START_FRACTION = 0.80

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

RWANDA_DISTRICTS = [
    "Bugesera", "Burera", "Gakenke", "Gasabo", "Gatsibo", "Gicumbi", "Gisagara",
    "Huye", "Kamonyi", "Karongi", "Kayonza", "Kicukiro", "Kirehe", "Muhanga",
    "Musanze", "Ngoma", "Ngororero", "Nyabihu", "Nyagatare", "Nyamagabe",
    "Nyamasheke", "Nyanza", "Nyarugenge", "Nyaruguru", "Rubavu", "Ruhango",
    "Rulindo", "Rusizi", "Rutsiro", "Rwamagana",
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


def train_hmm_model(train_df: pd.DataFrame, features: list[str]):
    X_train, lengths_train, train_ordered, scaler = prepare_sequence_matrix(
        train_df, features, scaler=None, fit_scaler=True
    )
    model = GaussianHmmModel(
        n_components=N_HMM_STATES,
        covariance_type="diag",
        n_iter=300,
        random_state=RANDOM_SEED,
        min_covar=1e-3,
    )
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
    """Build a district-day observation table from bundled historical_outages.csv."""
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


def build_obs_from_excel() -> pd.DataFrame:
    """Use notebook observation export if the user placed it under data/."""
    obs_path = DATA / "powermap_observation_table.csv"
    if obs_path.exists():
        obs = pd.read_csv(obs_path)
        obs["date"] = pd.to_datetime(obs["date"], errors="coerce")
        return obs
    raise FileNotFoundError(
        "Place rwanda_power_interruptions.xlsx in data/ and run the notebook, "
        "or export data/powermap_observation_table.csv"
    )


def load_observation_table() -> pd.DataFrame:
    xlsx = DATA / "rwanda_power_interruptions.xlsx"
    obs_csv = DATA / "powermap_observation_table.csv"
    if obs_csv.exists():
        return build_obs_from_excel()
    if xlsx.exists():
        raise FileNotFoundError(
            "Excel found but observation CSV missing. Run the HMM notebook to produce "
            "data/powermap_observation_table.csv, or delete the xlsx to use historical_outages.csv"
        )
    return build_obs_from_historical_csv()


def state_duration_map(train_states: pd.DataFrame) -> dict[int, float]:
    if "mean_duration_hours" not in train_states.columns:
        return {i: 3.4 for i in range(N_HMM_STATES)}
    return (
        train_states.groupby("hmm_state")["mean_duration_hours"]
        .mean()
        .to_dict()
    )


def main():
    np.random.seed(RANDOM_SEED)
    obs_df = load_observation_table()
    for col in NO_REG_FEATURES:
        if col not in obs_df.columns:
            obs_df[col] = 0.0
        obs_df[col] = pd.to_numeric(obs_df[col], errors="coerce").fillna(0.0)

    if "reg_notice" not in obs_df.columns:
        obs_df["reg_notice"] = 0

    obs_df = obs_df.sort_values(["date", "district"]).reset_index(drop=True)
    all_dates = sorted(obs_df["date"].unique())
    split_index = max(1, int(len(all_dates) * TEST_START_FRACTION))
    split_date = pd.Timestamp(all_dates[split_index])
    train_mask = obs_df["date"] < split_date
    test_mask = obs_df["date"] >= split_date

    train_df = obs_df.loc[train_mask].copy()
    test_df = obs_df.loc[test_mask].copy()

    model, scaler, train_states = train_hmm_model(train_df, NO_REG_FEATURES)
    test_states = predict_hmm_states(model, scaler, test_df, NO_REG_FEATURES)

    state_reg_rates = train_states.groupby("hmm_state")["reg_notice"].mean().to_dict()
    global_rate = float(train_df["reg_notice"].mean()) if len(train_df) else 0.05
    state_reg_rates = {int(k): float(v) for k, v in state_reg_rates.items()}

    train_states["hmm_no_reg_score"] = train_states["hmm_state"].map(state_reg_rates).fillna(global_rate)
    test_states["hmm_no_reg_score"] = test_states["hmm_state"].map(state_reg_rates).fillna(global_rate)

    threshold, train_f1 = optimize_threshold(train_states["reg_notice"], train_states["hmm_no_reg_score"])

    state_durations = {int(k): float(v) for k, v in state_duration_map(train_states).items()}

    joblib.dump(scaler, ARTIFACTS / "hmm_scaler.pkl")

    params = model.to_dict()
    (ARTIFACTS / "hmm_params.json").write_text(json.dumps(params, indent=2), encoding="utf-8")

    metadata = {
        "model_type": "gaussian_hmm_no_reg",
        "n_states": N_HMM_STATES,
        "features": NO_REG_FEATURES,
        "state_reg_rates": state_reg_rates,
        "global_reg_rate": global_rate,
        "score_threshold": threshold,
        "train_f1": train_f1,
        "state_duration_hours": state_durations,
        "split_date": str(split_date.date()),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
    }
    (ARTIFACTS / "hmm_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"[OK] HMM trained — states={N_HMM_STATES}, threshold={threshold:.4f}, train F1={train_f1:.4f}")
    print(f"[OK] Artifacts saved to {ARTIFACTS}")
    print("State REG notice rates:", state_reg_rates)


if __name__ == "__main__":
    main()
