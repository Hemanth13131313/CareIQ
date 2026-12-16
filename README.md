# CareIQ — A Supervised Agentic AI-Based Healthcare Intelligence and Patient Management System

*Right Patient. Right Hospital. Right Bed. Right Information. Right Time.*

> **ACADEMIC PROTOTYPE DISCLAIMER:** CareIQ is an academic final-year project prototype operating exclusively on **fictional/synthetic demonstration data** and one public historical tabular benchmark (`UCI Heart Disease id=45`, CC BY 4.0). It is **not** clinically validated, **not** connected to any real hospital, ambulance dispatch, or medical council registry, and **must not** be used for real patient care or emergency response. In a real emergency, call official services (`112` / `108` in India).

---

## 1. Platform Overview

### Public Unauthenticated Portal
- `/` — CareIQ public landing page (no confidential data or internal metrics exposed)
- `/register`, `/register/patient`, `/register/doctor`, `/registration-success` — Public registration workflows (**never create login accounts**; shared family mobile numbers allowed; private validated proof upload for doctor registrations)
- `/emergency` — Prominent non-monitoring emergency disclaimer, official reference numbers (`112`/`108`), authorized-only fictional demo ambulance contacts, and optional assistance request form
- `/contact` — Public fictional demo hospital directory
- `/status/:token` — Controlled minimal English / Telugu referral status link
- `/admin/login` — Protected administrator-only sign-in

### Protected Administrator ERP Console (`/admin/*` — Blue & White Design System)
All modules share one SQLite WAL database (`data/careiq.db`, 53 tables, Alembic head `ce4ba549c1fb`, 139 OpenAPI paths / 153 HTTP methods) and immutable append-only `audit_events` (`on_behalf_of_clinician` tracked separately from the authenticated administrator):
- **Client Updates (`CR-01`–`CR-10`):** Patient Registrations (approve & convert to linked active `Patient`), Doctor Registrations & Directory (admin academic review), Hospital Network Management, Ambulance Driver Directory (non-dialable fictional phones, privacy flag, atomic double-booking protection `uq_ambulance_active_assignment`), Dedicated Emergency Cases (red siren identity, 14-state controlled workflow), Notifications Center, Audit Logs, Unified Patient Timeline.
- **Core Five CareIQ Modules (Preserved):** PS-001 Smart Referral & Transfer, PS-002 Bed Allocation Intelligence & Forecasting, PS-003 Report Discrepancy Detector (*Before You Act*), PS9 Discharge Readiness (hard-gated finalization + PDF), PS10 Infection Control Surveillance (Ward G-2 cluster detector).
- **Supervised Agentic AI Engine:** 12-component orchestrator (`backend/app/agents/`) with 6 logical capabilities, 13 Pydantic-validated tools, persistent memory, per-capability allowlists, SHA-256 parameter-bound approvals, live DB revalidation, and Scenarios A/B/C.
- **Professor-Friendly Intelligence Centers:** AI Intelligence Lab (live inference on trained models), Agent Activity Center, Dataset Registry, Model Registry, Model Evaluation Center (real JSON metrics & ROC/forecast charts), Demo Center, and System Health Center.

---

## 2. Quick Start (Windows)

### Prerequisites
- Python **3.12+** (tested on Python 3.12.10)
- Node.js **20+** & npm (tested on Node v24.14.0 / npm 11.9.0)
- Optional: Tesseract OCR on `PATH` for scanned image-only PDFs (not installed on current host; digital PDFs extract via PyMuPDF).

### Install & Launch
```bat
INSTALL_CAREIQ.bat
START_CAREIQ.bat
```
Open **http://127.0.0.1:8000** (loopback only). Stop cleanly with `STOP_CAREIQ.bat`.

### Administrator-Only Demo Account (`CR-03`)
*(Seeded ONLY when `CAREIQ_DEMO_MODE=true`. Legacy non-admin accounts `dr.sender`, `dr.receiver`, `dr.hospa`, `mgr.beds`, `ic.reviewer` are disabled `is_active=false` and rejected with `403 ADMIN_ONLY_ACCESS`.)*

| Username | Email | Role | Password (Local Demo Only) |
|---|---|---|---|
| `admin.careiq` | `admin@demo.careiq.local` | `admin` (all 4 demo hospitals) | `CareIQ@Demo2026!` |

---

## 3. Standalone ML Training & Enabling Live Gemini GenAI

- **Train local models independently (never runs at server startup):**
  ```bat
  backend\.venv\Scripts\python.exe training\train_bed_forecast.py
  backend\.venv\Scripts\python.exe training\train_heart_disease.py
  ```
- **Enable Live Gemini (`A04`):** Copy `.env.example` to `.env`, add your `GEMINI_API_KEY=...` (never commit `.env`), optionally set `GEMINI_MODEL=gemini-2.5-flash`, and restart. Without a key, CareIQ honestly labels outputs `MANUAL / TEMPLATE (Not AI)` and `DETERMINISTIC_SUPERVISED`.

---

## 4. Windows Scripts & Verification
- `INSTALL_CAREIQ.bat` (alias to `INSTALL.bat`) • `START_CAREIQ.bat` • `STOP_CAREIQ.bat`
- `CHECK_SYSTEM.bat` • `BACKUP_DATA.bat` (alias to `BACKUP_CAREIQ.bat`) • `RESTORE_CAREIQ.bat` • `RESET_DEMO.bat`
- `RUN_TESTS.bat` — runs `backend\.venv\Scripts\python.exe -m pytest tests\ -v` (58 tests incl. adversarial regression suite `ADV-01..21`) and `npm --prefix frontend run build`
- `backend\.venv\Scripts\python.exe evaluation\eval_all.py` — regenerates `evaluation/results.json`
- [`audit/00_EXECUTIVE_AUDIT_SUMMARY.md`](audit/00_EXECUTIVE_AUDIT_SUMMARY.md) … [`audit/22_FINAL_ACCEPTANCE_REPORT.md`](audit/22_FINAL_ACCEPTANCE_REPORT.md) — independent adversarial audit, remediation changelog, and before/after evidence package

## 5. Documentation Index
- [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md) • [`docs/REQUIREMENT_TRACEABILITY.md`](docs/REQUIREMENT_TRACEABILITY.md) • [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md)
- [`docs/ARCHITECTURE_DECISIONS.md`](docs/ARCHITECTURE_DECISIONS.md) • [`docs/AGENTIC_REQUIREMENTS_TRACEABILITY.md`](docs/AGENTIC_REQUIREMENTS_TRACEABILITY.md) • [`docs/CHANGE_REQUEST_REPORT.md`](docs/CHANGE_REQUEST_REPORT.md)
- [`docs/DATASET_REGISTRY.md`](docs/DATASET_REGISTRY.md) • [`docs/MODEL_REGISTRY.md`](docs/MODEL_REGISTRY.md) • [`docs/DEFECT_REGISTER.md`](docs/DEFECT_REGISTER.md)
- [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md) • [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md) • [`docs/HANDOVER_CHECKLIST.md`](docs/HANDOVER_CHECKLIST.md)
- [`docs/DEMO_AND_VIVA_GUIDE.md`](docs/DEMO_AND_VIVA_GUIDE.md) (62 Q&As + demo scripts)
