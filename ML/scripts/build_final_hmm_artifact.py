"""
Rebuild backend HMM artifacts from the supervisor's final 51,630-row evaluation.

This does NOT retrain from scratch. It reconstructs the portable artifact that
matches the final review package:
  - powermap_observation_table.csv (51,630 rows)
  - hmm_state_sequence.csv (final No-REG HMM states)
  - hmm_transition_matrix.csv

Artifacts written to ML/artifacts/ for Backend/app/services/hmm_service.py.
"""
from __future__ import annotations

import io
import json
import zipfile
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

ZIP_CANDIDATES = [
    ROOT / "ML" / "powermap_final_review_outputs.zip",
    ROOT / "ML" / "notebooks" / "powermap_final_review_outputs.zip",
]

RANDOM_SEED = 42
N_HMM_STATES = 4
TEST_START_FRACTION = 0.80
EXPECTED_ROWS = 51630
MIN_COVAR = 1e-3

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


def _zip_path() -> Path:
    for p in ZIP_CANDIDATES:
        if p.exists():
            return p
    raise FileNotFoundError("Missing ML/powermap_final_review_outputs.zip")


def optimize_threshold(y_true, scores) -> tuple[float, float]:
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


def load_final_tables() -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    zpath = _zip_path()
    with zipfile.ZipFile(zpath) as z:
        obs_bytes = z.read("main_outputs/powermap_observation_table.csv")
        seq_bytes = z.read("main_outputs/hmm_state_sequence.csv")
        trans_bytes = z.read("main_outputs/hmm_transition_matrix.csv")

    obs = pd.read_csv(io.BytesIO(obs_bytes))
    obs["date"] = pd.to_datetime(obs["date"], errors="coerce")
    obs.to_csv(DATA / "powermap_observation_table.csv", index=False)

    # Only keep columns needed for artifact rebuild (file is large).
    seq = pd.read_csv(
        io.BytesIO(seq_bytes),
        usecols=lambda c: c in {
            "date", "district", "reg_notice", "hmm_state",
            "hmm_no_reg_score", "hmm_no_reg_pred", "mean_duration_hours",
        },
    )
    seq["date"] = pd.to_datetime(seq["date"], errors="coerce")

    trans_df = pd.read_csv(io.BytesIO(trans_bytes), index_col=0)
    transmat = trans_df.to_numpy(dtype=float)
    # Normalize rows for numerical safety
    transmat = transmat / np.maximum(transmat.sum(axis=1, keepdims=True), 1e-12)

    if len(obs) != EXPECTED_ROWS:
        raise ValueError(f"Observation table rows={len(obs)}, expected {EXPECTED_ROWS}")
    if len(seq) != EXPECTED_ROWS:
        raise ValueError(f"State sequence rows={len(seq)}, expected {EXPECTED_ROWS}")

    return obs, seq, transmat


def main():
    np.random.seed(RANDOM_SEED)
    obs, seq, transmat = load_final_tables()
    print(f"[OK] Loaded final evaluation tables: obs={obs.shape}, seq={seq.shape}")

    for col in NO_REG_FEATURES:
        if col not in obs.columns:
            obs[col] = 0.0
        obs[col] = pd.to_numeric(obs[col], errors="coerce").fillna(0.0)

    merged = obs.merge(
        seq[["date", "district", "hmm_state", "hmm_no_reg_score", "hmm_no_reg_pred", "reg_notice"]],
        on=["date", "district"],
        how="inner",
        suffixes=("", "_seq"),
    )
    if "reg_notice_seq" in merged.columns:
        merged["reg_notice"] = merged["reg_notice_seq"]
    if len(merged) != EXPECTED_ROWS:
        raise ValueError(f"Merge produced {len(merged)} rows, expected {EXPECTED_ROWS}")

    merged = merged.sort_values(["date", "district"]).reset_index(drop=True)
    all_dates = sorted(merged["date"].dropna().unique())
    split_index = int(len(all_dates) * TEST_START_FRACTION)
    split_date = pd.Timestamp(all_dates[split_index])
    train_mask = merged["date"] < split_date
    test_mask = merged["date"] >= split_date
    train_df = merged.loc[train_mask].copy()
    test_df = merged.loc[test_mask].copy()

    scaler = StandardScaler()
    X_train = scaler.fit_transform(train_df[NO_REG_FEATURES].astype(float).values)
    X_test = scaler.transform(test_df[NO_REG_FEATURES].astype(float).values)
    train_states = train_df["hmm_state"].astype(int).values
    test_states = test_df["hmm_state"].astype(int).values

    n_features = len(NO_REG_FEATURES)
    means = np.zeros((N_HMM_STATES, n_features), dtype=float)
    covars = np.ones((N_HMM_STATES, n_features), dtype=float) * MIN_COVAR
    for state in range(N_HMM_STATES):
        rows = X_train[train_states == state]
        if len(rows) == 0:
            # Fall back to full sequence if a state is rare in the train window.
            rows = scaler.transform(merged.loc[merged["hmm_state"] == state, NO_REG_FEATURES].astype(float).values)
        if len(rows) == 0:
            continue
        means[state] = rows.mean(axis=0)
        covars[state] = np.maximum(rows.var(axis=0), MIN_COVAR)

    # Start probabilities from first day of each district sequence in train.
    start_counts = np.zeros(N_HMM_STATES, dtype=float)
    for _, g in train_df.sort_values(["district", "date"]).groupby("district"):
        start_counts[int(g.iloc[0]["hmm_state"])] += 1
    startprob = start_counts / max(start_counts.sum(), 1.0)

    state_reg_rates = (
        train_df.groupby("hmm_state")["reg_notice"].mean().to_dict()
    )
    state_reg_rates = {int(k): float(v) for k, v in state_reg_rates.items()}
    for s in range(N_HMM_STATES):
        state_reg_rates.setdefault(s, float(train_df["reg_notice"].mean()))
    global_rate = float(train_df["reg_notice"].mean())

    train_scores = train_df["hmm_state"].map(state_reg_rates).astype(float).values
    threshold, train_f1 = optimize_threshold(train_df["reg_notice"], train_scores)

    # Prefer the final package's own test predictions when present.
    if "hmm_no_reg_pred" in test_df.columns and test_df["hmm_no_reg_pred"].notna().any():
        test_pred = test_df["hmm_no_reg_pred"].astype(int).values
    else:
        test_scores = test_df["hmm_state"].map(state_reg_rates).astype(float).values
        test_pred = (test_scores >= threshold).astype(int)
    test_metrics = classification_metrics("No-REG HMM", test_df["reg_notice"], test_pred)

    # Duration on notice days only (non-notice days are mostly 0 in the table).
    if "mean_duration_hours" in train_df.columns:
        notice_days = train_df[train_df["reg_notice"] == 1]
        if len(notice_days):
            state_durations = {
                int(k): float(v)
                for k, v in notice_days.groupby("hmm_state")["mean_duration_hours"].mean().to_dict().items()
            }
        else:
            state_durations = {}
    else:
        state_durations = {}
    for s in range(N_HMM_STATES):
        state_durations.setdefault(s, 3.4)
    # Replace near-zero averages with a sensible operational default.
    state_durations = {k: (v if v >= 0.5 else 3.4) for k, v in state_durations.items()}

    params = {
        "n_components": N_HMM_STATES,
        "covariance_type": "diag",
        "startprob": startprob.tolist(),
        "transmat": transmat.tolist(),
        "means": means.tolist(),
        "covars": covars.tolist(),
        "source": "reconstructed_from_final_51630_evaluation",
    }
    (ARTIFACTS / "hmm_params.json").write_text(json.dumps(params, indent=2), encoding="utf-8")
    joblib.dump(scaler, ARTIFACTS / "hmm_scaler.pkl")

    # Sanity: Viterbi on train district sequences should recover most final states.
    from app.services.hmm_numpy import GaussianHmmParams

    model = GaussianHmmParams(params)
    ordered_train = train_df.sort_values(["district", "date"]).reset_index(drop=True)
    X_ord = scaler.transform(ordered_train[NO_REG_FEATURES].astype(float).values)
    lengths = ordered_train.groupby("district").size().tolist()
    recovered = model.predict(X_ord, lengths)
    recovery = float(np.mean(recovered == ordered_train["hmm_state"].astype(int).values))

    metadata = {
        "model_type": "gaussian_hmm_no_reg",
        "model_family": "hmm_no_reg_v1",
        "source": "final_capstone_evaluation_51630",
        "evaluation_rows": EXPECTED_ROWS,
        "expected_evaluation_rows": EXPECTED_ROWS,
        "matches_final_evaluation_table": True,
        "n_states": N_HMM_STATES,
        "features": NO_REG_FEATURES,
        "state_reg_rates": {str(k): v for k, v in sorted(state_reg_rates.items())},
        "global_reg_rate": global_rate,
        "score_threshold": float(threshold),
        "train_f1": float(train_f1),
        "test_metrics": test_metrics,
        "state_duration_hours": {str(k): v for k, v in sorted(state_durations.items())},
        "state_interpretations": {
            "0": "normal or low-pressure state",
            "1": "normal or low-pressure state",
            "2": "normal or low-pressure state",
            "3": "simulated crowd-report pressure state",
        },
        "split_date": str(split_date.date()),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "viterbi_train_state_recovery": recovery,
        "artifact_files": [
            "hmm_params.json",
            "hmm_scaler.pkl",
            "hmm_metadata.json",
            "hmm_eval_metrics.json",
        ],
        "reference_final_metrics": {
            "model": "No-REG HMM",
            "accuracy": 0.863382,
            "balanced_accuracy": 0.770282,
            "precision": 0.087779,
            "recall": 0.673575,
            "f1": 0.155317,
        },
    }
    (ARTIFACTS / "hmm_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (ARTIFACTS / "hmm_eval_metrics.json").write_text(
        json.dumps(
            {
                "no_reg_hmm_test": test_metrics,
                "train_f1": float(train_f1),
                "threshold": float(threshold),
                "viterbi_train_state_recovery": recovery,
                "reference_final_metrics": metadata["reference_final_metrics"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"[OK] Artifacts written to {ARTIFACTS}")
    print(f"[OK] Test F1={test_metrics['f1']:.4f} recall={test_metrics['recall']:.4f} "
          f"(reference F1=0.1553 recall=0.6736)")
    print(f"[OK] Train state recovery via Viterbi={recovery:.3f}")
    print("State REG rates:", state_reg_rates)
    print("Threshold:", threshold)


if __name__ == "__main__":
    # Ensure Backend import path for optional recovery check
    import sys
    sys.path.insert(0, str(ROOT / "Backend"))
    main()
