"""Default illustrative synthetic rule thresholds (NOT clinical standards)."""

from __future__ import annotations

DEFAULT_SYSTEM_SETTINGS: dict[str, tuple[dict | list | str | int | float, str]] = {
    "priority_rules": (
        {
            "label": "Illustrative Synthetic Triage Rules (Non-Clinical)",
            "critical_spo2_lt": 90,
            "high_spo2_lt": 94,
            "critical_sbp_lt": 90,
            "high_sbp_lt": 100,
            "high_sbp_gt": 180,
            "critical_hr_gt": 130,
            "critical_hr_lt": 45,
            "high_hr_gt": 110,
            "high_temp_c_gt": 39.5,
            "moderate_temp_c_gt": 38.0,
            "critical_rr_gt": 30,
            "high_rr_gt": 24,
            "cardiac_red_flags": [
                "chest pain",
                "abnormal ecg",
                "st elevation",
                "shortness of breath",
                "syncope",
            ],
        },
        "Configurable illustrative vitals/symptom thresholds for PS-001 priority assistance.",
    ),
    "bed_policy": (
        {
            "cleaning_minutes_default": 45,
            "reservation_ttl_minutes": 180,
            "availability_stale_minutes": 120,
            "shortage_buffer_ratio": 0.9,
            "watch_utilization_ratio": 0.8,
        },
        "Illustrative bed cleaning, reservation TTL, staleness warning, and forecast alert settings.",
    ),
    "infection_rules": (
        {
            "rule_version": "1.0-synthetic",
            "rolling_window_hours": 48,
            "min_distinct_patients_monitor": 2,
            "min_distinct_patients_review": 3,
            "min_distinct_patients_high": 4,
            "min_distinct_patients_urgent": 5,
        },
        "Illustrative rolling-window cluster detection thresholds for PS10 surveillance.",
    ),
    "discrepancy_rules": (
        {
            "detection_version": "1.0-synthetic",
            "hemoglobin_diff_threshold_g_dl": 1.0,
            "systolic_bp_diff_threshold_mmhg": 15,
            "diastolic_bp_diff_threshold_mmhg": 10,
            "glucose_diff_threshold_mg_dl": 30,
            "stale_hours_threshold": 24,
            "age_diff_threshold_years": 1,
        },
        "Illustrative numerical tolerances and staleness window for PS-003 comparison.",
    ),
    "demo_reference_date": (
        "2026-12-15",
        "Fixed reference date used for deterministic synthetic seeding, forecasts, and windows.",
    ),
}
