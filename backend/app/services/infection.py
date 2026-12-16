"""PS10 Infection Control Surveillance — idempotent rolling-window cluster detector.

Flags POTENTIAL unusual patterns for human review — NEVER declares a confirmed outbreak.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.database import utc_iso
from app.models import ClinicalProcedure, ClusterMember, InfectionCluster, InfectionEvent, SystemSetting, Ward
from app.services.audit import record_audit_event


def _parse_iso(val: str) -> datetime:
    dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def get_infection_rules(db: Session) -> dict:
    row = db.get(SystemSetting, "infection_rules")
    if row is None:
        return {
            "rule_version": "1.0-synthetic",
            "rolling_window_hours": 48,
            "min_distinct_patients_monitor": 2,
            "min_distinct_patients_review": 3,
            "min_distinct_patients_high": 4,
            "min_distinct_patients_urgent": 5,
        }
    return json.loads(row.value_json)


def run_cluster_detection(db: Session, *, hospital_id: str, actor_id: str) -> list[InfectionCluster]:
    """Group distinct patients by (ward_id, category) inside rolling_window_hours.

    Excludes unrelated wards/categories and deduplicates same patient inside same cluster count.
    Idempotent by stable cluster_fingerprint = sha256(hospital|ward|category|rule_version|sorted_event_ids_anchor).
    """
    rules = get_infection_rules(db)
    window_h = int(rules.get("rolling_window_hours", 48))
    rule_ver = str(rules.get("rule_version", "1.0-synthetic"))
    min_mon = int(rules.get("min_distinct_patients_monitor", 2))
    min_rev = int(rules.get("min_distinct_patients_review", 3))
    min_high = int(rules.get("min_distinct_patients_high", 4))
    min_urg = int(rules.get("min_distinct_patients_urgent", 5))

    events = (
        db.query(InfectionEvent)
        .filter(InfectionEvent.hospital_id == hospital_id)
        .order_by(InfectionEvent.occurred_at_utc.asc())
        .all()
    )

    groups: dict[tuple[str, str], list[InfectionEvent]] = defaultdict(list)
    for ev in events:
        groups[(ev.ward_id, ev.category)].append(ev)

    created_or_updated: list[InfectionCluster] = []
    now_iso = utc_iso()

    for (ward_id, category), evs in groups.items():
        if len(evs) < min_mon:
            continue

        # Sliding window grouping preserving maximal non-overlapping clusters
        idx = 0
        while idx < len(evs):
            anchor_dt = _parse_iso(evs[idx].occurred_at_utc)
            window_end = anchor_dt + timedelta(hours=window_h)
            bucket = [e for e in evs[idx:] if _parse_iso(e.occurred_at_utc) <= window_end]
            distinct_patients = sorted({e.patient_id for e in bucket})
            if len(distinct_patients) >= min_mon:
                if len(distinct_patients) >= min_urg:
                    prio = "URGENT_REVIEW"
                elif len(distinct_patients) >= min_high:
                    prio = "HIGH_PRIORITY"
                elif len(distinct_patients) >= min_rev:
                    prio = "REVIEW_NEEDED"
                else:
                    prio = "MONITOR"

                # Stable fingerprint anchored by hospital+ward+category+rule_version+distinct patients + earliest event
                fp_raw = f"{hospital_id}|{ward_id}|{category}|{rule_ver}|{'|'.join(sorted(e.id for e in bucket))}"
                fingerprint = hashlib.sha256(fp_raw.encode("utf-8")).hexdigest()[:40]

                ward = db.get(Ward, ward_id)
                ward_name = ward.name if ward else ward_id
                # Check common procedures performed within 72h prior to window end for these patients
                proc_start = utc_iso(anchor_dt - timedelta(hours=48))
                proc_end = utc_iso(window_end)
                procs = (
                    db.query(ClinicalProcedure)
                    .filter(
                        ClinicalProcedure.ward_id == ward_id,
                        ClinicalProcedure.patient_id.in_(distinct_patients),
                        ClinicalProcedure.performed_at_utc >= proc_start,
                        ClinicalProcedure.performed_at_utc <= proc_end,
                    )
                    .all()
                )
                proc_by_patient: dict[str, ClinicalProcedure] = {}
                proc_cat_counts: dict[str, int] = defaultdict(int)
                for p in procs:
                    proc_by_patient.setdefault(p.patient_id, p)
                    proc_cat_counts[p.procedure_category] += 1
                shared_proc = next((cat for cat, cnt in proc_cat_counts.items() if cnt >= 2), None)

                why = (
                    f"Potential unusual pattern: {len(distinct_patients)} distinct patient(s) "
                    f"({len(bucket)} event(s)) in {ward_name} for category '{category}' "
                    f"within a {window_h}h window (rule {rule_ver})."
                    + (f" Shared recent procedure exposure: {shared_proc}." if shared_proc else "")
                )

                existing = db.query(InfectionCluster).filter(InfectionCluster.cluster_fingerprint == fingerprint).first()
                if existing is None:
                    cluster = InfectionCluster(
                        hospital_id=hospital_id,
                        ward_id=ward_id,
                        cluster_fingerprint=fingerprint,
                        category=category,
                        window_start_utc=bucket[0].occurred_at_utc,
                        window_end_utc=bucket[-1].occurred_at_utc,
                        distinct_patient_count=len(distinct_patients),
                        event_count=len(bucket),
                        rule_version=rule_ver,
                        priority=prio,
                        status="OPEN",
                        why_flagged=why,
                        common_details_json=json.dumps(
                            {
                                "ward_name": ward_name,
                                "shared_procedure_category": shared_proc,
                                "distinct_patient_ids": distinct_patients,
                                "window_hours": window_h,
                                "note": "Alert flags a potential pattern for review — NOT a confirmed outbreak.",
                            }
                        ),
                        created_at_utc=now_iso,
                        updated_at_utc=now_iso,
                    )
                    db.add(cluster)
                    db.flush()
                    for ev in bucket:
                        linked_proc = proc_by_patient.get(ev.patient_id)
                        db.add(
                            ClusterMember(
                                cluster_id=cluster.id,
                                infection_event_id=ev.id,
                                procedure_id=linked_proc.id if linked_proc else None,
                            )
                        )
                    record_audit_event(
                        db,
                        entity_type="infection_cluster",
                        entity_id=cluster.id,
                        event_type="CLUSTER_DETECTED",
                        actor_id=actor_id,
                        hospital_id=hospital_id,
                        diff={"ward": ward_name, "category": category, "distinct_patients": len(distinct_patients), "priority": prio},
                    )
                    created_or_updated.append(cluster)
                else:
                    created_or_updated.append(existing)
                idx += len(bucket)
            else:
                idx += 1

    db.commit()
    return db.query(InfectionCluster).filter(InfectionCluster.hospital_id == hospital_id).order_by(InfectionCluster.created_at_utc.desc()).all()
