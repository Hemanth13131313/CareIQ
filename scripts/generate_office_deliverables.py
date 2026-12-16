"""Generates professionally styled CareIQ Final Academic Report (.docx) and Presentation Deck (.pptx).
Run using the temporary tool venv containing python-docx, python-pptx, and pillow (never pollutes backend/requirements.txt).
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches as PptIn, Pt as PptPt

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "final_resolution" / "evidence" / "screenshots"
DOCX_OUT = ROOT / "CAREIQ_FINAL_DELIVERY" / "03_PROJECT_DOCUMENTATION" / "CAREIQ_FINAL_ACADEMIC_REPORT.docx"
PPTX_OUT = ROOT / "CAREIQ_FINAL_DELIVERY" / "04_PRESENTATION" / "CAREIQ_PRESENTATION_DECK.pptx"

DEEP_BLUE = RGBColor(18, 59, 117)      # #123B75
PRIMARY_BLUE = RGBColor(20, 99, 223)   # #1463DF
TEXT_DARK = RGBColor(20, 36, 58)       # #14243A
TEXT_MUTED = RGBColor(100, 116, 139)   # #64748B
EMERGENCY_RED = RGBColor(220, 38, 38)  # #DC2626

P_DEEP = PptRGB(18, 59, 117)
P_PRIM = PptRGB(20, 99, 223)
P_LIGHT = PptRGB(234, 243, 255)
P_BG = PptRGB(245, 248, 252)
P_TEXT = PptRGB(20, 36, 58)
P_MUTED = PptRGB(100, 116, 139)
P_RED = PptRGB(220, 38, 38)
P_WHITE = PptRGB(255, 255, 255)
P_GREEN = PptRGB(22, 163, 74)
P_AMBER = PptRGB(180, 83, 9)


def _shade_cell(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = tbl.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(255, 255, 255)
        _shade_cell(hdr[i], "123B75")
    for ridx, row in enumerate(rows):
        cells = tbl.add_row().cells
        bg = "F5F8FC" if ridx % 2 == 1 else "FFFFFF"
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            run = p.add_run(val)
            run.font.size = Pt(8.5)
            run.font.color.rgb = TEXT_DARK
            _shade_cell(cells[i], bg)
    doc.add_paragraph("")


def _add_h1(doc: Document, text: str) -> None:
    p = doc.add_heading(text, level=1)
    for r in p.runs:
        r.font.color.rgb = DEEP_BLUE
        r.font.name = "Calibri"


def _add_p(doc: Document, text: str, bold_prefix: str = "") -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.size = Pt(10)
        rb.font.color.rgb = TEXT_DARK
    r = p.add_run(text)
    r.font.size = Pt(10)
    r.font.color.rgb = TEXT_DARK


def _add_bullet(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(2.5)
    r = p.add_run(text)
    r.font.size = Pt(9.5)
    r.font.color.rgb = TEXT_DARK


def _add_shot(doc: Document, fname: str, caption: str, width_in: float = 6.2) -> None:
    fp = SHOTS / fname
    if not fp.is_file() or fp.stat().st_size < 35000:
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(fp), width=Inches(width_in))
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rc = cp.add_run(caption)
    rc.italic = True
    rc.font.size = Pt(8.5)
    rc.font.color.rgb = TEXT_MUTED
    doc.add_paragraph("")


def build_docx() -> None:
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)

    # Cover Page
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(80)
    sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r0 = sp.add_run("FINAL YEAR ACADEMIC PROJECT REPORT\n")
    r0.bold = True
    r0.font.size = Pt(12)
    r0.font.color.rgb = PRIMARY_BLUE

    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_before = Pt(14)
    rt = tp.add_run("CareIQ")
    rt.bold = True
    rt.font.size = Pt(40)
    rt.font.color.rgb = DEEP_BLUE

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = sub.add_run("A Supervised Agentic AI-Based Healthcare Intelligence\nand Patient Management System")
    rs.bold = True
    rs.font.size = Pt(17)
    rs.font.color.rgb = TEXT_DARK

    tag = doc.add_paragraph()
    tag.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tag.paragraph_format.space_before = Pt(12)
    rtag = tag.add_run("Right Patient. Right Hospital. Right Bed. Right Information. Right Time.")
    rtag.italic = True
    rtag.font.size = Pt(12)
    rtag.font.color.rgb = TEXT_MUTED

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.paragraph_format.space_before = Pt(120)
    rm = meta.add_run(
        "Classification: Academic Decision-Support Prototype (Synthetic Data + UCI id=45 CC BY 4.0)\n"
        "Release Status: READY WITH CLIENT CONFIGURATION (Gemini API Key Supplied by Client)\n"
        "Release Date: December 15, 2026  •  Pinned Runtime: Python 3.12 / scikit-learn 1.10.0 / React 19\n"
        "NOT clinically validated and NOT a live emergency dispatch service."
    )
    rm.font.size = Pt(9.5)
    rm.font.color.rgb = TEXT_MUTED
    doc.add_page_break()

    # Section 1: Abstract & Problem
    _add_h1(doc, "1. Abstract")
    _add_p(
        doc,
        "CareIQ is an end-to-end supervised Agentic AI healthcare intelligence and hospital management prototype "
        "implemented as a modular monolith (React 19, TypeScript, Vite, Tailwind CSS; FastAPI, SQLAlchemy, Alembic; "
        "SQLite WAL). It separates a public unauthenticated intake portal (patient registration, doctor registration, "
        "and emergency guidance) from a blue-and-white administrator-only ERP console uniting five core operational "
        "modules (PS-001 Smart Referral, PS-002 Bed Allocation Intelligence, PS-003 Report Discrepancy Detector, "
        "PS9 Discharge Readiness Checker, and PS10 Infection Control Surveillance), a dedicated 14-state Emergency "
        "module, an Ambulance Directory with privacy masking, a 12-component supervised Agentic AI orchestrator, "
        "a Google Gemini (google-genai v3.9.0, gemini-3.5-flash-lite) integration with citation verification and "
        "honest MANUAL_TEMPLATE fallback, and versioned scikit-learn 1.10.0 ML models. Zero external AI credentials "
        "are distributed; the client configures his own Gemini API key locally via CONFIGURE_AI.bat.",
    )

    _add_h1(doc, "2. Problem Statement & Objectives")
    for b in [
        "Eliminate blind hospital referrals to facilities lacking specialist capabilities or truly AVAILABLE beds (excluding CLEANING/RESERVED).",
        "Prevent concurrent double-booking of ICU beds and ambulances using SQLite BEGIN IMMEDIATE transactions and partial unique indexes.",
        "Detect cross-document clinical discrepancies (allergy contradictions, unit mismatches, laterality conflicts) without overwriting source records.",
        "Block premature discharge via server-enforced hard gates (labs, medications, instructions, follow-up slot) and flag potential ward infection clusters.",
        "Deliver supervised Agentic AI with dynamic live-DB replanning and SHA-256 parameter-bound human approvals, plus honest ML external validation.",
    ]:
        _add_bullet(doc, b)

    _add_h1(doc, "3. System Architecture & Technology Stack")
    _add_styled_table(
        doc,
        ["Layer", "Technology / Version", "Key Engineering Safeguards"],
        [
            ["Frontend ERP & Public Portal", "React 19, TypeScript, Vite, Tailwind CSS v4, Recharts, Lucide React", "Blue/white #1463DF / #F5F8FC theme, responsive 390px–1440px, IndexedDB offline drafts"],
            ["Backend API & Services", "Python 3.12, FastAPI, Pydantic v2, SQLAlchemy, Alembic", "Admin-only RBAC, scrypt hashing, CSRF double-submit, persistent login lockout, CSP headers"],
            ["Shared Database", "SQLite 3 (WAL mode, 53 tables, Alembic migrations)", "PRAGMA foreign_keys=1, CHECK constraints, partial unique indexes, append-only audit triggers"],
            ["Generative AI (Client Key)", "Google Gemini (google-genai v3.9.0, default gemini-3.5-flash-lite)", "Nonce XML escaping, Pydantic schema, verbatim quote verifier, honest MANUAL_TEMPLATE fallback"],
            ["Supervised Agentic AI", "Custom 12-component Python Orchestrator, 13 allowlisted tools", "Dynamic DB replan, SHA-256 param-bound approvals, restart recovery, step/tool bounds"],
            ["Local Trained ML", "scikit-learn 1.10.0, SciPy, NumPy, Joblib", "Versioned ml_registry.py (v2 active, v1/v3 rollback), controlled 503 on incompatible loads"],
            ["Documents & PDF", "PyMuPDF, Pillow, ReportLab 5.1.3 (+ optional Tesseract OCR)", "Magic-byte validation, UUID keys, traversal block, safe OCR_UNAVAILABLE fallback"],
        ],
    )

    _add_h1(doc, "4. Five Original Operational Modules & Client Changes")
    _add_styled_table(
        doc,
        ["Module", "Core Verified Capabilities", "Key Safety Guarantee"],
        [
            ["PS-001 Smart Referral", "Eligibility-first hospital matching, PDF export, public EN/TE status token, counter-referral", "AVAILABLE beds & capability checked strictly before distance ranking"],
            ["PS-002 Bed Intelligence", "Live counts, cleaning/maintenance lifecycle, 7-day balance + Ridge v2 companion", "BEGIN IMMEDIATE conditional UPDATE; unclamped shortages shown"],
            ["PS-003 Discrepancy Detector", "Allergy, unit, and laterality conflict detection; non-destructive review", "Word-boundary check prevents Ferrous sulfate ↔ Sulfa false positive"],
            ["PS9 Discharge Readiness", "Checklist gates, edit invalidation, PDF summary, follow-up booking", "Hard 409 block if labs pending, meds empty, or follow-up unbooked"],
            ["PS10 Infection Surveillance", "Time-window clustering by (hospital, ward, category)", "Flags potential clusters only — never claims confirmed outbreaks"],
            ["CR-02/03 Public Intake & Auth", "Patient & doctor public registration; admin-only login", "Registrations create ZERO logins; legacy non-admin accounts denied 403"],
            ["CR-04/05 Ambulance & Emergency", "14-state emergency lifecycle, ambulance directory, privacy mask", "AMB-DRV-103 hidden publicly; dispatch_confirmed=false by default"],
        ],
    )

    _add_h1(doc, "5. Completed Local ML Training vs. Unexecuted Research Notebooks")
    _add_p(
        doc,
        "Strict scientific integrity requires separating genuinely trained, locally integrated scikit-learn artifacts "
        "from the four UNEXECUTED external Colab/Kaggle research notebooks. None of the four external notebooks "
        "has been trained or integrated into the CareIQ runtime application.",
        bold_prefix="CRITICAL DISTINCTION: ",
    )
    _add_styled_table(
        doc,
        ["Track / Artifact", "Dataset & License", "Training Status", "Measured Result / Blocker"],
        [
            ["Active Heart v2\nheart_disease_v2_multicohort.joblib (3,093 B)", "UCI id=45, 4 cohorts (CC BY 4.0, n=918 unique, zero-cleaned)", "TRAINED, VERIFIED & ACTIVE (sklearn 1.10.0)", "Mean LOHO AUC 0.7934, F1 0.7891, PR-AUC 0.8914, Brier 0.1589, ECE 0.1418; pooled AUC 0.8709 [0.8472, 0.8930]"],
            ["Rollback Heart v1\nheart_disease_best.joblib (1.40 MB)", "Cleveland only (n=303, seed=42)", "TRAINED & PRESERVED (Rollback)", "Cleveland AUC 0.9394 dropped to pooled 0.8581 raw (0.8624 cleaned), sens 0.4892, VA 0.7323 on n=617 external"],
            ["Staged Heart v3\nheart_disease_v3_calibrated.joblib (11.3 KB)", "4 cohorts + inner sigmoid calibration", "TRAINED & PRESERVED (Negative Finding)", "Platt scaling HURT unseen-site Brier (0.1579 → 0.1866) & ECE (0.1390 → 0.1884) under prevalence shift"],
            ["Active Bed v2\nbed_forecast_v2_ridge365.joblib (663 B)", "Synthetic 365-day ICU series (seed=2026)", "TRAINED, VERIFIED & ACTIVE (sklearn 1.10.0)", "5-fold TimeSeriesSplit MAE 0.4354 ± 0.0793 vs Persistence 0.6467 & HistGBR 0.5924; beats baselines across 9 stress tests"],
            ["Rollback Bed v1\nbed_forecast_ridge.joblib (726 B)", "Synthetic 90-day ICU series (60/30)", "TRAINED & PRESERVED (Rollback)", "MAE 0.6249 / RMSE 0.8552 vs Persistence 0.9667"],
            ["Track B CTGAN Notebook", "UCI id=45 (Colab template)", "UNEXECUTED NOTEBOOK (NOT trained)", "torch/sdv/ctgan exceed 2.08 GiB free RAM; non-CTGAN jitter gave no gain"],
            ["Track A DNA Notebook", "human_nontata_promoters (Apache-2.0)", "UNEXECUTED NOTEBOOK (NOT trained)", "Regulatory promoters ≠ pathogenic mutations; PyTorch absent locally"],
            ["Track C Breast Histopathology", "BreaKHis v1.0 (Colab GPU template)", "UNEXECUTED NOTEBOOK (NOT trained)", "CBIS-DDSM 163.6 GB > free disk; GPU needed; no tabular substitution"],
            ["Track D Alzheimer's OASIS-2", "OASIS-2 longitudinal (DUA required)", "UNEXECUTED NOTEBOOK (NOT trained)", "Signed individual DUA required; cannot redistribute MRI data"],
        ],
    )

    _add_h1(doc, "6. Gemini API Integration & Security Controls")
    _add_p(
        doc,
        "Following Google's December 1, 2026 deprecation of gemini-2.5-flash, CareIQ defaults to gemini-3.5-flash-lite "
        "(configurable via GEMINI_MODEL in .env). No credentials ship in source code or archives. The client configures "
        "a key locally using CONFIGURE_AI.bat (masked input) and verifies live connectivity with scripts/verify_live_genai.py. "
        "Code-level safeguards (nonce XML prompt escaping, strict Pydantic output schema, verbatim quote verifier, timeout/429 "
        "retry handling) are verified by pytest; live Gemini inference remains explicitly PENDING client credentials.",
    )

    _add_h1(doc, "7. Live Application Screenshots (Verified Full Captures)")
    _add_shot(doc, "01_public_landing.png", "Figure 1: Public unauthenticated CareIQ landing portal (1440×900 blue & white ERP theme).")
    _add_shot(doc, "02_public_emergency.png", "Figure 2: Public emergency page with 112/108 guidance and privacy-filtered demo ambulances (AMB-DRV-103 hidden).")
    _add_shot(doc, "05_admin_dashboard.png", "Figure 3: Authenticated Admin Operations Dashboard with live DB KPIs and emergency badge (recaptured post-load).")
    _add_shot(doc, "06_admin_emergency.png", "Figure 4: Dedicated Emergency Cases queue with 14-state lifecycle badges.")
    _add_shot(doc, "07_bed_forecast_executed.png", "Figure 5: PS-002 7-Day Bed Demand Forecast showing explicit unclamped shortages and Ridge v2 companion panel.")
    _add_shot(doc, "08_ai_lab_heart_v2_verified.png", "Figure 6: AI Intelligence Lab executing live active Heart v2 (81.3%, SHA-256 ed5a0109...) and Bed v2 (13 beds, SHA-256 1a758dc5...).")
    _add_shot(doc, "09_agents_center.png", "Figure 7: Supervised Agent Activity Center with real DB traces and human approval gates.")
    _add_shot(doc, "10_model_registry_fixed.png", "Figure 8: Model Registry displaying active v2 models and honest amber NOT CONFIGURED status for Gemini.")
    _add_shot(doc, "11_system_health.png", "Figure 9: System Health Center confirming SQLite integrity, active v2 artifacts, missing Gemini key, and optional Tesseract status.")

    _add_h1(doc, "8. Testing, Reliability & Release Verification")
    for b in [
        "Automated Backend Regression: 63/63 pytest suite passing (including 6 real ThreadPoolExecutor concurrency races for bed, ambulance, registration, conversion, doctor approval, and agent approval) plus controlled 503 MODEL_INCOMPATIBLE_VERSION test and load_compatible=True verified across all 5 .joblib artifacts under pinned Python 3.12.10 / scikit-learn 1.10.0.",
        "Security Controls: 144/144 unauthenticated route sweep (0 leaks), legacy non-admin login rejection (403), missing CSRF (403), hostile CORS (400), upload magic-byte & size checks (422/415/413), append-only SQLite audit triggers.",
        "Backup & Restoration: Full ZIP bundle (DB + uploads + models + .env.example + SHA-256 manifest, zero .env secrets) verified via self-contained isolated DB test and tamper rejection.",
        "Frontend & Browser QA: tsc && vite build (2,103 modules, 0 errors), headless Chrome CDP across 7 public + 20 admin routes (0 console errors, 0 page exceptions, 0px mobile overflow).",
        "Turnkey Windows Launchers: INSTALL.bat requires Node.js/npm only if frontend/dist is missing; RUN_TESTS.bat checks frontend/node_modules before rebuild; CONFIGURE_AI.bat masks API keys.",
    ]:
        _add_bullet(doc, b)

    _add_h1(doc, "9. Limitations, Future Scope & Conclusion")
    _add_p(
        doc,
        "CareIQ is an academic prototype using synthetic operational data and historical 1988 UCI benchmark records. "
        "It is NOT clinically validated, admin-entered clinician attribution is NOT multi-actor cryptographic sign-off, "
        "ambulance status is manual (not live GPS/dispatch), scanned-image OCR awaits optional Tesseract installation, "
        "live Gemini calls await the client's API key, and the four external research notebooks remain unexecuted. "
        "Future production work would add per-clinician OIDC/MFA RBAC, PostgreSQL + Redis, HTTPS/KMS off-host backups, "
        "FHIR/HL7 integration, prospective IRB-approved multi-site validation, and GPU execution of the Colab notebooks.",
    )
    _add_p(
        doc,
        "Conclusion: CareIQ achieves READY WITH CLIENT CONFIGURATION status — a cohesive, technically defensible, "
        "reproducible, and thoroughly verified academic healthcare intelligence platform ready for client setup and professor viva.",
    )

    _add_h1(doc, "10. Key References")
    for ref in [
        "Detrano, R. et al. (1989). International application of a new probability algorithm for the diagnosis of coronary artery disease. UCI Heart Disease Dataset (id=45), CC BY 4.0.",
        "Spanhol, F. A. et al. (2016). A dataset for breast cancer histopathological image classification (BreaKHis). IEEE Trans. Biomed. Eng.",
        "LaMontagne, P. J. et al. (2019). OASIS-3: Longitudinal neuroimaging, clinical, and cognitive dataset for normal aging and Alzheimer disease. WUSTL.",
        "Grešová, K. et al. (2023). Genomic Benchmarks: a collection of datasets for genomic sequence classification. BMC Genomic Data.",
        "Google AI for Developers (2026). Gemini API documentation & model deprecation schedule (gemini-2.5-flash → gemini-3.5-flash-lite).",
        "OWASP Foundation. Web Security & API Security Top 10.",
    ]:
        _add_bullet(doc, ref)

    DOCX_OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(DOCX_OUT))
    print(f"[OK] DOCX saved: {DOCX_OUT} ({DOCX_OUT.stat().st_size:,} bytes)")


# ---------------------------------------------------------------------------
# PPTX Builder (16:9 Widescreen, 16 Slides, Speaker Notes)
# ---------------------------------------------------------------------------

def _ppt_bg(slide, color=P_BG) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _ppt_header(slide, title: str, tag: str = "CAREIQ") -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.95))
    bar.fill.solid()
    bar.fill.fore_color.rgb = P_DEEP
    bar.line.fill.background()
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0.95), PptIn(13.333), PptIn(0.06))
    accent.fill.solid()
    accent.fill.fore_color.rgb = P_PRIM
    accent.line.fill.background()

    tb = slide.shapes.add_textbox(PptIn(0.55), PptIn(0.20), PptIn(10.8), PptIn(0.55))
    tf = tb.text_frame
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.size = PptPt(24)
    r.font.bold = True
    r.font.color.rgb = P_WHITE

    pill = slide.shapes.add_textbox(PptIn(11.3), PptIn(0.30), PptIn(1.6), PptIn(0.35))
    pp = pill.text_frame.paragraphs[0]
    pp.alignment = PP_ALIGN.RIGHT
    pr = pp.add_run()
    pr.text = tag
    pr.font.size = PptPt(11)
    pr.font.bold = True
    pr.font.color.rgb = P_LIGHT


def _ppt_footer(slide, page_num: int, total: int) -> None:
    tb = slide.shapes.add_textbox(PptIn(0.55), PptIn(7.08), PptIn(10.5), PptIn(0.3))
    p = tb.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = "CareIQ Academic Prototype  •  Synthetic Data + UCI id=45 (CC BY 4.0)  •  NOT for Clinical Use"
    r.font.size = PptPt(9.5)
    r.font.color.rgb = P_MUTED
    pn = slide.shapes.add_textbox(PptIn(11.8), PptIn(7.08), PptIn(1.0), PptIn(0.3))
    pp = pn.text_frame.paragraphs[0]
    pp.alignment = PP_ALIGN.RIGHT
    pr = pp.add_run()
    pr.text = f"{page_num} / {total}"
    pr.font.size = PptPt(9.5)
    pr.font.color.rgb = P_MUTED


def _ppt_bullets(slide, items: list[str], left=0.65, top=1.35, width=12.0, height=5.3, size=17) -> None:
    tb = slide.shapes.add_textbox(PptIn(left), PptIn(top), PptIn(width), PptIn(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = PptPt(12)
        r = p.add_run()
        r.text = f"•  {item}"
        r.font.size = PptPt(size)
        r.font.color.rgb = P_TEXT


def _ppt_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def build_pptx() -> None:
    prs = Presentation()
    prs.slide_width = PptIn(13.333)
    prs.slide_height = PptIn(7.5)
    blank = prs.slide_layouts[6]
    TOTAL = 15

    # 1. Title slide
    s = prs.slides.add_slide(blank)
    _ppt_bg(s, P_DEEP)
    strip = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.18))
    strip.fill.solid(); strip.fill.fore_color.rgb = P_PRIM; strip.line.fill.background()
    badge = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(0.9), PptIn(1.55), PptIn(1.05), PptIn(1.05))
    badge.fill.solid(); badge.fill.fore_color.rgb = P_PRIM; badge.line.fill.background()
    btf = badge.text_frame; btf.paragraphs[0].alignment = PP_ALIGN.CENTER
    br = btf.paragraphs[0].add_run(); br.text = "CIQ"; br.font.size = PptPt(28); br.font.bold = True; br.font.color.rgb = P_WHITE
    tb = s.shapes.add_textbox(PptIn(0.9), PptIn(2.85), PptIn(11.5), PptIn(1.8))
    tf = tb.text_frame; tf.word_wrap = True
    r1 = tf.paragraphs[0].add_run(); r1.text = "CareIQ"; r1.font.size = PptPt(54); r1.font.bold = True; r1.font.color.rgb = P_WHITE
    p2 = tf.add_paragraph(); p2.space_before = PptPt(8)
    r2 = p2.add_run(); r2.text = "A Supervised Agentic AI-Based Healthcare Intelligence & Patient Management System"
    r2.font.size = PptPt(24); r2.font.color.rgb = P_LIGHT
    p3 = tf.add_paragraph(); p3.space_before = PptPt(16)
    r3 = p3.add_run(); r3.text = "Right Patient. Right Hospital. Right Bed. Right Information. Right Time."
    r3.font.size = PptPt(16); r3.font.italic = True; r3.font.color.rgb = PptRGB(147, 197, 253)
    foot = s.shapes.add_textbox(PptIn(0.9), PptIn(6.35), PptIn(11.5), PptIn(0.6))
    fr = foot.text_frame.paragraphs[0].add_run()
    fr.text = "Academic Prototype (Synthetic Data + UCI id=45 CC BY 4.0)  •  READY WITH CLIENT CONFIGURATION  •  Dec 2026"
    fr.font.size = PptPt(13); fr.font.color.rgb = P_LIGHT
    _ppt_notes(s, "Introduce CareIQ's goal, tagline, and clearly disclose it is an academic prototype using synthetic data.")

    slides_bullets = [
        ("Problem Identification & Motivation", "PROBLEM", [
            "Blind inter-hospital referrals send acute patients to facilities lacking ICU/specialist beds.",
            "Race conditions double-book last ICU beds or assign one ambulance to two emergencies.",
            "Cross-document contradictions (e.g., Penicillin allergy vs NKDA) risk unsafe handoffs.",
            "Premature discharges omit pending labs, medications, or confirmed follow-up slots.",
            "Ward infection patterns go unnoticed when records sit isolated in passive CRUD systems.",
        ], "Emphasize real operational failure modes that motivated an integrated, transaction-safe design."),
        ("Proposed Solution: CareIQ Modular Monolith", "SOLUTION", [
            "Separate Public Intake Portal (/, /register/*, /emergency) — ZERO confidential data exposed.",
            "Administrator-Only Blue & White ERP Console (/admin/*) — 53-table shared SQLite WAL DB.",
            "Unites PS-001..PS10, Ambulance Directory, 14-State Emergency Module, ML, GenAI & Agentic AI.",
            "Single-click Windows launchers: INSTALL.bat, CONFIGURE_AI.bat, START_CAREIQ.bat, BACKUP_DATA.bat.",
            "No microservices sprawl: clean modular monolith with atomic BEGIN IMMEDIATE transactions.",
        ], "Highlight why a modular monolith gives stronger transactional integrity for a hospital prototype."),
        ("System Architecture & Security", "ARCHITECTURE", [
            "Frontend: React 19 + TypeScript + Vite + Tailwind CSS v4 + Recharts + Lucide React.",
            "Backend: FastAPI + Pydantic v2 + SQLAlchemy + Alembic + ReportLab + PyMuPDF.",
            "Security: Admin-only login (403 legacy non-admin), scrypt hashing, CSRF, lockout, CSP headers.",
            "Auditability: Append-only SQLite audit_events (UPDATE/DELETE triggers); on_behalf_of_clinician logged.",
            "Verified: 144/144 unauthenticated sweep (0 leaks), hostile CORS 400, traversal & upload checks.",
        ], "Walk through the separation between public endpoints, authenticated admin ERP, and backend guards."),
        ("Five Original Operational Modules", "PS-001..PS10", [
            "PS-001 Smart Referral: Eligibility-first matching (AVAILABLE beds strictly before distance), PDF, EN/TE status.",
            "PS-002 Bed Intelligence: Atomic reserve [201, 409], cleaning state, 7-day balance + Ridge v2 companion.",
            "PS-003 Discrepancy Detector: Allergy (Ferrous sulfate ≠ Sulfa), unit & laterality checks; non-destructive review.",
            "PS9 Discharge Readiness: Hard 409 gate blocks incomplete checklists; PDF export; bed → CLEANING.",
            "PS10 Infection Surveillance: Ward time-window clustering ('potential cluster — NOT confirmed outbreak').",
        ], "Note that all five modules share one patient identity and appear in the Unified Patient Timeline."),
        ("Client Changes: Public Intake, Emergency & Ambulance", "CR-01..CR-05", [
            "Blue/white enterprise healthcare design (#1463DF, #123B75, #F5F8FC, #DC2626 emergency siren).",
            "Public Patient & Doctor Registrations create NO login accounts (Family shared-phone allowed).",
            "Emergency Module: 14-state strict graph; reported urgency ≠ system suggestion ≠ clinician review.",
            "Public /emergency shows 112/108 disclaimer; private driver AMB-DRV-103 strictly admin-only.",
            "Database partial unique index blocks assigning one ambulance to two active trips [201, 409].",
        ], "Point out how clinical accountability is preserved under admin-only login."),
        ("Supervised Agentic AI (12 Components)", "AGENTIC AI", [
            "Mapped directly to the 9-page Agentic AI System learning guide (pp. 2, 5–7, 9).",
            "13 Pydantic-validated tools across 6 capabilities with strict CAPABILITY_ALLOWLISTS.",
            "Dynamic proof: Hospital A full → replan_count=1 → Hospital B; flip 1 bed free → replan_count=0.",
            "SHA-256 parameter-bound approval gate blocks tampered executions (409 APPROVAL_HASH_MISMATCH).",
            "Honest mode label: DETERMINISTIC_SUPERVISED without key; GEMINI_LIVE ready when key configured.",
        ], "Explain why dynamic live-DB replanning proves genuine agency rather than hardcoded logs."),
        ("Generative AI Integration (Client-Configured Gemini)", "GENAI", [
            "Primary provider: Google Gemini via official google-genai v3.9.0 SDK.",
            "Deprecated gemini-2.5-flash (Dec 1, 2026) updated to gemini-3.5-flash-lite.",
            "Safety: Nonce XML-escaped <UNTRUSTED_SOURCE_*>, strict Pydantic schema, verbatim quote verifier.",
            "Zero API keys bundled — client runs CONFIGURE_AI.bat (masked input) + scripts/verify_live_genai.py.",
            "Without key: honestly surfaces MANUAL / TEMPLATE (Not AI) — live Gemini inference pending client key.",
        ], "Reassure the evaluator that no fake AI outputs are presented as live Gemini calls."),
        ("Heart Disease ML: Honest External Validation", "TRACK B ML", [
            "Official UCI Heart Disease id=45 (CC BY 4.0): 4 cohorts, 920 raw → 918 unique (2 dups dropped).",
            "Data defect caught: Switzerland 123/123 chol==0; VA 49 chol==0 & 1 trestbps==0 cleaned to NaN.",
            "v1 RF (Cleveland n=303): holdout AUC 0.9394 dropped to 0.8581 raw / sens 0.4892 / VA 0.7323 externally!",
            "Negative finding: Sigmoid calibration (v3) HURT unseen-site Brier (0.1579 → 0.1866) & ECE (0.1390 → 0.1884).",
            "Active v2 (LogReg+MissingIndicator, 3,093 B, -99.8% size): LOHO AUC 0.7934, F1 0.7891; v1/v3 rollback ready.",
        ], "This slide is strong for strict viva evaluators — highlight root-cause honesty over headline accuracy."),
        ("PS-002 Bed Demand Forecasting ML", "BED ML", [
            "Active v2: Ridge(alpha=1.0), 365-day synthetic ICU series (663 B, SHA-256 1a758dc5...).",
            "5-fold TimeSeriesSplit MAE 0.4354 ± 0.0793 vs Persistence 0.6467 & HistGBR 0.5924.",
            "9-scenario stress suite: +50%/+100% emergency surges, -40% discharges, seasonal, 3 depts, 15% missing.",
            "Linear Ridge extrapolates surges far better than tree-based HistGBR; 7d drift disclosed honestly.",
            "Runtime ml_registry.py enforces controlled 503 MODEL_INCOMPATIBLE_VERSION on corrupt/mismatched artifacts.",
        ], "Clarify that synthetic forecasting series do not establish real hospital forecasting accuracy."),
        ("Completed Training vs. Unexecuted Research Notebooks", "HONESTY", [
            "TRAINED & ACTIVE: Heart v2 (3 KB), Bed v2 (663 B) — verified load_compatible=True under sklearn 1.10.0.",
            "TRAINED & PRESERVED (Rollback): Heart v1 (1.4 MB), Heart v3 (11.3 KB), Bed v1 (726 B).",
            "UNEXECUTED COLAB NOTEBOOKS (NOT trained locally, NOT integrated):",
            "  • Track B CTGAN (RAM/torch), Track A DNA promoters (torch), Track C BreaKHis (GPU/disk), Track D OASIS-2 (DUA).",
            "Zero fabricated metrics; zero incompatible tabular/ultrasound substitutions.",
        ], "Emphasize crystal-clear separation between trained local models and unexecuted external templates."),
    ]

    for idx, (title, tag, bullets, notes) in enumerate(slides_bullets, start=2):
        sl = prs.slides.add_slide(blank)
        _ppt_bg(sl)
        _ppt_header(sl, title, tag)
        _ppt_bullets(sl, bullets)
        _ppt_footer(sl, idx, TOTAL)
        _ppt_notes(sl, notes)

    # Screenshot showcase slides (12, 13, 14)
    shot_slides = [
        (12, "Live Demo: Public Portal & Admin Dashboard", "UI DEMO", "01_public_landing.png", "05_admin_dashboard.png",
         "Public intake (left) vs authenticated blue/white Admin ERP dashboard (right).", "Point out clean separation of public and admin portals."),
        (13, "Live Demo: PS-002 Forecast & AI Intelligence Lab (v2)", "ML DEMO", "07_bed_forecast_executed.png", "08_ai_lab_heart_v2_verified.png",
         "7-day unclamped shortage forecast + Ridge v2 panel (left); Heart v2 81.3% & Bed v2 13 beds live (right).", "Highlight exact artifact SHA-256 provenance displayed on screen."),
        (14, "Live Demo: Model Registry & System Health", "GOVERNANCE", "10_model_registry_fixed.png", "11_system_health.png",
         "Model Registry amber NOT CONFIGURED Gemini chip (left); live System Health Center (right).", "Highlight honest reporting of pending Gemini key & optional Tesseract OCR."),
    ]
    for pnum, title, tag, img_l, img_r, cap, notes in shot_slides:
        sl = prs.slides.add_slide(blank)
        _ppt_bg(sl)
        _ppt_header(sl, title, tag)
        pl, pr = SHOTS / img_l, SHOTS / img_r
        if pl.is_file():
            sl.shapes.add_picture(str(pl), PptIn(0.5), PptIn(1.35), width=PptIn(6.0))
        if pr.is_file():
            sl.shapes.add_picture(str(pr), PptIn(6.8), PptIn(1.35), width=PptIn(6.0))
        ctb = sl.shapes.add_textbox(PptIn(0.55), PptIn(5.9), PptIn(12.2), PptIn(0.6))
        ctf = ctb.text_frame; ctf.word_wrap = True
        cr = ctf.paragraphs[0].add_run()
        cr.text = cap
        cr.font.size = PptPt(14); cr.font.italic = True; cr.font.color.rgb = P_MUTED
        _ppt_footer(sl, pnum, TOTAL)
        _ppt_notes(sl, notes)

    # 15. Conclusion & Handover
    s_end = prs.slides.add_slide(blank)
    _ppt_bg(s_end, P_DEEP)
    strip2 = s_end.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.18))
    strip2.fill.solid(); strip2.fill.fore_color.rgb = P_PRIM; strip2.line.fill.background()
    tb_e = s_end.shapes.add_textbox(PptIn(0.9), PptIn(1.3), PptIn(11.5), PptIn(4.8))
    tf_e = tb_e.text_frame; tf_e.word_wrap = True
    rh = tf_e.paragraphs[0].add_run()
    rh.text = "READY WITH CLIENT CONFIGURATION"
    rh.font.size = PptPt(36); rh.font.bold = True; rh.font.color.rgb = P_WHITE
    for line in [
        "All 5 operational modules (PS-001..PS10) & CR-01..10 client requirements verified.",
        "63/63 pytest regression tests + 6 real concurrency races + self-contained backup bundle test passing.",
        "Active v2 Heart & Bed models verified under pinned scikit-learn 1.10.0 (+ controlled 503 guard).",
        "Complete handover: DOCX + PDF report, PPTX deck, 62 Q&As, 4 unexecuted Colab notebooks, START_HERE.",
        "Client Next Steps: Run CONFIGURE_AI.bat with own GEMINI_API_KEY; optionally install Tesseract OCR.",
    ]:
        pe = tf_e.add_paragraph(); pe.space_before = PptPt(16)
        re = pe.add_run(); re.text = f"✓  {line}"; re.font.size = PptPt(18); re.font.color.rgb = P_LIGHT
    fp = s_end.shapes.add_textbox(PptIn(0.9), PptIn(6.5), PptIn(11.5), PptIn(0.4))
    fr = fp.text_frame.paragraphs[0].add_run()
    fr.text = "Thank you — Questions & Live Demonstration  •  15 / 15"
    fr.font.size = PptPt(14); fr.font.color.rgb = PptRGB(147, 197, 253)
    _ppt_notes(s_end, "Close by summarizing verified achievements and transparent client-configuration items.")

    PPTX_OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_OUT))
    print(f"[OK] PPTX saved: {PPTX_OUT} ({PPTX_OUT.stat().st_size:,} bytes, {len(prs.slides)} slides)")


if __name__ == "__main__":
    build_docx()
    build_pptx()
