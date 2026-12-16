"""Generates the 07_SAMPLE_MEDICAL_RECORDS/ package of strictly fictional,
clearly labeled synthetic medical records for testing CareIQ end-to-end.

Includes all 9 requested categories plus an actual image-only scanned PDF & PNG
so the student can test OCR right after installing Tesseract.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "CAREIQ_RELEASE_STAGE" / "CAREIQ" / "07_SAMPLE_MEDICAL_RECORDS"

C_DEEP = colors.HexColor("#123B75")
C_RED = colors.HexColor("#B91C1C")
C_BG = colors.HexColor("#F5F8FC")
C_BORDER = colors.HexColor("#CBD5E1")


def _pdf(filename: str, title: str, subtitle: str, sections: list[tuple[str, list[str]]], table_rows: list[list[str]] | None = None) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / filename
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=title)
    ss = getSampleStyleSheet()
    st_banner = ParagraphStyle("bn", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8.5, textColor=C_RED, alignment=1, spaceAfter=8)
    st_title = ParagraphStyle("tl", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=18, textColor=C_DEEP, alignment=0, spaceAfter=4)
    st_sub = ParagraphStyle("sb", parent=ss["Normal"], fontSize=9.5, textColor=colors.HexColor("#475569"), spaceAfter=12)
    st_h = ParagraphStyle("hh", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=11, textColor=C_DEEP, spaceBefore=10, spaceAfter=4)
    st_p = ParagraphStyle("pp", parent=ss["Normal"], fontSize=9.5, leading=13.5, spaceAfter=3)

    story = [
        Paragraph("SYNTHETIC SAMPLE RECORD — FICTIONAL DATA FOR ACADEMIC TESTING ONLY — NOT A REAL PATIENT", st_banner),
        Paragraph(title, st_title),
        Paragraph(subtitle, st_sub),
    ]
    if table_rows:
        t = Table(table_rows, colWidths=[4.2 * cm, 4.2 * cm, 4.2 * cm, 4.2 * cm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), C_DEEP),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_BG]),
            ("GRID", (0, 0), (-1, -1), 0.5, C_BORDER),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(t)
        story.append(Spacer(1, 0.35 * cm))
    for heading, lines in sections:
        story.append(Paragraph(heading, st_h))
        for ln in lines:
            story.append(Paragraph(ln, st_p))
    doc.build(story)


def _scanned_report() -> None:
    """Creates a realistic image-based (rasterized) medical report PNG & image-only PDF for OCR testing."""
    w, h = 1240, 1754
    img = Image.new("RGB", (w, h), (250, 249, 245))
    draw = ImageDraw.Draw(img)
    try:
        f_title = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 36)
        f_h = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 26)
        f_b = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 23)
    except Exception:
        f_title = f_h = f_b = ImageFont.load_default()

    draw.rectangle((45, 45, w - 45, 115), fill=(18, 59, 117))
    draw.text((75, 65), "SYNTHETIC SCANNED DIAGNOSTIC REPORT (OCR TEST)", fill=(255, 255, 255), font=f_title)
    draw.text((75, 145), "FICTIONAL SAMPLE DATA — NOT A REAL PATIENT RECORD", fill=(185, 28, 28), font=f_h)
    lines = [
        "",
        "Sample Patient Name: Arjun Rao (Synthetic)",
        "Sample MRN: SYN-SCAN-2026-014     Age/Sex: 58 / Male",
        "Report Date: 2026-12-10           Facility: Rural Health Centre 01 (Sample)",
        "",
        "Vitals Recorded:",
        "  Blood Pressure: 158 / 96 mmHg",
        "  Pulse Rate:     104 bpm",
        "  SpO2:           92% on room air",
        "  Temperature:    38.4 C",
        "",
        "Key Laboratory Values:",
        "  Troponin I:     0.84 ng/mL  (Reference: < 0.04 ng/mL — ELEVATED)",
        "  Hemoglobin:     12.6 g/dL   (Reference: 13.5 - 17.5 g/dL)",
        "  Creatinine:     1.3 mg/dL   (Reference: 0.7 - 1.3 mg/dL)",
        "",
        "Documented Allergy:",
        "  Allergy: Penicillin (moderate skin rash reported previously)",
        "",
        "Impression (Synthetic):",
        "  Acute chest discomfort with elevated cardiac troponin.",
        "  Recommend specialist cardiology evaluation and continuous monitoring.",
    ]
    y = 210
    for ln in lines:
        draw.text((80, y), ln, fill=(25, 35, 50), font=f_b)
        y += 50
    draw.rectangle((70, 1430, w - 70, 1545), outline=(148, 163, 184), width=3)
    draw.text((95, 1468), "NOTE: Image-only raster scan — requires Tesseract OCR to extract text.", fill=(71, 85, 105), font=f_b)

    png_path = OUT / "09_Scanned_Medical_Report_OCR_Test.png"
    pdf_path = OUT / "09_Scanned_Medical_Report_OCR_Test.pdf"
    img.save(png_path, format="PNG")
    img.save(pdf_path, format="PDF", resolution=150.0)


def build_all() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    _pdf(
        "01_Blood_Test_Report_Sample.pdf",
        "Sample Blood Test & Cardiac Panel",
        "Patient: Meera Nair (Synthetic)  |  MRN: SYN-BLD-001  |  Date: 2026-12-12  |  Age/Sex: 54 / Female",
        [
            ("Clinical Remarks", ["Sample CBC and cardiac biomarker panel created strictly for testing CareIQ document extraction and PS-003 unit checks."]),
            ("Documented Allergy", ["Allergy: Penicillin (hives)."]),
        ],
        [
            ["Test", "Observed Value", "Unit", "Reference Range"],
            ["Hemoglobin", "11.8", "g/dL", "12.0 - 16.0"],
            ["WBC Count", "14.2", "x10^9/L", "4.0 - 11.0"],
            ["Blood Glucose (Random)", "11.1", "mmol/L", "3.9 - 7.8"],
            ["Troponin I", "0.62", "ng/mL", "< 0.04"],
            ["Serum Creatinine", "1.1", "mg/dL", "0.6 - 1.1"],
        ],
    )
    _pdf(
        "02_Patient_History_Sample.pdf",
        "Sample Longitudinal Patient History",
        "Patient: Meera Nair (Synthetic)  |  MRN: SYN-BLD-001  |  Compiled: 2026-12-12",
        [
            ("Past Medical History", ["• Hypertension (diagnosed 2019, managed on Amlodipine 5 mg OD).", "• Type 2 Diabetes Mellitus (diagnosed 2021, managed on Metformin 500 mg BD).", "• Prior appendectomy (2012, uncomplicated)."]),
            ("Allergy Summary", ["• Confirmed allergy to Penicillin — rash and hives (recorded 2020)."]),
            ("Surgical & Family History", ["• Father: coronary artery disease at age 61. No known drug reactions to Ferrous sulfate."]),
        ],
    )
    _pdf(
        "03_Medical_Progress_Note_Sample.pdf",
        "Sample Physician Progress Note",
        "Patient: Meera Nair (Synthetic)  |  MRN: SYN-BLD-001  |  Date: 2026-12-13  |  Ward: Emergency Observation",
        [
            ("Subjective", ["Intermittent substernal chest tightness radiating to left shoulder for 2 hours. Mild diaphoresis. Denies syncope."]),
            ("Objective", ["BP: 152/94 mmHg | HR: 102 bpm | RR: 22/min | SpO2: 93% on RA | Temp: 37.9 C."]),
            ("Assessment & Plan", ["Suspected acute coronary syndrome with elevated Troponin I (0.62 ng/mL). Initiate cardiac monitoring, review allergy status before antimicrobials, and prepare specialist cardiology referral."]),
        ],
    )
    _pdf(
        "04_Prescription_Sample.pdf",
        "Sample Inpatient Prescription Sheet",
        "Patient: Meera Nair (Synthetic)  |  MRN: SYN-BLD-001  |  Date: 2026-12-13",
        [
            ("Safety Check Note", ["Ferrous sulfate is included intentionally to test false-positive protection against Sulfa allergy matching."]),
        ],
        [
            ["Medication", "Dose", "Frequency", "Route / Notes"],
            ["Aspirin", "150 mg", "Stat then 75 mg OD", "Oral (if no bleed)"],
            ["Amlodipine", "5 mg", "Once daily", "Oral"],
            ["Metformin", "500 mg", "Hold pending renal check", "Oral"],
            ["Ferrous sulfate", "200 mg", "Once daily", "Oral (non-sulfonamide)"],
        ],
    )
    _pdf(
        "05_Conflicting_Allergy_and_Laterality_Report.pdf",
        "Sample Conflicting Record (PS-003 Discrepancy Test)",
        "Patient: Meera Nair (Synthetic)  |  MRN: SYN-BLD-001  |  Date: 2026-12-14  |  Source: Outside Clinic Sheet",
        [
            ("INTENTIONAL CONFLICT 1 — Allergy Contradiction", ["Recorded Allergy: NKDA (No Known Drug Allergies).  [Conflicts with 2026-12-12 record listing Penicillin allergy!]"]),
            ("INTENTIONAL CONFLICT 2 — Glucose Unit Mismatch", ["Blood Glucose (Random): 200 mg/dL.  [Compare carefully against 11.1 mmol/L — approx equivalent, unit mismatch warning.]"]),
            ("INTENTIONAL CONFLICT 3 — Laterality Conflict", ["Procedure note: Right lower-limb venous Doppler ordered.  [Previous note documented LEFT calf tenderness.]"]),
            ("Reviewer Instruction", ["Upload alongside 01_Blood_Test_Report_Sample.pdf to test PS-003 non-destructive discrepancy detection."]),
        ],
    )
    _pdf(
        "06_Hospital_Referral_Packet_Sample.pdf",
        "Sample Inter-Hospital Referral Packet (PS-001)",
        "From: Nalgonda Rural Health Centre (Sample)  →  To: Specialist Hospital B (Sample)  |  Specialty: Cardiology ICU",
        [
            ("Reason for Referral", ["Requires Specialist-level Cardiology evaluation, continuous telemetry, and ICU monitoring unavailable at the Rural Health Centre."]),
            ("Clinical Summary", ["54F (synthetic), acute chest tightness, BP 152/94 mmHg, SpO2 93%, Troponin I 0.62 ng/mL, Penicillin allergy."]),
            ("Treatment Given Prior to Transfer", ["Oxygen 2 L/min via nasal cannula, Aspirin 150 mg oral, IV access established."]),
        ],
    )
    _pdf(
        "07_Discharge_Summary_Sample.pdf",
        "Sample Discharge Summary & Follow-Up Plan (PS9)",
        "Patient: Meera Nair (Synthetic)  |  MRN: SYN-BLD-001  |  Admission: 2026-12-13  |  Discharge: 2026-12-16",
        [
            ("Readiness Gate Checklist (All Items Required Before Release)", ["• Pending investigations: All cardiac troponin & renal panels finalized.", "• Medications reconciled: Aspirin 75 mg OD, Amlodipine 5 mg OD, Atorvastatin 40 mg HS.", "• Patient instructions reviewed: Return immediately for recurrent chest pain, dyspnea, or dizziness.", "• Follow-up slot confirmed: Cardiology OPD — 2026-12-23 at 10:00 AM (Hospital B)."]),
            ("Bed Turnover", ["Upon finalized discharge, assigned ICU bed transitions to CLEANING status automatically."]),
        ],
    )
    _pdf(
        "08_Ward_Infection_Surveillance_Log.pdf",
        "Sample Ward Infection Surveillance Event Log (PS10)",
        "Hospital: Specialist Hospital B (Sample)  |  Ward: ICU-1  |  Observation Window: 2026-12-10 to 2026-12-15",
        [
            ("Interpretation Notice", ["Pattern flags represent a POTENTIAL CLUSTER FOR REVIEW ONLY — NOT a confirmed outbreak or microbiological diagnosis."]),
        ],
        [
            ["Event Date", "Sample Case ID", "Syndrome Category", "Notes"],
            ["2026-12-11", "INF-S01 (Synthetic)", "FEVER_RESPIRATORY", "Temp 38.6 C, cough"],
            ["2026-12-12", "INF-S02 (Synthetic)", "FEVER_RESPIRATORY", "Temp 38.4 C, WBC 13.8"],
            ["2026-12-14", "INF-S03 (Synthetic)", "FEVER_RESPIRATORY", "Temp 38.9 C, isolation"],
            ["2026-12-14", "INF-S04 (Synthetic)", "UNRELATED_GI", "Control non-matching event"],
        ],
    )
    _scanned_report()
    readme = """# Sample Medical Records Package (Synthetic Data Only)

**IMPORTANT:** Every document in this folder is **100% fictional and synthetic**, created solely for academic testing of CareIQ. Do **not** upload real patient information into CareIQ.

| File | Purpose / Module Tested |
|---|---|
| `01_Blood_Test_Report_Sample.pdf` | Digital PDF extraction, labs, and Penicillin allergy baseline (Records / Gemini / PS-003) |
| `02_Patient_History_Sample.pdf` | Longitudinal history, allergies, and prior conditions (Patient Summarization) |
| `03_Medical_Progress_Note_Sample.pdf` | Vitals & acute chest pain note (Triage & PS-001 Smart Referral) |
| `04_Prescription_Sample.pdf` | Medication list including `Ferrous sulfate` (verifies zero false-positive `Sulfa` alert) |
| `05_Conflicting_Allergy_and_Laterality_Report.pdf` | Intentional NKDA allergy, unit, and laterality conflicts (PS-003 Discrepancy Detector) |
| `06_Hospital_Referral_Packet_Sample.pdf` | Sample Cardiology ICU referral packet (PS-001) |
| `07_Discharge_Summary_Sample.pdf` | Complete discharge checklist & follow-up example (PS9) |
| `08_Ward_Infection_Surveillance_Log.pdf` | 3 matching + 1 control event for ward cluster review (PS10) |
| `09_Scanned_Medical_Report_OCR_Test.pdf` / `.png` | **Image-only scanned report** — returns `OCR_UNAVAILABLE` without Tesseract; extracts text once Tesseract is installed |
"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    print(f"[OK] Generated {len(list(OUT.iterdir()))} sample medical record files in {OUT}")


if __name__ == "__main__":
    build_all()
