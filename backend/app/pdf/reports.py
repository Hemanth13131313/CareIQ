"""ReportLab PDF generators for CareIQ Referral Packets (PS-001) and Discharge Summaries (PS9)."""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _safe(text: object) -> str:
    return escape(str(text if text is not None else "—"))


def _base_styles():
    styles = getSampleStyleSheet()
    title = ParagraphStyle(
        "CareIQTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0f2942"),
        spaceAfter=4,
    )
    subtitle = ParagraphStyle(
        "CareIQSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#b91c1c"),
        spaceAfter=10,
    )
    heading = ParagraphStyle(
        "CareIQH2",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0f766e"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body = ParagraphStyle(
        "CareIQBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
    )
    return title, subtitle, heading, body


def _kv_table(rows: list[tuple[str, str]]) -> Table:
    data = [[Paragraph(f"<b>{_safe(k)}</b>", getSampleStyleSheet()["Normal"]), Paragraph(_safe(v), getSampleStyleSheet()["Normal"])] for k, v in rows]
    tbl = Table(data, colWidths=[52 * mm, 122 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def build_referral_pdf(context: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    title, subtitle, heading, body = _base_styles()

    elems = [
        Paragraph(f"CareIQ Referral Packet — {_safe(context.get('referral_code'))}", title),
        Paragraph("ACADEMIC PROTOTYPE — SYNTHETIC DATA ONLY • Not clinically validated or for real patient care.", subtitle),
        Paragraph("Referral Overview", heading),
        _kv_table([
            ("Patient (Synthetic)", f"{context.get('patient_name')} ({context.get('patient_mrn') or context.get('mrn') or '—'})"),
            ("Age / Sex", f"{context.get('patient_age') if context.get('patient_age') is not None else context.get('age', '—')} / {context.get('patient_sex') or context.get('sex') or '—'}"),
            ("Sending Hospital", context.get("sending_hospital_name", "—")),
            ("Receiving Hospital", context.get("receiving_hospital_name", "Pending selection")),
            ("Department / Care Level", f"{context.get('required_department_code')} / {context.get('required_care_level')} (Bed: {context.get('required_bed_type')})"),
            ("Priority (Final / Suggested)", f"{context.get('priority_final') or 'Pending'} / {context.get('priority_suggested') or 'Pending'}"),
            ("Emergency Escalated", "YES" if context.get("is_emergency_escalated") else "No"),
            ("Current State", context.get("state", "—")),
            ("Approved At (UTC)", context.get("approved_at_utc") or "Not yet approved"),
        ]),
        Paragraph("Clinical Summary & Reason for Referral", heading),
        Paragraph(_safe(context.get("referral_summary") or "No summary provided."), body),
        Spacer(1, 4),
        _kv_table([
            ("Priority Reasons (Illustrative Rules)", "; ".join(context.get("priority_reasons") or []) or "None recorded"),
            ("Reason for Referral", context.get("reason_for_referral") or "—"),
            ("Treatment Given So Far", context.get("treatment_given_so_far") or "—"),
            ("Missing Info Flags", "; ".join(context.get("missing_info") or []) or "None flagged"),
        ]),
    ]

    counter = context.get("counter_referral")
    if counter:
        elems.extend([
            Paragraph("Counter-Referral Summary (Closed Loop)", heading),
            _kv_table([
                ("Treatment Completed", counter.get("treatment_completed", "—")),
                ("Patient Condition", counter.get("condition_at_return", "—")),
                ("Continuing Medicines", counter.get("continuing_medicines", "—")),
                ("Follow-up Instructions", counter.get("follow_up_instructions", "—")),
            ]),
        ])

    elems.append(Spacer(1, 10))
    elems.append(Paragraph("Human-in-the-loop disclaimer: Clinician retains final authority for referral urgency, destination, and treatment. CareIQ rules are illustrative synthetic configurations.", body))
    doc.build(elems)
    return buf.getvalue()


def build_discharge_pdf(snapshot: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    title, subtitle, heading, body = _base_styles()

    elems = [
        Paragraph(f"CareIQ Discharge Summary — {_safe(snapshot.get('patient_name'))}", title),
        Paragraph("ACADEMIC PROTOTYPE — SYNTHETIC DATA ONLY • Not clinically validated or for real patient care.", subtitle),
        Paragraph("Patient & Admission Details", heading),
        _kv_table([
            ("Patient (Synthetic)", f"{snapshot.get('patient_name')} ({snapshot.get('mrn')})"),
            ("Hospital / Ward", f"{snapshot.get('hospital_name')} — {snapshot.get('ward_name', '—')}"),
            ("Finalized By", snapshot.get("finalized_by_name", "—")),
            ("Finalized At (UTC)", snapshot.get("finalized_at_utc", "—")),
            ("Chief Complaint", snapshot.get("chief_complaint", "—")),
        ]),
        Paragraph("Investigations Summary", heading),
    ]
    inv_rows = [["Investigation", "Status", "Required", "Notes / Reason"]]
    for inv in snapshot.get("investigations", []):
        inv_rows.append([
            _safe(inv.get("name")),
            _safe(inv.get("status")),
            "Yes" if inv.get("is_required") else "No",
            _safe(inv.get("not_required_reason") or inv.get("result_summary") or inv.get("notes") or "—"),
        ])
    t_inv = Table(inv_rows, colWidths=[50 * mm, 30 * mm, 20 * mm, 74 * mm])
    t_inv.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f2942")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    elems.append(t_inv)

    elems.append(Paragraph("Clinician-Confirmed Medication Plan", heading))
    med_rows = [["Medicine", "Dose", "Frequency", "Timing", "Duration", "Action", "Instructions"]]
    for m in snapshot.get("medications", []):
        med_rows.append([
            _safe(m.get("medicine_name")),
            _safe(m.get("dose")),
            _safe(m.get("frequency")),
            _safe(m.get("timing")),
            _safe(m.get("duration")),
            _safe(m.get("action")),
            _safe(m.get("patient_instructions")),
        ])
    if len(med_rows) == 1:
        med_rows.append(["None listed", "—", "—", "—", "—", "—", "—"])
    t_med = Table(med_rows, colWidths=[30 * mm, 18 * mm, 22 * mm, 20 * mm, 18 * mm, 18 * mm, 48 * mm])
    t_med.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    elems.append(t_med)

    elems.append(Paragraph("Follow-up Plan", heading))
    fup = snapshot.get("followup")
    if snapshot.get("followup_required") and fup:
        elems.append(_kv_table([
            ("Department", fup.get("department_code", "—")),
            ("Clinician", fup.get("clinician_name", "—")),
            ("Date & Time", f"{fup.get('slot_date_iso')} at {fup.get('slot_time_hhmm')}"),
            ("Visit Reason", fup.get("visit_reason", "—")),
        ]))
    else:
        elems.append(Paragraph(f"Follow-up not required. Documented reason: {_safe(snapshot.get('no_followup_reason') or '—')}", body))

    elems.append(Spacer(1, 10))
    elems.append(Paragraph("This discharge summary snapshot is immutable and intended strictly for academic demonstration.", body))
    doc.build(elems)
    return buf.getvalue()
