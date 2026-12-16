"""Single-source-of-truth Active ML Model Loader with Configurable Version Selection & Rollback.

Supports v1, v2, and v3 artifacts cleanly without overwriting or deleting earlier versions.
Never falls back silently to a different version — reports exact active artifact path, version, and SHA-256.
"""

from __future__ import annotations

import hashlib
import json
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import sklearn
from sklearn.exceptions import InconsistentVersionWarning

from app.core.config import get_settings
from app.core.errors import CareIQError


def _models_dir() -> Path:
    return get_settings().models_dir

HEART_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "v1": {
        "version_key": "v1",
        "filename": "heart_disease_best.joblib",
        "metrics_file": "heart_disease_metrics.json",
        "display_name": "UCI Heart Disease RF v1 (Cleveland n=303 single-cohort)",
        "default_threshold": 0.5,
        "limitations": "Trained on n=303 Cleveland records only. External 3-hospital eval showed AUC drop 0.9394→0.8581 & sensitivity 0.4892 at 0.5 threshold.",
    },
    "v2": {
        "version_key": "v2",
        "filename": "heart_disease_v2_multicohort.joblib",
        "metrics_file": "heart_disease_v2_metrics.json",
        "display_name": "UCI Heart Disease LogReg+MissingIndicator v2 (4-cohort n=918)",
        "default_threshold": 0.5,
        "limitations": "Multi-cohort LOHO validated (n=918 unique, zero-cleaned); NOT clinically validated; threshold uncalibrated.",
    },
    "v3": {
        "version_key": "v3",
        "filename": "heart_disease_v3_calibrated.joblib",
        "metrics_file": "heart_disease_v3_metrics.json",
        "display_name": "UCI Heart Disease Calibrated L2 LogReg+MissingIndicator v3 (4-cohort n=918)",
        "default_threshold": 0.5,
        "limitations": "Multi-cohort LOHO calibrated via inner sigmoid CV & nested threshold tuning; historical 1988 UCI data — NOT clinically validated.",
    },
}

BED_MODEL_SPECS: dict[str, dict[str, Any]] = {
    "v1": {
        "version_key": "v1",
        "filename": "bed_forecast_ridge.joblib",
        "metrics_file": "bed_forecast_metrics.json",
        "model_id": "ps002-bed-forecast-ridge-v1",
        "display_name": "PS-002 Bed Demand Ridge v1 (90d synthetic, 60 train)",
        "limitations": "Trained on synthetic 90-day ICU series (seed=2026) — distinct from live DB bed counts.",
    },
    "v2": {
        "version_key": "v2",
        "filename": "bed_forecast_v2_ridge365.joblib",
        "metrics_file": "bed_forecast_v2_metrics.json",
        "model_id": "ps002-bed-forecast-ridge365-v2",
        "display_name": "PS-002 Bed Demand Ridge v2 (365d synthetic TS-CV)",
        "limitations": "Trained on synthetic 365-day ICU series (seed=2026, TimeSeriesSplit MAE 0.4354) — distinct from live DB bed counts.",
    },
}


@lru_cache(maxsize=8)
def _sha256_cached(path_str: str, mtime_ns: int) -> str:
    return hashlib.sha256(Path(path_str).read_bytes()).hexdigest()


@lru_cache(maxsize=8)
def _load_bundle_with_check(path_str: str, mtime_ns: int) -> tuple[Any | None, list[str], str | None]:
    """Load serialized sklearn bundle with controlled error and version-mismatch capture."""
    warn_msgs: list[str] = []
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            bundle = joblib.load(path_str)
        for w in caught:
            if issubclass(w.category, InconsistentVersionWarning) or "version" in str(w.message).lower():
                warn_msgs.append(str(w.message)[:240])
        if not isinstance(bundle, dict):
            return None, warn_msgs, "Serialized model bundle is not a valid dictionary manifest."
        return bundle, warn_msgs, None
    except Exception as exc:
        return None, warn_msgs, f"{type(exc).__name__}: {str(exc)[:220]}"


def _load_bundle_or_raise(art: Path, version_key: str) -> tuple[dict[str, Any], list[str]]:
    if not art.is_file():
        raise CareIQError("MODEL_UNAVAILABLE", f"Configured model artifact missing: models/{art.name}", 503)
    bundle, warn_msgs, err = _load_bundle_with_check(str(art), art.stat().st_mtime_ns)
    if err is not None or bundle is None:
        raise CareIQError(
            "MODEL_INCOMPATIBLE_VERSION",
            f"Model '{version_key}' (models/{art.name}) failed to load safely under scikit-learn {sklearn.__version__}: {err}",
            503,
        )
    if warn_msgs and get_settings().careiq_strict_model_compat:
        raise CareIQError(
            "MODEL_INCOMPATIBLE_VERSION",
            f"Model '{version_key}' (models/{art.name}) raised scikit-learn version mismatch under {sklearn.__version__}: {warn_msgs[0]}",
            503,
        )
    return bundle, warn_msgs


def _safe_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def get_active_heart_spec() -> dict[str, Any]:
    key = (get_settings().careiq_heart_model_version or "v1").strip().lower()
    if key not in HEART_MODEL_SPECS:
        raise CareIQError("INVALID_MODEL_VERSION", f"Unknown CAREIQ_HEART_MODEL_VERSION='{key}'. Allowed: v1, v2, v3.", 422)
    return HEART_MODEL_SPECS[key]


def get_active_bed_spec() -> dict[str, Any]:
    key = (get_settings().careiq_bed_model_version or "v1").strip().lower()
    if key not in BED_MODEL_SPECS:
        raise CareIQError("INVALID_MODEL_VERSION", f"Unknown CAREIQ_BED_MODEL_VERSION='{key}'. Allowed: v1, v2.", 422)
    return BED_MODEL_SPECS[key]


def get_heart_model_info(version_override: str | None = None) -> dict[str, Any]:
    key = (version_override or get_settings().careiq_heart_model_version or "v1").strip().lower()
    if key not in HEART_MODEL_SPECS:
        raise CareIQError("INVALID_MODEL_VERSION", f"Unknown heart model version '{key}'.", 422)
    spec = HEART_MODEL_SPECS[key]
    art = _models_dir() / spec["filename"]
    exists = art.is_file()
    sha = _sha256_cached(str(art), art.stat().st_mtime_ns) if exists else None
    metrics = _safe_json(_models_dir() / spec["metrics_file"])
    compat_ok = False
    compat_warnings: list[str] = []
    load_error: str | None = None
    if exists:
        b, compat_warnings, load_error = _load_bundle_with_check(str(art), art.stat().st_mtime_ns)
        compat_ok = b is not None and load_error is None
    return {
        **spec,
        "artifact_path": f"models/{spec['filename']}",
        "exists": exists,
        "size_bytes": art.stat().st_size if exists else 0,
        "sha256": sha,
        "sklearn_runtime_version": sklearn.__version__,
        "load_compatible": compat_ok,
        "version_warnings": compat_warnings,
        "load_error": load_error,
        "metrics": metrics,
    }


def get_bed_model_info(version_override: str | None = None) -> dict[str, Any]:
    key = (version_override or get_settings().careiq_bed_model_version or "v1").strip().lower()
    if key not in BED_MODEL_SPECS:
        raise CareIQError("INVALID_MODEL_VERSION", f"Unknown bed model version '{key}'.", 422)
    spec = BED_MODEL_SPECS[key]
    art = _models_dir() / spec["filename"]
    exists = art.is_file()
    sha = _sha256_cached(str(art), art.stat().st_mtime_ns) if exists else None
    metrics = _safe_json(_models_dir() / spec["metrics_file"])
    compat_ok = False
    compat_warnings: list[str] = []
    load_error: str | None = None
    if exists:
        b, compat_warnings, load_error = _load_bundle_with_check(str(art), art.stat().st_mtime_ns)
        compat_ok = b is not None and load_error is None
    return {
        **spec,
        "artifact_path": f"models/{spec['filename']}",
        "exists": exists,
        "size_bytes": art.stat().st_size if exists else 0,
        "sha256": sha,
        "sklearn_runtime_version": sklearn.__version__,
        "load_compatible": compat_ok,
        "version_warnings": compat_warnings,
        "load_error": load_error,
        "metrics": metrics,
    }


def predict_heart_risk(
    values: dict[str, float | None],
    *,
    version_override: str | None = None,
    threshold_mode: str = "default",
) -> dict[str, Any]:
    info = get_heart_model_info(version_override)
    if not info["exists"]:
        raise CareIQError("MODEL_UNAVAILABLE", f"Configured heart model artifact missing: {info['artifact_path']}", 503)
    art = _models_dir() / info["filename"]
    bundle, version_warnings = _load_bundle_or_raise(art, info["version_key"])
    feats: list[str] = bundle["features"]
    row = [np.nan if values.get(f) is None else float(values[f]) for f in feats]  # type: ignore[arg-type]
    X = np.array([row], dtype=float)
    cleaned_zeros = False
    if bundle.get("clean_impossible_zeros", False):
        # Convert physiologically impossible 0 values (trestbps=idx 3, chol=idx 4) to NaN before imputation
        if not np.isnan(X[0, 3]) and X[0, 3] == 0.0:
            X[0, 3] = np.nan
            cleaned_zeros = True
        if not np.isnan(X[0, 4]) and X[0, 4] == 0.0:
            X[0, 4] = np.nan
            cleaned_zeros = True
    try:
        prob = float(bundle["pipeline"].predict_proba(X)[0][1])
    except Exception as exc:
        raise CareIQError(
            "MODEL_INCOMPATIBLE_VERSION",
            f"Heart model '{info['version_key']}' failed inference under scikit-learn {sklearn.__version__}: {type(exc).__name__}: {str(exc)[:180]}",
            503,
        ) from exc

    if threshold_mode == "screening_sens85" and "recommended_threshold_screening_sens85" in bundle:
        thr = float(bundle["recommended_threshold_screening_sens85"])
    elif threshold_mode == "youden" and "recommended_threshold_youden" in bundle:
        thr = float(bundle["recommended_threshold_youden"])
    else:
        thr = float(bundle.get("default_threshold", info["default_threshold"]))

    pred = int(prob >= thr)
    return {
        "model_version": info["version_key"],
        "model_name": bundle["model_name"],
        "artifact_path": info["artifact_path"],
        "artifact_sha256": info["sha256"],
        "threshold_used": round(thr, 4),
        "threshold_mode": threshold_mode,
        "clean_impossible_zeros_applied": cleaned_zeros,
        "missing_features_supplied": [f for f in feats if values.get(f) is None],
        "sklearn_runtime_version": sklearn.__version__,
        "compatibility_warnings": version_warnings,
        "predicted_class": pred,
        "positive_probability": round(prob, 4),
        "interpretation": (
            "Elevated statistical pattern in UCI historical cohort"
            if pred == 1
            else "Lower statistical pattern in UCI historical cohort"
        ),
        "disclaimer": (
            f"ACADEMIC RESEARCH DEMO ONLY ({info['display_name']}). "
            "NOT validated for clinical diagnosis or patient triage."
        ),
    }


def predict_bed_occupancy(
    *,
    current_occ: float,
    planned_adm: float,
    emergencies: float,
    expected_disch: float,
    is_weekend: bool,
    capacity: float | None = None,
    version_override: str | None = None,
) -> dict[str, Any]:
    info = get_bed_model_info(version_override)
    if not info["exists"]:
        raise CareIQError("MODEL_UNAVAILABLE", f"Configured bed model artifact missing: {info['artifact_path']}", 503)
    art = _models_dir() / info["filename"]
    bundle, version_warnings = _load_bundle_or_raise(art, info["version_key"])
    model = bundle["model"]
    X = np.array([[current_occ, planned_adm, emergencies, expected_disch, 1.0 if is_weekend else 0.0]], dtype=float)
    try:
        raw_pred = float(model.predict(X)[0])
    except Exception as exc:
        raise CareIQError(
            "MODEL_INCOMPATIBLE_VERSION",
            f"Bed model '{info['version_key']}' failed inference under scikit-learn {sklearn.__version__}: {type(exc).__name__}: {str(exc)[:180]}",
            503,
        ) from exc
    clipped = max(0.0, raw_pred)
    if capacity is not None:
        clipped = min(capacity, clipped)
    shortage = max(0.0, raw_pred - capacity) if capacity is not None else 0.0
    return {
        "model_version": info["version_key"],
        "model_id": info["model_id"],
        "artifact_path": info["artifact_path"],
        "artifact_sha256": info["sha256"],
        "sklearn_runtime_version": sklearn.__version__,
        "compatibility_warnings": version_warnings,
        "raw_predicted_demand": round(raw_pred, 2),
        "predicted_next_day_occupancy": round(clipped, 2),
        "projected_shortage_unclamped": round(shortage, 2),
        "disclaimer": info["limitations"],
    }
