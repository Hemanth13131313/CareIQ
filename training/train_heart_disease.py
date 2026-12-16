"""Reproducible standalone training script: Research Track B — UCI Heart Disease (id=45).

Source: Official UCI Machine Learning Repository (CC BY 4.0)
URL: https://archive.ics.uci.edu/dataset/45/heart+disease
Compares Logistic Regression (baseline), Random Forest, and MLPClassifier on a
stratified train/test split with preprocessing fitted strictly on training data only.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "datasets" / "uci_heart_disease"
MODELS_DIR = ROOT / "models"

FEATURES = [
    "age",
    "sex",
    "cp",
    "trestbps",
    "chol",
    "fbs",
    "restecg",
    "thalach",
    "exang",
    "oldpeak",
    "slope",
    "ca",
    "thal",
]


def load_cleveland_data(csv_path: Path) -> tuple[np.ndarray, np.ndarray, int]:
    X_rows: list[list[float]] = []
    y_rows: list[int] = []
    missing_cells = 0
    for line in csv_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != 14:
            continue
        vals: list[float] = []
        for p in parts[:13]:
            if p == "?" or p == "":
                vals.append(float("nan"))
                missing_cells += 1
            else:
                vals.append(float(p))
        target_raw = float(parts[13])
        X_rows.append(vals)
        y_rows.append(1 if target_raw > 0 else 0)
    return np.array(X_rows, dtype=float), np.array(y_rows, dtype=int), missing_cells


def eval_clf(pipe: Pipeline, X_test: np.ndarray, y_test: np.ndarray) -> dict:
    probs = pipe.predict_proba(X_test)[:, 1]
    preds = (probs >= 0.5).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, preds, labels=[0, 1]).ravel()
    spec = tn / max(1, tn + fp)
    fpr, tpr, _ = roc_curve(y_test, probs)
    # Downsample curve cleanly for UI rendering
    step = max(1, len(fpr) // 25)
    roc_pts = [{"fpr": round(float(fpr[i]), 3), "tpr": round(float(tpr[i]), 3)} for i in range(0, len(fpr), step)]
    if roc_pts[-1]["fpr"] != 1.0:
        roc_pts.append({"fpr": 1.0, "tpr": 1.0})
    return {
        "precision": round(float(precision_score(y_test, preds, zero_division=0)), 4),
        "sensitivity_recall": round(float(recall_score(y_test, preds, zero_division=0)), 4),
        "specificity": round(float(spec), 4),
        "f1": round(float(f1_score(y_test, preds, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "roc_curve": roc_pts,
    }


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    data_file = DATA_DIR / "processed.cleveland.data"
    if not data_file.is_file():
        zip_path = DATA_DIR / "heart_disease.zip"
        if zip_path.is_file():
            with zipfile.ZipFile(io.BytesIO(zip_path.read_bytes())) as zf:
                zf.extract("processed.cleveland.data", DATA_DIR)
        else:
            raise FileNotFoundError(
                f"Dataset not found at {data_file}. Download official UCI Heart Disease zip first."
            )

    sha256 = hashlib.sha256(data_file.read_bytes()).hexdigest()
    X, y, missing_cells = load_cleveland_data(data_file)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, stratify=y, random_state=42
    )

    models = {
        "logistic_regression": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000, random_state=42)),
        ]),
        "random_forest": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("clf", RandomForestClassifier(n_estimators=200, max_depth=6, random_state=42)),
        ]),
        "mlp_classifier": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", MLPClassifier(hidden_layer_sizes=(32, 16), max_iter=600, random_state=42)),
        ]),
    }

    results = {}
    best_name = ""
    best_auc = -1.0
    for name, pipe in models.items():
        pipe.fit(X_train, y_train)
        m = eval_clf(pipe, X_test, y_test)
        results[name] = m
        if m["roc_auc"] > best_auc:
            best_auc = m["roc_auc"]
            best_name = name

    artifact_path = MODELS_DIR / "heart_disease_best.joblib"
    joblib.dump(
        {
            "model_name": best_name,
            "pipeline": models[best_name],
            "features": FEATURES,
            "dataset_sha256": sha256,
            "seed": 42,
        },
        artifact_path,
    )

    summary = {
        "track": "RES-02 (Research Track B — Tabular Heart Disease Risk Screening Demo)",
        "dataset": {
            "name": "UCI Heart Disease — Cleveland Cohort (id=45)",
            "publisher": "UCI Machine Learning Repository / Hungarian & Cleveland Clinic",
            "url": "https://archive.ics.uci.edu/dataset/45/heart+disease",
            "license": "CC BY 4.0",
            "sha256_processed_cleveland": sha256,
            "n_samples": int(len(y)),
            "n_features": len(FEATURES),
            "positive_class_rate": round(float(y.mean()), 4),
            "missing_cells": int(missing_cells),
        },
        "split": {"method": "stratified_75_25", "random_seed": 42, "train_n": int(len(y_train)), "test_n": int(len(y_test))},
        "models": results,
        "selected_model": best_name,
        "artifact_path": "models/heart_disease_best.joblib",
        "limitations": [
            "Small historical cohort (n=303 Cleveland records) — strictly for academic ML methodology comparison.",
            "NOT validated for clinical diagnosis or patient triage.",
            "CTGAN augmentation experiment was NOT run here because sdv/ctgan is not installed in the CPU-lightweight environment.",
        ],
    }
    (MODELS_DIR / "heart_disease_metrics.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("Trained UCI Heart Disease models. Best:", best_name, "AUC:", best_auc)


if __name__ == "__main__":
    main()
