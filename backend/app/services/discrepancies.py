"""PS-003 Deterministic Record Discrepancy Engine & Controlled Demo Allergy Dictionary.

Illustrative synthetic rules only — NOT a comprehensive pharmacopoeia or clinical diagnostic system.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.database import utc_iso
from app.core.i18n import get_record_health_text
from app.models import Discrepancy, Observation, Patient, SystemSetting

# Curated illustrative synthetic demo allergy-class dictionary
ALLERGY_CLASS_MAP: dict[str, set[str]] = {
    "penicillin": {"penicillin", "amoxicillin", "ampicillin", "piperacillin", "augmentin", "co-amoxiclav", "cloxacillin", "benzylpenicillin"},
    "beta-lactam": {"penicillin", "amoxicillin", "ampicillin", "ceftriaxone", "cefixime", "cephalexin", "meropenem"},
    "cephalosporin": {"cephalosporin", "ceftriaxone", "cefixime", "cephalexin", "cefuroxime", "cefepime"},
    "sulfa": {"sulfa", "sulfonamide", "sulfamethoxazole", "cotrimoxazole", "bactrim", "sulfasalazine"},
    "nsaid": {"nsaid", "ibuprofen", "diclofenac", "naproxen", "ketorolac", "indomethacin", "piroxicam"},
    "aspirin": {"aspirin", "ecosprin", "acetylsalicylic acid"},
    "macrolide": {"macrolide", "azithromycin", "clarithromycin", "erythromycin"},
    "fluoroquinolone": {"ciprofloxacin", "levofloxacin", "moxifloxacin", "ofloxacin"},
    "contrast": {"contrast", "iodinated contrast", "iohexol", "radiocontrast"},
}
KNOWN_DRUG_TOKENS = set().union(*ALLERGY_CLASS_MAP.values()) | {
    "paracetamol", "acetaminophen", "metformin", "atorvastatin", "amlodipine",
    "pantoprazole", "omeprazole", "insulin", "losartan", "enalapril", "clopidogrel",
}


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _get_rules(db: Session) -> dict:
    row = db.get(SystemSetting, "discrepancy_rules")
    if row is None:
        return {
            "detection_version": "1.0-synthetic",
            "hemoglobin_diff_threshold_g_dl": 1.0,
            "systolic_bp_diff_threshold_mmhg": 15,
            "diastolic_bp_diff_threshold_mmhg": 10,
            "glucose_diff_threshold_mg_dl": 30,
            "stale_hours_threshold": 24,
            "age_diff_threshold_years": 1,
        }
    return json.loads(row.value_json)


def normalize_unit_value(concept: str, value: float | None, unit: str | None) -> tuple[float | None, str | None, bool]:
    """Convert ONLY verified equivalent units; preserve original raw value on Observation."""
    if value is None:
        return None, unit, False
    u = (unit or "").strip().lower().replace("°", "")
    c = concept.lower()
    if c == "hemoglobin":
        if u in {"g/dl", "gm/dl", "g/100ml", ""}:
            return round(value, 3), "g/dL", True
        if u == "g/l":
            return round(value / 10.0, 3), "g/dL", True
        return None, unit, False
    if c == "glucose":
        if u in {"mg/dl", ""}:
            return round(value, 2), "mg/dL", True
        if u == "mmol/l":
            return round(value * 18.0182, 2), "mg/dL", True
        return None, unit, False
    if c == "temperature":
        if u in {"c", "celsius", ""}:
            return round(value, 2), "C", True
        if u in {"f", "fahrenheit"}:
            return round((value - 32.0) * 5.0 / 9.0, 2), "C", True
        return None, unit, False
    if c in {"spo2"}:
        if u in {"%", "percent", ""}:
            return round(value, 1), "%", True
        return None, unit, False
    if c in {"heart_rate"}:
        if u in {"bpm", "/min", "beats/min", ""}:
            return round(value, 1), "bpm", True
        return None, unit, False
    return value, unit, True


def _parse_bp(text: str) -> tuple[int, int] | None:
    m = re.search(r"(\d{2,3})\s*/\s*(\d{2,3})", text or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def _obs_ref(obs: Observation) -> dict:
    return {
        "observation_id": obs.id,
        "source_label": obs.source_label,
        "source_type": obs.source_type,
        "source_doc_id": obs.source_doc_id,
        "source_note_id": obs.source_note_id,
        "source_page": obs.source_page,
        "evidence_quote": obs.evidence_quote,
        "value_text": obs.value_text,
        "unit": obs.unit,
        "laterality": obs.laterality,
        "negated": obs.negated,
        "observed_at_utc": obs.observed_at_utc,
        "verification_status": obs.verification_status,
    }


def _fingerprint(dtype: str, patient_id: str, concept: str, a_id: str, b_id: str = "") -> str:
    ids = sorted([a_id, b_id]) if b_id else [a_id]
    raw = f"{dtype}|{patient_id}|{concept}|{'|'.join(ids)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def _determine_newer(a: Observation, b: Observation, stale_hours: int) -> tuple[str, str]:
    dt_a = _parse_iso(a.observed_at_utc)
    dt_b = _parse_iso(b.observed_at_utc)
    if dt_a is None or dt_b is None:
        return "UNKNOWN", "One or both observations lack a reliable timestamp — cannot assume which value is newer."
    diff_hours = abs((dt_a - dt_b).total_seconds()) / 3600.0
    if diff_hours < 0.05:
        return "EQUAL", "Both entries carry nearly identical timestamps."
    newer = "A" if dt_a > dt_b else "B"
    if diff_hours >= stale_hours:
        return newer, f"Side {newer} is newer by {diff_hours:.1f} hours (>= {stale_hours}h window). Older reading may be outdated or reflect a real temporal change."
    return newer, f"Side {newer} is newer by {diff_hours:.1f} hours (values may still differ due to measurement method or clinical change)."


def run_discrepancy_detection(db: Session, patient_id: str) -> list[Discrepancy]:
    """Run deterministic comparison on active observations; never mutates source observations."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        return []
    rules = _get_rules(db)
    det_ver = rules.get("detection_version", "1.0-synthetic")
    stale_h = int(rules.get("stale_hours_threshold", 24))

    obs_list = (
        db.query(Observation)
        .filter(
            Observation.patient_id == patient_id,
            Observation.verification_status.notin_(["SUPERSEDED", "REJECTED"]),
        )
        .order_by(Observation.observed_at_utc.asc(), Observation.created_at_utc.asc())
        .all()
    )

    superseded_ids = {o.supersedes_obs_id for o in obs_list if o.supersedes_obs_id}
    active = [o for o in obs_list if o.id not in superseded_ids]

    candidates: list[dict] = []

    # Group by concept_code
    by_concept: dict[str, list[Observation]] = {}
    for o in active:
        by_concept.setdefault(o.concept_code.lower(), []).append(o)

    # 1. Blood pressure comparison
    bp_items = by_concept.get("blood_pressure", [])
    for i in range(len(bp_items)):
        for j in range(i + 1, len(bp_items)):
            a, b = bp_items[i], bp_items[j]
            if a.source_label == b.source_label and a.value_text == b.value_text:
                continue
            pa, pb = _parse_bp(a.value_text), _parse_bp(b.value_text)
            if not pa or not pb:
                continue
            if abs(pa[0] - pb[0]) >= rules["systolic_bp_diff_threshold_mmhg"] or abs(pa[1] - pb[1]) >= rules["diastolic_bp_diff_threshold_mmhg"]:
                newer, tnote = _determine_newer(a, b, stale_h)
                is_stale = "newer by" in tnote and f">= {stale_h}h" in tnote
                dtype = "OUTDATED_INFO" if is_stale else "LAB_VALUE"
                candidates.append(
                    {
                        "fp": _fingerprint(dtype, patient_id, "blood_pressure", a.id, b.id),
                        "type": dtype,
                        "severity": "MODERATE",
                        "concept": "blood_pressure",
                        "title": f"Blood pressure differs ({a.value_text} vs {b.value_text})",
                        "explanation": f"'{a.source_label}' records BP {a.value_text} while '{b.source_label}' records {b.value_text}.",
                        "possible_explanation": "Blood pressure fluctuates over time, posture, and stress; both readings can be valid if measured at different times.",
                        "a": a,
                        "b": b,
                        "newer": newer,
                        "tnote": tnote,
                        "block": False,
                    }
                )

    # 2. Numeric labs & vitals (with verified unit normalization + incompatible unit check)
    for concept, items in by_concept.items():
        if concept == "blood_pressure":
            continue
        if concept == "hemoglobin":
            tol = float(rules["hemoglobin_diff_threshold_g_dl"])
            sev = "HIGH"
        elif concept == "glucose":
            tol = float(rules["glucose_diff_threshold_mg_dl"])
            sev = "MODERATE"
        elif concept == "age":
            tol = float(rules["age_diff_threshold_years"])
            sev = "MINOR"
        elif concept in {"spo2", "heart_rate", "temperature"}:
            tol = 3.0 if concept == "spo2" else 15.0 if concept == "heart_rate" else 1.0
            sev = "MODERATE"
        else:
            continue

        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a.source_label == b.source_label and a.value_text == b.value_text:
                    continue
                if a.value_numeric is None or b.value_numeric is None:
                    continue
                na, ua, oka = normalize_unit_value(concept, a.value_numeric, a.unit)
                nb, ub, okb = normalize_unit_value(concept, b.value_numeric, b.unit)
                if not oka or not okb or ua != ub:
                    candidates.append(
                        {
                            "fp": _fingerprint("UNIT_MISMATCH", patient_id, concept, a.id, b.id),
                            "type": "UNIT_MISMATCH",
                            "severity": "MODERATE",
                            "concept": concept,
                            "title": f"Incompatible units for {a.concept_label} ({a.unit or 'unknown'} vs {b.unit or 'unknown'})",
                            "explanation": f"Cannot safely compare {a.value_text} {a.unit or ''} against {b.value_text} {b.unit or ''} without verified conversion.",
                            "possible_explanation": "Different laboratories may report incompatible or missing units; manual clinician check required.",
                            "a": a,
                            "b": b,
                            "newer": "UNKNOWN",
                            "tnote": "Automatic comparison skipped due to unverified/incompatible units.",
                            "block": False,
                        }
                    )
                    continue
                assert na is not None and nb is not None
                if abs(na - nb) > tol:
                    newer, tnote = _determine_newer(a, b, stale_h)
                    dtype = "PATIENT_INFO" if concept == "age" else "LAB_VALUE"
                    candidates.append(
                        {
                            "fp": _fingerprint(dtype, patient_id, concept, a.id, b.id),
                            "type": dtype,
                            "severity": sev,
                            "concept": concept,
                            "title": f"{a.concept_label} differs ({a.value_text} {a.unit or ''} vs {b.value_text} {b.unit or ''})",
                            "explanation": f"'{a.source_label}' records {a.value_text} {a.unit or ''} (normalized {na} {ua}) while '{b.source_label}' records {b.value_text} {b.unit or ''} (normalized {nb} {ub}).",
                            "possible_explanation": (
                                "If measured at different dates, values may reflect real physiological change (e.g., bleeding or treatment response) rather than documentation error."
                                if dtype == "LAB_VALUE"
                                else "Verify patient DOB/age against identity record."
                            ),
                            "a": a,
                            "b": b,
                            "newer": newer,
                            "tnote": tnote,
                            "block": dtype == "LAB_VALUE" and sev == "HIGH" and concept == "hemoglobin" and abs(na - nb) >= 2.5,
                        }
                    )

    # 3. Scan laterality & negation conflicts
    lat_items = [o for o in active if o.category == "LATERALITY" or o.laterality is not None]
    lat_groups: dict[str, list[Observation]] = {}
    for o in lat_items:
        lat_groups.setdefault(o.concept_code.lower(), []).append(o)
    for concept, items in lat_groups.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a.laterality and b.laterality and a.laterality != b.laterality and not (a.negated and b.negated):
                    newer, tnote = _determine_newer(a, b, stale_h)
                    candidates.append(
                        {
                            "fp": _fingerprint("SCAN_LATERALITY", patient_id, concept, a.id, b.id),
                            "type": "SCAN_LATERALITY",
                            "severity": "HIGH",
                            "concept": concept,
                            "title": f"Laterality conflict: {a.concept_label} ({a.laterality} vs {b.laterality})",
                            "explanation": f"'{a.source_label}' states '{a.laterality}' while '{b.source_label}' states '{b.laterality}' for {a.concept_label}.",
                            "possible_explanation": "Laterality disagreement carries significant procedure risk unless bilateral involvement occurred at different times. Verify original imaging report.",
                            "a": a,
                            "b": b,
                            "newer": newer,
                            "tnote": tnote,
                            "block": True,
                        }
                    )
                elif a.negated != b.negated and a.laterality == b.laterality:
                    newer, tnote = _determine_newer(a, b, stale_h)
                    candidates.append(
                        {
                            "fp": _fingerprint("DIAGNOSIS", patient_id, concept, a.id, b.id),
                            "type": "DIAGNOSIS",
                            "severity": "HIGH",
                            "concept": concept,
                            "title": f"Negation conflict for {a.concept_label}",
                            "explanation": f"One record affirms '{a.value_text}' while another negates it ('{b.value_text}').",
                            "possible_explanation": "Condition may have resolved between dates or been mis-transcribed.",
                            "a": a,
                            "b": b,
                            "newer": newer,
                            "tnote": tnote,
                            "block": False,
                        }
                    )

    # 4. Diagnosis negation / disagreement
    dx_items = [o for o in active if o.category == "DIAGNOSIS"]
    dx_groups: dict[str, list[Observation]] = {}
    for o in dx_items:
        dx_groups.setdefault(o.concept_code.lower(), []).append(o)
    for concept, items in dx_groups.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a.negated != b.negated or (a.value_text.strip().lower() != b.value_text.strip().lower() and a.source_label != b.source_label):
                    if a.value_text.strip().lower() in b.value_text.strip().lower() or b.value_text.strip().lower() in a.value_text.strip().lower():
                        if a.negated == b.negated:
                            continue
                    newer, tnote = _determine_newer(a, b, stale_h)
                    candidates.append(
                        {
                            "fp": _fingerprint("DIAGNOSIS", patient_id, concept, a.id, b.id),
                            "type": "DIAGNOSIS",
                            "severity": "HIGH",
                            "concept": concept,
                            "title": f"Diagnosis difference: {a.concept_label}",
                            "explanation": f"'{a.source_label}' states '{a.value_text}' while '{b.source_label}' states '{b.value_text}'.",
                            "possible_explanation": "Working diagnosis may have evolved with newer investigations; verify active diagnosis.",
                            "a": a,
                            "b": b,
                            "newer": newer,
                            "tnote": tnote,
                            "block": False,
                        }
                    )

    # 5. Medication discrepancies (different medications across note vs prescription) + Controlled Allergy Dict check!
    allergy_obs = [o for o in active if o.category == "ALLERGY" and not o.negated]
    med_obs = [o for o in active if o.category == "MEDICATION"]

    allergy_texts = [a.lower() for a in json.loads(patient.known_allergies_json or "[]")]
    for ao in allergy_obs:
        allergy_texts.append(ao.value_text.lower())

    # Map patient allergy classes from controlled demo dictionary
    matched_allergy_classes: list[tuple[str, Observation | None]] = []
    for ao in allergy_obs:
        txt = ao.value_text.lower()
        found_cls = False
        for cls_name, drugs in ALLERGY_CLASS_MAP.items():
            if re.search(rf"\b{re.escape(cls_name)}\b", txt) or any(re.search(rf"\b{re.escape(d)}\b", txt) for d in drugs):
                matched_allergy_classes.append((cls_name, ao))
                found_cls = True
        if not found_cls and "no known" not in txt and "nkda" not in txt:
            candidates.append(
                {
                    "fp": _fingerprint("ALLERGY_CONCERN", patient_id, f"unknown_allergy_{ao.id}", ao.id),
                    "type": "ALLERGY_CONCERN",
                    "severity": "HIGH",
                    "concept": "unknown_allergy",
                    "title": f"Unmapped allergy requires manual clinician review: '{ao.value_text}'",
                    "explanation": f"'{ao.value_text}' is not in CareIQ's limited synthetic demo allergy dictionary. Manual cross-check required before prescribing.",
                    "possible_explanation": "Demo dictionary covers representative classes only (penicillin, sulfa, NSAID, aspirin, cephalosporin, macrolide, fluoroquinolone, contrast).",
                    "a": ao,
                    "b": None,
                    "newer": "UNKNOWN",
                    "tnote": "Unknown allergy flagged conservatively for human review.",
                    "block": True,
                }
            )

    for mo in med_obs:
        mtxt = mo.value_text.lower()
        for cls_name, ao in matched_allergy_classes:
            drugs = ALLERGY_CLASS_MAP[cls_name]
            hit_drug = next((d for d in drugs if re.search(rf"\b{re.escape(d)}\b", mtxt)), None)
            if hit_drug and ao is not None:
                candidates.append(
                    {
                        "fp": _fingerprint("ALLERGY_CONCERN", patient_id, f"{cls_name}_{hit_drug}", ao.id, mo.id),
                        "type": "ALLERGY_CONCERN",
                        "severity": "CRITICAL",
                        "concept": f"allergy_vs_{hit_drug}",
                        "title": f"BEFORE YOU ACT: {cls_name.title()} allergy vs {mo.value_text}",
                        "explanation": f"Patient record documents '{ao.value_text}' ({ao.source_label}) while medication entry lists '{mo.value_text}' ({mo.source_label}), which belongs to the {cls_name} class in the demo dictionary.",
                        "possible_explanation": "Verify allergy accuracy and reaction history before proceeding. Clinician review is mandatory before finalization.",
                        "a": ao,
                        "b": mo,
                        "newer": "B",
                        "tnote": "Illustrative demo allergy cross-check — NOT exhaustive clinical pharmacology.",
                        "block": True,
                    }
                )
        # Flag unknown medication names when patient has any positive (non-NKDA) recorded allergy
        positive_allergies = [a for a in allergy_obs if "no known" not in a.value_text.lower() and "nkda" not in a.value_text.lower()]
        if positive_allergies and not any(re.search(rf"\b{re.escape(tok)}\b", mtxt) for tok in KNOWN_DRUG_TOKENS):
            candidates.append(
                {
                    "fp": _fingerprint("ALLERGY_CONCERN", patient_id, f"unknown_med_{mo.id}", mo.id),
                    "type": "ALLERGY_CONCERN",
                    "severity": "MODERATE",
                    "concept": "unknown_medication",
                    "title": f"Unknown medication requires allergy review: '{mo.value_text}'",
                    "explanation": f"'{mo.value_text}' is not in CareIQ's limited synthetic demo drug dictionary; cannot automatically confirm safety against recorded allergies.",
                    "possible_explanation": "Perform manual allergy verification.",
                    "a": mo,
                    "b": None,
                    "newer": "UNKNOWN",
                    "tnote": "Limited demo dictionary warning.",
                    "block": False,
                }
            )

    # Check differing medication entries sharing the same concept_code
    med_groups: dict[str, list[Observation]] = {}
    for mo in med_obs:
        med_groups.setdefault(mo.concept_code.lower(), []).append(mo)
    for concept, items in med_groups.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a.source_label != b.source_label and a.value_text.strip().lower() != b.value_text.strip().lower():
                    newer, tnote = _determine_newer(a, b, stale_h)
                    candidates.append(
                        {
                            "fp": _fingerprint("MEDICATION", patient_id, concept, a.id, b.id),
                            "type": "MEDICATION",
                            "severity": "HIGH",
                            "concept": concept,
                            "title": f"Medication difference: {a.value_text} vs {b.value_text}",
                            "explanation": f"'{a.source_label}' lists '{a.value_text}' while '{b.source_label}' lists '{b.value_text}'.",
                            "possible_explanation": "Dose or agent may have been changed during care; reconcile active medication list.",
                            "a": a,
                            "b": b,
                            "newer": newer,
                            "tnote": tnote,
                            "block": False,
                        }
                    )

    now_iso = utc_iso()
    persisted: list[Discrepancy] = []
    for c in candidates:
        existing = db.query(Discrepancy).filter(Discrepancy.fingerprint == c["fp"]).first()
        if existing is None:
            disc = Discrepancy(
                patient_id=patient_id,
                encounter_id=c["a"].encounter_id,
                fingerprint=c["fp"],
                discrepancy_type=c["type"],
                severity=c["severity"],
                concept_code=c["concept"],
                title=c["title"],
                explanation_deterministic=c["explanation"],
                possible_explanation=c["possible_explanation"],
                source_a_ref_json=json.dumps(_obs_ref(c["a"]), ensure_ascii=False),
                source_b_ref_json=json.dumps(_obs_ref(c["b"]), ensure_ascii=False) if c["b"] else None,
                newer_side=c["newer"],
                temporal_note=c["tnote"],
                detection_version=det_ver,
                status="OPEN",
                blocks_before_you_act=bool(c["block"]),
                created_at_utc=now_iso,
                updated_at_utc=now_iso,
            )
            db.add(disc)
            persisted.append(disc)
        else:
            persisted.append(existing)
    db.commit()
    return db.query(Discrepancy).filter(Discrepancy.patient_id == patient_id).all()


def compute_record_health(db: Session, patient_id: str, lang: str = "en") -> dict:
    discs = db.query(Discrepancy).filter(Discrepancy.patient_id == patient_id).all()
    open_items = [d for d in discs if d.status in {"OPEN", "IN_REVIEW", "REOPENED"}]
    crit_high = [d for d in open_items if d.severity in {"CRITICAL", "HIGH"}]
    blockers = [d for d in open_items if d.blocks_before_you_act]

    if crit_high or blockers:
        status = "ATTENTION_REQUIRED"
    elif open_items:
        status = "REVIEW_NEEDED"
    else:
        status = "VERIFIED"

    return {
        "patient_id": patient_id,
        "status": status,
        "status_text_en": get_record_health_text(status, "en"),
        "status_text_te": get_record_health_text(status, "te"),
        "localized_text": get_record_health_text(status, lang),
        "total_discrepancies": len(discs),
        "open_count": len(open_items),
        "resolved_count": len(discs) - len(open_items),
        "critical_high_open": len(crit_high),
        "before_you_act_blocked": len(blockers) > 0,
        "blocking_discrepancies": [{"id": d.id, "title": d.title, "severity": d.severity} for d in blockers],
    }
