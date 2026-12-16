"""Generates the complete CareIQ client-ready PDF documentation suite (12 PDFs)
plus START_HERE.md and README.md inside CAREIQ_RELEASE_STAGE/CAREIQ/.

Every figure, metric, test count, filename, and limitation reflects the actual
verified CareIQ codebase. Zero invented student/university details.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "CAREIQ_RELEASE_STAGE" / "CAREIQ"
DIAG = STAGE / "06_DIAGRAMS_AND_SCREENSHOTS"
SHOTS = ROOT / "final_resolution" / "evidence" / "screenshots"

C_DEEP = colors.HexColor("#123B75")
C_PRIM = colors.HexColor("#1463DF")
C_LIGHT = colors.HexColor("#EAF3FF")
C_TEXT = colors.HexColor("#14243A")
C_MUTED = colors.HexColor("#64748B")
C_BG = colors.HexColor("#F5F8FC")
C_BORDER = colors.HexColor("#CBD5E1")
C_AMBER_BG = colors.HexColor("#FFFBEB")
C_AMBER = colors.HexColor("#B45309")
C_GREEN_BG = colors.HexColor("#ECFDF5")
C_RED = colors.HexColor("#B91C1C")

SS = getSampleStyleSheet()
ST_TAG = ParagraphStyle("tag", parent=SS["Normal"], fontName="Helvetica-Bold", fontSize=10, textColor=C_PRIM, alignment=1, spaceAfter=10)
ST_COVER = ParagraphStyle("cv", parent=SS["Title"], fontName="Helvetica-Bold", fontSize=32, textColor=C_DEEP, alignment=1, leading=36, spaceAfter=10)
ST_SUB = ParagraphStyle("sub", parent=SS["Normal"], fontName="Helvetica-Bold", fontSize=14, textColor=C_TEXT, alignment=1, leading=19, spaceAfter=10)
ST_META = ParagraphStyle("mt", parent=SS["Normal"], fontSize=9.2, textColor=C_MUTED, alignment=1, leading=14)
ST_H1 = ParagraphStyle("h1", parent=SS["Heading1"], fontName="Helvetica-Bold", fontSize=13, textColor=C_DEEP, spaceBefore=13, spaceAfter=5, keepWithNext=True)
ST_H2 = ParagraphStyle("h2", parent=SS["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, textColor=C_PRIM, spaceBefore=8, spaceAfter=3, keepWithNext=True)
ST_BODY = ParagraphStyle("bd", parent=SS["Normal"], fontSize=9.0, textColor=C_TEXT, leading=13, spaceAfter=4.5)
ST_BUL = ParagraphStyle("bl", parent=SS["Normal"], fontSize=8.8, textColor=C_TEXT, leading=12.2, leftIndent=12, spaceAfter=2.5)
ST_CODE = ParagraphStyle("cd", parent=SS["Normal"], fontName="Courier", fontSize=8.0, textColor=C_DEEP, backColor=C_BG, borderPadding=4, leading=10.8, spaceAfter=4)
ST_CAP = ParagraphStyle("cp", parent=SS["Normal"], fontName="Helvetica-Oblique", fontSize=7.8, textColor=C_MUTED, alignment=1, spaceAfter=7)
ST_CELL = ParagraphStyle("cl", parent=SS["Normal"], fontSize=7.6, textColor=C_TEXT, leading=9.8)
ST_CELL_H = ParagraphStyle("clh", parent=SS["Normal"], fontName="Helvetica-Bold", fontSize=8.0, textColor=colors.white, leading=10)
ST_CALL = ParagraphStyle("call", parent=SS["Normal"], fontSize=8.6, textColor=C_TEXT, leading=12)


def _chrome(title_short: str):
    def draw(canvas, doc) -> None:
        canvas.saveState()
        if doc.page > 1:
            canvas.setStrokeColor(C_BORDER)
            canvas.line(1.8 * cm, A4[1] - 1.3 * cm, A4[0] - 1.8 * cm, A4[1] - 1.3 * cm)
            canvas.setFont("Helvetica-Bold", 7.5)
            canvas.setFillColor(C_DEEP)
            canvas.drawString(1.8 * cm, A4[1] - 1.1 * cm, "CareIQ")
            canvas.setFont("Helvetica", 7.5)
            canvas.setFillColor(C_MUTED)
            canvas.drawRightString(A4[0] - 1.8 * cm, A4[1] - 1.1 * cm, title_short)
        canvas.setStrokeColor(C_BORDER)
        canvas.line(1.8 * cm, 1.4 * cm, A4[0] - 1.8 * cm, 1.4 * cm)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(C_MUTED)
        canvas.drawString(1.8 * cm, 0.95 * cm, "CareIQ — Academic Decision-Support Prototype (Synthetic Sample Data) • Not for Clinical Use")
        canvas.drawRightString(A4[0] - 1.8 * cm, 0.95 * cm, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def _save_pdf(rel_path: str, title_short: str, story: list) -> None:
    out = STAGE / rel_path
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=title_short)
    fn = _chrome(title_short)
    doc.build(story, onFirstPage=fn, onLaterPages=fn)
    print(f"[OK] {rel_path} ({out.stat().st_size:,} bytes)")


def _cover(doc_type: str, title: str, subtitle: str, extra_meta: str = "", include_student_fields: bool = False) -> list:
    s = [
        Spacer(1, 3.8 * cm),
        Paragraph(doc_type.upper(), ST_TAG),
        Paragraph(title, ST_COVER),
        Paragraph(subtitle, ST_SUB),
        Spacer(1, 0.6 * cm),
        Paragraph("<i>Right Patient. Right Hospital. Right Bed. Right Information. Right Time.</i>", ST_META),
        Spacer(1, 2.2 * cm),
    ]
    if include_student_fields:
        fields = [
            ["Submitted By", "[Student Name] — Register No: [Register Number]"],
            ["Department / Program", "[Department Name] — [Degree / Program]"],
            ["Institution", "[University / College Name]"],
            ["Project Guide", "[Guide Name & Designation]"],
            ["Academic Year", "[YYYY–YYYY]"],
            ["Category", "Healthcare Intelligence and Decision Support System"],
        ]
        s.append(_tbl(["Field", "Details (Editable Before Submission)"], fields, [4.8 * cm, 12.6 * cm]))
        s.append(Spacer(1, 1.4 * cm))
    else:
        s.append(Spacer(1, 2.6 * cm))
    s.append(Paragraph(
        f"{extra_meta}<br/>"
        "Release Status: <b>READY WITH CLIENT CONFIGURATION</b> (Google Gemini API key supplied by user)<br/>"
        "Academic Prototype — Uses synthetic sample records &amp; UCI Heart Disease (id=45, CC BY 4.0).<br/>"
        "Not clinically validated and not a live emergency dispatch service.",
        ST_META,
    ))
    s.append(PageBreak())
    return s


def _tbl(headers: list[str], rows: list[list[str]], widths: list[float]) -> Table:
    data = [[Paragraph(str(h), ST_CELL_H) for h in headers]]
    for r in rows:
        data.append([Paragraph(str(c), ST_CELL) for c in r])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), C_DEEP),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, C_BG]),
        ("GRID", (0, 0), (-1, -1), 0.4, C_BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _callout(text: str, bg=C_LIGHT, border=C_PRIM) -> Table:
    t = Table([[Paragraph(text, ST_CALL)]], colWidths=[17.4 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("BOX", (0, 0), (-1, -1), 0.8, border),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _img(path: Path, caption: str, max_w_cm: float = 16.4, max_h_cm: float = 10.5):
    if not path.is_file() or path.stat().st_size < 10000:
        return Spacer(1, 0.1 * cm)
    from PIL import Image as PILImg
    with PILImg.open(path) as im:
        w, h = im.size
    ratio = h / max(w, 1)
    wc = max_w_cm
    hc = wc * ratio
    if hc > max_h_cm:
        hc = max_h_cm
        wc = hc / ratio
    return KeepTogether([RLImage(str(path), width=wc * cm, height=hc * cm), Spacer(1, 0.1 * cm), Paragraph(caption, ST_CAP)])


def _buls(items: list[str]) -> list:
    return [Paragraph(f"• &nbsp;{x}", ST_BUL) for x in items]


# ---------------------------------------------------------------------------
# 1. START_HERE.pdf + Markdown + README.md
# ---------------------------------------------------------------------------

def build_start_here() -> None:
    s = _cover("Quick Start Guide", "START HERE", "CareIQ — Installation, Configuration & First Launch",
               "Start with this document before extracting or running any scripts.")
    s.append(Paragraph("1. What Is CareIQ?", ST_H1))
    s.append(Paragraph(
        "<b>CareIQ — An Agentic AI-Based Healthcare Intelligence and Patient Management System</b> is an academic "
        "healthcare decision-support web application built with React, TypeScript, FastAPI, SQLite, Scikit-learn, "
        "and optional Google Gemini API integration. It connects public patient/doctor registrations and emergency "
        "guidance with an administrator-only hospital operations dashboard covering Smart Referrals, Bed Allocation "
        "Intelligence, Medical Report Discrepancy Detection, Discharge Readiness, Infection Surveillance, and Supervised Agentic AI.",
        ST_BODY,
    ))
    s.append(_callout(
        "<b>Safety Notice:</b> CareIQ uses <b>100% synthetic sample records</b> plus the public historical UCI Heart Disease "
        "dataset (id=45, CC BY 4.0). Never enter real patient information. For real medical emergencies in India, call <b>112 / 108</b>.",
        C_AMBER_BG, C_AMBER,
    ))

    s.append(Paragraph("2. Package Contents Overview", ST_H1))
    s.append(_tbl(["Folder / File", "What You Will Find Inside"], [
        ["START_HERE.pdf &amp; README.md", "First-read setup guide and package overview."],
        ["01_APPLICATION/", "Complete runnable CareIQ app (prebuilt frontend, backend, models, datasets, tests, Windows .bat scripts)."],
        ["02_INSTALLATION_AND_USER_GUIDES/", "Detailed Installation Guide, User Manual, and Troubleshooting Guide (PDFs)."],
        ["03_ACADEMIC_DOCUMENTATION/", "Project Brief, Full Project Report (DOCX + PDF), and Technical Learning Guide (PDF)."],
        ["04_PRESENTATION/", "21-slide PowerPoint presentation (PPTX) and Application Walkthrough Guide (PDF)."],
        ["05_VIVA_PREPARATION/", "105 categorized Viva Questions &amp; Answers (PDF)."],
        ["06_DIAGRAMS_AND_SCREENSHOTS/", "15 high-resolution SVG + PNG diagrams and live application screenshots."],
        ["07_SAMPLE_MEDICAL_RECORDS/", "10 synthetic PDF/PNG medical records including an image-based OCR test report."],
        ["08_DATASETS_AND_MODEL_RESEARCH/", "Dataset &amp; Model Report, measured JSON metrics, licenses, and 4 unexecuted Colab notebooks."],
        ["09_TESTING_AND_VERIFICATION/", "Testing Report, Requirement Compliance Matrix, and Final Release Status (PDFs)."],
    ], [6.2 * cm, 11.2 * cm]))

    s.append(Paragraph("3. System Requirements &amp; Official Downloads", ST_H1))
    s.append(_tbl(["Component", "Minimum", "Recommended", "Official Download Link"], [
        ["Operating System", "Windows 10 (64-bit)", "Windows 11 (64-bit)", "Built-in OS"],
        ["RAM / Storage", "8 GB RAM, 2 GB free", "16 GB RAM, 5 GB free", "Local machine"],
        ["Python", "Python 3.12 (64-bit)", "Python 3.12.10", "https://www.python.org/downloads/"],
        ["Node.js (Optional)", "Not needed for prebuilt UI", "Node.js 20 LTS (only to rebuild UI)", "https://nodejs.org/"],
        ["Tesseract OCR (Optional)", "Needed only for scanned images", "UB-Mannheim Tesseract 5.x", "winget install --id UB-Mannheim.TesseractOCR -e"],
        ["Google Gemini Key (Optional)", "Free tier AI Studio account", "GEMINI_API_KEY in .env", "https://aistudio.google.com/"],
    ], [3.8 * cm, 3.8 * cm, 4.4 * cm, 5.4 * cm]))

    s.append(Paragraph("4. Step-by-Step Quick Installation &amp; Launch", ST_H1))
    s.extend(_buls([
        "<b>Step 1 — Extract Archive:</b> Right-click <b>CAREIQ_COMPLETE_PROJECT.zip</b> → Extract All to a normal folder such as <code>C:\\CareIQ</code> (paths with spaces are supported).",
        "<b>Step 2 — Install Dependencies:</b> Open <code>01_APPLICATION</code> and double-click <b>INSTALL_CAREIQ.bat</b>. It creates <code>backend\\.venv</code>, installs pinned Python packages, checks model compatibility, initializes a fresh SQLite database (existing databases are never overwritten), and reuses the prebuilt <code>frontend\\dist</code> (Node.js/npm is NOT needed).",
        "<b>Step 3 — Set Your Administrator Password (Recommended):</b> Run <code>backend\\.venv\\Scripts\\python.exe scripts\\setup_admin.py</code> inside <code>01_APPLICATION</code> to set a private password for <code>admin.careiq</code>.",
        "<b>Step 4 — Configure Gemini API Key (Optional):</b> Double-click <b>CONFIGURE_AI.bat</b>, paste your Google AI Studio key privately (never shown on screen), and optionally run <code>scripts\\verify_live_genai.py</code> to confirm live inference.",
        "<b>Step 5 — Install Optional Tesseract OCR:</b> Run <code>winget install --id UB-Mannheim.TesseractOCR -e</code> if you want to extract text from scanned images/PDFs.",
        "<b>Step 6 — Verify System:</b> Double-click <b>CHECK_SYSTEM.bat</b> to confirm database integrity, active v2 models, Gemini status, and OCR detection.",
        "<b>Step 7 — Start CareIQ:</b> Double-click <b>START_CAREIQ.bat</b>. Your browser opens automatically at <code>http://127.0.0.1:8000</code> (Public Portal) and <code>http://127.0.0.1:8000/admin/login</code> (Admin Login).",
        "<b>Step 8 — Stop, Backup &amp; Reset:</b> Use <b>STOP_CAREIQ.bat</b> to stop the server, <b>BACKUP_CAREIQ.bat</b> for a checksummed ZIP backup (excluding .env secrets), and <b>RESET_SAMPLE_RECORDS.bat</b> (while stopped) to restore clean synthetic sample records.",
    ]))
    s.append(Spacer(1, 0.25 * cm))
    s.append(_img(SHOTS / "05_admin_dashboard.png", "Figure 1: CareIQ Administrator Operations Dashboard after authentication and data load.", 15.6, 8.8))
    _save_pdf("START_HERE.pdf", "CareIQ — Start Here Quick Guide", s)

    md = """# START HERE — CareIQ Quick Setup Guide

**CareIQ — An Agentic AI-Based Healthcare Intelligence and Patient Management System**  
*Academic Prototype — Synthetic sample records only. Never enter real patient data. For emergencies in India, call **112 / 108**.*

1. **Extract** `CAREIQ_COMPLETE_PROJECT.zip` to a local folder (e.g., `C:\\CareIQ`). Open `CAREIQ/01_APPLICATION/`.
2. **Install Python 3.12+** (if missing) from https://www.python.org/downloads/ and check *"Add Python to PATH"*. *(Node.js is NOT required unless you choose to rebuild the frontend.)*
3. **Double-click `INSTALL_CAREIQ.bat`** — creates `backend\\.venv`, installs pinned dependencies (`scikit-learn==1.10.0`), initializes `data\\careiq.db` safely (never overwrites an existing DB), and verifies trained model artifacts.
4. *(Recommended)* **Set your administrator password:** `backend\\.venv\\Scripts\\python.exe scripts\\setup_admin.py` (username: `admin.careiq`).
5. *(Optional)* **Add your Gemini API key:** Double-click `CONFIGURE_AI.bat` (masked input → `.env`, default model `gemini-3.5-flash-lite`). Verify live calls with `backend\\.venv\\Scripts\\python.exe scripts\\verify_live_genai.py`.
6. *(Optional)* **Enable scanned PDF/image OCR:** `winget install --id UB-Mannheim.TesseractOCR -e`.
7. **Double-click `START_CAREIQ.bat`** — launches `http://127.0.0.1:8000` (Public Portal) and opens the browser. Admin login: `http://127.0.0.1:8000/admin/login`.
8. **Double-click `STOP_CAREIQ.bat`** to stop, **`BACKUP_CAREIQ.bat`** to back up, **`RESET_SAMPLE_RECORDS.bat`** to reset sample records, and **`RUN_TESTS.bat`** to execute all 63 automated tests.

For full instructions, open **`START_HERE.pdf`** and **`02_INSTALLATION_AND_USER_GUIDES/CAREIQ_INSTALLATION_AND_SETUP_GUIDE.pdf`**.
"""
    (STAGE / "START_HERE.md").write_text(md, encoding="utf-8")
    readme = """# CareIQ — Complete Project Package

**Title:** CareIQ — An Agentic AI-Based Healthcare Intelligence and Patient Management System  
**Category:** Healthcare Intelligence and Decision Support System  
**Status:** `READY WITH CLIENT CONFIGURATION` (User provides own Google Gemini API key)

Open **`START_HERE.pdf`** first!

## Folder Structure
- `01_APPLICATION/` — Runnable source code, prebuilt UI, models, datasets, tests, and Windows `.bat` scripts.
- `02_INSTALLATION_AND_USER_GUIDES/` — Setup guide, user manual, and troubleshooting guide.
- `03_ACADEMIC_DOCUMENTATION/` — Project brief, full report (DOCX & PDF), and technical learning guide.
- `04_PRESENTATION/` — 21-slide PowerPoint presentation (PPTX) and application walkthrough guide.
- `05_VIVA_PREPARATION/` — 105 categorized viva questions and answers.
- `06_DIAGRAMS_AND_SCREENSHOTS/` — 15 SVG/PNG technical diagrams and live UI captures.
- `07_SAMPLE_MEDICAL_RECORDS/` — Fictional synthetic records (including an image-only scan for OCR testing).
- `08_DATASETS_AND_MODEL_RESEARCH/` — Dataset & model report, evaluation metrics, licenses, and 4 **unexecuted** Colab/Kaggle research notebook templates.
- `09_TESTING_AND_VERIFICATION/` — Testing report, requirement compliance matrix, and final release status.

*Note: CareIQ is an academic decision-support prototype using synthetic data and historical UCI Heart Disease data (`id=45`, CC BY 4.0). It is not clinically validated and not a live emergency response service.*
"""
    (STAGE / "README.md").write_text(readme, encoding="utf-8")


# ---------------------------------------------------------------------------
# 2. Installation, User Manual & Troubleshooting Guides
# ---------------------------------------------------------------------------

def build_install_user_troubleshooting() -> None:
    # Installation & Setup Guide
    s = _cover("Installation & Setup Guide", "CAREIQ INSTALLATION & SETUP", "Complete Step-by-Step Windows Configuration Manual",
               "Covers Python, optional Node.js, Administrator Setup, Gemini API Key, and Tesseract OCR.")
    s.append(Paragraph("1. Before You Begin", ST_H1))
    s.extend(_buls([
        "Verify Windows 10/11 (64-bit), at least 8 GB RAM (16 GB recommended), and 2 GB free disk space.",
        "Internet access is required once during installation to download pinned Python packages from PyPI, and later for live Google Gemini API requests. Core workflows run offline.",
        "Extract the ZIP archive to a writable folder (e.g., <code>C:\\CareIQ</code> or <code>C:\\Users\\&lt;Name&gt;\\Documents\\CareIQ</code>). Do not run scripts directly from inside the ZIP preview window.",
    ]))
    s.append(Paragraph("2. Downloading Required &amp; Optional Software", ST_H1))
    s.append(_tbl(["Software", "Required?", "Download / Install Command", "Verification Command"], [
        ["Python 3.12 (64-bit)", "Mandatory", "https://www.python.org/downloads/ (check Add Python to PATH)", "python --version"],
        ["Node.js 20 LTS", "Optional (UI is prebuilt)", "https://nodejs.org/ (only needed if editing/rebuilding frontend)", "npm --version"],
        ["Tesseract OCR 5.x", "Optional (scanned images)", "winget install --id UB-Mannheim.TesseractOCR -e", "tesseract --version"],
        ["Google Gemini API Key", "Optional (live GenAI)", "https://aistudio.google.com/ → Get API key", "scripts\\verify_live_genai.py"],
    ], [3.6 * cm, 3.2 * cm, 6.4 * cm, 4.2 * cm]))
    s.append(Paragraph("3. Installing CareIQ", ST_H1))
    s.extend(_buls([
        "Open <code>CAREIQ\\01_APPLICATION</code> in Windows File Explorer.",
        "Double-click <b>INSTALL_CAREIQ.bat</b>. The script prefers Python 3.12 automatically (via <code>py -3.12</code>, standard user install folder, or <code>python</code> on PATH).",
        "It creates <code>backend\\.venv</code>, installs pinned dependencies (including <code>scikit-learn==1.10.0</code>, matching the trained artifacts), runs Alembic migrations, initializes <code>data\\careiq.db</code> <b>only if absent</b>, and validates active Heart v2 and Bed v2 models.",
        "Because <code>frontend\\dist\\index.html</code> is already built, Node.js and npm are skipped automatically.",
    ]))
    s.append(Paragraph("4. Secure Administrator Account Setup &amp; Recovery", ST_H1))
    s.append(Paragraph(
        "Public registration pages never create login accounts. Only administrators can sign in to <code>/admin/login</code>. "
        "Initial setup seeds an evaluation account (<code>admin.careiq</code>) defined in <code>backend\\seed.py</code>. "
        "Immediately change its password (or create a dedicated admin account) with:",
        ST_BODY,
    ))
    s.append(Paragraph("backend\\.venv\\Scripts\\python.exe scripts\\setup_admin.py", ST_CODE))
    s.append(Paragraph(
        "Passwords are entered privately (hidden), hashed with <b>scrypt</b>, must be at least 12 characters, and the utility "
        "automatically resets lockout counters if you ever need local administrative recovery.",
        ST_BODY,
    ))
    s.append(Paragraph("5. Configuring Google Gemini API Key (Step-by-Step)", ST_H1))
    s.extend(_buls([
        "1. Visit <b>https://aistudio.google.com/</b> and sign in with your Google account.",
        "2. Click <b>Get API key</b> → <b>Create API key</b> and copy the key safely.",
        "3. In <code>01_APPLICATION</code>, double-click <b>CONFIGURE_AI.bat</b>.",
        "4. Paste your key at the masked prompt (characters are hidden and never printed or logged). The script writes <code>GEMINI_API_KEY</code> and <code>GEMINI_MODEL=gemini-3.5-flash-lite</code> into local <code>.env</code>.",
        "5. Choose <b>Y</b> when prompted to run <code>scripts\\verify_live_genai.py</code> — this verifies live extraction, summarization, referral drafting, discrepancy explanation, discharge drafting, cluster summary, and agent tool selection on unseen synthetic records.",
        "6. If you receive HTTP 401/403, regenerate the key; for HTTP 429, wait for quota reset or check AI Studio billing; for timeouts, check internet/firewall access.",
    ]))
    s.append(Paragraph("6. Installing &amp; Testing Tesseract OCR (Optional)", ST_H1))
    s.extend(_buls([
        "Why needed: Digital PDFs are extracted directly by PyMuPDF. Rasterized/scanned image PDFs and PNG/JPG reports require Tesseract OCR.",
        "Install from trusted source: <code>winget install --id UB-Mannheim.TesseractOCR -e</code> (or download the UB-Mannheim Windows installer from GitHub).",
        "Auto-detection: CareIQ checks <code>TESSERACT_CMD</code>, system <code>PATH</code>, <code>C:\\Program Files\\Tesseract-OCR\\tesseract.exe</code>, and <code>C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe</code> automatically.",
        "Test it: Restart CareIQ, open <b>Medical Records</b>, and upload <code>07_SAMPLE_MEDICAL_RECORDS\\09_Scanned_Medical_Report_OCR_Test.pdf</code>. Without Tesseract it safely reports <code>OCR_UNAVAILABLE</code>; with Tesseract it extracts the text.",
    ]))
    s.append(Paragraph("7. Windows Operation Scripts Reference", ST_H1))
    s.append(_tbl(["Script", "Purpose"], [
        ["INSTALL_CAREIQ.bat", "One-time installer: venv, dependencies, safe DB init, model check, optional UI build."],
        ["CONFIGURE_AI.bat", "Secure masked setup for GEMINI_API_KEY and optional live connectivity verification."],
        ["START_CAREIQ.bat", "Checks .env, DB, and port 8000; applies migrations; starts server and opens browser."],
        ["STOP_CAREIQ.bat", "Stops the local CareIQ server listening on port 8000 cleanly."],
        ["CHECK_SYSTEM.bat", "Reports DB quick_check, Gemini flag, Tesseract status, and active ML artifact versions."],
        ["BACKUP_CAREIQ.bat", "Creates checksummed ZIP bundle (DB + uploads + models + .env.example; NO .env secrets)."],
        ["RESTORE_CAREIQ.bat", "Verifies SHA-256 checksums and restores a ZIP bundle or .db backup to a new target path."],
        ["RESET_SAMPLE_RECORDS.bat", "Creates safety backup and resets local synthetic sample records (server must be stopped)."],
        ["RUN_TESTS.bat", "Runs all 63 pytest tests; installs frontend/node_modules if missing before build check."],
    ], [5.4 * cm, 12.0 * cm]))
    s.append(Spacer(1, 0.2 * cm))
    s.append(_img(SHOTS / "11_system_health.png", "Figure 2: System Health Center confirming DB integrity, active v2 models, Gemini status, and OCR detection.", 15.2, 8.6))
    _save_pdf("02_INSTALLATION_AND_USER_GUIDES/CAREIQ_INSTALLATION_AND_SETUP_GUIDE.pdf", "CareIQ — Installation & Setup Guide", s)

    # User Manual
    u = _cover("User Manual", "CAREIQ USER MANUAL", "Operating the Public Portal & Administrator ERP Console",
               "Intended for evaluators, students, and healthcare workflow reviewers.")
    u.append(Paragraph("1. Accessing the Two Portals", ST_H1))
    u.append(_tbl(["Portal", "URL", "Authentication", "Primary Capabilities"], [
        ["Public Portal", "http://127.0.0.1:8000/", "None (Public)", "Overview, Patient Registration, Doctor Registration, Emergency Guidance (112/108), Referral Status Token, Contact."],
        ["Admin Console", "http://127.0.0.1:8000/admin/login", "Admin Only", "All 5 operational modules, Emergency Queue, Ambulance Directory, AI Lab, Agent Activity, Model Registry, System Health, Audit Logs."],
    ], [3.0 * cm, 4.6 * cm, 2.8 * cm, 7.0 * cm]))
    u.append(Paragraph("2. Public Registration Workflows", ST_H1))
    u.extend(_buls([
        "<b>Patient Registration (/register/patient):</b> Collects minimal personal, contact, location, and optional emergency contact info. Generates a reference number (<code>CREG-PAT-...</code>) in <i>Pending Review</i> status. Multiple family members may share a phone number. <b>Creates NO login account.</b>",
        "<b>Doctor Registration (/register/doctor):</b> Collects professional qualification, specialization, council registration number, facility, and optional supporting proof document (stored privately, never publicly served). Enters <i>Pending Verification</i> status. <b>Creates NO login account.</b>",
        "<b>Emergency Guidance (/emergency):</b> Displays India emergency numbers (112 / 108), explicitly states CareIQ is NOT a live emergency monitoring service, lists only public ambulance contacts (private driver contacts hidden), and submits urgent intake requests.",
    ]))
    u.append(Paragraph("3. Core Administrator Operational Modules", ST_H1))
    u.append(_tbl(["Sidebar Section", "Key Workflow Steps"], [
        ["Dashboard", "Live database-driven KPIs (patients, pending reviews, doctors, emergencies, ambulances, referrals, beds, occupancy, discrepancies, discharges, alerts), charts, and Quick Actions."],
        ["Patient / Doctor Reviews", "Inspect pending submissions, request more info, reject with reason, approve, or convert an approved patient registration directly to an active Patient MRN without duplicating data."],
        ["Emergency Cases", "14-state controlled lifecycle separating publicly reported urgency, system suggestion, and clinician-reviewed priority. Assign available ambulances atomically."],
        ["Ambulance Directory", "Manage vehicles, driver contacts, availability status, and public visibility flags. Manual status — not live GPS telemetry."],
        ["Patient Referrals (PS-001)", "Eligibility-first hospital matching (checks specialty, care level, and AVAILABLE beds before distance), referral packet PDF export, EN/TE status token, and counter-referral closure."],
        ["Bed Allocation (PS-002)", "Live bed board (AVAILABLE / RESERVED / OCCUPIED / CLEANING / MAINTENANCE), atomic reserve, 7-day demand forecast with unclamped shortages + Ridge v2 companion."],
        ["Medical Records &amp; Discrepancies (PS-003)", "Upload PDF/TXT/image records, trigger extraction (Gemini or honest MANUAL_TEMPLATE fallback), review allergy/unit/laterality conflicts non-destructively."],
        ["Discharge Readiness (PS9)", "Enforces hard gate before discharge (labs complete, meds reconciled, instructions reviewed, follow-up slot booked). Transitions bed automatically to CLEANING."],
        ["Infection Surveillance (PS10)", "Time-window ward clustering flagging POTENTIAL clusters for clinician review (never confirmed outbreaks)."],
        ["AI Lab, Agents &amp; Governance", "Run versioned Heart v2 / Bed v2 predictions, launch supervised Agentic AI goals with approval gates, inspect Dataset/Model/Evaluation registries, Audit Logs, and System Health."],
    ], [4.2 * cm, 13.2 * cm]))
    u.append(_img(SHOTS / "06_admin_emergency.png", "Figure 3: Dedicated Emergency Cases Queue showing separate urgency badges.", 15.2, 8.6))
    u.append(_img(SHOTS / "07_bed_forecast_executed.png", "Figure 4: PS-002 7-day Bed Demand Forecast displaying explicit unclamped shortages.", 15.2, 8.6))
    _save_pdf("02_INSTALLATION_AND_USER_GUIDES/CAREIQ_USER_MANUAL.pdf", "CareIQ — User Manual", u)

    # Troubleshooting Guide
    t = _cover("Troubleshooting Guide", "CAREIQ TROUBLESHOOTING", "Causes, Checks & Solutions for Common Issues",
               "Reference manual for installation, runtime, AI key, OCR, model, and backup issues.")
    issues = [
        ("Python not found during installation", "Python 3.12 not installed or missing from PATH.", "Run `python --version` and `py -0p`.", "Install Python 3.12 (64-bit) from python.org and check 'Add Python to PATH', then rerun INSTALL_CAREIQ.bat."),
        ("Dependency installation (pip) failure", "No internet, proxy block, or incompatible Python version (e.g., 3.14 wheels).", "Check `backend\\.venv\\Scripts\\python.exe --version`.", "Ensure Python 3.12 is used for `backend\\.venv`, check network access, delete `backend\\.venv`, and rerun INSTALL_CAREIQ.bat."),
        ("Virtual environment missing", "START_CAREIQ.bat launched before installing.", "Check if `backend\\.venv\\Scripts\\python.exe` exists.", "Double-click INSTALL_CAREIQ.bat first."),
        ("Application not starting / exits immediately", "Missing `.env`, missing DB, or port conflict.", "Run CHECK_SYSTEM.bat and inspect console message.", "Verify `.env` and `data\\careiq.db` exist; run STOP_CAREIQ.bat then START_CAREIQ.bat."),
        ("Port 8000 already in use", "Previous CareIQ instance or another app owns port 8000.", "Run `netstat -ano | findstr :8000`.", "Run STOP_CAREIQ.bat (or end the listed PID carefully) and restart."),
        ("Database initialization / migration failure", "Corrupted DB file or locked WAL file while server runs.", "Stop CareIQ and check `PRAGMA quick_check`.", "Close running server; restore from backup via RESTORE_CAREIQ.bat or run RESET_SAMPLE_RECORDS.bat."),
        ("Administrator login failure / lockout", "Wrong password, legacy non-admin username, or 5+ failed tries.", "Confirm username is `admin.careiq` (legacy accounts return 403).", "Run `backend\\.venv\\Scripts\\python.exe scripts\\setup_admin.py` to reset password and clear lockout."),
        ("Invalid Gemini API key (401/403)", "Key copied partially, revoked, or malformed.", "Run `scripts\\verify_live_genai.py`.", "Generate a new key at aistudio.google.com and re-enter via CONFIGURE_AI.bat."),
        ("Gemini quota exhausted (429)", "Free-tier RPM/daily request limit reached.", "Inspect error code in AI status or verify script.", "Wait for quota reset, verify AI Studio tier, or continue using labeled MANUAL_TEMPLATE mode."),
        ("Internet disconnection", "Network dropped during live Gemini call or install.", "Open System Health Center.", "CareIQ automatically degrades to honest MANUAL_TEMPLATE / DETERMINISTIC_SUPERVISED without crashing; offline drafts remain in IndexedDB."),
        ("Tesseract OCR not detected", "Tesseract not installed on system.", "Run CHECK_SYSTEM.bat or `tesseract --version`.", "Run `winget install --id UB-Mannheim.TesseractOCR -e` and restart CareIQ."),
        ("Scanned document extraction returns OCR_UNAVAILABLE", "Image-only PDF/PNG uploaded without Tesseract.", "Check System Health Center OCR tile.", "Install Tesseract OCR (above) and re-upload `09_Scanned_Medical_Report_OCR_Test.pdf`."),
        ("Model-loading failure / HTTP 503 MODEL_INCOMPATIBLE_VERSION", "Corrupt .joblib file or mismatched scikit-learn version.", "Check `pip show scikit-learn` (must be `1.10.0`).", "Restore original `models\\*.joblib` from archive and run `pip install -r backend\\requirements.txt`."),
        ("Incompatible dependency versions", "Packages upgraded manually outside pinned requirements.", "Compare `pip list` against `backend\\requirements.txt`.", "Recreate `backend\\.venv` using INSTALL_CAREIQ.bat to restore exact pins."),
        ("Browser shows stale UI or blank page", "Cached old build or missing `frontend\\dist`.", "Hard refresh (`Ctrl+Shift+R`) and check console.", "Confirm `frontend\\dist\\index.html` exists; if rebuilding, install Node.js 20 LTS and run `RUN_TESTS.bat`."),
        ("Backup / restoration checksum mismatch", "ZIP bundle tampered or truncated during copy.", "Inspect error text from RESTORE_CAREIQ.bat.", "Restore from an intact earlier backup ZIP; CareIQ refuses tampered archives to protect data integrity."),
    ]
    t.append(Paragraph("Quick Diagnostic Matrix", ST_H1))
    t.append(_tbl(["Problem", "Likely Cause", "How to Verify", "Corrective Action"],
                  [[p, c, v, a] for p, c, v, a in issues], [3.6 * cm, 3.6 * cm, 4.0 * cm, 6.2 * cm]))
    _save_pdf("02_INSTALLATION_AND_USER_GUIDES/CAREIQ_TROUBLESHOOTING_GUIDE.pdf", "CareIQ — Troubleshooting Guide", t)


# ---------------------------------------------------------------------------
# 3. Project Brief (6 pages), Full Project Report (29 sections), Technical Learning Guide
# ---------------------------------------------------------------------------

def build_academic_docs() -> None:
    # Project Brief
    b = _cover("Executive Project Brief", "CAREIQ PROJECT BRIEF", "Complete Plain-Language Overview of CareIQ",
               "Approximately 6–8 pages — understand the entire project without reading source code.")
    b.append(Paragraph("1. Project Overview", ST_H1))
    b.append(Paragraph(
        "<b>CareIQ — An Agentic AI-Based Healthcare Intelligence and Patient Management System</b> is an integrated "
        "academic platform addressing a major healthcare coordination gap: rural and district hospitals frequently transfer "
        "patients without live visibility into receiving hospital capabilities, genuinely free beds, conflicting allergies, "
        "or follow-up readiness. CareIQ solves this through a single shared relational database uniting intake, emergency "
        "tracking, smart referrals, bed allocation, report safety checks, discharge gating, infection surveillance, "
        "machine learning, Google Gemini drafting/extraction, and a supervised 12-component Agentic AI engine.",
        ST_BODY,
    ))
    b.append(_tbl(["Attribute", "Details"], [
        ["Category", "Healthcare Intelligence and Decision Support System (Academic Prototype)"],
        ["Intended Users", "Public visitors/patients, applying doctors, and authorized hospital/system administrators"],
        ["Tagline", "Right Patient. Right Hospital. Right Bed. Right Information. Right Time."],
        ["Core Architecture", "Modular Monolith — React 19 + TypeScript | FastAPI + SQLAlchemy | SQLite WAL (53 tables)"],
        ["Clinical Disclaimer", "Decision-support prototype using synthetic data &amp; UCI id=45. NOT clinically validated."],
    ], [4.2 * cm, 13.2 * cm]))

    b.append(Paragraph("2. Module Explanations", ST_H1))
    b.append(_tbl(["Module", "Problem Solved", "How CareIQ Handles It"], [
        ["Public Intake &amp; Admin Auth", "Separate public requests from protected operations", "Patient &amp; doctor public forms create NO login credentials. Only administrators access /admin/*."],
        ["Emergency &amp; Ambulances", "Track urgent cases without risking double-assignment", "14-state lifecycle separates reported vs reviewed urgency. Partial unique DB lock prevents double ambulance trips."],
        ["PS-001 Smart Referral", "Stop blind transfers to full/unequipped hospitals", "Filters specialty, care level &amp; AVAILABLE beds BEFORE distance. Exports PDF packets &amp; EN/TE status tokens."],
        ["PS-002 Bed Intelligence", "Prevent double-booked beds &amp; hidden shortages", "Atomic BEGIN IMMEDIATE conditional update ([201, 409]), cleaning state, 7d balance + Ridge v2 projection."],
        ["PS-003 Discrepancy Detector", "Catch dangerous record contradictions safely", "Flags allergy, unit &amp; laterality conflicts non-destructively (word-boundary avoids Ferrous sulfate ↔ Sulfa false positive)."],
        ["PS9 Discharge Readiness", "Prevent premature discharge missing key items", "Server returns 409 if labs pending, meds empty, or follow-up unbooked; sets bed to CLEANING upon discharge."],
        ["PS10 Infection Surveillance", "Spot emerging ward syndrome patterns early", "Time-window clustering by (hospital, ward, category). Explicitly labeled POTENTIAL cluster, never confirmed outbreak."],
    ], [3.6 * cm, 4.6 * cm, 9.2 * cm]))

    b.append(PageBreak())
    b.append(Paragraph("3. Complete End-to-End Patient Workflow", ST_H1))
    b.append(_img(DIAG / "Architecture" / "02_application_workflow.png", "Figure 1: Six-stage end-to-end CareIQ workflow over one shared SQLite WAL database.", 16.5, 7.2))
    b.append(Paragraph(
        "A patient begins by submitting a public registration (or emergency request). An administrator reviews and converts "
        "the approved entry into a single active Patient MRN. Uploaded reports pass through PyMuPDF (plus optional Tesseract OCR) "
        "and Gemini extraction (or labeled MANUAL_TEMPLATE fallback) with verbatim quote checks. PS-001 and the supervised "
        "Agentic Orchestrator verify hospital capabilities and live AVAILABLE beds, replanning automatically if a facility is full. "
        "After SHA-256 hash-bound human approval, the bed is locked atomically and an ambulance is assigned. Throughout care, "
        "PS-003 checks conflicting allergies/units/laterality, PS10 monitors ward clustering, and PS9 enforces a strict discharge "
        "readiness gate before freeing the bed to CLEANING and booking follow-up.",
        ST_BODY,
    ))

    b.append(Paragraph("4. Technical Building Blocks (Plain Language)", ST_H1))
    b.append(_tbl(["Layer", "Plain-Language Role"], [
        ["Frontend (React 19 + TS)", "Clean blue-and-white ERP screens in the browser, responsive 390px–1440px, with IndexedDB offline draft queue."],
        ["Backend (FastAPI)", "Validates every request, enforces admin-only security &amp; business rules, and serves REST APIs at /api/v1/*."],
        ["Database (SQLite WAL)", "Single 53-table file with foreign keys, atomic transactions, partial unique indexes, and immutable audit triggers."],
        ["Generative AI (Gemini)", "Optional pretrained API (gemini-3.5-flash-lite, user supplies key) for cited extraction/drafting — NOT trained locally."],
        ["Agentic AI (12 Components)", "Observes live DB, selects from 13 validated tools, replans on live bed changes, and pauses for SHA-256 human approval."],
        ["Machine Learning (Local)", "Compact trained Scikit-learn 1.10.0 models: active Heart v2 (UCI n=918) and Bed v2 (365d synthetic)."],
        ["OCR &amp; Security", "PyMuPDF + optional Tesseract OCR; scrypt password hashing, CSRF double-submit, lockout, CSP, append-only audit log."],
    ], [4.6 * cm, 12.8 * cm]))

    b.append(Paragraph("5. Architecture &amp; Agentic AI Visuals", ST_H1))
    b.append(_img(DIAG / "Architecture" / "01_system_architecture.png", "Figure 2: CareIQ Complete System Architecture (Modular Monolith).", 16.4, 9.6))
    b.append(PageBreak())
    b.append(_img(DIAG / "Architecture" / "04_agentic_ai_architecture.png", "Figure 3: 12-Component Supervised Agentic AI Architecture.", 16.4, 8.8))

    b.append(Paragraph("6. Actual Models, Datasets &amp; Honest Research Limitations", ST_H1))
    b.extend(_buls([
        "<b>Trained &amp; Active:</b> Heart Disease v2 (<code>LogReg+MissingIndicator</code>, 3,093 B, UCI id=45 4-cohort n=918 unique, mean LOHO AUC 0.7934, pooled 0.8709) and Bed Demand v2 (<code>Ridge(alpha=1.0)</code>, 663 B, 365-day synthetic ICU series, 5-fold TS-CV MAE 0.4354).",
        "<b>Preserved Rollback/Comparison:</b> Heart v1 RF (Cleveland n=303; exposed external drop 0.9394→0.8581, sens 0.4892), Heart v3 calibrated (negative finding: Platt scaling hurt unseen-site Brier 0.1579→0.1866), and Bed v1 Ridge (90d).",
        "<b>Unsubmitted / Unexecuted External Research Notebooks:</b> Four reproducible Colab/Kaggle notebook templates (CTGAN, DNA promoters, Breast Histopathology BreaKHis, Alzheimer's OASIS-2) are provided in <code>08_DATASETS_AND_MODEL_RESEARCH/Research_Notebooks/</code> — <b>NONE has been trained locally or integrated into the runtime app</b> due to host RAM, disk, GPU, or individual DUA requirements.",
        "<b>Operational Boundaries:</b> Live Gemini inference awaits the user's own API key; scanned image OCR awaits optional Tesseract installation; ambulance availability is manual (not GPS telemetry); CareIQ is not clinically validated.",
    ]))
    _save_pdf("03_ACADEMIC_DOCUMENTATION/CAREIQ_PROJECT_BRIEF.pdf", "CareIQ — Project Brief", b)

    # Full 29-Section Academic Project Report (PDF)
    r = _cover(
        "Final Year Project Report",
        "CareIQ",
        "An Agentic AI-Based Healthcare Intelligence<br/>and Patient Management System",
        "Version 1.0 — Academic Submission Edition",
        include_student_fields=True,
    )
    r.append(Paragraph("Table of Contents", ST_H1))
    toc_items = [
        ("1. Abstract", "Core overview and verified achievements"),
        ("2. Introduction", "Healthcare coordination context"),
        ("3. Problem Statement", "Operational failure modes addressed"),
        ("4. Project Objectives", "Measurable engineering goals"),
        ("5. Project Scope", "In-scope modules vs out-of-scope boundaries"),
        ("6. Literature Review", "Foundational datasets, standards &amp; guides"),
        ("7. Existing System", "Limitations of passive CRUD portals"),
        ("8. Proposed System", "Integrated CareIQ modular monolith"),
        ("9. Requirements Analysis", "Functional &amp; non-functional requirements"),
        ("10. Feasibility Analysis", "Technical, operational &amp; economic feasibility"),
        ("11. System Architecture", "Layered architecture &amp; security gateway"),
        ("12. Software Design", "UML use cases, DFDs &amp; sequence diagrams"),
        ("13. Database Design", "53-table SQLite WAL ER schema &amp; locks"),
        ("14. Module Descriptions", "PS-001..PS10, Intake, Emergency &amp; Ambulance"),
        ("15. Generative AI Implementation", "Google Gemini SDK &amp; quote verification"),
        ("16. Agentic AI Implementation", "12-component loop &amp; human approval"),
        ("17. Machine Learning Methodology", "Splits, zero-cleaning &amp; nested CV"),
        ("18. Dataset Descriptions", "UCI id=45, synthetic ops &amp; blocked tracks"),
        ("19. Model Evaluation", "Actual measured metrics &amp; negative findings"),
        ("20. Implementation Details", "Key files, APIs &amp; Windows launchers"),
        ("21. Testing Methodology", "Unit, concurrency, security &amp; browser QA"),
        ("22. Actual Test Results", "63/63 pytest &amp; verification summary"),
        ("23. Application Screenshots", "Verified full post-load captures"),
        ("24. Security and Privacy", "Auth, CSRF, upload checks &amp; audit log"),
        ("25. Project Limitations", "Clinical, data, OCR &amp; external constraints"),
        ("26. Future Scope", "Production deployment roadmap"),
        ("27. Conclusion", "Summary of deliverables"),
        ("28. References", "Verified scholarly &amp; technical citations"),
    ]
    r.append(_tbl(["Section", "Summary"], [[a, b_] for a, b_ in toc_items], [6.2 * cm, 11.2 * cm]))
    r.append(PageBreak())

    r.append(Paragraph("1. Abstract", ST_H1))
    r.append(Paragraph(
        "CareIQ is an end-to-end supervised Agentic AI healthcare intelligence and hospital management prototype "
        "implemented as a modular monolith using React 19, TypeScript, Vite, Tailwind CSS v4, FastAPI, SQLAlchemy, "
        "Alembic, SQLite (WAL mode), Scikit-learn 1.10.0, PyMuPDF, ReportLab, and the official Google Gemini SDK "
        "(<code>google-genai</code> v3.9.0, default <code>gemini-3.5-flash-lite</code>). It separates a public intake "
        "portal from an administrator-only blue-and-white ERP console uniting Smart Referral (PS-001), Bed Allocation "
        "Intelligence (PS-002), Medical Report Discrepancy Detection (PS-003), Discharge Readiness (PS9), Infection "
        "Surveillance (PS10), a 14-state Emergency module, and an Ambulance Directory. Rigorous multi-cohort external "
        "validation on UCI Heart Disease (id=45, n=918 unique zero-cleaned records) exposed single-site overfitting and "
        "guided promotion of compact v2 models with rollback support and controlled HTTP 503 compatibility guards. "
        "All 63 automated tests pass, zero credentials are bundled, and four external research notebooks are transparently "
        "marked unexecuted.",
        ST_BODY,
    ))

    for num, heading, body in [
        ("2.", "Introduction", "Inter-hospital transfers and inpatient handoffs require timely, verified coordination across facilities, beds, diagnostics, and clinicians. Disconnected spreadsheets and passive record systems obscure real-time capacity and safety risks. CareIQ integrates these workflows into a cohesive academic decision-support prototype emphasizing safety, traceability, and human supervision."),
        ("3.", "Problem Statement", "Rural and district hospitals face five recurring failure modes: (a) blind referrals to facilities lacking specialist capabilities or free ICU beds; (b) race conditions double-booking last beds or ambulances; (c) undetected cross-document contradictions (e.g., Penicillin allergy vs NKDA); (d) premature discharges missing labs, medications, or follow-up slots; and (e) unnoticed ward infection syndrome clusters."),
        ("4.", "Project Objectives", "1) Unify PS-001 through PS10 on a shared 53-table relational database. 2) Provide public patient/doctor intake with zero automatic login creation and strict administrator-only access. 3) Implement a dedicated emergency workflow and privacy-masked ambulance directory. 4) Deliver supervised 12-component Agentic AI with live-DB replanning and SHA-256 approval gates. 5) Integrate Google Gemini safely with quote verification and honest fallback. 6) Execute leakage-free ML evaluation with full scientific honesty."),
        ("5.", "Project Scope", "<b>In Scope:</b> Public intake, admin ERP, all five operational modules, emergency &amp; ambulance management, deterministic supervised Agentic AI, Gemini integration ready for user API key, local Heart v2 &amp; Bed v2 ML models, Windows installers/backups, and automated testing. <b>Out of Scope:</b> Clinical diagnosis/treatment, live emergency dispatch/GPS telemetry, real patient PHI, multi-clinician OIDC/SSO, and local training of heavy deep-learning imaging/genomic/MRI research tracks."),
        ("6.", "Literature Review", "CareIQ builds upon UCI Heart Disease multi-cohort benchmarking (Detrano et al., 1989), BreaKHis breast histopathology methodology (Spanhol et al., 2016), OASIS-2/3 longitudinal neuroimaging protocols (Marcus et al., 2010; LaMontagne et al., 2019), Genomic Benchmarks (Grešová et al., 2023), OWASP Web/API Security Top 10 guidance, and supervised agentic systems architecture principles (perception, planning, tools, reflection, guardrails, human-in-the-loop)."),
        ("7.", "Existing System", "Conventional hospital CRUD applications store static records without live concurrency locking, cross-document safety verification, eligibility-first transfer matching, or auditable AI grounding. Consequently, capacity errors, allergy conflicts, and incomplete discharges rely solely on manual inspection."),
        ("8.", "Proposed System", "CareIQ adopts a modular monolith where presentation, API gateway, domain services, supervised agent orchestration, AI/ML services, and SQLite WAL persistence share strict boundaries and one canonical patient identity — eliminating microservice sprawl while strengthening ACID transactional guarantees."),
        ("9.", "Requirements Analysis", "<b>Functional:</b> Public registration/tracking, admin-only RBAC, PS-001..PS10, emergency 14-state machine, ambulance locks, AI Lab, Agent Center, Registries, System Health, backups. <b>Non-Functional:</b> Foreign keys &amp; CHECK constraints, append-only audit log, scrypt hashing, CSRF &amp; lockout, CSP headers, 390–1440px responsiveness, Windows path-with-spaces compatibility, zero bundled secrets."),
        ("10.", "Feasibility Analysis", "<b>Technical:</b> Runs on standard Windows 10/11 laptops (8 GB RAM) with Python 3.12 and prebuilt React assets; heavy DL tracks deferred honestly to Colab/Kaggle notebooks. <b>Operational:</b> Single-click `.bat` scripts eliminate multi-terminal setup. <b>Economic:</b> Open-source stack with optional free-tier Google AI Studio API key."),
    ]:
        r.append(Paragraph(f"{num} {heading}", ST_H1))
        r.append(Paragraph(body, ST_BODY))

    r.append(PageBreak())
    r.append(Paragraph("11. System Architecture", ST_H1))
    r.append(_img(DIAG / "Architecture" / "01_system_architecture.png", "Figure 1: Complete CareIQ Modular Monolith Architecture.", 16.4, 9.6))
    r.append(Paragraph("12. Software Design (UML, DFDs &amp; Sequence Diagrams)", ST_H1))
    r.append(_img(DIAG / "UML" / "08_uml_use_case.png", "Figure 2: UML Use Case Diagram separating public visitors and authorized administrators.", 16.0, 9.0))
    r.append(PageBreak())
    r.append(_img(DIAG / "UML" / "09_dfd_level_0.png", "Figure 3: DFD Level 0 (Context Diagram).", 15.8, 6.4))
    r.append(_img(DIAG / "UML" / "10_dfd_level_1.png", "Figure 4: DFD Level 1 (Major Processes and Data Stores).", 15.8, 8.2))
    r.append(PageBreak())
    r.append(_img(DIAG / "UML" / "12_referral_sequence.png", "Figure 5: Smart Hospital Referral Sequence Diagram (PS-001).", 15.8, 7.6))
    r.append(_img(DIAG / "UML" / "13_bed_reservation_sequence.png", "Figure 6: Atomic Bed Reservation Sequence Diagram (PS-002).", 15.8, 6.8))
    r.append(PageBreak())
    r.append(Paragraph("13. Database Design (53-Table SQLite WAL Schema)", ST_H1))
    r.append(_img(DIAG / "Database" / "15_database_er_diagram.png", "Figure 7: Core Grouped Entity-Relationship Diagram (53 tables).", 16.4, 10.0))
    r.append(Paragraph(
        "SQLite runs in WAL mode with <code>PRAGMA foreign_keys=1</code>, Alembic migrations, partial unique indexes "
        "(<code>uq_bed_active_reservation</code>, <code>uq_referral_active_reservation</code>, active ambulance lock, "
        "unique follow-up slot), SQL CHECK constraints, and BEFORE UPDATE / BEFORE DELETE triggers making "
        "<code>audit_events</code> append-only.",
        ST_BODY,
    ))

    r.append(Paragraph("14. Module Descriptions", ST_H1))
    r.append(_tbl(["Module", "Core Implementation &amp; Verified Safety Guarantees"], [
        ["PS-001 Smart Referral", "Eligibility-first hospital filter (specialty, level, AVAILABLE beds before distance), PDF packet, EN/TE public status token, counter-referral closure."],
        ["PS-002 Bed Intelligence", "Live status counts, atomic BEGIN IMMEDIATE reserve [201, 409], cleaning turnover, 7-day demand balance + Ridge v2 companion projection (shortages never clamped)."],
        ["PS-003 Discrepancy Detector", "Allergy, unit, and laterality conflict detection; word-boundary rule prevents Ferrous sulfate ↔ Sulfa false positive; non-destructive clinician review."],
        ["PS9 Discharge Readiness", "Hard HTTP 409 block if labs pending, meds empty, instructions unreviewed, or follow-up unbooked; edit invalidates confirmation; bed → CLEANING."],
        ["PS10 Infection Surveillance", "Time-window clustering by (hospital, ward, category); flags potential clusters only (never claims confirmed outbreaks)."],
        ["Public Intake &amp; Auth", "Patient &amp; doctor public forms create ZERO login accounts; family shared phone allowed; legacy non-admin accounts rejected HTTP 403."],
        ["Emergency &amp; Ambulances", "14-state controlled lifecycle; reported ≠ suggested ≠ clinician-reviewed urgency; private driver AMB-DRV-103 hidden publicly; atomic trip lock."],
    ], [4.0 * cm, 13.4 * cm]))

    r.append(PageBreak())
    r.append(Paragraph("15. Generative AI Implementation", ST_H1))
    r.append(_img(DIAG / "Architecture" / "06_genai_pipeline.png", "Figure 8: Generative AI Processing, Grounding &amp; Honest Fallback Pipeline.", 16.4, 6.2))
    r.append(Paragraph(
        "CareIQ integrates Google Gemini via the official <code>google-genai</code> v3.9.0 SDK defaulting to "
        "<code>gemini-3.5-flash-lite</code> (replacing deprecated <code>gemini-2.5-flash</code>). Every untrusted document "
        "is wrapped inside nonce-tagged XML-escaped <code>&lt;UNTRUSTED_SOURCE_*&gt;</code> blocks; responses must validate "
        "against strict Pydantic schemas and a verbatim quote verifier checking source ID and page number. When "
        "<code>GEMINI_API_KEY</code> is absent, CareIQ transparently labels outputs <b>MANUAL / TEMPLATE (Not AI)</b>. "
        "Zero API keys are packaged; live Gemini verification remains pending user configuration via <code>CONFIGURE_AI.bat</code>.",
        ST_BODY,
    ))

    r.append(Paragraph("16. Agentic AI Implementation", ST_H1))
    r.append(_img(DIAG / "Architecture" / "04_agentic_ai_architecture.png", "Figure 9: 12-Component Supervised Agentic AI Architecture.", 16.0, 8.6))
    r.append(Paragraph(
        "The custom Python orchestrator (<code>backend/app/agents/orchestrator.py</code>) exposes 13 Pydantic-validated tools "
        "restricted by <code>CAPABILITY_ALLOWLISTS</code>. Read/draft actions run at autonomy level L3; state-changing actions "
        "pause at L2 behind a SHA-256 parameter-bound approval gate blocking tampered requests with HTTP 409 "
        "<code>APPROVAL_HASH_MISMATCH</code>. Dynamic live-DB replanning is proven by toggling Hospital A ICU beds "
        "(0 free → <code>replan_count=1</code> → Hospital B; 1 free → <code>replan_count=0</code>). Without a Gemini key, "
        "the engine runs honestly in <code>DETERMINISTIC_SUPERVISED</code> mode.",
        ST_BODY,
    ))

    r.append(PageBreak())
    r.append(Paragraph("17. Machine Learning Methodology", ST_H1))
    r.append(_img(DIAG / "Architecture" / "07_ml_training_inference_pipeline.png", "Figure 10: ML Training, Versioning &amp; Runtime Compatibility Pipeline.", 16.4, 6.6))
    r.append(Paragraph("18. Dataset Descriptions &amp; 19. Model Evaluation", ST_H1))
    r.append(_tbl(["Artifact / Track", "Dataset (License)", "Status", "Measured Metric / Limitation"], [
        ["Active Heart v2 (3,093 B)", "UCI id=45, 4 cohorts (CC BY 4.0, n=918)", "Trained &amp; Active", "Mean LOHO AUC 0.7934, F1 0.7891, PR-AUC 0.8914, Brier 0.1589, ECE 0.1418; pooled 0.8709 [0.8472, 0.8930]."],
        ["Rollback Heart v1 (1.40 MB)", "Cleveland only (n=303, seed=42)", "Preserved (Rollback)", "Holdout 0.9394 fell externally to 0.8581 raw (0.8624 cleaned), sens 0.4892, VA 0.7323 (n=617)."],
        ["Staged Heart v3 (11.3 KB)", "4 cohorts + inner sigmoid CV", "Preserved (Neg. Finding)", "Platt scaling HURT unseen-site Brier (0.1579→0.1866) &amp; ECE (0.1390→0.1884) under shift."],
        ["Active Bed v2 (663 B)", "Synthetic 365d ICU (seed=2026)", "Trained &amp; Active", "5-fold TimeSeriesSplit MAE 0.4354 ± 0.0793 vs Persistence 0.6467 &amp; HistGBR 0.5924."],
        ["Rollback Bed v1 (726 B)", "Synthetic 90d ICU", "Preserved (Rollback)", "MAE 0.6249 / RMSE 0.8552 vs Persistence 0.9667."],
        ["4 Colab Notebooks", "CTGAN, DNA, BreaKHis, OASIS-2", "UNEXECUTED (NOT Trained)", "Host RAM/disk/GPU/DUA blocked. Templates only; NOT integrated into runtime."],
    ], [3.6 * cm, 3.8 * cm, 3.2 * cm, 6.8 * cm]))
    r.append(Paragraph(
        "<b>Important Data Integrity Finding:</b> Independent inspection uncovered invalid zero encoding in UCI id=45 "
        "(Switzerland 123/123 <code>chol==0</code>; VA Long Beach 49 <code>chol==0</code> and 1 <code>trestbps==0</code>) "
        "plus 2 duplicate rows (920→918 unique). Active v2 cleans impossible zeros to NaN and uses a MissingIndicator "
        "pipeline matching inference preprocessing identically.",
        ST_BODY,
    ))

    r.append(Paragraph("20. Implementation Details, 21. Testing Methodology &amp; 22. Actual Test Results", ST_H1))
    r.append(_tbl(["Verification Category", "Scope Executed", "Actual Verified Result"], [
        ["Backend Automated Suite", "pytest across 10 test modules + concurrency + guards", "<b>63 passed in 147.09s</b> (0 failed, incl. self-contained isolated backup test)."],
        ["Concurrency Race Tests", "ThreadPoolExecutor real simultaneous writes", "<b>6/6 passed</b> (bed, ambulance, reg idempotency, conversion, doctor, agent approval)."],
        ["Model Compatibility", "Pinned Python 3.12.10 / scikit-learn 1.10.0 / joblib 1.6.0", "<b>5/5 artifacts load_compatible=True</b>; corrupt artifact returns controlled 503."],
        ["Frontend Build &amp; Browser QA", "tsc &amp;&amp; vite build + Chrome CDP (7 public, 20 admin routes)", "<b>2,103 modules, 0 errors</b>; 0 console errors, 0px mobile overflow, 15 PNGs &gt; 35 KB."],
        ["Security Sweep", "Unauthenticated API sweep, CORS, CSRF, upload checks", "<b>144/144 routes 0 leaks</b>; legacy logins 403; hostile CORS 400; append-only triggers OK."],
        ["OCR Matrix", "10-case digital/scanned/corrupt/oversized file matrix", "Digital PDFs EXTRACTED; scanned PDFs safely report OCR_UNAVAILABLE (Tesseract optional)."],
        ["Backup Bundle Roundtrip", "DB + uploads + models + .env.example (NO .env)", "Restore quick_check=ok; tampered ZIP rejected via SHA-256 mismatch."],
        ["Live Gemini Inference", "google-genai live test script", "<b>PENDING CLIENT KEY</b> (BLOCKED_MISSING_API_KEY, exit 2)."],
    ], [4.0 * cm, 6.2 * cm, 7.2 * cm]))

    r.append(PageBreak())
    r.append(Paragraph("23. Application Screenshots", ST_H1))
    for fn, cap in [
        ("01_public_landing.png", "Figure 11: Public CareIQ landing portal (1440×900, blue &amp; white theme)."),
        ("05_admin_dashboard.png", "Figure 12: Authenticated Admin Operations Dashboard (live DB KPIs)."),
    ]:
        r.append(_img(SHOTS / fn, cap, 15.8, 9.0))
    r.append(PageBreak())
    for fn, cap in [
        ("08_ai_lab_heart_v2_verified.png", "Figure 13: AI Intelligence Lab executing live Heart v2 (81.3%) and Bed v2 (13 beds)."),
        ("10_model_registry_fixed.png", "Figure 14: Model Registry displaying active v2 models &amp; amber NOT CONFIGURED Gemini chip."),
    ]:
        r.append(_img(SHOTS / fn, cap, 15.8, 9.0))

    r.append(PageBreak())
    for num, heading, body in [
        ("24.", "Security and Privacy", "CareIQ enforces admin-only authentication, scrypt password hashing, HttpOnly session cookies, CSRF double-submit tokens, persistent account lockout, strict CORS allowlisting, CSP security headers, UUID upload storage with magic-byte validation, nonce XML prompt escaping, SHA-256 approval hash binding, and SQLite append-only audit triggers. Zero API keys or real patient records are packaged."),
        ("25.", "Project Limitations", "Academic prototype only — NOT clinically validated. Admin-entered clinician attributions are not cryptographic multi-actor signatures. Ambulance availability is manual (not live GPS). Live Gemini calls await the user's API key. Scanned image OCR awaits optional Tesseract installation. Bed forecasting uses synthetic data. Four external Colab research notebooks remain unexecuted."),
        ("26.", "Future Scope", "Production hardening would introduce per-clinician OIDC/MFA RBAC, PostgreSQL with Redis queues, HTTPS/TLS with encrypted off-host KMS backups, FHIR/HL7 hospital interoperability, prospective IRB-approved multi-site ML validation, real-time ambulance telemetry, and GPU execution of the four research notebooks."),
        ("27.", "Conclusion", "CareIQ delivers a cohesive, technically defensible, security-hardened, and thoroughly verified Agentic AI healthcare intelligence prototype packaged for independent installation, study, demonstration, and academic defense — with complete transparency regarding optional external dependencies and unexecuted research tracks."),
    ]:
        r.append(Paragraph(f"{num} {heading}", ST_H1))
        r.append(Paragraph(body, ST_BODY))

    r.append(Paragraph("28. References", ST_H1))
    r.extend(_buls([
        "Detrano, R. et al. (1989). International application of a new probability algorithm for the diagnosis of coronary artery disease. <i>Am. J. Cardiol.</i>, 64(5), 304–310. UCI Heart Disease Dataset (id=45), CC BY 4.0.",
        "Spanhol, F. A. et al. (2016). A dataset for breast cancer histopathological image classification (BreaKHis). <i>IEEE Trans. Biomed. Eng.</i>, 63(7), 1455–1462.",
        "Marcus, D. S. et al. (2010) &amp; LaMontagne, P. J. et al. (2019). OASIS-2 / OASIS-3 longitudinal neuroimaging datasets. Washington University in St. Louis.",
        "Grešová, K. et al. (2023). Genomic Benchmarks: a collection of datasets for genomic sequence classification. <i>BMC Genomic Data</i>, 24(1).",
        "Google AI for Developers (2026). Gemini API documentation &amp; model migration guidance (gemini-2.5-flash → gemini-3.5-flash-lite).",
        "OWASP Foundation (2023–2025). Web Application Security &amp; API Security Top 10.",
        "FastAPI, React, SQLAlchemy, Scikit-learn, PyMuPDF, and ReportLab official documentation.",
    ]))
    _save_pdf("03_ACADEMIC_DOCUMENTATION/CAREIQ_PROJECT_REPORT.pdf", "CareIQ — Full Project Report", r)

    # Technical Learning Guide
    tl = _cover("Student Technical Learning Guide", "CAREIQ LEARNING GUIDE", "Beginner-Friendly Tour of Actual Source Code & Architecture",
                "Learn how every major directory, file, API, agent, model, and test works.")
    tl.append(Paragraph("1. Important Source Code Directories", ST_H1))
    tl.append(_tbl(["Path (inside 01_APPLICATION/)", "Responsibility"], [
        ["frontend/src/pages/", "Public pages (Landing, Register, Emergency) and Admin ERP pages (Dashboard, Referrals, Beds, AI Lab, Agents, Models, Health)."],
        ["frontend/src/lib/", "API client with CSRF handling, session state, IndexedDB offline draft queue, and shared TypeScript types."],
        ["backend/app/main.py", "FastAPI entry point: mounts routers, CORS/CSP middleware, static frontend/dist, and /health endpoint."],
        ["backend/app/api/", "REST routers (auth, public, referrals, beds, records, discrepancies, discharge, infection, emergency, intelligence, agents)."],
        ["backend/app/services/", "Core business logic, atomic transactions, PDF exports, ml_registry.py, backup helpers, and audit logging."],
        ["backend/app/models/__init__.py", "SQLAlchemy ORM definitions for all 53 tables, CHECK constraints, foreign keys, and partial unique indexes."],
        ["backend/app/agents/", "12-component supervised orchestrator (orchestrator.py), 13 Pydantic tools (tools.py), and approval hashing."],
        ["backend/app/ai/", "Gemini SDK provider (providers.py), nonce XML prompt escaping, and verbatim quote verifier (verifier.py)."],
        ["backend/alembic/versions/", "Schema migration history applied automatically by `alembic upgrade head`."],
        ["models/ &amp; training/", "5 versioned .joblib artifacts, SHA-256 metrics JSONs, reproducible training scripts, and 4 unexecuted Colab notebooks."],
        ["scripts/ &amp; tests/", "Backup/restore, setup_admin, Gemini verifier, and all 63 automated pytest verification tests."],
    ], [5.4 * cm, 12.0 * cm]))
    tl.append(Paragraph("2. Key Workflows Explained Step-by-Step", ST_H1))
    tl.extend(_buls([
        "<b>Authentication Flow:</b> React calls <code>POST /api/v1/auth/login</code> → FastAPI checks persistent DB lockout → verifies scrypt hash → rejects non-admin roles with HTTP 403 → sets HttpOnly session cookie + CSRF token.",
        "<b>API Request/Response Example (Heart ML):</b> <code>POST /api/v1/intelligence/lab/heart-predict</code> sends 13 clinical features (nullable optional labs allowed on v2/v3) → <code>ml_registry.predict_heart_risk()</code> cleans impossible zeros (<code>chol=0 → NaN</code>), checks artifact compatibility, runs inference, and returns probability, active version, missing-feature list, and SHA-256 hash.",
        "<b>Agent Orchestration &amp; Tool Registry:</b> <code>orchestrator.py</code> accepts a typed goal, reads live DB state, picks allowlisted tools from <code>tools.py</code> (e.g., <code>rank_hospitals</code>, <code>reserve_bed_hold</code>), records every step in <code>agent_steps</code>, replans if Hospital A is full, and hashes parameters with SHA-256 before creating a pending row in <code>agent_approvals</code>.",
        "<b>Document Extraction &amp; Quote Verification:</b> Uploaded files pass magic-byte checks and are saved under UUID filenames. <code>PyMuPDF</code> reads digital pages; image-only scans invoke Tesseract if installed (otherwise returning <code>OCR_UNAVAILABLE</code>). AI outputs must pass Pydantic validation and exact substring checks before entering DRAFT review.",
        "<b>Error Handling &amp; Controlled Failures:</b> Domain errors raise <code>CareIQError(code, message, status_code)</code> so the UI receives predictable JSON (e.g., <code>409</code> on double booking or tampered approval, <code>503 MODEL_INCOMPATIBLE_VERSION</code> on corrupt/mismatched models).",
        "<b>How Tests Are Organized:</b> <code>tests/</code> isolates temporary SQLite databases via fixtures, tests real multi-threaded races using <code>ThreadPoolExecutor</code>, verifies security headers/IDOR checks, and runs an end-to-end 30-step patient journey.",
    ]))
    _save_pdf("03_ACADEMIC_DOCUMENTATION/CAREIQ_TECHNICAL_LEARNING_GUIDE.pdf", "CareIQ — Technical Learning Guide", tl)


# ---------------------------------------------------------------------------
# 4. Application Walkthrough (30s, 2m, 5m, 10m)
# ---------------------------------------------------------------------------

def build_walkthrough() -> None:
    w = _cover("Application Walkthrough", "CAREIQ WALKTHROUGH", "30-Sec, 2-Min, 5-Min & 10-Min Presentation Scripts",
               "Follow exact steps live using the preloaded synthetic sample dataset.")
    w.append(Paragraph("1. Timed Verbal Introductions", ST_H1))
    w.append(Paragraph("<b>30-Second Pitch:</b> “CareIQ is an Agentic AI healthcare intelligence and hospital management prototype built with React, FastAPI, SQLite, Scikit-learn, and optional Google Gemini integration. It connects public patient/doctor registrations with an administrator ERP uniting five hospital modules — Smart Referral, Bed Intelligence, Discrepancy Detection, Discharge Readiness, and Infection Surveillance — safeguarded by atomic bed locks, human approval gates, and honest external ML validation.”", ST_BODY))
    w.append(Paragraph("<b>2-Minute Explanation:</b> Cover (1) the problem of blind referrals, double-booked beds, conflicting allergies, premature discharges, and hidden ward clusters; (2) the separated public portal vs admin-only ERP; (3) the shared 53-table DB with atomic transactions and append-only audit triggers; (4) supervised 12-component Agentic AI with live replanning; and (5) honest ML validation (UCI id=45 v2 active, 4 Colab notebooks transparently unexecuted) plus user-supplied Gemini API key.", ST_BODY))
    w.append(Paragraph("2. 5-Minute &amp; 10-Minute Live Walkthrough Sequence", ST_H1))
    w.append(_tbl(["#", "Screen / Step", "Action to Perform", "Expected Result / Point to Explain"], [
        ["1", "Public Landing (/)", "Show blue/white theme &amp; banner", "Zero confidential data exposed; clear academic disclaimer."],
        ["2", "Patient Registration", "Submit fictional patient form", "Gets reference ID (Pending Review); NO login created; family shared phone allowed."],
        ["3", "Doctor Registration", "Open /register/doctor", "Credential proof stored privately; NO login created."],
        ["4", "Public Emergency", "Open /emergency", "112/108 warning; private driver AMB-DRV-103 hidden publicly."],
        ["5", "Admin Login &amp; Dashboard", "Sign in as admin.careiq", "Live DB KPIs, emergency badge, occupancy chart, Quick Actions."],
        ["6", "Review Registrations", "Approve &amp; convert patient reg", "Single active Patient MRN created (no duplicate record)."],
        ["7", "Emergency &amp; Ambulance", "Open Emergency Cases &amp; assign", "14-state flow; DB unique lock prevents double ambulance assignment."],
        ["8", "Medical Records", "Upload Sample Record 01 &amp; 05", "PyMuPDF extracts text; shows Gemini LIVE or honest MANUAL_TEMPLATE."],
        ["9", "Discrepancy Check (PS-003)", "Run discrepancy scan", "Flags Penicillin vs NKDA, unit &amp; laterality; Ferrous sulfate ≠ Sulfa."],
        ["10", "Smart Referral (PS-001)", "Match Cardiology ICU patient", "Filters capability &amp; AVAILABLE beds BEFORE distance; exports PDF."],
        ["11", "Bed Allocation (PS-002)", "Run 7-day forecast", "Shows unclamped shortages + Ridge v2 companion projection."],
        ["12", "Agent Activity Center", "Run Referral Agent goal", "Shows live replan (replan_count=1 if Hosp A full) + SHA-256 approval pause."],
        ["13", "Approve &amp; Transfer", "Approve agent bed hold", "Atomic commit executes; state becomes EXECUTED."],
        ["14", "Discharge (PS9) &amp; PS10", "Show hard gate &amp; cluster view", "Blocks incomplete discharge (409); bed → CLEANING; potential cluster flag."],
        ["15", "AI Lab, Registry &amp; Health", "Run Heart v2 &amp; inspect health", "Displays Heart v2 SHA-256, amber Gemini key status, optional OCR status."],
    ], [0.8 * cm, 3.6 * cm, 4.6 * cm, 8.4 * cm]))
    w.append(Paragraph("3. Recovery If External Dependencies Are Unavailable During Viva", ST_H1))
    w.extend(_buls([
        "<b>If Gemini API key is missing or offline:</b> Point calmly to the yellow <i>MANUAL / TEMPLATE (Not AI)</i> badge and explain that CareIQ degrades honestly rather than faking AI output. Show <code>CONFIGURE_AI.bat</code> and the quote verifier code.",
        "<b>If Tesseract OCR is not installed:</b> Upload <code>09_Scanned_Medical_Report_OCR_Test.pdf</code> to prove CareIQ detects missing OCR and safely flags <code>OCR_UNAVAILABLE</code> without fabricating text.",
        "<b>Note for 10-minute deep dive:</b> Also demonstrate rollback selection (v1 vs v2) in AI Intelligence Lab, open one of the 15 diagrams in <code>06_DIAGRAMS_AND_SCREENSHOTS/</code>, and open <code>09_TESTING_AND_VERIFICATION/CAREIQ_TESTING_REPORT.pdf</code>.",
    ]))
    _save_pdf("04_PRESENTATION/CAREIQ_APPLICATION_WALKTHROUGH.pdf", "CareIQ — Application Walkthrough", w)


# ---------------------------------------------------------------------------
# 5. Dataset & Model Report + Testing, Compliance & Final Release Status PDFs
# ---------------------------------------------------------------------------

def build_research_and_verification_pdfs() -> None:
    # Dataset & Model Report
    m = _cover("Dataset & Model Report", "DATASETS & ML MODELS", "Reproducible Training, External Validation & Honest Status",
               "Distinguishes trained local models, pretrained APIs, deterministic rules, and unexecuted notebooks.")
    m.append(Paragraph("1. Classification of Every AI / ML Component", ST_H1))
    m.append(_tbl(["Component / Track", "Category", "Dataset &amp; License", "Status", "Key Measured Result / Caveat"], [
        ["Heart v2 (3,093 B)", "Trained &amp; Integrated ML", "UCI id=45, 4 cohorts (CC BY 4.0, n=918)", "<b>ACTIVE</b>", "LOHO AUC 0.7934, F1 0.7891, PR-AUC 0.8914, Brier 0.1589, ECE 0.1418; pooled 0.8709 [0.8472, 0.8930]."],
        ["Bed v2 (663 B)", "Trained &amp; Integrated ML", "Synthetic 365d ICU (seed=2026)", "<b>ACTIVE</b>", "5-fold TS-CV MAE 0.4354 ± 0.0793 vs Persistence 0.6467 &amp; HistGBR 0.5924."],
        ["Heart v1 RF (1.40 MB)", "Trained Comparison (Rollback)", "Cleveland only (n=303)", "Preserved", "Holdout 0.9394 fell externally to 0.8581 raw (0.8624 cleaned), sens 0.4892, VA 0.7323."],
        ["Heart v3 Calib. (11.3 KB)", "Trained Comparison (Neg. Finding)", "4 cohorts + inner sigmoid CV", "Preserved", "Platt scaling HURT unseen-site Brier (0.1579→0.1866) &amp; ECE (0.1390→0.1884)."],
        ["Bed v1 Ridge (726 B)", "Trained Comparison (Rollback)", "Synthetic 90d ICU", "Preserved", "MAE 0.6249 / RMSE 0.8552 vs Persistence 0.9667."],
        ["Google Gemini (3.5-flash-lite)", "Pretrained External API", "Not trained locally", "Pending Key", "google-genai v3.9.0; quote verifier verified; live inference awaits user key."],
        ["Template &amp; Discrepancy Rules", "Deterministic Algorithms", "Rule-based logic", "Operational", "Zero training needed; honestly labeled MANUAL_TEMPLATE when key absent."],
        ["Track B CTGAN", "Unexecuted Notebook", "UCI id=45 (Colab)", "<b>NOT Trained</b>", "torch/sdv exceed 2.08 GiB free RAM; template in Research_Notebooks/."],
        ["Track A DNA Promoters", "Unexecuted Notebook", "human_nontata_promoters (Apache-2.0)", "<b>NOT Trained</b>", "Promoters ≠ pathogenic mutations; torch absent locally."],
        ["Track C Breast Histopathology", "Unexecuted Notebook", "BreaKHis v1.0", "<b>NOT Trained</b>", "CBIS-DDSM 163.6 GB &gt; free disk; GPU needed; no tabular substitution."],
        ["Track D Alzheimer's", "Unexecuted Notebook", "OASIS-2 (DUA required)", "<b>NOT Trained</b>", "Signed individual DUA required; cannot redistribute MRI data."],
    ], [3.2 * cm, 3.0 * cm, 3.4 * cm, 2.1 * cm, 5.7 * cm]))

    m.append(Paragraph("2. UCI Heart Disease Cohort Breakdown &amp; Data Defects Found", ST_H1))
    m.append(_tbl(["Cohort", "Raw Rows", "Unique Rows", "Zero-Encoded Defects Cleaned to NaN", "Prevalence"], [
        ["Cleveland", "303", "303", "0 chol==0, 0 trestbps==0", "45.9%"],
        ["Hungarian", "294", "293 (-1 dup)", "23 chol==0", "36.2%"],
        ["Switzerland", "123", "123", "<b>123 / 123 chol==0 (100%!)</b>", "93.5%"],
        ["VA Long Beach", "200", "199 (-1 dup)", "49 chol==0, 1 trestbps==0", "74.9%"],
        ["<b>Total Pooled</b>", "<b>920</b>", "<b>918</b>", "<b>195 chol, 1 trestbps → NaN</b>", "<b>55.3%</b>"],
    ], [3.2 * cm, 2.0 * cm, 2.6 * cm, 6.8 * cm, 2.8 * cm]))
    m.append(Paragraph(
        "<b>Important Note:</b> An individual model output such as <i>81.3%</i> on a single patient profile in the AI Intelligence Lab "
        "is that sample input's <b>predicted probability</b> — NOT the model's overall accuracy. All 5 .joblib artifacts were "
        "verified <code>load_compatible=True</code>, <code>version_warnings=[]</code>, <code>load_error=None</code> under "
        "pinned <code>Python 3.12.10</code> / <code>scikit-learn==1.10.0</code> / <code>joblib==1.6.0</code>.",
        ST_BODY,
    ))
    m.append(Paragraph("3. Active vs Rollback Model Configuration", ST_H1))
    m.append(Paragraph("CAREIQ_HEART_MODEL_VERSION=v2   # Set v1 or v3 in .env to roll back\nCAREIQ_BED_MODEL_VERSION=v2     # Set v1 in .env to roll back\nCAREIQ_STRICT_MODEL_COMPAT=false # Optional strict warning check", ST_CODE))
    m.append(Paragraph("4. Artifact SHA-256 Checksums", ST_H1))
    m.append(_tbl(["Artifact", "Size", "SHA-256"], [
        ["heart_disease_v2_multicohort.joblib (ACTIVE)", "3,093 B", "ed5a01098ccc6d5e068205726ac3653b333fd67750dcd10c9d260072c4b26e5e"],
        ["heart_disease_best.joblib (v1 rollback)", "1,403,355 B", "ac0c76a33ef0cc92cf94a6033dc9a465a68857a81cd7f47436d87e310e107c1b"],
        ["heart_disease_v3_calibrated.joblib (v3)", "11,278 B", "e5dd2e099db26bc6f79947053804a3b9db20de16264e16e44421596fa5de4d4d"],
        ["bed_forecast_v2_ridge365.joblib (ACTIVE)", "663 B", "1a758dc589754767f72fc7c69b5e59b93f1ddab3fb7ac0f8709f71e4dbfa9cac"],
        ["bed_forecast_ridge.joblib (v1 rollback)", "726 B", "b9d0125bcc9329d10cabfc82c9d34ae71fba558e9124c39f5c159707b3f5a3b5"],
    ], [6.2 * cm, 2.2 * cm, 9.0 * cm]))
    _save_pdf("08_DATASETS_AND_MODEL_RESEARCH/CAREIQ_DATASET_AND_MODEL_REPORT.pdf", "CareIQ — Dataset & Model Report", m)

    # Testing Report
    tr = _cover("Testing & Verification Report", "CAREIQ TESTING REPORT", "Automated Regression, Concurrency, Security & UI Evidence",
                "Executed directly against the release codebase (no fabricated metrics).")
    tr.append(Paragraph("1. Summary of Verified Automated &amp; Manual Checks", ST_H1))
    tr.append(_tbl(["Test Suite / Check", "Command / Tool", "Outcome", "Details"], [
        ["Backend Pytest Suite", "RUN_TESTS.bat / pytest tests", "<b>63 / 63 PASSED</b>", "147.09s; Python 3.12.10, pytest 9.2.0. Zero failures."],
        ["Isolated Backup Bundle Test", "test_final_resolution_guards.py", "<b>PASSED</b>", "Builds isolated SQLite DB strictly in tmp_path (zero dependency on data/careiq.db); blocks tampered ZIP."],
        ["Incompatible Model 503 Guard", "test_final_resolution_guards.py", "<b>PASSED</b>", "Corrupt joblib returns controlled HTTP 503 MODEL_INCOMPATIBLE_VERSION."],
        ["Model Runtime Compatibility", "ml_registry check (sklearn 1.10.0)", "<b>5 / 5 OK</b>", "HEART v1/v2/v3 &amp; BED v1/v2: load_compatible=True, zero warnings."],
        ["Concurrency Race Tests", "ThreadPoolExecutor (real DB locks)", "<b>6 / 6 PASSED</b>", "Bed reserve, ambulance lock, reg replay, conversion, doctor approval, agent approval ([201,409]/[200,409])."],
        ["Security Sweep", "Unauth API / CSRF / CORS / Uploads", "<b>144 / 144 (0 leaks)</b>", "Legacy logins 403; hostile CORS 400; path traversal blocked; audit triggers immutable."],
        ["Frontend Build &amp; Browser QA", "tsc &amp;&amp; vite build + Chrome CDP", "<b>PASSED</b>", "2,103 modules, 0 build errors, 0 console errors, 0px mobile overflow, 15 PNGs &gt; 35 KB."],
        ["OCR Ingestion Matrix", "10-case document tests", "<b>VERIFIED (Digital)</b>", "Digital PDFs EXTRACTED; image-only scans safely return OCR_UNAVAILABLE pending Tesseract."],
        ["Live Gemini Inference", "scripts/verify_live_genai.py", "<b>PENDING KEY</b>", "Exits 2 (BLOCKED_MISSING_API_KEY) until user supplies own API key."],
    ], [4.0 * cm, 4.2 * cm, 2.8 * cm, 6.4 * cm]))
    tr.append(Paragraph("2. Screenshot Verification Audit", ST_H1))
    tr.append(Paragraph(
        "All 15 screenshots inside <code>06_DIAGRAMS_AND_SCREENSHOTS/Application_Screenshots/</code> were checked "
        "post-authentication and post-data-load (including recaptured <code>05_admin_dashboard.png</code> at 149 KB, "
        "<code>06_admin_emergency.png</code> at 131 KB, <code>09_agents_center.png</code> at 103 KB, and "
        "<code>11_system_health.png</code> at 130 KB). Zero loading spinners or session-check screens remain.",
        ST_BODY,
    ))
    tr.append(Paragraph("3. Installation Verification Scope", ST_H1))
    tr.append(Paragraph(
        "Archive extraction and startup in a path containing spaces were verified on this Windows host (see "
        "<code>09_TESTING_AND_VERIFICATION/FINAL_RELEASE_STATUS.pdf</code>). A completely separate clean Windows virtual "
        "machine was not available in this environment, so fresh-host verification notes that exact boundary honestly.",
        ST_BODY,
    ))
    _save_pdf("09_TESTING_AND_VERIFICATION/CAREIQ_TESTING_REPORT.pdf", "CareIQ — Testing Report", tr)

    # Requirement Compliance PDF
    rc = _cover("Requirement Compliance Matrix", "REQUIREMENT COMPLIANCE", "Operational, Client, Agentic AI & Security Verification",
                "Maps every confirmed requirement to its actual status and evidence.")
    rc.append(_tbl(["ID / Area", "Requirement", "Status", "Evidence"], [
        ["PS-001", "Smart Referral, eligibility-first, PDF, EN/TE status, counter-referral", "<b>VERIFIED</b>", "test_referrals_and_beds.py, test_e2e_page40.py"],
        ["PS-002", "Bed Allocation, atomic lock, cleaning lifecycle, 7d + Ridge v2", "<b>VERIFIED</b>", "Concurrent race [201,409], 07_bed_forecast_executed.png"],
        ["PS-003", "Discrepancy Detector (allergy/unit/laterality, no false Sulfa)", "<b>VERIFIED</b>", "test_discrepancies_discharge_infection.py"],
        ["PS9", "Discharge Readiness hard gate, invalidation, follow-up, bed clean", "<b>VERIFIED</b>", "HTTP 409 gate tested, test_e2e_page40.py"],
        ["PS10", "Infection Control time-window clustering (potential cluster only)", "<b>VERIFIED</b>", "test_discrepancies_discharge_infection.py"],
        ["Client UI", "Blue/white healthcare ERP theme (#1463DF / #F5F8FC / #DC2626)", "<b>VERIFIED</b>", "All 15 screenshots, 0px mobile overflow"],
        ["Public Intake", "Patient &amp; doctor public forms creating ZERO logins", "<b>VERIFIED</b>", "test_cr_and_agents.py, family shared phone OK"],
        ["Admin Auth", "Admin-only login; legacy non-admin accounts rejected 403", "<b>VERIFIED</b>", "test_auth_and_security.py, 144/144 sweep 0 leaks"],
        ["Emergency", "Dedicated siren icon, 14-state flow, ambulance contact privacy", "<b>VERIFIED</b>", "06_admin_emergency.png, AMB-DRV-103 masked"],
        ["Agentic AI", "12 components, 13 tools, live DB replan, SHA-256 approval gate", "<b>VERIFIED (Det.)</b>", "DETERMINISTIC_SUPERVISED; GEMINI_LIVE pending key"],
        ["Gemini GenAI", "google-genai v3.9.0, gemini-3.5-flash-lite, quote verifier", "<b>PENDING KEY</b>", "Code verified; live inference awaits user key"],
        ["OCR Support", "PyMuPDF digital + Tesseract scanned image auto-detect", "<b>PARTIAL (Opt.)</b>", "Digital OK; scanned images await optional Tesseract"],
        ["ML Registry", "Active v2 Heart/Bed, v1/v3 rollback, 503 compat guard", "<b>VERIFIED</b>", "5/5 load_compatible=True under sklearn 1.10.0"],
        ["Research Tracks", "CTGAN, DNA, Breast Img., Alzheimer's (external notebooks)", "<b>UNEXECUTED</b>", "4 reproducible Colab templates in Research_Notebooks/"],
    ], [2.4 * cm, 6.2 * cm, 2.8 * cm, 6.0 * cm]))
    _save_pdf("09_TESTING_AND_VERIFICATION/REQUIREMENT_COMPLIANCE.pdf", "CareIQ — Requirement Compliance", rc)

    # Final Release Status PDF
    fs = _cover("Final Release Status", "FINAL RELEASE STATUS", "READY WITH CLIENT CONFIGURATION",
                "Honest summary of completed work, verified checks, and optional user steps.")
    fs.append(_callout(
        "<b>Final Release Classification: READY WITH CLIENT CONFIGURATION</b><br/>"
        "All verified operational modules, security safeguards, database locks, active v2 ML models, Windows scripts, "
        "15 diagrams, 10 synthetic sample records, academic reports (DOCX + PDF), 21-slide PPTX, and 105 viva Q&amp;As are complete. "
        "No external AI credentials are bundled.",
        C_GREEN_BG, colors.HexColor("#15803D"),
    ))
    fs.append(Paragraph("1. Completed &amp; Verified Items", ST_H1))
    fs.extend(_buls([
        "63 / 63 automated pytest tests pass (including 6 concurrency races, isolated backup test, and 503 compat test).",
        "All 5 trained .joblib artifacts verified load_compatible=True under pinned Python 3.12.10 / scikit-learn 1.10.0.",
        "INSTALL_CAREIQ.bat prefers Python 3.12, never overwrites existing DB, verifies models, and keeps Node/npm optional for prebuilt UI.",
        "RUN_TESTS.bat installs frontend dependencies if missing before attempting production rebuild.",
        "START_CAREIQ.bat checks config/DB/port 8000, migrates, launches server, and opens browser automatically.",
        "scripts/setup_admin.py enables private interactive administrator password setup &amp; recovery.",
        "All 15 live screenshots verified post-auth/post-load (&gt; 35 KB); zero spinner or session-check captures.",
    ]))
    fs.append(Paragraph("2. Remaining User-Side Configuration (Honest Disclosures)", ST_H1))
    fs.extend(_buls([
        "<b>Google Gemini API Key:</b> Run <code>CONFIGURE_AI.bat</code> with your own Google AI Studio key to activate LIVE inference (<code>gemini-3.5-flash-lite</code>). Until then, CareIQ operates transparently in <code>MANUAL / TEMPLATE</code> and <code>DETERMINISTIC_SUPERVISED</code> mode.",
        "<b>Tesseract OCR (Optional):</b> Run <code>winget install --id UB-Mannheim.TesseractOCR -e</code> to enable scanned PDF/image text extraction.",
        "<b>Administrator Password:</b> Run <code>scripts/setup_admin.py</code> to replace the initial evaluation password before any shared demonstration.",
        "<b>Four Unexecuted Research Notebooks:</b> CTGAN, DNA, BreaKHis, and OASIS-2 templates in <code>08_DATASETS_AND_MODEL_RESEARCH/Research_Notebooks/</code> are NOT trained locally or integrated into runtime.",
    ]))
    _save_pdf("09_TESTING_AND_VERIFICATION/FINAL_RELEASE_STATUS.pdf", "CareIQ — Final Release Status", fs)


def main() -> None:
    build_start_here()
    build_install_user_troubleshooting()
    build_academic_docs()
    build_walkthrough()
    build_research_and_verification_pdfs()
    print("[DONE] All 12 PDFs + START_HERE.md + README.md generated successfully.")


if __name__ == "__main__":
    main()
