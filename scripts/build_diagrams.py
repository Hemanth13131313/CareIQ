"""Generates all 15 high-resolution CareIQ technical diagrams (SVG + PNG).

Uses PyMuPDF (already installed in backend/.venv) to rasterize vector-crisp SVGs
at 180 DPI so diagrams are sharp in DOCX, PDF, PPTX, and standalone viewing.
Zero external services or fictional components are included.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
OUT_BASE = ROOT / "CAREIQ_RELEASE_STAGE" / "CAREIQ" / "06_DIAGRAMS_AND_SCREENSHOTS"

DEEP = "#123B75"
BLUE = "#1463DF"
SEC = "#3B82F6"
LIGHT = "#EAF3FF"
BG = "#F5F8FC"
WHITE = "#FFFFFF"
TEXT = "#14243A"
MUTED = "#64748B"
BORDER = "#CBD5E1"
GREEN_BG = "#ECFDF5"
GREEN = "#15803D"
AMBER_BG = "#FFFBEB"
AMBER = "#B45309"
RED_BG = "#FEF2F2"
RED = "#DC2626"


class Diagram:
    def __init__(self, width: int, height: int, title: str, subtitle: str = "CareIQ — An Agentic AI-Based Healthcare Intelligence and Patient Management System"):
        self.w = width
        self.h = height
        self.els: list[str] = []
        self.els.append(f'<rect x="0" y="0" width="{width}" height="{height}" fill="{BG}"/>')
        self.els.append(f'<rect x="0" y="0" width="{width}" height="68" fill="{DEEP}"/>')
        self.els.append(f'<rect x="0" y="68" width="{width}" height="4" fill="{BLUE}"/>')
        self.els.append(f'<text x="28" y="34" font-family="Segoe UI, Arial, sans-serif" font-size="22" font-weight="bold" fill="{WHITE}">{escape(title)}</text>')
        self.els.append(f'<text x="28" y="55" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#DBEAFE">{escape(subtitle)}</text>')
        self.els.append(
            f'<defs>'
            f'<marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{BLUE}"/></marker>'
            f'<marker id="arrDark" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{DEEP}"/></marker>'
            f'<marker id="arrRed" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{RED}"/></marker>'
            f'<marker id="arrGreen" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{GREEN}"/></marker>'
            f'</defs>'
        )

    def box(self, x: float, y: float, w: float, h: float, title: str, lines: list[str] | None = None,
            fill: str = WHITE, stroke: str = BLUE, title_color: str = DEEP, rx: int = 8, sw: float = 1.8) -> None:
        self.els.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
        lines = lines or []
        if not lines:
            self.els.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 5}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="bold" fill="{title_color}">{escape(title)}</text>')
            return
        self.els.append(f'<text x="{x + w / 2}" y="{y + 24}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="bold" fill="{title_color}">{escape(title)}</text>')
        for i, ln in enumerate(lines):
            self.els.append(f'<text x="{x + w / 2}" y="{y + 44 + i * 16}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="{TEXT}">{escape(ln)}</text>')

    def panel(self, x: float, y: float, w: float, h: float, label: str, stroke: str = BORDER, fill: str = "#FFFFFF") -> None:
        self.els.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.5" stroke-dasharray="6,4"/>')
        self.els.append(f'<text x="{x + 14}" y="{y + 21}" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" font-weight="bold" fill="{MUTED}">{escape(label)}</text>')

    def pill(self, x: float, y: float, w: float, h: float, text: str, fill: str = LIGHT, color: str = DEEP, stroke: str = BLUE) -> None:
        self.els.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
        self.els.append(f'<text x="{x + w / 2}" y="{y + h / 2 + 4}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" font-weight="bold" fill="{color}">{escape(text)}</text>')

    def arrow(self, x1: float, y1: float, x2: float, y2: float, label: str = "", color: str = BLUE, marker: str = "arr", dashed: bool = False, lx_off: float = 0, ly_off: float = -6) -> None:
        import math
        dash = ' stroke-dasharray="5,4"' if dashed else ""
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        ax, ay = x2 - ux * 8, y2 - uy * 8
        self.els.append(f'<line x1="{x1}" y1="{y1}" x2="{ax}" y2="{ay}" stroke="{color}" stroke-width="2"{dash}/>')
        px, py = -uy * 4.8, ux * 4.8
        pts = f"{x2:.1f},{y2:.1f} {ax + px:.1f},{ay + py:.1f} {ax - px:.1f},{ay - py:.1f}"
        self.els.append(f'<polygon points="{pts}" fill="{color}"/>')
        if label:
            mx, my = (x1 + x2) / 2 + lx_off, (y1 + y2) / 2 + ly_off
            tw = len(label) * 6.0 + 10
            self.els.append(f'<rect x="{mx - tw / 2}" y="{my - 11}" width="{tw}" height="15" rx="3" fill="{BG}" opacity="0.94"/>')
            self.els.append(f'<text x="{mx}" y="{my}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.2" font-weight="bold" fill="{color}">{escape(label)}</text>')

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str = BORDER, sw: float = 1.4, dashed: bool = False) -> None:
        dash = ' stroke-dasharray="4,4"' if dashed else ""
        self.els.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"{dash}/>')

    def ellipse(self, cx: float, cy: float, rx: float, ry: float, text: str, fill: str = LIGHT, stroke: str = BLUE) -> None:
        self.els.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>')
        parts = text.split("\n")
        if len(parts) == 1:
            self.els.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="bold" fill="{DEEP}">{escape(text)}</text>')
        else:
            self.els.append(f'<text x="{cx}" y="{cy - 3}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.8" font-weight="bold" fill="{DEEP}">{escape(parts[0])}</text>')
            self.els.append(f'<text x="{cx}" y="{cy + 12}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.8" font-weight="bold" fill="{DEEP}">{escape(parts[1])}</text>')

    def diamond(self, cx: float, cy: float, hw: float, hh: float, text: str, fill: str = AMBER_BG, stroke: str = AMBER) -> None:
        pts = f"{cx},{cy - hh} {cx + hw},{cy} {cx},{cy + hh} {cx - hw},{cy}"
        self.els.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>')
        self.els.append(f'<text x="{cx}" y="{cy + 4}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="bold" fill="{stroke}">{escape(text)}</text>')

    def actor(self, cx: float, cy: float, label: str) -> None:
        self.els.append(f'<circle cx="{cx}" cy="{cy - 18}" r="11" fill="{LIGHT}" stroke="{DEEP}" stroke-width="2"/>')
        self.els.append(f'<line x1="{cx}" y1="{cy - 7}" x2="{cx}" y2="{cy + 22}" stroke="{DEEP}" stroke-width="2"/>')
        self.els.append(f'<line x1="{cx - 16}" y1="{cy + 4}" x2="{cx + 16}" y2="{cy + 4}" stroke="{DEEP}" stroke-width="2"/>')
        self.els.append(f'<line x1="{cx}" y1="{cy + 22}" x2="{cx - 13}" y2="{cy + 42}" stroke="{DEEP}" stroke-width="2"/>')
        self.els.append(f'<line x1="{cx}" y1="{cy + 22}" x2="{cx + 13}" y2="{cy + 42}" stroke="{DEEP}" stroke-width="2"/>')
        for i, ln in enumerate(label.split("\n")):
            self.els.append(f'<text x="{cx}" y="{cy + 58 + i * 14}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="bold" fill="{TEXT}">{escape(ln)}</text>')

    def db_cyl(self, x: float, y: float, w: float, h: float, title: str, lines: list[str]) -> None:
        self.els.append(f'<path d="M {x},{y + 12} A {w / 2},12 0 0,1 {x + w},{y + 12} L {x + w},{y + h - 12} A {w / 2},12 0 0,1 {x},{y + h - 12} Z" fill="{LIGHT}" stroke="{DEEP}" stroke-width="2"/>')
        self.els.append(f'<ellipse cx="{x + w / 2}" cy="{y + 12}" rx="{w / 2}" ry="12" fill="#DBEAFE" stroke="{DEEP}" stroke-width="2"/>')
        self.els.append(f'<text x="{x + w / 2}" y="{y + 42}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="bold" fill="{DEEP}">{escape(title)}</text>')
        for i, ln in enumerate(lines):
            self.els.append(f'<text x="{x + w / 2}" y="{y + 60 + i * 15}" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="{TEXT}">{escape(ln)}</text>')

    def footer(self, note: str = "Academic Decision-Support Prototype  •  Synthetic Data + UCI Heart Disease id=45 (CC BY 4.0)  •  Not Clinically Validated") -> None:
        self.els.append(f'<line x1="28" y1="{self.h - 32}" x2="{self.w - 28}" y2="{self.h - 32}" stroke="{BORDER}" stroke-width="1"/>')
        self.els.append(f'<text x="28" y="{self.h - 14}" font-family="Segoe UI, Arial, sans-serif" font-size="10" fill="{MUTED}">{escape(note)}</text>')

    def save(self, subdir: str, stem: str) -> None:
        self.footer()
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">' + "".join(self.els) + "</svg>"
        out_dir = OUT_BASE / subdir
        out_dir.mkdir(parents=True, exist_ok=True)
        svg_path = out_dir / f"{stem}.svg"
        png_path = out_dir / f"{stem}.png"
        svg_path.write_text(svg, encoding="utf-8")
        doc = pymupdf.open(stream=svg.encode("utf-8"), filetype="svg")
        pix = doc[0].get_pixmap(dpi=180, alpha=False)
        pix.save(str(png_path))
        doc.close()


def build_all() -> int:
    # 1. Complete System Architecture
    d = Diagram(1200, 720, "1. CareIQ Complete System Architecture", "Modular Monolith — Public Portal, Admin ERP, FastAPI, Agentic Orchestrator, Gemini, ML, SQLite WAL")
    d.panel(30, 92, 1140, 108, "PRESENTATION LAYER (React 19 + TypeScript + Vite + Tailwind CSS v4)")
    d.box(55, 118, 340, 68, "Public Unauthenticated Portal", ["/, /register/patient, /register/doctor", "/emergency, /contact, /status/:token"], fill=LIGHT)
    d.box(430, 118, 410, 68, "Administrator-Only ERP Console", ["/admin/* • PS-001..PS10 • Emergency • Ambulances", "AI Lab • Agent Center • Model Registry • Health"], fill=WHITE)
    d.box(875, 118, 270, 68, "Offline Draft Queue", ["IndexedDB draft persistence", "Recharts • Lucide React • 390–1440px"], fill=WHITE, stroke=SEC)

    d.panel(30, 224, 1140, 90, "API & SECURITY GATEWAY (FastAPI + Pydantic v2)")
    d.box(55, 248, 1090, 52, "REST API (/api/v1/*)  •  Admin RBAC (403 legacy logins)  •  scrypt Auth  •  CSRF Double-Submit  •  Lockout  •  Rate Limits  •  CSP", fill=WHITE, stroke=DEEP)
    d.arrow(225, 186, 225, 248)
    d.arrow(635, 186, 635, 248)

    d.panel(30, 336, 1140, 198, "APPLICATION SERVICES, AGENTIC ORCHESTRATOR & AI / ML LAYER")
    d.box(55, 366, 360, 148, "Operational Domain Services", ["PS-001 Smart Referral & Counter-Referral", "PS-002 Bed Intelligence & 7d Balance", "PS-003 Report Discrepancy Detector", "PS9 Discharge Readiness Hard Gate", "PS10 Infection Cluster Surveillance", "Emergency (14-State) & Ambulances"])
    d.box(440, 366, 330, 148, "Supervised Agentic Orchestrator", ["12-Component Loop (orchestrator.py)", "13 Allowlisted Pydantic Tools", "Dynamic Live-DB Replanning", "SHA-256 Param-Bound Approval Gate", "Persistent SQL Memory & Trace"], fill=LIGHT)
    d.box(795, 366, 350, 70, "Google Gemini Integration (Client Key)", ["google-genai v3.9.0 • gemini-3.5-flash-lite", "Nonce XML Escape • Verbatim Quote Verifier"], fill=AMBER_BG, stroke=AMBER, title_color=AMBER)
    d.box(795, 446, 350, 68, "Local ML Registry (scikit-learn 1.10.0)", ["Active Heart v2 (UCI n=918) • Bed v2 (365d)", "Rollback v1/v3 • Controlled 503 Guard"], fill=GREEN_BG, stroke=GREEN, title_color=GREEN)

    d.arrow(235, 300, 235, 366)
    d.arrow(605, 300, 605, 366)
    d.arrow(970, 300, 970, 366)
    d.arrow(440, 440, 415, 440, "reuses", DEEP, "arrDark", ly_off=-10)
    d.arrow(770, 401, 795, 401, "", AMBER, "arr")

    d.panel(30, 556, 1140, 120, "SHARED PERSISTENCE, FILES & AUDIT LAYER")
    d.db_cyl(65, 588, 350, 76, "SQLite 3 (WAL Mode • 53 Tables)", ["PRAGMA foreign_keys=1 • BEGIN IMMEDIATE", "Partial Unique Indexes • Alembic"])
    d.box(455, 592, 250, 66, "Document Storage (data/uploads/)", ["UUID keys • Magic-byte check", "PyMuPDF + Optional Tesseract OCR"])
    d.box(735, 592, 200, 66, "Model Artifacts (models/)", ["5 versioned .joblib files", "SHA-256 provenance manifest"])
    d.box(965, 592, 180, 66, "Audit & Backups", ["Append-only triggers", "ZIP bundles (no .env)"])

    d.arrow(235, 514, 235, 588)
    d.arrow(605, 514, 340, 588, "state", DEEP, "arrDark")
    d.arrow(970, 514, 835, 592, "", GREEN, "arrGreen")
    d.arrow(360, 514, 570, 592, "", BLUE, "arr")
    d.save("Architecture", "01_system_architecture")

    # 2. Application Workflow
    d = Diagram(1200, 460, "2. End-to-End Application Workflow", "Two separated portals connected to one shared operational workflow")
    steps = [
        ("Public Intake", ["Patient / Doctor Reg", "Emergency Request", "(No Login Created)"], LIGHT),
        ("Admin Review", ["Verify Details", "Convert to Patient", "Assign Priority"], WHITE),
        ("Records & AI", ["Upload PDF/Scan", "Extract Facts", "Quote Verification"], AMBER_BG),
        ("Smart Referral", ["Filter Capability", "Live AVAILABLE Beds", "Agentic Replan"], LIGHT),
        ("Reserve & Move", ["Atomic Bed Hold", "Assign Ambulance", "Transfer Patient"], GREEN_BG),
        ("Safety & Close", ["Discrepancy Check", "Discharge Gate", "Follow-Up & Alert"], WHITE),
    ]
    for i, (t, ls, fl) in enumerate(steps):
        x = 34 + i * 192
        d.box(x, 155, 168, 128, f"{i + 1}. {t}", ls, fill=fl)
        if i < len(steps) - 1:
            d.arrow(x + 168, 219, x + 192, 219)
    d.box(190, 328, 820, 62, "Shared SQLite WAL Database  •  Unified Patient Timeline  •  Append-Only Audit Log  •  Human Approval Required for Actions", fill=DEEP, stroke=DEEP, title_color=WHITE)
    for i in range(6):
        d.arrow(118 + i * 192, 283, 118 + i * 192, 328, "", SEC, "arr", dashed=True)
    d.save("Architecture", "02_application_workflow")

    # 3. Patient Lifecycle
    d = Diagram(1200, 420, "3. Patient Journey & Lifecycle State Flow", "Single patient identity linked across registration, emergency, referral, admission, discharge, and follow-up")
    nodes = [
        (36, 150, 128, 72, "Registered", ["Pending Review"], LIGHT),
        (188, 150, 128, 72, "Active Patient", ["MRN Assigned"], WHITE),
        (340, 150, 128, 72, "Triaged", ["Emergency / OPD"], RED_BG),
        (492, 150, 128, 72, "Referred", ["Sent / Accepted"], LIGHT),
        (644, 150, 128, 72, "Admitted", ["Bed OCCUPIED"], GREEN_BG),
        (796, 150, 128, 72, "Discharge Ready", ["Gate Verified"], AMBER_BG),
        (948, 150, 128, 72, "Discharged", ["Bed -> CLEANING"], WHITE),
        (1096, 150, 82, 72, "Closed", ["Follow-up"], LIGHT),
    ]
    for i, (x, y, w, h, t, ls, fl) in enumerate(nodes):
        sc = RED if "Triaged" in t else (GREEN if "Admitted" in t else BLUE)
        d.box(x, y, w, h, t, ls, fill=fl, stroke=sc)
        if i < len(nodes) - 1:
            d.arrow(x + w, y + h / 2, nodes[i + 1][0], y + h / 2)
    d.box(240, 278, 320, 62, "Parallel Check: PS-003 Discrepancies", ["Allergy / Unit / Laterality conflicts flagged"], fill=AMBER_BG, stroke=AMBER, title_color=AMBER)
    d.box(640, 278, 340, 62, "Parallel Check: PS10 Infection Surveillance", ["Potential ward time-window clustering alerts"], fill=RED_BG, stroke=RED, title_color=RED)
    d.arrow(404, 222, 400, 278, "", AMBER, "arr", dashed=True)
    d.arrow(708, 222, 780, 278, "", RED, "arrRed", dashed=True)
    d.save("Architecture", "03_patient_lifecycle")

    # 4. Agentic AI Architecture (12 Components)
    d = Diagram(1200, 640, "4. Supervised Agentic AI Architecture (12 Components)", "Mapped to the CareIQ Supervised Agent Orchestrator (orchestrator.py + tools.py)")
    comps = [
        ("1. Goal", "Typed task objective\n(Referral / Bed / Triage)"),
        ("2. Perception", "Live SQLite DB queries\n(no stale cache)"),
        ("3. Reasoning", "GEMINI_LIVE or honest\nDETERMINISTIC_SUPERVISED"),
        ("4. Planning", "Ordered action sequence\nwithin step budget"),
        ("5. Memory", "Persistent SQL trace\n(agent_executions/steps)"),
        ("6. Knowledge", "Cited documents &\nhospital capabilities"),
        ("7. Tools (13)", "Pydantic-validated &\ncapability-allowlisted"),
        ("8. Action", "Read/draft L3 auto;\nstate-change L2 gated"),
        ("9. Reflection", "Observe DB result;\nreplan_count += 1"),
        ("10. Autonomy", "Supervised levels L2/L3\n(no silent actions)"),
        ("11. Orchestration", "Step/tool caps, cancel,\nrestart recovery"),
        ("12. Guardrails", "SHA-256 param hash,\nidempotency, audit log"),
    ]
    for idx, (t, sub) in enumerate(comps):
        col = idx % 4
        row = idx // 4
        x = 55 + col * 278
        y = 112 + row * 124
        fl = AMBER_BG if idx in (7, 11) else (LIGHT if idx in (0, 2, 6, 8) else WHITE)
        sc = AMBER if idx in (7, 11) else BLUE
        d.box(x, y, 250, 90, t, sub.split("\n"), fill=fl, stroke=sc, title_color=AMBER if idx in (7, 11) else DEEP)
        if col < 3:
            d.arrow(x + 250, y + 45, x + 278, y + 45)
        elif row < 2:
            d.line(x + 125, y + 90, x + 125, y + 107, BLUE, 1.8)
            d.line(x + 125, y + 107, 180, y + 107, BLUE, 1.8)
            d.arrow(180, y + 107, 180, y + 124)
    d.box(160, 496, 880, 74, "Verified Dynamic Proof: Hospital A Full → replan_count=1 → Selects Hospital B  |  Flip 1 Bed Free → replan_count=0",
          ["Tampered approval payload → HTTP 409 APPROVAL_HASH_MISMATCH  •  Concurrent approve → [200, 409]"], fill=GREEN_BG, stroke=GREEN, title_color=GREEN)
    d.save("Architecture", "04_agentic_ai_architecture")

    # 5. Agent Execution Lifecycle
    d = Diagram(1200, 450, "5. Agent Execution Lifecycle & Replanning Loop", "Controlled execution states persisted in SQLite with human approval and safe termination")
    d.box(40, 175, 130, 62, "CREATED", ["Goal Stored"], LIGHT)
    d.box(205, 175, 150, 62, "RUNNING", ["Observe & Plan"], WHITE)
    d.diamond(455, 206, 78, 48, "Bed Free?")
    d.box(575, 108, 175, 62, "REPLAN", ["replan_count += 1", "Try Next Hospital"], AMBER_BG, stroke=AMBER, title_color=AMBER)
    d.box(575, 232, 185, 68, "AWAITING_APPROVAL", ["SHA-256 Hash Bound", "Human Admin Review"], LIGHT)
    d.diamond(850, 266, 66, 44, "Approved?")
    d.box(965, 168, 175, 62, "EXECUTED", ["Atomic Commit"], GREEN_BG, stroke=GREEN, title_color=GREEN)
    d.box(965, 290, 175, 62, "REJECTED /", ["CANCELLED / FAILED"], RED_BG, stroke=RED, title_color=RED)
    d.arrow(170, 206, 205, 206)
    d.arrow(355, 206, 377, 206)
    d.arrow(455, 158, 575, 139, "No", AMBER, "arr")
    d.arrow(575, 120, 280, 175, "loop", AMBER, "arr", dashed=True)
    d.arrow(533, 206, 575, 255, "Yes", GREEN, "arrGreen")
    d.arrow(760, 266, 784, 266)
    d.arrow(916, 252, 965, 204, "Yes", GREEN, "arrGreen")
    d.arrow(916, 280, 965, 316, "No", RED, "arrRed")
    d.box(210, 326, 280, 52, "No Suitable Hospital →", ["TERMINATED_SAFE (No fake acceptance)"], RED_BG, stroke=RED, title_color=RED)
    d.arrow(455, 254, 350, 326, "Exhausted", RED, "arrRed", dashed=True)
    d.save("Architecture", "05_agent_execution_lifecycle")

    # 6. Generative AI Processing Pipeline
    d = Diagram(1200, 440, "6. Generative AI Processing & Grounding Pipeline", "Google Gemini API (client-supplied key) with prompt-injection defense and verbatim quote verification")
    g_steps = [
        ("Document Input", ["PDF / Image / Note", "PyMuPDF (+ OCR)"], WHITE),
        ("Key Check", ["GEMINI_API_KEY?", "Absent → Fallback"], AMBER_BG),
        ("Prompt Guard", ["Nonce XML Escape", "<UNTRUSTED_SOURCE>"], LIGHT),
        ("Gemini SDK", ["google-genai v3.9.0", "gemini-3.5-flash-lite"], LIGHT),
        ("Schema & Verifier", ["Pydantic JSON Schema", "Verbatim Quote Check"], GREEN_BG),
        ("Human Review", ["DRAFT → APPROVED", "Never Auto-Saved"], WHITE),
    ]
    for i, (t, ls, fl) in enumerate(g_steps):
        x = 34 + i * 192
        d.box(x, 140, 168, 108, t, ls, fill=fl)
        if i < len(g_steps) - 1:
            d.arrow(x + 168, 194, x + 192, 194)
    d.box(190, 296, 360, 68, "Honest Fallback: MANUAL / TEMPLATE (Not AI)", ["Deterministic regex/template extractor", "Clearly badged in UI & database mode field"], fill=AMBER_BG, stroke=AMBER, title_color=AMBER)
    d.arrow(310, 248, 350, 296, "No Key / Err", AMBER, "arr", dashed=True)
    d.box(630, 296, 390, 68, "Audit Record (ai_jobs + ai_artifacts)", ["Stores mode, model_id, input_hash, latency_ms,", "validation_report_json & reviewer ID"], fill=WHITE, stroke=DEEP)
    d.arrow(886, 248, 845, 296, "Logged", DEEP, "arrDark")
    d.save("Architecture", "06_genai_pipeline")

    # 7. Model Training & Inference Pipeline
    d = Diagram(1200, 480, "7. Machine Learning Training, Versioning & Inference Pipeline", "Strict train/test split separation, artifact SHA-256 tracking, and controlled compatibility handling")
    d.panel(30, 96, 1140, 150, "OFFLINE TRAINING & EVALUATION (Never Runs on App Startup)")
    d.box(55, 132, 220, 92, "Datasets", ["UCI id=45 (4 cohorts, n=918)", "Synthetic 365d ICU Series"], LIGHT)
    d.box(315, 132, 230, 92, "Leakage-Safe Cleaning", ["Deduplication (2 dropped)", "Zero->NaN (chol/trestbps)"], WHITE)
    d.box(585, 132, 245, 92, "Nested CV / LOHO / TS-CV", ["Heart: LogReg+MissingInd.", "Bed: Ridge(alpha=1.0)"], WHITE)
    d.box(870, 132, 275, 92, "Versioned Joblib Artifacts", ["Active: v2 Heart & v2 Bed", "Rollback: v1 & v3 + SHA-256"], GREEN_BG, stroke=GREEN, title_color=GREEN)
    d.arrow(275, 178, 315, 178); d.arrow(545, 178, 585, 178); d.arrow(830, 178, 870, 178)

    d.panel(30, 274, 1140, 154, "RUNTIME INFERENCE (ml_registry.py • scikit-learn==1.10.0)")
    d.box(55, 312, 230, 88, "Validated API Request", ["AI Lab or PS-002 Forecast", "Version Override Optional"], WHITE)
    d.box(325, 312, 260, 88, "Compatibility Gate", ["Detects InconsistentVersion", "Corrupt → HTTP 503 Guard"], AMBER_BG, stroke=AMBER, title_color=AMBER)
    d.box(625, 312, 250, 88, "Live Inference", ["Applies identical zero-clean", "Returns raw + SHA-256"], LIGHT)
    d.box(915, 312, 230, 88, "UI Display & Provenance", ["Shows active version,", "artifact hash & caveats"], GREEN_BG, stroke=GREEN, title_color=GREEN)
    d.arrow(285, 356, 325, 356); d.arrow(585, 356, 625, 356); d.arrow(875, 356, 915, 356)
    d.arrow(1007, 224, 455, 312, "loads .joblib", GREEN, "arrGreen", dashed=True)
    d.save("Architecture", "07_ml_training_inference_pipeline")

    # 8. UML Use Case Diagram
    d = Diagram(1200, 680, "8. UML Use Case Diagram", "Strict separation between unauthenticated public visitors and authenticated CareIQ administrators")
    d.panel(265, 92, 665, 536, "CareIQ System Boundary", stroke=DEEP, fill=WHITE)
    d.actor(115, 195, "Patient / Public\nVisitor")
    d.actor(115, 435, "Doctor\nApplicant")
    d.actor(1065, 290, "Authorized\nAdministrator")
    d.actor(1065, 520, "Google Gemini\n(External API)")

    pub_cases = [
        (430, 145, "Submit Patient\nRegistration"),
        (430, 225, "Track Referral\nStatus Token"),
        (430, 305, "View Emergency\nGuidance (112/108)"),
        (430, 395, "Submit Doctor\nRegistration + Proof"),
        (430, 480, "View Public\nContact Info"),
    ]
    adm_cases = [
        (740, 140, "Review & Convert\nRegistrations"),
        (740, 212, "Manage Emergency\n& Ambulances"),
        (740, 284, "Create Smart\nReferral (PS-001)"),
        (740, 356, "Reserve Beds &\nForecast (PS-002)"),
        (740, 428, "Review Discrepancies\n& Records (PS-003)"),
        (740, 500, "Approve Discharge &\nAlerts (PS9/PS10)"),
        (740, 572, "Run Agents, ML Lab\n& Backups"),
    ]
    for cx, cy, label in pub_cases:
        d.ellipse(cx, cy, 118, 30, label, LIGHT, BLUE)
    for cx, cy, label in adm_cases:
        d.ellipse(cx, cy, 122, 28, label, WHITE, DEEP)
    for i in range(3):
        d.line(135, 195, 312, pub_cases[i][1], BLUE)
    d.line(135, 195, 312, pub_cases[4][1], BLUE)
    d.line(135, 435, 312, pub_cases[3][1], BLUE)
    for cx, cy, _ in adm_cases:
        d.line(1038, 290, cx + 122, cy, DEEP)
    d.line(1038, 520, 862, 428, AMBER, dashed=True)
    d.line(1038, 520, 862, 572, AMBER, dashed=True)
    d.save("UML", "08_uml_use_case")

    # 9. DFD Level 0 (Context Diagram)
    d = Diagram(1200, 480, "9. Data Flow Diagram — Level 0 (Context Diagram)", "External entities exchanging data with the single CareIQ system boundary")
    d.box(430, 170, 340, 150, "0.0 CareIQ System", ["Healthcare Intelligence &", "Patient Management Platform", "(Shared SQLite WAL DB)"], fill=DEEP, stroke=DEEP, title_color=WHITE)
    d.box(50, 115, 220, 74, "Patient / Public", ["Registrations, Emergency Req."], fill=LIGHT)
    d.box(50, 265, 220, 74, "Doctor Applicant", ["Credentials, Proof Upload"], fill=LIGHT)
    d.box(930, 115, 220, 74, "Administrator", ["Reviews, Approvals, Decisions"], fill=WHITE)
    d.box(930, 265, 220, 74, "Gemini API (Optional)", ["Structured JSON / Drafts"], fill=AMBER_BG, stroke=AMBER, title_color=AMBER)
    d.arrow(270, 145, 430, 210, "intake data")
    d.arrow(430, 232, 270, 168, "ref. number", SEC)
    d.arrow(270, 300, 430, 270, "credentials")
    d.arrow(930, 145, 770, 210, "commands", DEEP, "arrDark")
    d.arrow(770, 232, 930, 168, "dashboards/PDFs", DEEP, "arrDark")
    d.arrow(770, 270, 930, 296, "escaped text", AMBER, "arr")
    d.arrow(930, 318, 770, 292, "cited JSON", AMBER, "arr")
    d.save("UML", "09_dfd_level_0")

    # 10. DFD Level 1
    d = Diagram(1200, 620, "10. Data Flow Diagram — Level 1", "Major functional processes and data stores inside CareIQ")
    procs = [
        (60, 112, "P1.0 Auth & RBAC", ["Admin login, scrypt,", "CSRF, lockout"]),
        (330, 112, "P2.0 Public Intake", ["Patient/Doctor reg,", "Emergency requests"]),
        (600, 112, "P3.0 Records & AI", ["PDF/OCR extraction,", "Gemini + quote check"]),
        (870, 112, "P4.0 Smart Referral", ["Eligibility matching,", "Counter-referral PDF"]),
        (60, 282, "P5.0 Bed Allocation", ["Atomic reserve &", "7d + Ridge v2 forecast"]),
        (330, 282, "P6.0 Safety Checks", ["PS-003 discrepancies", "& PS10 ward clusters"]),
        (600, 282, "P7.0 Discharge", ["Readiness hard gate,", "Follow-up & bed clean"]),
        (870, 282, "P8.0 Agent Engine", ["13 tools, replanning,", "SHA-256 approvals"]),
    ]
    for x, y, t, ls in procs:
        d.box(x, y, 250, 96, t, ls, fill=LIGHT if "P8" in t or "P3" in t else WHITE)
    stores = [
        (60, 466, "D1: SQLite WAL (53 Tables)"),
        (355, 466, "D2: Uploads (UUID Files)"),
        (650, 466, "D3: ML Models (.joblib)"),
        (915, 466, "D4: Audit Log (Immutable)"),
    ]
    for x, y, t in stores:
        d.box(x, y, 230, 58, t, [], fill=DEEP if "D1" in t else WHITE, stroke=DEEP, title_color=WHITE if "D1" in t else DEEP)
    d.arrow(185, 208, 185, 282); d.arrow(455, 208, 455, 282)
    d.arrow(725, 208, 725, 282); d.arrow(995, 208, 995, 282)
    d.arrow(580, 160, 600, 160); d.arrow(850, 160, 870, 160)
    d.arrow(185, 378, 185, 466); d.arrow(725, 208, 470, 466, "", SEC, dashed=True)
    d.arrow(455, 378, 765, 466, "", GREEN, "arrGreen", dashed=True)
    d.arrow(995, 378, 1030, 466, "", DEEP, "arrDark", dashed=True)
    d.save("UML", "10_dfd_level_1")

    # 11. Human Approval Workflow
    d = Diagram(1200, 430, "11. Human Approval & Tamper-Protection Workflow", "State-changing agent actions require cryptographic parameter-hash match before execution")
    steps = [
        (36, 155, 190, 86, "Agent Proposes", ["e.g., hold_bed(bed_id,", "referral_id)"], LIGHT),
        (264, 155, 210, 86, "Hash Bound", ["SHA-256 over exact", "canonical JSON params"], WHITE),
        (512, 155, 195, 86, "Admin Reviews", ["Views rationale, target,", "and live DB context"], AMBER_BG),
        (745, 155, 185, 86, "Re-Verify Hash", ["Match current payload", "vs stored approval hash"], LIGHT),
        (968, 108, 192, 68, "EXECUTE & AUDIT", ["Commit atomically", "[200 OK]"], GREEN_BG),
        (968, 226, 192, 68, "BLOCKED (409)", ["APPROVAL_HASH_MISMATCH", "No DB Mutation"], RED_BG),
    ]
    for x, y, w, h, t, ls, fl in steps:
        sc = GREEN if "EXECUTE" in t else (RED if "BLOCKED" in t else (AMBER if "Review" in t else BLUE))
        d.box(x, y, w, h, t, ls, fill=fl, stroke=sc, title_color=sc if sc != BLUE else DEEP)
    d.arrow(226, 198, 264, 198); d.arrow(474, 198, 512, 198); d.arrow(707, 198, 745, 198)
    d.arrow(930, 184, 968, 142, "match", GREEN, "arrGreen")
    d.arrow(930, 212, 968, 260, "mismatch", RED, "arrRed")
    d.save("UML", "11_human_approval_workflow")

    # 12. Hospital Referral Sequence
    d = Diagram(1200, 560, "12. Smart Hospital Referral Sequence Diagram (PS-001)", "Eligibility-first matching, atomic bed hold, transfer confirmation, and counter-referral")
    lanes = [(120, "Admin / Clinician"), (360, "Referral API"), (600, "Matching Engine"), (840, "Bed Service"), (1070, "SQLite WAL DB")]
    for lx, lbl in lanes:
        d.box(lx - 78, 92, 156, 44, lbl, fill=DEEP, stroke=DEEP, title_color=WHITE)
        d.line(lx, 136, lx, 505, BORDER, 1.5, dashed=True)
    msgs = [
        (120, 360, 175, "1. POST /referrals (patient, dept, care_level)"),
        (360, 600, 215, "2. rank_candidate_hospitals()"),
        (600, 1070, 255, "3. Query capability + AVAILABLE beds (excl. CLEANING)"),
        (1070, 600, 295, "4. Return eligible facilities sorted by distance"),
        (360, 840, 340, "5. Hold target bed (accept_referral)"),
        (840, 1070, 382, "6. BEGIN IMMEDIATE UPDATE WHERE version=?"),
        (1070, 840, 422, "7. rowcount==1 (Committed) / 0 (409 Conflict)"),
        (360, 120, 466, "8. PDF packet + EN/TE status token + Audit event"),
    ]
    for x1, x2, y, lbl in msgs:
        col = GREEN if y >= 420 else (BLUE if x2 > x1 else DEEP)
        mk = "arrGreen" if y >= 420 else ("arr" if x2 > x1 else "arrDark")
        d.arrow(x1, y, x2, y, lbl, col, mk, ly_off=-7)
    d.save("UML", "12_referral_sequence")

    # 13. Bed Reservation Sequence
    d = Diagram(1200, 500, "13. Atomic Bed Reservation Sequence Diagram (PS-002)", "Concurrency-safe reservation verified by multi-threaded race tests ([201, 409])")
    lanes = [(140, "Thread A (Admin 1)"), (390, "Thread B (Admin 2)"), (680, "Bed Service"), (1010, "SQLite WAL DB")]
    for lx, lbl in lanes:
        d.box(lx - 86, 92, 172, 44, lbl, fill=DEEP, stroke=DEEP, title_color=WHITE)
        d.line(lx, 136, lx, 445, BORDER, 1.5, dashed=True)
    d.arrow(140, 180, 680, 180, "1a. Reserve ICU-01 (t=0ms)")
    d.arrow(390, 208, 680, 208, "1b. Reserve ICU-01 (t=0ms)", AMBER)
    d.arrow(680, 250, 1010, 250, "2a. BEGIN IMMEDIATE UPDATE WHERE status='AVAILABLE'")
    d.arrow(1010, 290, 680, 290, "3a. rowcount=1 → status='RESERVED' (COMMIT)", GREEN, "arrGreen")
    d.arrow(680, 326, 140, 326, "4a. HTTP 201 Created (Reservation Saved)", GREEN, "arrGreen")
    d.arrow(680, 368, 1010, 368, "2b. Retry UPDATE WHERE status='AVAILABLE'", RED, "arrRed")
    d.arrow(1010, 402, 680, 402, "3b. rowcount=0 (No longer AVAILABLE)", RED, "arrRed")
    d.arrow(680, 434, 390, 434, "4b. HTTP 409 Conflict (Double-booking prevented)", RED, "arrRed")
    d.save("UML", "13_bed_reservation_sequence")

    # 14. Authentication Workflow
    d = Diagram(1200, 470, "14. Administrator-Only Authentication Workflow", "Public intake never creates login accounts; non-admin legacy accounts are blocked with HTTP 403")
    d.box(40, 165, 165, 78, "Login Request", ["POST /auth/login", "(HTTPS/Loopback)"], LIGHT)
    d.box(245, 165, 180, 78, "Rate & Lockout", ["Persistent DB lockout", "after failed attempts"], WHITE)
    d.box(465, 165, 190, 78, "scrypt Verify", ["Constant-time hash", "check (no plaintext)"], WHITE)
    d.diamond(755, 204, 72, 48, "Role=admin?")
    d.box(885, 110, 265, 74, "Issue Session + CSRF", ["HttpOnly cookie + double-submit", "Redirects to /admin Dashboard"], GREEN_BG, stroke=GREEN, title_color=GREEN)
    d.box(885, 232, 265, 74, "Reject HTTP 403 / 401", ["Legacy non-admin: ADMIN_ONLY_ACCESS", "Invalid creds: generic 401"], RED_BG, stroke=RED, title_color=RED)
    d.arrow(205, 204, 245, 204); d.arrow(425, 204, 465, 204); d.arrow(655, 204, 683, 204)
    d.arrow(827, 190, 885, 148, "Yes & Active", GREEN, "arrGreen")
    d.arrow(827, 218, 885, 268, "No", RED, "arrRed")
    d.box(245, 326, 610, 62, "Logout & Session Expiration: Server deletes DB session + clears cookie  •  Local password setup via scripts/setup_admin.py", fill=LIGHT, stroke=DEEP)
    d.save("UML", "14_authentication_workflow")

    # 15. Database ER Diagram (Core Grouped Schema — 53 Tables)
    d = Diagram(1240, 760, "15. Database Entity-Relationship Diagram (Core Groups — 53 Tables)", "SQLite 3 WAL • PRAGMA foreign_keys=1 • Partial unique indexes • Append-only audit triggers")
    groups = [
        (40, 108, 270, 162, "Identity & Organization", ["hospitals (PK id, level)", "departments (FK hospital_id)", "wards (FK hospital_id, dept_id)", "users (PK id, password_hash)", "user_roles (role='admin', hosp_id)", "auth_sessions • login_events"]),
        (345, 108, 280, 162, "Intake & Patients", ["patient_registrations", "doctor_registrations + proofs", "doctor_directory", "patients (PK id, MRN, synthetic)", "encounters (FK patient_id)", "consent_records • notifications"]),
        (660, 108, 265, 162, "Documents & AI Engine", ["documents (FK patient_id, sha256)", "document_pages (page_number)", "clinical_notes (immutable)", "observations (source_doc/note)", "ai_jobs (mode, model_id)", "ai_artifacts • extracted_facts"]),
        (960, 108, 240, 162, "Emergency & Transport", ["emergency_cases (14-state)", "emergency_status_history", "ambulances (is_public, phone)", "ambulance_assignments", "(UNIQUE active trip index)", ""]),
        (40, 322, 270, 155, "PS-001 Smart Referrals", ["referrals (state, FK patient/enc)", "referral_events", "info_requests", "public_status_token_hash", "counter_referral_json", ""]),
        (345, 322, 280, 155, "PS-002 Beds & Forecasts", ["beds (status, version, type)", "bed_reservations (ACTIVE unique)", "bed_events", "capacity_history", "demand_inputs • bed_forecasts", ""]),
        (660, 322, 265, 155, "PS-003 / PS9 / PS10", ["discrepancies + review_events", "discharge_plans + checklists", "discharge_investigations", "medication_plan_items", "follow_up_slots (unique slot)", "infection_events • clusters"]),
        (960, 322, 240, 155, "Agentic & Governance", ["agent_executions", "agent_steps (real tool logs)", "agent_approvals (SHA-256 hash)", "audit_events (APPEND-ONLY)", "dataset_registry • model_registry", "system_settings"]),
    ]
    for x, y, w, h, t, ls in groups:
        fl = LIGHT if "Identity" in t or "Agentic" in t else WHITE
        d.box(x, y, w, h, t, [l for l in ls if l], fill=fl, stroke=DEEP if "Identity" in t else BLUE)
    # Key relationships (routed cleanly in the corridor between rows so no arrow crosses text)
    d.arrow(310, 185, 345, 185, "1:N")
    d.arrow(625, 185, 660, 185, "1:N")
    d.line(540, 270, 540, 294, RED, 1.8, dashed=True)
    d.line(540, 294, 1080, 294, RED, 1.8, dashed=True)
    d.arrow(1080, 294, 1080, 270, "1:N", RED, "arrRed", dashed=True, lx_off=24, ly_off=0)
    d.arrow(410, 270, 175, 322, "FK patient", BLUE, "arr", lx_off=-22, ly_off=-3)
    d.arrow(485, 270, 485, 322, "FK enc")
    d.arrow(790, 270, 790, 322, "FK doc/obs")
    d.arrow(310, 398, 345, 398, "holds")
    d.arrow(925, 398, 960, 398, "audits", DEEP, "arrDark")

    d.box(40, 520, 1160, 162, "Key Database Integrity & Safety Guarantees (Enforced at Engine Level)", [
        "1. Referential Integrity: PRAGMA foreign_keys = ON enforced on every connection.",
        "2. Concurrency Safety: Partial unique indexes prevent double active bed reservations (uq_bed_active_reservation),",
        "   double active referral holds, double follow-up bookings, and assigning one ambulance to two active trips.",
        "3. State Check Constraints: SQL CHECK clauses restrict bed statuses, referral states, emergency states, AI job modes, and doc types.",
        "4. Immutable Audit Trail: SQLite BEFORE UPDATE / BEFORE DELETE triggers reject mutations to audit_events.",
        "5. Schema Versioning: Controlled exclusively through Alembic migrations (alembic upgrade head); 53 total tables.",
    ], fill=GREEN_BG, stroke=GREEN, title_color=GREEN)
    d.save("Database", "15_database_er_diagram")
    return 15


if __name__ == "__main__":
    n = build_all()
    print(f"[OK] Generated {n} diagrams (SVG + 180-DPI PNG each) in {OUT_BASE}")
