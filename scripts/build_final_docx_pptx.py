"""Generates the final client-ready Word Academic Report (.docx) and
21-Slide PowerPoint Presentation (.pptx) inside CAREIQ_RELEASE_STAGE/CAREIQ/.

Run using $env:TEMP\\careiq_docgen_venv (keeps backend/requirements.txt untouched).
Zero invented student names, university details, or fabricated claims.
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
STAGE = ROOT / "CAREIQ_RELEASE_STAGE" / "CAREIQ"
DIAG = STAGE / "06_DIAGRAMS_AND_SCREENSHOTS"
SHOTS = ROOT / "final_resolution" / "evidence" / "screenshots"

DOCX_OUT = STAGE / "03_ACADEMIC_DOCUMENTATION" / "CAREIQ_PROJECT_REPORT.docx"
PPTX_OUT = STAGE / "04_PRESENTATION" / "CAREIQ_PROJECT_PRESENTATION.pptx"

DEEP = RGBColor(18, 59, 117)
BLUE = RGBColor(20, 99, 223)
DARK = RGBColor(20, 36, 58)
MUTED = RGBColor(100, 116, 139)

P_DEEP = PptRGB(18, 59, 117)
P_PRIM = PptRGB(20, 99, 223)
P_LIGHT = PptRGB(234, 243, 255)
P_BG = PptRGB(245, 248, 252)
P_TEXT = PptRGB(20, 36, 58)
P_MUTED = PptRGB(100, 116, 139)
P_WHITE = PptRGB(255, 255, 255)


def _shade(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _tbl(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        p = t.rows[0].cells[i].paragraphs[0]
        r = p.add_run(h)
        r.bold = True; r.font.size = Pt(9); r.font.color.rgb = RGBColor(255, 255, 255)
        _shade(t.rows[0].cells[i], "123B75")
    for idx, row in enumerate(rows):
        cells = t.add_row().cells
        bg = "F5F8FC" if idx % 2 == 1 else "FFFFFF"
        for i, val in enumerate(row):
            p = cells[i].paragraphs[0]
            r = p.add_run(val)
            r.font.size = Pt(8.5); r.font.color.rgb = DARK
            _shade(cells[i], bg)
    doc.add_paragraph("")


def _h1(doc: Document, text: str) -> None:
    p = doc.add_heading(text, level=1)
    for r in p.runs:
        r.font.color.rgb = DEEP; r.font.name = "Calibri"


def _p(doc: Document, text: str, bold_prefix: str = "") -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4.5)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True; rb.font.size = Pt(9.8); rb.font.color.rgb = DARK
    r = p.add_run(text)
    r.font.size = Pt(9.8); r.font.color.rgb = DARK


def _b(doc: Document, items: list[str]) -> None:
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(item)
        r.font.size = Pt(9.3); r.font.color.rgb = DARK


def _fig(doc: Document, path: Path, caption: str, width_in: float = 6.2) -> None:
    if not path.is_file() or path.stat().st_size < 10000:
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(path), width=Inches(width_in))
    cp = doc.add_paragraph()
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rc = cp.add_run(caption)
    rc.italic = True; rc.font.size = Pt(8.2); rc.font.color.rgb = MUTED
    doc.add_paragraph("")


def _setup_footer(doc: Document) -> None:
    sec = doc.sections[0]
    sec.different_first_page_header_footer = True
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("CareIQ — Academic Decision-Support Prototype (Synthetic Sample Data)  •  Not Clinically Validated")
    r.font.size = Pt(8); r.font.color.rgb = MUTED


def build_docx() -> None:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(9.8)
    _setup_footer(doc)

    # Cover Page (Editable student fields — zero invented names!)
    p0 = doc.add_paragraph(); p0.alignment = WD_ALIGN_PARAGRAPH.CENTER; p0.paragraph_format.space_before = Pt(55)
    r0 = p0.add_run("FINAL YEAR PROJECT REPORT")
    r0.bold = True; r0.font.size = Pt(12); r0.font.color.rgb = BLUE

    pt = doc.add_paragraph(); pt.alignment = WD_ALIGN_PARAGRAPH.CENTER; pt.paragraph_format.space_before = Pt(12)
    rt = pt.add_run("CareIQ")
    rt.bold = True; rt.font.size = Pt(40); rt.font.color.rgb = DEEP

    ps = doc.add_paragraph(); ps.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = ps.add_run("An Agentic AI-Based Healthcare Intelligence\nand Patient Management System")
    rs.bold = True; rs.font.size = Pt(17); rs.font.color.rgb = DARK

    ptg = doc.add_paragraph(); ptg.alignment = WD_ALIGN_PARAGRAPH.CENTER; ptg.paragraph_format.space_before = Pt(10)
    rtg = ptg.add_run("Right Patient. Right Hospital. Right Bed. Right Information. Right Time.")
    rtg.italic = True; rtg.font.size = Pt(11); rtg.font.color.rgb = MUTED

    doc.add_paragraph("")
    _tbl(doc, ["Submission Field", "Editable Details"], [
        ["Submitted By", "[Student Name] — Register No: [Register Number]"],
        ["Department / Program", "[Department Name] — [Degree / Program]"],
        ["Institution", "[University / College Name]"],
        ["Project Guide", "[Guide Name & Designation]"],
        ["Academic Year", "[YYYY–YYYY]"],
        ["Application Category", "Healthcare Intelligence and Decision Support System"],
    ])
    pm = doc.add_paragraph(); pm.alignment = WD_ALIGN_PARAGRAPH.CENTER; pm.paragraph_format.space_before = Pt(30)
    rm = pm.add_run("Academic Prototype — Synthetic Sample Data & UCI Heart Disease (id=45, CC BY 4.0)\nRelease Status: READY WITH CLIENT CONFIGURATION  •  Not Clinically Validated")
    rm.font.size = Pt(9); rm.font.color.rgb = MUTED
    doc.add_page_break()

    # Table of Contents
    _h1(doc, "Table of Contents")
    toc = [
        ["1. Abstract", "15. Generative AI Implementation"],
        ["2. Introduction", "16. Agentic AI Implementation"],
        ["3. Problem Statement", "17. Machine Learning Methodology"],
        ["4. Project Objectives", "18. Dataset Descriptions"],
        ["5. Project Scope", "19. Model Evaluation"],
        ["6. Literature Review", "20. Implementation Details"],
        ["7. Existing System", "21. Testing Methodology"],
        ["8. Proposed System", "22. Actual Test Results"],
        ["9. Requirements Analysis", "23. Application Screenshots"],
        ["10. Feasibility Analysis", "24. Security and Privacy"],
        ["11. System Architecture", "25. Project Limitations"],
        ["12. Software Design (UML / DFD / Seq.)", "26. Future Scope"],
        ["13. Database Design (53 Tables)", "27. Conclusion"],
        ["14. Module Descriptions", "28. References"],
    ]
    _tbl(doc, ["Part I", "Part II"], toc)
    doc.add_page_break()

    _h1(doc, "1. Abstract")
    _p(doc, "CareIQ is an end-to-end supervised Agentic AI healthcare intelligence and hospital management prototype built as a modular monolith using React 19, TypeScript, Vite, Tailwind CSS v4, FastAPI, SQLAlchemy, Alembic, SQLite (WAL mode), Scikit-learn 1.10.0, PyMuPDF, ReportLab, and the official Google Gemini SDK (google-genai v3.9.0, default gemini-3.5-flash-lite). It separates a public intake portal from an administrator-only blue-and-white ERP console uniting Smart Referral (PS-001), Bed Allocation Intelligence (PS-002), Medical Report Discrepancy Detection (PS-003), Discharge Readiness (PS9), Infection Surveillance (PS10), a 14-state Emergency module, and an Ambulance Directory. Multi-cohort external evaluation on UCI Heart Disease (id=45, n=918 unique zero-cleaned records) exposed single-site overfitting and guided promotion of compact v2 models with rollback safety and controlled HTTP 503 compatibility handling. All 63 automated tests pass, zero API keys are bundled, and four external Colab/Kaggle research notebooks are transparently marked unexecuted.")

    for heading, body in [
        ("2. Introduction", "Coordinating inter-hospital referrals, critical bed capacity, conflicting diagnostic reports, and safe patient discharges remains difficult when hospitals rely on isolated, passive CRUD applications. CareIQ integrates these workflows into a cohesive academic decision-support prototype emphasizing safety, traceability, and human supervision."),
        ("3. Problem Statement", "Hospitals routinely encounter: (a) blind referrals to facilities lacking specialist capabilities or truly available ICU beds; (b) concurrency race conditions double-booking last beds or ambulances; (c) undetected cross-document contradictions (e.g., Penicillin allergy vs NKDA); (d) premature discharges missing labs, medications, or follow-up slots; and (e) unnoticed ward syndrome clusters."),
        ("4. Project Objectives", "1) Unify PS-001 through PS10 on a single 53-table relational database. 2) Provide public patient and doctor registrations creating zero login accounts, alongside administrator-only authentication. 3) Implement a dedicated emergency module and privacy-masked ambulance directory. 4) Deliver a supervised 12-component Agentic AI orchestrator with live-DB replanning and SHA-256 human approvals. 5) Integrate Google Gemini safely with quote verification and honest fallback. 6) Execute reproducible, leakage-free ML evaluation."),
        ("5. Project Scope", "In Scope: Public intake, admin ERP, all five operational modules, emergency & ambulance management, deterministic supervised Agentic AI, Gemini integration ready for user API key, local Heart v2 & Bed v2 models, Windows installers/backups, and automated testing. Out of Scope: Clinical diagnosis/treatment, live emergency dispatch/GPS telemetry, real patient PHI, multi-actor clinician OIDC/SSO, and local training of heavy imaging/genomic/MRI research tracks."),
        ("6. Literature Review", "CareIQ builds on UCI Heart Disease multi-cohort benchmarking (Detrano et al., 1989), BreaKHis breast histopathology (Spanhol et al., 2016), OASIS-2/3 longitudinal neuroimaging (Marcus et al., 2010; LaMontagne et al., 2019), Genomic Benchmarks (Grešová et al., 2023), OWASP Web/API Security Top 10, and supervised agentic system design principles."),
        ("7. Existing System", "Conventional hospital CRUD applications store static records without live concurrency locking, cross-document safety checks, eligibility-first transfer matching, or grounded AI verification — leaving operational errors dependent on manual review."),
        ("8. Proposed System", "CareIQ implements a modular monolith unifying presentation, REST API gateway, domain services, supervised agent orchestration, AI/ML layers, and SQLite WAL persistence under one canonical patient identity."),
        ("9. Requirements Analysis", "Functional: Public registration/status tracking, admin RBAC, PS-001..PS10, 14-state emergency workflow, ambulance locks, AI Lab, Agent Activity Center, Registries, System Health, backups. Non-Functional: Foreign keys, CHECK constraints, append-only audit log, scrypt hashing, CSRF, lockout, CSP headers, responsive 390–1440px UI, path-with-spaces compatibility, zero bundled credentials."),
        ("10. Feasibility Analysis", "Technical: Runs on standard Windows 10/11 laptops (8 GB RAM) with Python 3.12 and prebuilt frontend assets. Operational: Turnkey Windows .bat launchers require zero multi-terminal setup. Economic: Open-source stack with optional free-tier Google AI Studio API key."),
    ]:
        _h1(doc, heading)
        _p(doc, body)

    doc.add_page_break()
    _h1(doc, "11. System Architecture")
    _fig(doc, DIAG / "Architecture" / "01_system_architecture.png", "Figure 1: Complete CareIQ System Architecture (Modular Monolith).")
    _fig(doc, DIAG / "Architecture" / "02_application_workflow.png", "Figure 2: Six-Stage End-to-End Application Workflow.")

    _h1(doc, "12. Software Design (UML, DFDs & Sequence Diagrams)")
    _fig(doc, DIAG / "UML" / "08_uml_use_case.png", "Figure 3: UML Use Case Diagram.")
    _fig(doc, DIAG / "UML" / "09_dfd_level_0.png", "Figure 4: Data Flow Diagram — Level 0 (Context).")
    _fig(doc, DIAG / "UML" / "10_dfd_level_1.png", "Figure 5: Data Flow Diagram — Level 1.")
    _fig(doc, DIAG / "UML" / "12_referral_sequence.png", "Figure 6: Smart Hospital Referral Sequence Diagram (PS-001).")
    _fig(doc, DIAG / "UML" / "13_bed_reservation_sequence.png", "Figure 7: Atomic Bed Reservation Sequence Diagram (PS-002).")

    doc.add_page_break()
    _h1(doc, "13. Database Design (53 Tables)")
    _fig(doc, DIAG / "Database" / "15_database_er_diagram.png", "Figure 8: Grouped Entity-Relationship Diagram (SQLite 3 WAL, 53 tables).")
    _p(doc, "Enforces PRAGMA foreign_keys=1, Alembic schema versioning, SQL CHECK constraints, partial unique indexes (uq_bed_active_reservation, active referral hold, active ambulance lock, unique follow-up slot), and BEFORE UPDATE / BEFORE DELETE append-only audit triggers.")

    _h1(doc, "14. Module Descriptions")
    _tbl(doc, ["Module", "Verified Capabilities & Safety Guarantees"], [
        ["PS-001 Smart Referral", "Eligibility-first hospital matching (AVAILABLE beds strictly before distance), PDF export, EN/TE public status token, counter-referral closure."],
        ["PS-002 Bed Intelligence", "Live counts, atomic BEGIN IMMEDIATE reserve [201, 409], cleaning lifecycle, 7-day balance + Ridge v2 companion projection (shortages never clamped)."],
        ["PS-003 Discrepancy Detector", "Allergy, unit, and laterality conflicts; word-boundary prevents Ferrous sulfate ↔ Sulfa false positive; non-destructive clinician review."],
        ["PS9 Discharge Readiness", "Hard HTTP 409 gate if labs pending, meds empty, instructions unreviewed, or follow-up unbooked; edit invalidates confirmation; bed → CLEANING."],
        ["PS10 Infection Surveillance", "Time-window clustering by (hospital, ward, category); flags potential clusters only (never claims confirmed outbreaks)."],
        ["Public Intake & Admin Auth", "Patient & doctor public forms create ZERO logins; family shared phone allowed; legacy non-admin accounts rejected HTTP 403."],
        ["Emergency & Ambulances", "14-state controlled graph; reported vs suggested vs clinician-reviewed urgency; private driver AMB-DRV-103 hidden publicly; atomic trip lock."],
    ])

    _h1(doc, "15. Generative AI Implementation")
    _fig(doc, DIAG / "Architecture" / "06_genai_pipeline.png", "Figure 9: Generative AI Processing, Grounding & Fallback Pipeline.")
    _p(doc, "Integrates Google Gemini via google-genai v3.9.0 defaulting to gemini-3.5-flash-lite (replacing deprecated gemini-2.5-flash). Untrusted source text is XML-escaped inside nonce tags (<UNTRUSTED_SOURCE_*>), parsed strictly via Pydantic, and verified verbatim against source_id/page before entering DRAFT review. Missing API keys transparently degrade to MANUAL / TEMPLATE (Not AI). Zero keys are packaged; live verification runs via scripts/verify_live_genai.py after user setup.")

    _h1(doc, "16. Agentic AI Implementation")
    _fig(doc, DIAG / "Architecture" / "04_agentic_ai_architecture.png", "Figure 10: 12-Component Supervised Agentic AI Architecture.")
    _fig(doc, DIAG / "Architecture" / "05_agent_execution_lifecycle.png", "Figure 11: Agent Execution Lifecycle & Dynamic Replanning Loop.")
    _fig(doc, DIAG / "UML" / "11_human_approval_workflow.png", "Figure 12: SHA-256 Parameter-Bound Human Approval Gate.")

    doc.add_page_break()
    _h1(doc, "17. Machine Learning Methodology")
    _fig(doc, DIAG / "Architecture" / "07_ml_training_inference_pipeline.png", "Figure 13: ML Training, Versioning & Runtime Compatibility Pipeline.")
    _h1(doc, "18. Dataset Descriptions & 19. Model Evaluation")
    _tbl(doc, ["Artifact / Track", "Dataset & License", "Status", "Measured Metric / Limitation"], [
        ["Active Heart v2 (3,093 B)", "UCI id=45, 4 cohorts (CC BY 4.0, n=918)", "Trained & Active", "Mean LOHO AUC 0.7934, F1 0.7891, PR-AUC 0.8914, Brier 0.1589, ECE 0.1418; pooled 0.8709 [0.8472, 0.8930]."],
        ["Rollback Heart v1 (1.40 MB)", "Cleveland only (n=303, seed=42)", "Preserved (Rollback)", "Holdout 0.9394 fell externally to 0.8581 raw (0.8624 cleaned), sens 0.4892, VA 0.7323 (n=617)."],
        ["Staged Heart v3 (11.3 KB)", "4 cohorts + inner sigmoid CV", "Preserved (Neg. Finding)", "Platt scaling HURT unseen-site Brier (0.1579→0.1866) & ECE (0.1390→0.1884)."],
        ["Active Bed v2 (663 B)", "Synthetic 365d ICU (seed=2026)", "Trained & Active", "5-fold TS-CV MAE 0.4354 ± 0.0793 vs Persistence 0.6467 & HistGBR 0.5924."],
        ["Rollback Bed v1 (726 B)", "Synthetic 90d ICU", "Preserved (Rollback)", "MAE 0.6249 / RMSE 0.8552 vs Persistence 0.9667."],
        ["4 Colab Notebooks", "CTGAN, DNA, BreaKHis, OASIS-2", "UNEXECUTED (NOT Trained)", "RAM/disk/GPU/DUA blocked. Templates only; NOT integrated into runtime."],
    ])
    _p(doc, "UCI id=45 data inspection uncovered 2 duplicate rows (920→918 unique) and invalid zero encoding (Switzerland 123/123 chol==0; VA 49 chol==0, 1 trestbps==0). Active v2 cleans impossible zeros to NaN and shares identical preprocessing at inference time. Note: individual patient probabilities (e.g., 81.3% in AI Lab) are NOT overall model accuracy.", bold_prefix="Data Integrity & Interpretation: ")

    _h1(doc, "20. Implementation Details, 21. Testing Methodology & 22. Actual Test Results")
    _tbl(doc, ["Verification Area", "Method", "Result"], [
        ["Backend Automated Suite", "pytest (10 modules + concurrency + guards)", "63 / 63 PASSED in 147.09s (0 failures)"],
        ["Isolated Backup Bundle Test", "tmp_path SQLite DB + tamper check", "PASSED (zero runtime DB dependency; NO .env secrets)"],
        ["Model Runtime Compatibility", "Pinned Python 3.12.10 / sklearn 1.10.0", "5 / 5 load_compatible=True; corrupt → HTTP 503"],
        ["Concurrency Race Tests", "ThreadPoolExecutor real DB locks", "6 / 6 PASSED ([201, 409] / [200, 409])"],
        ["Security Sweep", "Unauth API / CSRF / CORS / uploads", "144 / 144 (0 leaks); legacy logins 403; hostile CORS 400"],
        ["Frontend Build & Browser QA", "tsc && vite build + Chrome CDP", "2,103 modules, 0 errors, 0 console errors, 0px mobile overflow"],
        ["Live Gemini Verification", "scripts/verify_live_genai.py", "PENDING USER API KEY (exit 2)"],
    ])

    doc.add_page_break()
    _h1(doc, "23. Application Screenshots")
    for fn, cap in [
        ("01_public_landing.png", "Figure 14: Public CareIQ landing portal (1440×900 blue & white theme)."),
        ("05_admin_dashboard.png", "Figure 15: Authenticated Admin Operations Dashboard (live DB metrics)."),
        ("06_admin_emergency.png", "Figure 16: Dedicated Emergency Cases Queue."),
        ("07_bed_forecast_executed.png", "Figure 17: PS-002 7-Day Forecast & Ridge v2 Companion Panel."),
        ("08_ai_lab_heart_v2_verified.png", "Figure 18: AI Intelligence Lab executing Heart v2 & Bed v2."),
        ("10_model_registry_fixed.png", "Figure 19: Model Registry (active v2 & amber NOT CONFIGURED Gemini chip)."),
        ("11_system_health.png", "Figure 20: System Health Center."),
    ]:
        _fig(doc, SHOTS / fn, cap, 5.9)

    for heading, body in [
        ("24. Security and Privacy", "Enforces admin-only auth, scrypt hashing, HttpOnly session cookies, CSRF double-submit tokens, persistent account lockout, strict CORS, CSP headers, UUID upload storage with magic-byte validation, nonce XML prompt escaping, SHA-256 approval hash binding, and append-only audit triggers. Zero API keys or real patient records ship in the archive."),
        ("25. Project Limitations", "Academic prototype only — not clinically validated. Admin-entered clinician attributions are not cryptographic multi-actor signatures. Ambulance statuses are manual (not live GPS). Live Gemini calls await the user's API key. Scanned image OCR awaits optional Tesseract installation. Bed forecasting uses synthetic data. Four external Colab research notebooks remain unexecuted."),
        ("26. Future Scope", "Per-clinician OIDC/MFA RBAC, PostgreSQL + Redis, HTTPS/KMS off-host backups, FHIR/HL7 exchange, prospective IRB-approved multi-site validation, live ambulance telemetry, and GPU execution of the four research notebooks."),
        ("27. Conclusion", "CareIQ achieves READY WITH CLIENT CONFIGURATION status — a cohesive, technically defensible, security-hardened, and thoroughly verified Agentic AI healthcare intelligence prototype ready for installation, study, demonstration, and academic evaluation."),
    ]:
        _h1(doc, heading)
        _p(doc, body)

    _h1(doc, "28. References")
    _b(doc, [
        "Detrano, R. et al. (1989). International application of a new probability algorithm for the diagnosis of coronary artery disease. Am. J. Cardiol., 64(5), 304–310. UCI Heart Disease Dataset (id=45), CC BY 4.0.",
        "Spanhol, F. A. et al. (2016). A dataset for breast cancer histopathological image classification (BreaKHis). IEEE Trans. Biomed. Eng., 63(7), 1455–1462.",
        "Marcus, D. S. et al. (2010) & LaMontagne, P. J. et al. (2019). OASIS-2 / OASIS-3 longitudinal neuroimaging datasets. WUSTL.",
        "Grešová, K. et al. (2023). Genomic Benchmarks. BMC Genomic Data, 24(1).",
        "Google AI for Developers (2026). Gemini API documentation & model deprecation notice (gemini-2.5-flash → gemini-3.5-flash-lite).",
        "OWASP Foundation. Web & API Security Top 10.",
    ])

    DOCX_OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(DOCX_OUT))
    print(f"[OK] DOCX saved: {DOCX_OUT} ({DOCX_OUT.stat().st_size:,} bytes)")


# ---------------------------------------------------------------------------
# 21-Slide Widescreen PPTX Presentation
# ---------------------------------------------------------------------------

def _ppt_bg(s, color=P_BG) -> None:
    f = s.background.fill; f.solid(); f.fore_color.rgb = color


def _ppt_hdr(s, title: str, tag: str) -> None:
    bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.95))
    bar.fill.solid(); bar.fill.fore_color.rgb = P_DEEP; bar.line.fill.background()
    acc = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0.95), PptIn(13.333), PptIn(0.06))
    acc.fill.solid(); acc.fill.fore_color.rgb = P_PRIM; acc.line.fill.background()
    tb = s.shapes.add_textbox(PptIn(0.55), PptIn(0.20), PptIn(10.5), PptIn(0.55))
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = title; r.font.size = PptPt(24); r.font.bold = True; r.font.color.rgb = P_WHITE
    pl = s.shapes.add_textbox(PptIn(11.1), PptIn(0.30), PptIn(1.7), PptIn(0.35))
    pp = pl.text_frame.paragraphs[0]; pp.alignment = PP_ALIGN.RIGHT
    pr = pp.add_run(); pr.text = tag; pr.font.size = PptPt(11); pr.font.bold = True; pr.font.color.rgb = P_LIGHT


def _ppt_ftr(s, n: int, total: int) -> None:
    tb = s.shapes.add_textbox(PptIn(0.55), PptIn(7.06), PptIn(10.8), PptIn(0.3))
    r = tb.text_frame.paragraphs[0].add_run()
    r.text = "CareIQ — Academic Decision-Support Prototype (Synthetic Sample Data)  •  Not Clinically Validated"
    r.font.size = PptPt(9.5); r.font.color.rgb = P_MUTED
    pn = s.shapes.add_textbox(PptIn(11.8), PptIn(7.06), PptIn(1.0), PptIn(0.3))
    pp = pn.text_frame.paragraphs[0]; pp.alignment = PP_ALIGN.RIGHT
    pr = pp.add_run(); pr.text = f"{n} / {total}"; pr.font.size = PptPt(9.5); pr.font.color.rgb = P_MUTED


def _ppt_bullets(s, items: list[str], left=0.65, top=1.4, width=12.0, size=17) -> None:
    tb = s.shapes.add_textbox(PptIn(left), PptIn(top), PptIn(width), PptIn(5.3))
    tf = tb.text_frame; tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = PptPt(13)
        r = p.add_run(); r.text = f"•  {item}"; r.font.size = PptPt(size); r.font.color.rgb = P_TEXT


def _ppt_img_slide(prs, blank, num: int, total: int, title: str, tag: str, img_path: Path, caption: str, notes: str) -> None:
    s = prs.slides.add_slide(blank)
    _ppt_bg(s); _ppt_hdr(s, title, tag)
    if img_path.is_file():
        s.shapes.add_picture(str(img_path), PptIn(0.9), PptIn(1.22), width=PptIn(11.5))
    cb = s.shapes.add_textbox(PptIn(0.7), PptIn(6.48), PptIn(11.9), PptIn(0.45))
    cp = cb.text_frame.paragraphs[0]; cp.alignment = PP_ALIGN.CENTER
    cr = cp.add_run(); cr.text = caption; cr.font.size = PptPt(12.5); cr.font.italic = True; cr.font.color.rgb = P_MUTED
    _ppt_ftr(s, num, total)
    s.notes_slide.notes_text_frame.text = notes


def build_pptx() -> None:
    prs = Presentation()
    prs.slide_width = PptIn(13.333); prs.slide_height = PptIn(7.5)
    blank = prs.slide_layouts[6]
    TOTAL = 21

    # 1. Title
    s = prs.slides.add_slide(blank); _ppt_bg(s, P_DEEP)
    strip = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.18))
    strip.fill.solid(); strip.fill.fore_color.rgb = P_PRIM; strip.line.fill.background()
    badge = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(0.9), PptIn(1.4), PptIn(1.0), PptIn(1.0))
    badge.fill.solid(); badge.fill.fore_color.rgb = P_PRIM; badge.line.fill.background()
    btf = badge.text_frame; btf.paragraphs[0].alignment = PP_ALIGN.CENTER
    br = btf.paragraphs[0].add_run(); br.text = "CIQ"; br.font.size = PptPt(26); br.font.bold = True; br.font.color.rgb = P_WHITE
    tb = s.shapes.add_textbox(PptIn(0.9), PptIn(2.65), PptIn(11.5), PptIn(2.6))
    tf = tb.text_frame; tf.word_wrap = True
    r1 = tf.paragraphs[0].add_run(); r1.text = "CareIQ"; r1.font.size = PptPt(54); r1.font.bold = True; r1.font.color.rgb = P_WHITE
    p2 = tf.add_paragraph(); p2.space_before = PptPt(8)
    r2 = p2.add_run(); r2.text = "An Agentic AI-Based Healthcare Intelligence & Patient Management System"; r2.font.size = PptPt(23); r2.font.color.rgb = P_LIGHT
    p3 = tf.add_paragraph(); p3.space_before = PptPt(16)
    r3 = p3.add_run(); r3.text = "Right Patient. Right Hospital. Right Bed. Right Information. Right Time."; r3.font.size = PptPt(15); r3.font.italic = True; r3.font.color.rgb = PptRGB(147, 197, 253)
    p4 = tf.add_paragraph(); p4.space_before = PptPt(32)
    r4 = p4.add_run(); r4.text = "Presented By: [Student Name]  |  [Register Number]  |  Guide: [Guide Name]  |  [Institution Name]"; r4.font.size = PptPt(13); r4.font.color.rgb = P_LIGHT
    s.notes_slide.notes_text_frame.text = "Introduce CareIQ, fill in your student/university details before presenting, and disclose it is an academic prototype using synthetic data."

    bullet_slides = [
        (2, "Problem Statement", "PROBLEM", [
            "Blind inter-hospital referrals send urgent patients to facilities lacking ICU or specialty beds.",
            "Concurrent requests double-book last beds or assign one ambulance to two emergency trips.",
            "Cross-document contradictions (e.g., Penicillin allergy vs NKDA) create handoff risk.",
            "Premature discharges miss pending labs, medications, or confirmed follow-up slots.",
            "Ward infection patterns stay hidden inside isolated, passive record tables.",
        ], "Frame the five operational gaps that CareIQ solves together."),
        (3, "Project Objectives", "OBJECTIVES", [
            "Unify five core modules (PS-001 to PS10) on one shared 53-table relational database.",
            "Separate public patient/doctor intake from an administrator-only ERP console.",
            "Enforce concurrency-safe bed and ambulance locking at the database engine level.",
            "Build a 12-component supervised Agentic AI engine with dynamic live-DB replanning.",
            "Integrate Google Gemini safely and evaluate ML models honestly across multiple cohorts.",
        ], "Walk through each measurable engineering objective."),
        (4, "Existing System Limitations", "EXISTING", [
            "Passive CRUD forms store data without cross-module timeline linkage.",
            "No transaction-level lock prevents simultaneous bed or ambulance double-booking.",
            "Manual copy-paste transfers risk dropping critical allergies or unit mismatches.",
            "Static AI demos fabricate outputs without grounding quotes or honest fallbacks.",
        ], "Contrast static hospital forms with transaction-safe decision support."),
        (5, "Proposed Solution: CareIQ", "SOLUTION", [
            "Modular monolith: React 19 + TypeScript frontend | FastAPI + SQLAlchemy backend | SQLite WAL DB.",
            "Blue-and-white healthcare ERP design (#1463DF, #123B75, #F5F8FC, #DC2626 emergency alerts).",
            "Public portal creates zero login accounts; only authorized administrators enter /admin/*.",
            "Turnkey Windows scripts: INSTALL_CAREIQ.bat, CONFIGURE_AI.bat, START_CAREIQ.bat, BACKUP_CAREIQ.bat.",
        ], "Explain why a modular monolith gives stronger ACID guarantees than microservices."),
    ]
    for num, title, tag, items, notes in bullet_slides:
        sl = prs.slides.add_slide(blank); _ppt_bg(sl); _ppt_hdr(sl, title, tag)
        _ppt_bullets(sl, items); _ppt_ftr(sl, num, TOTAL)
        sl.notes_slide.notes_text_frame.text = notes

    _ppt_img_slide(prs, blank, 6, TOTAL, "CareIQ System Architecture", "ARCHITECTURE",
                   DIAG / "Architecture" / "01_system_architecture.png",
                   "Modular monolith connecting public/admin portals, FastAPI, 12-component Agentic AI, Gemini, ML v2, and SQLite WAL.",
                   "Trace a request from the browser through FastAPI security down to domain services and SQLite WAL.")
    _ppt_img_slide(prs, blank, 7, TOTAL, "Complete Patient Workflow", "WORKFLOW",
                   DIAG / "Architecture" / "02_application_workflow.png",
                   "Every stage updates one canonical Patient MRN across registration, records, referral, admission, and discharge.",
                   "Walk left to right following one synthetic patient through the full journey.")

    # 8. Five Operational Modules
    sl8 = prs.slides.add_slide(blank); _ppt_bg(sl8); _ppt_hdr(sl8, "Five Operational Modules", "CORE MODULES")
    _ppt_bullets(sl8, [
        "PS-001 Smart Referral: Eligibility-first filter (AVAILABLE beds before distance), PDF export, EN/TE status token.",
        "PS-002 Bed Allocation Intelligence: Atomic lock [201, 409], cleaning turnover, 7-day balance + Ridge v2 companion.",
        "PS-003 Discrepancy Detector: Allergy (Ferrous sulfate ≠ Sulfa), unit & laterality checks; non-destructive review.",
        "PS9 Discharge Readiness: Hard HTTP 409 gate blocks incomplete checklists; bed moves to CLEANING automatically.",
        "PS10 Infection Surveillance: Ward time-window clustering (explicitly labeled potential cluster, not outbreak).",
    ])
    _ppt_ftr(sl8, 8, TOTAL)
    sl8.notes_slide.notes_text_frame.text = "Highlight that all five modules share one patient identity and timeline."

    # 9. Generative AI
    sl9 = prs.slides.add_slide(blank); _ppt_bg(sl9); _ppt_hdr(sl9, "Generative AI Integration (Google Gemini)", "GENAI")
    _ppt_bullets(sl9, [
        "Official google-genai v3.9.0 SDK defaulting to gemini-3.5-flash-lite (replaces deprecated gemini-2.5-flash).",
        "Prompt safety: XML-escaped <UNTRUSTED_SOURCE_*> nonce tags + strict Pydantic JSON schema validation.",
        "Grounding: Verbatim quote verifier checks exact source ID and page number before DRAFT review.",
        "Zero bundled keys: User enters own key privately via CONFIGURE_AI.bat (verified with verify_live_genai.py).",
        "Honest fallback: Without key, transparently labels MANUAL / TEMPLATE (Not AI).",
    ])
    _ppt_ftr(sl9, 9, TOTAL)
    sl9.notes_slide.notes_text_frame.text = "Emphasize that Gemini is an external pretrained API and never fakes outputs when unconfigured."

    # 10. Agentic AI
    sl10 = prs.slides.add_slide(blank); _ppt_bg(sl10); _ppt_hdr(sl10, "Supervised Agentic AI (12 Components)", "AGENTIC AI")
    _ppt_bullets(sl10, [
        "12 components: Goal, Perception, Reasoning, Planning, Memory, Knowledge, 13 Tools, Action, Reflection, Autonomy, Orchestration, Guardrails.",
        "13 Pydantic-validated tools restricted by strict CAPABILITY_ALLOWLISTS (read/draft L3 vs state-change L2).",
        "Dynamic proof: Hospital A full → replan_count=1 → Hospital B; flip 1 bed free → replan_count=0.",
        "SHA-256 parameter-bound approval gate blocks tampered requests (HTTP 409 APPROVAL_HASH_MISMATCH).",
        "Honest reasoning badge: DETERMINISTIC_SUPERVISED without key; GEMINI_LIVE ready once configured.",
    ])
    _ppt_ftr(sl10, 10, TOTAL)
    sl10.notes_slide.notes_text_frame.text = "Explain the difference between passive GenAI text generation and live tool-using agentic workflows."

    _ppt_img_slide(prs, blank, 11, TOTAL, "Agent Execution Lifecycle & Replanning", "LIFECYCLE",
                   DIAG / "Architecture" / "05_agent_execution_lifecycle.png",
                   "Persistent SQLite execution state supporting dynamic replanning, human approval pauses, and safe termination.",
                   "Trace the Bed Free? diamond showing how the agent replans or terminates safely with zero fake acceptance.")

    # 12–14. Datasets, ML Models, Evaluation
    for num, title, tag, items, notes in [
        (12, "Dataset Details & Integrity Checks", "DATASETS", [
            "UCI Heart Disease id=45 (CC BY 4.0): 4 hospital cohorts, 920 raw → 918 unique (2 duplicate rows dropped).",
            "Data defect discovered: Switzerland 123/123 chol==0; VA 49 chol==0 & 1 trestbps==0 cleaned to NaN.",
            "Synthetic 365-day ICU bed demand series (seed=2026) — explicitly separated from live hospital beds.",
            "All operational patients, records, and emergency cases are 100% synthetic sample data.",
        ], "Mention the real zero-encoding defect found in UCI Switzerland/VA cohorts — professors appreciate this depth."),
        (13, "Machine Learning Models & Status", "ML MODELS", [
            "ACTIVE Heart v2: LogReg + MissingIndicator (3,093 B, -99.8% size vs v1 RF), verified sklearn 1.10.0.",
            "ACTIVE Bed v2: Ridge(alpha=1.0) on 365d synthetic ICU series (663 B), beats Persistence & HistGBR.",
            "PRESERVED Rollback: Heart v1 (1.4 MB RF), Heart v3 (11.3 KB calibrated), Bed v1 (726 B).",
            "UNEXECUTED Colab Templates (NOT trained locally): CTGAN, DNA promoters, BreaKHis, OASIS-2 (DUA).",
        ], "Be crystal clear: only Heart v1/v2/v3 and Bed v1/v2 are trained locally; the 4 notebooks are unexecuted templates."),
        (14, "Actual Model Evaluation Results", "EVALUATION", [
            "Heart v1 (Cleveland only n=303): holdout AUC 0.9394 dropped to 0.8581 raw, sens 0.4892, VA 0.7323 externally!",
            "Heart v3 (Platt calibration negative finding): HURT unseen-site Brier (0.1579→0.1866) & ECE (0.1390→0.1884).",
            "Heart v2 (Promoted): Mean LOHO AUC 0.7934, F1 0.7891, PR-AUC 0.8914, pooled 0.8709 [0.8472, 0.8930].",
            "Bed v2 (Promoted): 5-fold TimeSeriesSplit MAE 0.4354 ± 0.0793 vs Persistence 0.6467 & HistGBR 0.5924.",
        ], "Explain why we chose v2 using honest multi-cohort external validation rather than single-site accuracy."),
    ]:
        sl = prs.slides.add_slide(blank); _ppt_bg(sl); _ppt_hdr(sl, title, tag)
        _ppt_bullets(sl, items); _ppt_ftr(sl, num, TOTAL)
        sl.notes_slide.notes_text_frame.text = notes

    # 15–16. Live Application Screenshots
    _ppt_img_slide(prs, blank, 15, TOTAL, "Application Screenshot: Admin Dashboard", "UI DEMO",
                   SHOTS / "05_admin_dashboard.png",
                   "Authenticated blue-and-white Admin ERP Dashboard displaying live DB KPIs, charts, and Quick Actions.",
                   "Show live counts, urgent emergency badge, and quick action shortcuts.")
    _ppt_img_slide(prs, blank, 16, TOTAL, "Application Screenshot: AI Lab & Model Registry", "LIVE ML",
                   SHOTS / "08_ai_lab_heart_v2_verified.png",
                   "AI Intelligence Lab executing active Heart v2 (81.3% single-case probability, SHA ed5a0109...) & Bed v2 (13 beds).",
                   "Clarify immediately that 81.3% is one sample patient's predicted probability, NOT overall model accuracy.")

    # 17–20. Testing, Security, Limitations, Future
    for num, title, tag, items, notes in [
        (17, "Testing & Verification Results", "TESTING", [
            "63 / 63 automated pytest tests passing in 147.09s (zero failures).",
            "6 / 6 real ThreadPoolExecutor concurrency races ([201, 409] / [200, 409]).",
            "Self-contained isolated backup bundle test (tmp_path DB, zero .env secrets, tamper refused).",
            "5 / 5 .joblib artifacts load_compatible=True under pinned Python 3.12.10 / scikit-learn 1.10.0.",
            "Frontend build (2,103 modules, 0 errors) & Chrome CDP QA (0 console errors, 0px mobile overflow).",
        ], "Note that live Gemini verification remains pending the user's API key."),
        (18, "Security & Privacy Safeguards", "SECURITY", [
            "Admin-only login enforced; legacy non-admin accounts rejected HTTP 403; 144/144 unauth sweep 0 leaks.",
            "scrypt password hashing, HttpOnly session cookies, CSRF double-submit, persistent DB lockout.",
            "Magic-byte upload checks, random UUID storage keys, path-traversal blocking, private driver masking.",
            "Append-only SQLite triggers on audit_events; controlled HTTP 503 on corrupt/incompatible ML models.",
        ], "Highlight defense in depth across frontend, API, AI prompt, and database layers."),
        (19, "Project Limitations (Honest Disclosures)", "LIMITATIONS", [
            "Academic prototype using synthetic sample data & historical 1988 UCI data — not clinically validated.",
            "Live Gemini inference requires user's own API key (CONFIGURE_AI.bat); OCR requires optional Tesseract.",
            "Ambulance status is manual (not GPS telemetry); clinician attribution is not cryptographic multi-actor sign-off.",
            "Four external research notebooks (CTGAN, DNA, BreaKHis, OASIS-2) remain unexecuted templates.",
        ], "Being transparent about limitations builds strong credibility with strict evaluators."),
        (20, "Future Improvements & Roadmap", "FUTURE", [
            "Per-clinician OIDC / MFA role-based access control and cryptographic signing.",
            "PostgreSQL + Redis deployment behind HTTPS/TLS with KMS-encrypted off-host backups.",
            "FHIR / HL7 interoperability and prospective IRB-approved multi-site ML validation.",
            "Execute CTGAN, DNA, BreaKHis, and OASIS-2 Colab notebooks on GPU hardware / authorized DUAs.",
        ], "Summarize realistic engineering milestones toward hospital production readiness."),
    ]:
        sl = prs.slides.add_slide(blank); _ppt_bg(sl); _ppt_hdr(sl, title, tag)
        _ppt_bullets(sl, items); _ppt_ftr(sl, num, TOTAL)
        sl.notes_slide.notes_text_frame.text = notes

    # 21. Conclusion & Questions
    s_end = prs.slides.add_slide(blank); _ppt_bg(s_end, P_DEEP)
    strip2 = s_end.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(0.18))
    strip2.fill.solid(); strip2.fill.fore_color.rgb = P_PRIM; strip2.line.fill.background()
    tb_e = s_end.shapes.add_textbox(PptIn(0.9), PptIn(1.5), PptIn(11.5), PptIn(4.6))
    tf_e = tb_e.text_frame; tf_e.word_wrap = True
    rh = tf_e.paragraphs[0].add_run(); rh.text = "Conclusion & Questions"; rh.font.size = PptPt(40); rh.font.bold = True; rh.font.color.rgb = P_WHITE
    for ln in [
        "Unified 5-module healthcare ERP, Emergency & Ambulance workflows on one 53-table database.",
        "Supervised 12-component Agentic AI with dynamic live-DB replanning & SHA-256 human approvals.",
        "Honest multi-cohort ML validation (v2 active, v1/v3 rollback, 4 unexecuted Colab templates).",
        "Status: READY WITH CLIENT CONFIGURATION — Thank you! Questions?",
    ]:
        pe = tf_e.add_paragraph(); pe.space_before = PptPt(18)
        re = pe.add_run(); re.text = f"✓  {ln}"; re.font.size = PptPt(18); re.font.color.rgb = P_LIGHT
    s_end.notes_slide.notes_text_frame.text = "Invite questions and offer to walk through any live module, diagram, or test log."

    PPTX_OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(PPTX_OUT))
    print(f"[OK] PPTX saved: {PPTX_OUT} ({PPTX_OUT.stat().st_size:,} bytes, {len(prs.slides)} slides)")


if __name__ == "__main__":
    build_docx()
    build_pptx()
