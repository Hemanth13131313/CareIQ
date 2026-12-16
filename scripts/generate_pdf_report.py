"""Generates professionally formatted CareIQ Final Academic Report PDF using ReportLab 5.1.3."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "final_resolution" / "evidence" / "screenshots"
PDF_OUT = ROOT / "CAREIQ_FINAL_DELIVERY" / "03_PROJECT_DOCUMENTATION" / "CAREIQ_FINAL_ACADEMIC_REPORT.pdf"

C_DEEP = colors.HexColor("#123B75")
C_PRIM = colors.HexColor("#1463DF")
C_TEXT = colors.HexColor("#14243A")
C_MUTED = colors.HexColor("#64748B")
C_BG = colors.HexColor("#F5F8FC")
C_BORDER = colors.HexColor("#E2E8F0")


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(C_BORDER)
    canvas.line(1.8 * cm, 1.5 * cm, A4[0] - 1.8 * cm, 1.5 * cm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(C_MUTED)
    canvas.drawString(1.8 * cm, 1.0 * cm, "CareIQ — Academic Prototype (Synthetic Data + UCI id=45 CC BY 4.0) • NOT for Clinical Use")
    canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def _tbl(headers: list[str], rows: list[list[str]], col_widths: list[float]) -> Table:
    data = [headers] + rows
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), C_DEEP),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8.2),
            ("FONTSIZE", (0, 1), (-1, -1), 7.6),
            ("TEXTCOLOR", (0, 1), (-1, -1), C_TEXT),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_BG]),
            ("GRID", (0, 0), (-1, -1), 0.4, C_BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    return t


def build_pdf() -> None:
    PDF_OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(PDF_OUT),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.8 * cm,
        bottomMargin=2.0 * cm,
        title="CareIQ Final Academic Project Report",
    )
    ss = getSampleStyleSheet()
    st_cover_tag = ParagraphStyle("ct", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=11, textColor=C_PRIM, alignment=1, spaceAfter=14)
    st_cover_h = ParagraphStyle("ch", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=36, textColor=C_DEEP, alignment=1, spaceAfter=12)
    st_cover_sub = ParagraphStyle("cs", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=15, textColor=C_TEXT, alignment=1, leading=20, spaceAfter=10)
    st_cover_meta = ParagraphStyle("cm", parent=ss["Normal"], fontSize=9.5, textColor=C_MUTED, alignment=1, leading=14)
    st_h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=13, textColor=C_DEEP, spaceBefore=12, spaceAfter=5)
    st_body = ParagraphStyle("b", parent=ss["Normal"], fontSize=9.2, textColor=C_TEXT, leading=13, spaceAfter=5)
    st_cap = ParagraphStyle("cap", parent=ss["Normal"], fontName="Helvetica-Oblique", fontSize=8, textColor=C_MUTED, alignment=1, spaceAfter=8)
    st_cell = ParagraphStyle("cell", parent=ss["Normal"], fontSize=7.4, leading=9.5, textColor=C_TEXT)

    story = []
    # Cover
    story.append(Spacer(1, 5 * cm))
    story.append(Paragraph("FINAL YEAR ACADEMIC PROJECT REPORT", st_cover_tag))
    story.append(Paragraph("CareIQ", st_cover_h))
    story.append(Paragraph("A Supervised Agentic AI-Based Healthcare Intelligence<br/>and Patient Management System", st_cover_sub))
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph("<i>Right Patient. Right Hospital. Right Bed. Right Information. Right Time.</i>", st_cover_meta))
    story.append(Spacer(1, 6 * cm))
    story.append(Paragraph(
        "Classification: Academic Decision-Support Prototype (Synthetic Data + UCI id=45 CC BY 4.0)<br/>"
        "Release Status: <b>READY WITH CLIENT CONFIGURATION</b> (Client Supplies Own Gemini API Key)<br/>"
        "Release Date: December 15, 2026 &nbsp;|&nbsp; Pinned Runtime: Python 3.12 / scikit-learn 1.10.0 / React 19<br/>"
        "NOT clinically validated and NOT a live emergency dispatch service.",
        st_cover_meta,
    ))
    story.append(PageBreak())

    # 1. Abstract & Architecture
    story.append(Paragraph("1. Abstract &amp; Objectives", st_h1))
    story.append(Paragraph(
        "CareIQ is an end-to-end supervised Agentic AI healthcare intelligence and hospital management prototype "
        "built as a modular monolith (React 19, TypeScript, Vite, Tailwind CSS; FastAPI, SQLAlchemy, Alembic; SQLite WAL). "
        "It pairs an unauthenticated public portal (patient registration, doctor registration, emergency guidance) with "
        "an administrator-only blue-and-white ERP console uniting PS-001 Smart Referral, PS-002 Bed Allocation Intelligence, "
        "PS-003 Report Discrepancy Detector, PS9 Discharge Readiness, PS10 Infection Control Surveillance, a 14-state Emergency "
        "module, an Ambulance Directory, a 12-component supervised Agentic Orchestrator, Google Gemini integration "
        "(google-genai v3.9.0, gemini-3.5-flash-lite — client-supplied API key), and versioned scikit-learn 1.10.0 ML models.",
        st_body,
    ))

    story.append(Paragraph("2. System Architecture &amp; Core Modules", st_h1))
    story.append(_tbl(
        ["Component", "Implementation & Key Safeguard"],
        [
            ["Frontend Portal & ERP", "React 19, TypeScript, Tailwind CSS (#1463DF / #F5F8FC), Recharts, responsive 390–1440px, IndexedDB offline drafts."],
            ["Backend & Security", "FastAPI, scrypt hashing, admin-only RBAC (403 legacy logins), CSRF double-submit, persistent lockout, CSP headers."],
            ["Shared SQLite WAL DB", "53 tables, PRAGMA foreign_keys=1, partial unique indexes, append-only audit_events triggers."],
            ["PS-001 Smart Referral", "Eligibility-first matching (AVAILABLE beds before distance), PDF export, EN/TE public status token, counter-referral."],
            ["PS-002 Bed Intelligence", "BEGIN IMMEDIATE atomic reserve [201, 409], cleaning lifecycle, 7-day balance + active Ridge v2 companion."],
            ["PS-003 Discrepancy", "Allergy (Ferrous sulfate != Sulfa), unit & laterality checks; non-destructive clinician review."],
            ["PS9 Discharge Gate", "Hard 409 block if labs pending, meds empty, or follow-up unbooked; PDF export; bed -> CLEANING."],
            ["PS10 Infection Control", "Ward time-window clustering flagging potential clusters (explicitly NOT confirmed outbreaks)."],
            ["Agentic Orchestrator", "12 components, 13 allowlisted Pydantic tools, live DB replanning (0<->1), SHA-256 bound approvals, restart recovery."],
            ["GenAI (Client Key)", "gemini-3.5-flash-lite (replaces deprecated gemini-2.5-flash), nonce XML escape, quote verifier, MANUAL_TEMPLATE fallback."],
        ],
        [4.4 * cm, 13.0 * cm],
    ))

    story.append(Paragraph("3. Completed Local ML Models vs. Unexecuted Research Notebooks", st_h1))
    story.append(Paragraph(
        "<b>CRITICAL HONESTY DISTINCTION:</b> Only the classical scikit-learn models listed in the first five rows below "
        "were trained and verified locally (all reporting <i>load_compatible=True</i> under pinned scikit-learn 1.10.0). "
        "The four external Colab/Kaggle research notebooks are <b>UNEXECUTED templates — NO model has been trained or integrated</b>.",
        st_body,
    ))
    story.append(_tbl(
        ["Track / Artifact", "Dataset / License", "Status", "Measured Result / Blocker"],
        [
            [Paragraph("<b>Heart v2 (Active)</b><br/>3,093 B", st_cell), Paragraph("UCI id=45, 4 cohorts<br/>CC BY 4.0 (n=918)", st_cell), Paragraph("<b>TRAINED &amp; ACTIVE</b>", st_cell), Paragraph("LOHO AUC 0.7934, F1 0.7891, Brier 0.1589, ECE 0.1418; pooled 0.8709 [0.8472, 0.8930].", st_cell)],
            [Paragraph("Heart v1 (Rollback)<br/>1.40 MB", st_cell), Paragraph("Cleveland only<br/>(n=303, seed=42)", st_cell), Paragraph("Preserved (Rollback)", st_cell), Paragraph("Holdout 0.9394 fell to 0.8581 raw, sens 0.4892, VA 0.7323 externally (n=617).", st_cell)],
            [Paragraph("Heart v3 (Staged)<br/>11.3 KB", st_cell), Paragraph("4 cohorts + sigmoid cal.", st_cell), Paragraph("Preserved (Neg. Finding)", st_cell), Paragraph("Platt scaling HURT Brier (0.1579->0.1866) &amp; ECE (0.1390->0.1884) under shift.", st_cell)],
            [Paragraph("<b>Bed v2 (Active)</b><br/>663 B", st_cell), Paragraph("365d synthetic ICU<br/>(seed=2026)", st_cell), Paragraph("<b>TRAINED &amp; ACTIVE</b>", st_cell), Paragraph("5-fold TimeSeriesSplit MAE 0.4354 vs Persistence 0.6467 &amp; HistGBR 0.5924.", st_cell)],
            [Paragraph("Bed v1 (Rollback)<br/>726 B", st_cell), Paragraph("90d synthetic ICU", st_cell), Paragraph("Preserved (Rollback)", st_cell), Paragraph("MAE 0.6249 / RMSE 0.8552 vs Persistence 0.9667.", st_cell)],
            [Paragraph("CTGAN Notebook", st_cell), Paragraph("UCI id=45 (Colab)", st_cell), Paragraph("<b>UNEXECUTED</b>", st_cell), Paragraph("torch/sdv exceed 2.08 GiB free RAM; NOT trained.", st_cell)],
            [Paragraph("Track A DNA", st_cell), Paragraph("human_nontata_promoters", st_cell), Paragraph("<b>UNEXECUTED</b>", st_cell), Paragraph("Promoters != pathogenic mutations; torch absent; NOT trained.", st_cell)],
            [Paragraph("Track C Breast Img.", st_cell), Paragraph("BreaKHis v1.0", st_cell), Paragraph("<b>UNEXECUTED</b>", st_cell), Paragraph("CBIS-DDSM 163.6 GB &gt; disk; GPU required; NOT trained.", st_cell)],
            [Paragraph("Track D Alzheimer's", st_cell), Paragraph("OASIS-2 (DUA req.)", st_cell), Paragraph("<b>UNEXECUTED</b>", st_cell), Paragraph("Individual signed DUA required; NOT trained.", st_cell)],
        ],
        [3.6 * cm, 3.6 * cm, 3.4 * cm, 6.8 * cm],
    ))

    story.append(Paragraph("4. Verification, Testing &amp; Operational Readiness", st_h1))
    story.append(Paragraph(
        "• <b>63/63 pytest regression tests passing</b>, including 6/6 real ThreadPoolExecutor concurrency races and controlled HTTP 503 <i>MODEL_INCOMPATIBLE_VERSION</i> guard (all 5 .joblib artifacts verified <i>load_compatible=True</i> under pinned Python 3.12.10 / scikit-learn 1.10.0).<br/>"
        "• Self-contained backup bundle test creates an isolated SQLite DB in temp storage (DB + uploads + models + .env.example, zero .env secrets) and blocks tampered archives.<br/>"
        "• INSTALL.bat prefers Python 3.12 and requires Node.js/npm strictly when <i>frontend/dist</i> is missing; RUN_TESTS.bat checks <i>node_modules</i> before rebuilding; CONFIGURE_AI.bat captures GEMINI_API_KEY via masked input.<br/>"
        "• 144/144 unauthenticated sweep (0 leaks), Chrome CDP QA (0 console errors, 0px mobile overflow, all 15 PNG captures &gt; 35 KB post-load), and 10-case OCR ingestion matrix (Tesseract optional).",
        st_body,
    ))

    story.append(PageBreak())
    story.append(Paragraph("5. Verified Live Application Screenshots", st_h1))
    img_pairs = [
        ("01_public_landing.png", "Figure 1: Public landing portal (1440×900)."),
        ("05_admin_dashboard.png", "Figure 2: Authenticated Admin Operations Dashboard (recaptured post-load)."),
        ("07_bed_forecast_executed.png", "Figure 3: PS-002 7-day forecast + Ridge v2 companion panel."),
        ("08_ai_lab_heart_v2_verified.png", "Figure 4: AI Intelligence Lab executing live Heart v2 (81.3%) and Bed v2 (13 beds)."),
        ("10_model_registry_fixed.png", "Figure 5: Model Registry showing active v2 models &amp; amber NOT CONFIGURED Gemini chip."),
        ("11_system_health.png", "Figure 6: System Health Center (DB ok, v2 models ok, Gemini pending, Tesseract optional)."),
    ]
    for fname, cap in img_pairs:
        fp = SHOTS / fname
        if fp.is_file() and fp.stat().st_size > 35000:
            story.append(RLImage(str(fp), width=14.6 * cm, height=9.125 * cm))
            story.append(Paragraph(cap, st_cap))
            story.append(Spacer(1, 0.2 * cm))

    story.append(PageBreak())
    story.append(Paragraph("6. Limitations, Future Scope &amp; Handover Verdict", st_h1))
    story.append(Paragraph(
        "<b>Verdict: READY WITH CLIENT CONFIGURATION.</b> CareIQ is a reproducible, security-hardened academic prototype "
        "ready for client setup and professor evaluation. Post-delivery client steps: (1) run <i>CONFIGURE_AI.bat</i> with "
        "own Google AI Studio <i>GEMINI_API_KEY</i> and run <i>scripts/verify_live_genai.py</i>; (2) optionally install "
        "Tesseract OCR via <i>winget install --id UB-Mannheim.TesseractOCR -e</i>; (3) rotate <i>DEMO_PASSWORD_DEFAULT</i> "
        "before any shared demo. CareIQ is NOT clinically validated, admin-entered clinician attributions are NOT cryptographic "
        "multi-actor signatures, ambulance statuses are manual, and the four external research notebooks remain unexecuted.",
        st_body,
    ))
    story.append(Paragraph("7. Key References", st_h1))
    story.append(Paragraph(
        "• Detrano, R. et al. (1989). UCI Heart Disease Dataset (id=45), CC BY 4.0.<br/>"
        "• Spanhol, F. A. et al. (2016). BreaKHis Breast Cancer Histopathology Database (UFPR VRI).<br/>"
        "• LaMontagne, P. J. et al. (2019). OASIS-3 Longitudinal Neuroimaging Dataset (WUSTL).<br/>"
        "• Grešová, K. et al. (2023). Genomic Benchmarks (Apache-2.0).<br/>"
        "• Google Gemini API Docs (2026): gemini-2.5-flash deprecated Dec 1, 2026 -&gt; gemini-3.5-flash-lite.<br/>"
        "• OWASP Web &amp; API Security Top 10.",
        st_body,
    ))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    print(f"[OK] PDF saved: {PDF_OUT} ({PDF_OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build_pdf()
