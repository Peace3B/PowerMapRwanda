# No-REG HMM artifact (final evaluation)

The backend uses the **same final evaluation table** as the capstone notebook review package:

| Item | Value |
|------|--------|
| Source zip | `ML/powermap_final_review_outputs.zip` |
| Observation rows | **51,630** district-days |
| Model | No-REG Gaussian HMM (4 states) |
| Reference test F1 | **0.1553** |
| Reference test recall | **0.6736** |

## Rebuild artifacts

```bash
python ML/scripts/build_final_hmm_artifact.py
```

Writes to `ML/artifacts/`:

- `hmm_params.json` — startprob / transmat / means / covars
- `hmm_scaler.pkl` — StandardScaler fitted on the train split
- `hmm_metadata.json` — state REG rates, threshold, test metrics
- `hmm_eval_metrics.json` — evaluation summary

Runtime loading is in `Backend/app/services/hmm_service.py` (no `hmmlearn` required).

## Optional full retrain

If Docker + `hmmlearn` are available:

```bash
python ML/scripts/train_hmm_model.py
```

Prefer `build_final_hmm_artifact.py` so the backend stays aligned with the supervisor’s 51,630-row evaluation outputs.
