"""Reproducible standalone training script: PS-002 Bed Demand Forecasting.

Trains Ridge Regression vs Persistence Baseline on a deterministic 90-day synthetic
hospital ICU occupancy series using a STRICT chronological split (no shuffle).
Training runs separately from application startup.
"""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "models"


def generate_synthetic_icu_series(days: int = 90, seed: int = 2026) -> list[dict]:
    rng = np.random.default_rng(seed)
    capacity = 16
    occ = 11.0
    rows: list[dict] = []
    for d in range(days):
        dow = d % 7
        weekend_dip = -0.8 if dow in (5, 6) else 0.4
        planned = int(max(0, round(rng.poisson(1.8 if dow not in (5, 6) else 0.8))))
        emerg = int(max(0, round(rng.poisson(1.6))))
        disch = int(max(0, round(rng.poisson(2.4))))
        next_occ = int(np.clip(round(occ + 0.35 * (planned + emerg - disch) + weekend_dip * 0.4 + rng.normal(0, 0.7)), 6, capacity))
        rows.append(
            {
                "day": d,
                "dow": dow,
                "current_occ": int(round(occ)),
                "planned_adm": planned,
                "emergencies": emerg,
                "expected_disch": disch,
                "next_day_occ": next_occ,
            }
        )
        occ = float(next_occ)
    return rows


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    rows = generate_synthetic_icu_series(days=90, seed=2026)
    X = np.array([[r["current_occ"], r["planned_adm"], r["emergencies"], r["expected_disch"], 1.0 if r["dow"] in (5, 6) else 0.0] for r in rows], dtype=float)
    y = np.array([r["next_day_occ"] for r in rows], dtype=float)

    split_idx = 60  # strict chronological split: train days 0..59, test days 60..89
    X_train, y_train = X[:split_idx], y[:split_idx]
    X_test, y_test = X[split_idx:], y[split_idx:]

    # Persistence baseline: tomorrow == today
    y_persist = X_test[:, 0]
    persist_mae = float(mean_absolute_error(y_test, y_persist))
    persist_rmse = float(root_mean_squared_error(y_test, y_persist))

    model = Ridge(alpha=1.0, random_state=2026)
    model.fit(X_train, y_train)
    y_pred = np.clip(model.predict(X_test), 0, 16)
    ridge_mae = float(mean_absolute_error(y_test, y_pred))
    ridge_rmse = float(root_mean_squared_error(y_test, y_pred))

    model_path = MODELS_DIR / "bed_forecast_ridge.joblib"
    joblib.dump(
        {
            "model": model,
            "feature_names": ["current_occ", "planned_adm", "emergencies", "expected_disch", "is_weekend"],
            "capacity": 16,
            "seed": 2026,
        },
        model_path,
    )

    metrics = {
        "model_id": "ps002-bed-forecast-ridge-v1",
        "dataset": "Synthetic 90-day ICU occupancy series (deterministic seed=2026, NOT real hospital data)",
        "split": {"method": "chronological_no_shuffle", "train_n": int(len(y_train)), "test_n": int(len(y_test))},
        "persistence_baseline": {"mae": round(persist_mae, 4), "rmse": round(persist_rmse, 4)},
        "ridge_model": {"mae": round(ridge_mae, 4), "rmse": round(ridge_rmse, 4)},
        "series": [
            {"day": int(rows[split_idx + i]["day"]), "actual": float(y_test[i]), "persistence": float(y_persist[i]), "ridge_pred": round(float(y_pred[i]), 2)}
            for i in range(len(y_test))
        ],
        "artifact_path": "models/bed_forecast_ridge.joblib",
        "limitations": [
            "Trained purely on synthetic stationary data — does not prove real-world hospital forecasting accuracy.",
            "Forecast values are distinct from authoritative live DB bed counts.",
        ],
    }
    (MODELS_DIR / "bed_forecast_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print("Saved bed forecast model & metrics:", json.dumps(metrics["ridge_model"]))


if __name__ == "__main__":
    main()
