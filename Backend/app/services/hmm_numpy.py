"""Portable Gaussian HMM (diag covariance) — training and inference without hmmlearn."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np


def _logsumexp(arr: np.ndarray, axis: int | None = None) -> np.ndarray:
    arr = np.asarray(arr, dtype=float)
    max_val = np.max(arr, axis=axis, keepdims=True)
    stable = np.exp(arr - max_val)
    out = np.log(np.sum(stable, axis=axis, keepdims=True)) + max_val
    return np.squeeze(out, axis=axis) if axis is not None else float(np.squeeze(out))


def _log_gaussian_diag_row(x: np.ndarray, mean: np.ndarray, covar: np.ndarray) -> np.ndarray:
    covar = np.maximum(covar, 1e-6)
    diff = x - mean
    return -0.5 * (np.log(2 * np.pi * covar) + (diff * diff) / covar)


def _log_emissions(x: np.ndarray, means: np.ndarray, covars: np.ndarray) -> np.ndarray:
    n_states = means.shape[0]
    log_b = np.empty((x.shape[0], n_states), dtype=float)
    for state in range(n_states):
        log_b[:, state] = np.sum(_log_gaussian_diag_row(x, means[state], covars[state]))
    return log_b


def _split_sequences(x: np.ndarray, lengths: list[int]) -> list[np.ndarray]:
    sequences: list[np.ndarray] = []
    start = 0
    for length in lengths:
        sequences.append(x[start : start + length])
        start += length
    return sequences


def predict_state(
    x: np.ndarray,
    startprob: np.ndarray,
    means: np.ndarray,
    covars: np.ndarray,
) -> int:
    n_states = means.shape[0]
    log_scores = np.empty(n_states, dtype=float)
    for state in range(n_states):
        log_scores[state] = np.log(max(float(startprob[state]), 1e-300)) + float(
            np.sum(_log_gaussian_diag_row(x, means[state], covars[state]))
        )
    return int(np.argmax(log_scores))


def _viterbi(seq: np.ndarray, startprob: np.ndarray, transmat: np.ndarray, means: np.ndarray, covars: np.ndarray) -> np.ndarray:
    t_len, n_states = seq.shape[0], means.shape[0]
    log_b = _log_emissions(seq, means, covars)
    log_trans = np.log(np.maximum(transmat, 1e-300))
    log_start = np.log(np.maximum(startprob, 1e-300))

    delta = np.zeros((t_len, n_states), dtype=float)
    psi = np.zeros((t_len, n_states), dtype=int)
    delta[0] = log_start + log_b[0]
    for t in range(1, t_len):
        for j in range(n_states):
            scores = delta[t - 1] + log_trans[:, j]
            psi[t, j] = int(np.argmax(scores))
            delta[t, j] = scores[psi[t, j]] + log_b[t, j]

    states = np.zeros(t_len, dtype=int)
    states[-1] = int(np.argmax(delta[-1]))
    for t in range(t_len - 2, -1, -1):
        states[t] = psi[t + 1, states[t + 1]]
    return states


def _forward_backward(
    seq: np.ndarray,
    startprob: np.ndarray,
    transmat: np.ndarray,
    means: np.ndarray,
    covars: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:
    t_len, n_states = seq.shape[0], means.shape[0]
    log_b = _log_emissions(seq, means, covars)
    log_trans = np.log(np.maximum(transmat, 1e-300))
    log_start = np.log(np.maximum(startprob, 1e-300))

    alpha = np.zeros((t_len, n_states), dtype=float)
    alpha[0] = log_start + log_b[0]
    for t in range(1, t_len):
        for j in range(n_states):
            alpha[t, j] = _logsumexp(alpha[t - 1] + log_trans[:, j]) + log_b[t, j]

    beta = np.zeros((t_len, n_states), dtype=float)
    for t in range(t_len - 2, -1, -1):
        for i in range(n_states):
            beta[t, i] = _logsumexp(log_trans[i, :] + log_b[t + 1] + beta[t + 1])

    loglik = _logsumexp(alpha[-1])

    gamma = np.zeros((t_len, n_states), dtype=float)
    for t in range(t_len):
        gamma[t] = np.exp(alpha[t] + beta[t] - loglik)

    xi = np.zeros((t_len - 1, n_states, n_states), dtype=float)
    for t in range(t_len - 1):
        for i in range(n_states):
            for j in range(n_states):
                xi[t, i, j] = np.exp(
                    alpha[t, i] + log_trans[i, j] + log_b[t + 1, j] + beta[t + 1, j] - loglik
                )
    return gamma, xi, float(loglik)


class GaussianHmmModel:
    """Gaussian HMM with diagonal covariances (hmmlearn-compatible surface)."""

    def __init__(
        self,
        n_components: int = 4,
        covariance_type: str = "diag",
        n_iter: int = 300,
        random_state: int = 42,
        min_covar: float = 1e-3,
    ):
        if covariance_type != "diag":
            raise ValueError("Only diag covariance is supported")
        self.n_components = n_components
        self.n_iter = n_iter
        self.random_state = random_state
        self.min_covar = min_covar
        self.startprob_: np.ndarray | None = None
        self.transmat_: np.ndarray | None = None
        self.means_: np.ndarray | None = None
        self.covars_: np.ndarray | None = None

    def _init_params(self, x: np.ndarray, rng: np.random.Generator):
        n_features = x.shape[1]
        k = self.n_components
        indices = rng.choice(len(x), size=k, replace=False)
        self.means_ = x[indices].copy()
        self.covars_ = np.maximum(np.var(x, axis=0), self.min_covar) * np.ones((k, n_features))
        self.startprob_ = np.full(k, 1.0 / k)
        self.transmat_ = np.full((k, k), 1.0 / k)

    def fit(self, x: np.ndarray, lengths: list[int]) -> "GaussianHmmModel":
        x = np.asarray(x, dtype=float)
        sequences = _split_sequences(x, lengths)
        rng = np.random.default_rng(self.random_state)
        self._init_params(x, rng)

        for _ in range(self.n_iter):
            start_acc = np.zeros(self.n_components)
            trans_acc = np.zeros((self.n_components, self.n_components))
            means_num = np.zeros_like(self.means_)
            means_den = np.zeros(self.n_components)
            covars_num = np.zeros_like(self.covars_)
            covars_den = np.zeros(self.n_components)

            for seq in sequences:
                gamma, xi, _ = _forward_backward(seq, self.startprob_, self.transmat_, self.means_, self.covars_)
                start_acc += gamma[0]
                trans_acc += np.sum(xi, axis=0)
                for state in range(self.n_components):
                    w = gamma[:, state]
                    means_num[state] += w @ seq
                    means_den[state] += np.sum(w)
                    diff = seq - self.means_[state]
                    covars_num[state] += w @ (diff * diff)
                    covars_den[state] += np.sum(w)

            self.startprob_ = start_acc / max(np.sum(start_acc), 1e-6)
            row_sums = np.sum(trans_acc, axis=1, keepdims=True)
            self.transmat_ = trans_acc / np.maximum(row_sums, 1e-6)
            self.means_ = means_num / np.maximum(means_den[:, None], 1e-6)
            self.covars_ = np.maximum(covars_num / np.maximum(covars_den[:, None], 1e-6), self.min_covar)

        return self

    def predict(self, x: np.ndarray, lengths: list[int]) -> np.ndarray:
        assert self.means_ is not None
        sequences = _split_sequences(np.asarray(x, dtype=float), lengths)
        states: list[np.ndarray] = []
        for seq in sequences:
            if len(seq) == 1:
                states.append(np.array([predict_state(seq[0], self.startprob_, self.means_, self.covars_)]))
            else:
                states.append(_viterbi(seq, self.startprob_, self.transmat_, self.means_, self.covars_))
        return np.concatenate(states)

    def to_dict(self) -> dict:
        return {
            "n_components": self.n_components,
            "covariance_type": "diag",
            "startprob": self.startprob_.tolist(),
            "transmat": self.transmat_.tolist(),
            "means": self.means_.tolist(),
            "covars": self.covars_.tolist(),
        }


class GaussianHmmParams:
    def __init__(self, payload: dict):
        self.n_components = int(payload["n_components"])
        self.startprob = np.asarray(payload["startprob"], dtype=float)
        self.transmat = np.asarray(payload["transmat"], dtype=float)
        self.means = np.asarray(payload["means"], dtype=float)
        self.covars = np.asarray(payload["covars"], dtype=float)

    def predict(self, x_scaled: np.ndarray, lengths: list[int] | None = None) -> np.ndarray:
        model = GaussianHmmModel(n_components=self.n_components)
        model.startprob_ = self.startprob
        model.transmat_ = self.transmat
        model.means_ = self.means
        model.covars_ = self.covars
        x = np.asarray(x_scaled, dtype=float)
        if lengths is None:
            lengths = [x.shape[0]]
        return model.predict(x, lengths)

    @classmethod
    def from_json_path(cls, path: Path) -> "GaussianHmmParams":
        return cls(json.loads(path.read_text(encoding="utf-8")))
