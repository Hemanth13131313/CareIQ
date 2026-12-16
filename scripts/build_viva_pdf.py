"""Generates 05_VIVA_PREPARATION/CAREIQ_VIVA_QUESTIONS_AND_ANSWERS.pdf
with 105 genuine, technically accurate, beginner-friendly Q&As across all 10 categories.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "CAREIQ_RELEASE_STAGE" / "CAREIQ" / "05_VIVA_PREPARATION" / "CAREIQ_VIVA_QUESTIONS_AND_ANSWERS.pdf"

C_DEEP = colors.HexColor("#123B75")
C_PRIM = colors.HexColor("#1463DF")
C_TEXT = colors.HexColor("#14243A")
C_MUTED = colors.HexColor("#64748B")
C_BORDER = colors.HexColor("#CBD5E1")

QA_SECTIONS: list[tuple[str, list[tuple[str, str]]]] = [
    ("1. Basic Project Questions (1–10)", [
        ("What is CareIQ?", "CareIQ is an Agentic AI-Based Healthcare Intelligence and Patient Management System built as an academic decision-support prototype combining five hospital workflow modules with ML, optional Gemini GenAI, and supervised Agentic AI."),
        ("Why is this project required?", "Disconnected hospital portals cause blind referrals to full ICUs, double-booked beds, undetected allergy conflicts, incomplete discharges, and missed ward infection clusters."),
        ("What exact problems does it solve?", "It unifies intake, emergency triage, eligibility-first referrals, atomic bed reservation, non-destructive discrepancy detection, hard discharge gating, and ward syndrome surveillance on one database."),
        ("Who are the intended users?", "Public visitors/patients (registration & guidance), applying doctors (credential submission), and authorized hospital/system administrators (all operational workflows)."),
        ("What are the major modules?", "Public Portal, Emergency & Ambulance Directory, PS-001 Smart Referral, PS-002 Bed Allocation, PS-003 Discrepancy Detector, PS9 Discharge Readiness, PS10 Infection Surveillance, AI Lab, Agent Activity Center, and System Health."),
        ("Is CareIQ a clinically validated medical device?", "No. It is an academic prototype using synthetic sample data and historical UCI Heart Disease data (id=45). It must not be used for real patient care or emergency dispatch."),
        ("What is the project tagline?", "Right Patient. Right Hospital. Right Bed. Right Information. Right Time."),
        ("Why use a modular monolith instead of microservices?", "A modular monolith keeps strict ACID transaction boundaries inside one SQLite WAL database (critical for bed and ambulance locks) while keeping code cleanly separated by service."),
        ("Can the application run without an internet connection?", "Yes for all core workflows, local ML models, deterministic templates, and offline draft queuing. Internet is only needed once for pip install and for live Google Gemini API calls."),
        ("Where do sample patient records come from?", "All operational patient, bed, referral, and medical record data are 100% synthetic/fictional, clearly watermarked as sample records."),
    ]),
    ("2. Frontend Questions (11–20)", [
        ("Why was React selected?", "React 19 provides component reuse, declarative UI state, fast Vite bundling, and a mature ecosystem for data tables, forms, and Recharts visualizations."),
        ("What is TypeScript and why use it?", "TypeScript adds static type checking on top of JavaScript, catching API contract mismatches and null-access bugs during compilation (`tsc`) before the app runs."),
        ("How does the frontend communicate with the backend?", "Through typed HTTP REST calls (`fetch`) to `/api/v1/*`, automatically carrying HttpOnly session cookies and double-submit CSRF tokens."),
        ("How are forms validated?", "Client-side validation gives instant UX feedback, while Pydantic v2 on the FastAPI backend re-validates every field authoritatively so browser checks can never be bypassed."),
        ("How are protected routes handled?", "Admin routes (`/admin/*`) wrap a session guard checking `/api/v1/auth/me` and redirect unauthenticated users to `/admin/login`. Real security is enforced server-side on every API endpoint."),
        ("Why is Node.js optional during installation?", "The release archive ships a prebuilt `frontend/dist` bundle served directly by FastAPI, so end users only need Node.js/npm if editing or rebuilding UI source code."),
        ("How does offline draft persistence work?", "In-progress referral drafts are cached locally inside browser IndexedDB so brief disconnects do not discard typed work."),
        ("How is accessibility supported in the color system?", "Status indicators pair colors with explicit text labels and icons (never color alone), and emergency red (`#DC2626`) is reserved for urgent alerts and destructive actions."),
        ("How is responsiveness verified?", "Layouts adapt cleanly from mobile (`390×844`) to desktop (`1440×900`) with zero horizontal overflow verified via headless Chrome."),
        ("What charting and icon libraries are used?", "Recharts renders database-driven occupancy and forecast charts; Lucide React supplies consistent healthcare ERP icons."),
    ]),
    ("3. Backend Questions (21–30)", [
        ("Why was FastAPI selected?", "FastAPI delivers high-performance Python APIs with native Pydantic v2 validation, automatic OpenAPI docs, clean dependency injection, and seamless integration with Scikit-learn and PyMuPDF."),
        ("What is a REST API?", "A stateless HTTP interface mapping resources (`/referrals`, `/beds`, `/patients`) to standard methods (`GET`, `POST`, `PATCH`, `DELETE`) and status codes (`200`, `201`, `401`, `403`, `409`, `422`, `503`)."),
        ("How is request input validated?", "Every endpoint accepts typed Pydantic models rejecting invalid types (e.g., booleans for integer years), missing fields, out-of-range numbers, and oversized payloads."),
        ("How are database transactions managed?", "Critical updates (bed reserve, ambulance assign, patient conversion, agent approval) use explicit SQLite `BEGIN IMMEDIATE` transactions with optimistic version checks."),
        ("How are errors handled consistently?", "Application code raises `CareIQError(code, message, status_code)` returning structured JSON errors instead of raw stack traces."),
        ("How does FastAPI serve the frontend?", "It mounts the compiled `frontend/dist` static directory and serves `index.html` for SPA routes while reserving `/api/v1/*` and `/health` for backend JSON."),
        ("What does the `/health` endpoint check?", "It returns service status and readiness so `START_CAREIQ.bat` knows when to open the browser."),
        ("How are PDF reports generated on the backend?", "ReportLab builds referral packets, discharge summaries, and academic documentation directly in Python."),
        ("How does CORS protection work?", "Only configured local origins are allowed; hostile cross-origin requests are rejected (HTTP 400)."),
        ("Why does CareIQ avoid retraining ML models on startup?", "Startup loads compact pre-trained `.joblib` artifacts quickly and deterministically, keeping boot fast and predictions reproducible."),
    ]),
    ("4. Database Questions (31–40)", [
        ("Why is SQLite used?", "SQLite requires zero external server setup, stores the entire 53-table relational schema in one portable file, supports WAL concurrency, foreign keys, CHECK constraints, and triggers — ideal for a single-node academic prototype."),
        ("What is SQLAlchemy?", "SQLAlchemy is a Python ORM mapping classes (`Patient`, `Hospital`, `Bed`, `Referral`, etc.) cleanly to SQLite tables while allowing parameterized SQL and explicit transactions."),
        ("What is WAL mode?", "Write-Ahead Logging allows concurrent readers alongside a writer and improves crash durability compared to rollback journals."),
        ("What are primary and foreign keys?", "Primary keys uniquely identify each row; foreign keys enforce relational links (e.g., `beds.hospital_id → hospitals.id`) with `PRAGMA foreign_keys = ON`."),
        ("How are duplicate bed reservations prevented?", "A partial unique index (`uq_bed_active_reservation` where `status='ACTIVE'`) plus conditional `UPDATE ... WHERE status='AVAILABLE' AND version=?` guarantees only one concurrent request wins (`[201, 409]`)."),
        ("How are duplicate ambulance assignments prevented?", "A partial unique index on active `ambulance_assignments` guarantees one vehicle cannot be assigned to two active emergency trips simultaneously."),
        ("How does Alembic help?", "Alembic tracks versioned database migrations so schemas evolve reproducibly (`alembic upgrade head`) without wiping existing records."),
        ("What are append-only audit triggers?", "SQLite `BEFORE UPDATE` and `BEFORE DELETE` triggers block modifications to `audit_events`, preserving tamper-evident logs."),
        ("How are CHECK constraints used?", "They restrict allowed values directly at the database engine level (e.g., bed statuses, referral states, AI modes, document types)."),
        ("How are backups kept consistent?", "`scripts/backup_restore.py` uses SQLite's online backup API and bundles DB + uploads + models + `.env.example` (NO `.env` secrets) with SHA-256 verification."),
    ]),
    ("5. Generative AI Questions (41–51)", [
        ("What is Generative AI?", "Models trained on vast corpora that generate structured summaries, extractions, or drafts from input text — distinct from classical tabular classifiers."),
        ("Why does CareIQ use Google Gemini?", "Google Gemini (`google-genai` v3.9.0, default `gemini-3.5-flash-lite`) supports strict JSON schema output, fast latency, and a free-tier API key students can configure locally."),
        ("Why was `gemini-2.5-flash` replaced?", "Google deprecated `gemini-2.5-flash` on December 1, 2026, so CareIQ updated its default configurable model to `gemini-3.5-flash-lite`."),
        ("What is an API key?", "A private credential authenticating requests to Google's API server. Users create their own free key at Google AI Studio and store it locally in `.env` via `CONFIGURE_AI.bat`."),
        ("Was Gemini trained locally?", "No. Gemini is an external pretrained cloud model called over HTTPS. CareIQ locally trains only classical Scikit-learn models (Heart v2 & Bed v2)."),
        ("What happens when `GEMINI_API_KEY` is missing?", "The app runs normally without crashing and honestly labels outputs `MANUAL / TEMPLATE (Not AI)` and agent runs `DETERMINISTIC_SUPERVISED`."),
        ("How are prompt-injection attacks defended against?", "All untrusted uploaded document text is XML-escaped and wrapped inside randomly generated nonce tags (`<UNTRUSTED_SOURCE_*>`), preventing text from masquerading as system instructions."),
        ("How are AI outputs validated?", "Responses must parse against strict Pydantic schemas (`StructuredAIOutput`) and pass `verifier.py` checks."),
        ("What prevents hallucinated facts from entering approved records?", "The verbatim quote verifier matches each extracted quote back to exact `source_id` and page text, rejecting unsupported facts — and all AI outputs start as `DRAFT` requiring human review."),
        ("Why are zero API keys bundled in the ZIP?", "Bundling credentials leaks secrets and violates provider terms. Keeping `.env` excluded lets each student configure their own key securely."),
        ("How do you verify live Gemini connectivity once a key is added?", "Run `backend\\.venv\\Scripts\\python.exe scripts\\verify_live_genai.py`, which tests 7 real unseen synthetic tasks and prints pass/fail without leaking the key."),
    ]),
    ("6. Agentic AI Questions (52–63)", [
        ("What is Agentic AI?", "A goal-driven system that perceives live environment state, plans steps, invokes validated tools, observes results, adapts/replans when reality changes, and stops safely."),
        ("How is Agentic AI different from Generative AI?", "GenAI produces text/JSON from a prompt; Agentic AI executes multi-step, state-aware workflows using tools, live observations, feedback loops, and action gates."),
        ("Why is CareIQ genuinely agentic?", "CareIQ implements all 12 core components in `orchestrator.py`: Goal, Perception, Reasoning, Planning, Memory, Knowledge, 13 Tools, Action, Reflection, Autonomy, Orchestration, and Guardrails."),
        ("What is tool calling?", "Invoking explicitly registered, Pydantic-validated Python functions (`tools.py`) rather than letting an LLM run arbitrary code or raw SQL."),
        ("What are capability allowlists?", "Strict mappings restricting which tools each agent type can invoke (`CAPABILITY_ALLOWLISTS`), enforcing least privilege."),
        ("What is agent memory?", "Persistent relational state stored in `agent_executions`, `agent_steps`, and `agent_approvals` tables — surviving server restarts."),
        ("What is planning in CareIQ?", "Choosing an ordered sequence of read, draft, and approval-gated tool calls to satisfy a hospital goal within bounded step/tool limits."),
        ("What is replanning?", "When Hospital A runs out of AVAILABLE ICU beds mid-execution, the agent observes zero availability, increments `replan_count`, and selects the next eligible facility (Hospital B)."),
        ("How do you prove replanning is dynamic and not hardcoded?", "Toggling 1 ICU bed free in Hospital A flips the execution trace from `replan_count=1` (Hospital B) to `replan_count=0` (Hospital A) automatically."),
        ("What are stopping conditions?", "Goal satisfied, pending human approval pause, no suitable hospital remaining (`TERMINATED_SAFE`), max step/tool cap reached, or explicit cancellation."),
        ("Why is human approval critical?", "In healthcare, state-changing actions (holding a bed, sending a referral) must never execute silently. CareIQ binds approvals with a SHA-256 hash over exact parameters (`409` on tamper)."),
        ("What are autonomy levels L2 and L3?", "Read-only checks and draft preparation run at L3 (automatic); database state mutations run at L2 (paused pending administrator approval)."),
    ]),
    ("7. Machine Learning Questions (64–75)", [
        ("Which models have actually been trained locally?", "Five Scikit-learn artifacts: Active Heart v2 (`LogReg+MissingIndicator`), Rollback Heart v1 (`RF`), Staged Heart v3 (`Calibrated LogReg`), Active Bed v2 (`Ridge(alpha=1.0)`), and Rollback Bed v1 (`Ridge`)."),
        ("Which models are currently integrated at runtime?", "Heart Disease **v2** (`3,093 B`) and Bed Demand **v2** (`663 B`), wired via single-source-of-truth `backend/app/services/ml_registry.py`."),
        ("What is Logistic Regression?", "A linear classifier modeling log-odds of a binary outcome (`heart disease present/absent`) via a sigmoid function, offering interpretability and resistance to overfitting on small cohorts."),
        ("What is a MissingIndicator pipeline?", "It records binary flags noting which lab values were originally missing before imputing them, allowing the model to handle incomplete clinical data honestly."),
        ("What is Ridge Regression?", "Linear regression with L2 regularization (`alpha=1.0`) penalizing large weights, preventing overfitting while extrapolating emergency surges better than tree models."),
        ("What is cross-validation?", "Splitting training data into multiple folds so every record is evaluated out-of-sample. CareIQ uses Leave-One-Hospital-Out (LOHO) for Heart and 5-fold `TimeSeriesSplit` for Bed demand."),
        ("What is ROC-AUC?", "Area under the Receiver Operating Characteristic curve (0.5 = random, 1.0 = perfect ranking across thresholds). Heart v2 achieves mean LOHO AUC `0.7934` and pooled `0.8709`."),
        ("What are sensitivity and specificity?", "Sensitivity is true positive rate (catching actual disease); specificity is true negative rate (avoiding false alarms). v1's external sensitivity dropped from `0.8857` to `0.4892`!"),
        ("What is data leakage?", "Information from test/future records leaking into training/imputation/scaling, artificially inflating scores. CareIQ splits BEFORE fitting imputers/scalers and uses chronological `TimeSeriesSplit`."),
        ("Why did Heart v1 performance drop externally?", "v1 was trained only on Cleveland (n=303). Unseen hospitals had different missingness, prevalence (36%–94%), and impossible `chol=0` entries, exposing single-site overfitting."),
        ("Why was Heart v3 Platt calibration NOT promoted?", "Negative finding: fitting sigmoid calibration hurt unseen-site Brier (`0.1579 → 0.1866`) and ECE (`0.1390 → 0.1884`) under hospital prevalence shift."),
        ("Why is Bed Forecasting trained on synthetic data?", "No real hospital ICU time-series dataset was authorized/available locally; synthetic 365-day data lets us validate temporal splits and 9 surge stress scenarios transparently."),
    ]),
    ("8. Dataset Questions (76–85)", [
        ("What real public dataset is used?", "UCI Machine Learning Repository Heart Disease (`id=45`, `CC BY 4.0`) — 4 real hospital cohorts totaling 920 raw rows (918 unique after removing 2 duplicates)."),
        ("What data defect was found in UCI id=45?", "Switzerland had 123/123 `chol==0` (impossible!) and VA Long Beach had 49 `chol==0` plus 1 `trestbps==0`. Active v2 converts impossible zeros to `NaN`."),
        ("How was the Heart dataset split?", "By hospital cohort (Leave-One-Hospital-Out) for external generalization testing rather than only random row splits."),
        ("What is synthetic data?", "Fictional computer-generated records created to mirror realistic schemas without exposing real patient privacy."),
        ("Where are dataset licenses documented?", "Inside `08_DATASETS_AND_MODEL_RESEARCH/Dataset_Sources_and_Licenses/`."),
        ("What is the CTGAN notebook?", "An **unexecuted** Colab template testing synthetic augmentation inside training folds only; skipped locally because `torch`/`sdv` exceed `2.08 GiB` free RAM."),
        ("Why is Track A DNA not claimed as mutation diagnosis?", "The public `human_nontata_promoters` dataset classifies regulatory promoter sequences — NOT clinical pathogenic mutations. Its Colab notebook remains **unexecuted**."),
        ("Why is Track C Breast Imaging unexecuted?", "CBIS-DDSM requires `163.6 GB` (exceeding free disk), and BreaKHis histopathology requires GPU PyTorch training. CareIQ refused to substitute an incompatible tabular dataset."),
        ("Why is Track D Alzheimer's OASIS-2 unexecuted?", "OASIS-2 longitudinal MRI data requires an individual signed Data Use Agreement (DUA) that cannot be redistributed or bypassed."),
        ("Is 81.3% shown in AI Lab the model's accuracy?", "No! It is the **individual predicted probability** for one specific patient input vector. Overall evaluation uses LOHO AUC, F1, PR-AUC, Brier, and ECE."),
    ]),
    ("9. Security and Testing Questions (86–95)", [
        ("How are administrator passwords protected?", "Hashed with `scrypt` (memory-hard KDF), never stored in plaintext, entered privately via `scripts/setup_admin.py`, and guarded by persistent DB lockout."),
        ("Can patients or doctors log into `/admin`?", "No. Public registrations create zero credentials, and legacy non-admin seed accounts are strictly rejected with HTTP 403 `ADMIN_ONLY_ACCESS`."),
        ("How are CSRF attacks blocked?", "HttpOnly session cookies are paired with double-submit CSRF tokens required on state-changing requests."),
        ("How are uploaded documents secured?", "Checked by actual magic bytes (not just filename extension), size-capped, stored under random UUID keys outside static web roots, and blocked against path traversal."),
        ("How are concurrent operations tested?", "`tests/` spawns real `ThreadPoolExecutor` threads colliding on the last ICU bed, single ambulance, patient conversion, public reg replay, and agent approval."),
        ("What automated tests were executed?", "63 pytest checks (all passing in 147.09s), 144/144 unauthenticated route sweep (0 leaks), `tsc && vite build`, and headless Chrome CDP checks across 27 routes."),
        ("What happens if a `.joblib` model file is corrupt or wrong sklearn version?", "`ml_registry.py` catches `InconsistentVersionWarning` and load errors, returning controlled HTTP 503 `MODEL_INCOMPATIBLE_VERSION` instead of crashing FastAPI."),
        ("What happens if someone tampers with a backup ZIP?", "`restore_bundle()` validates SHA-256 checksums of every member in the manifest before extracting and aborts on any mismatch."),
        ("Are `.env` secrets included in backups or the delivery archive?", "No. Both `BACKUP_CAREIQ.bat` and release packaging explicitly exclude `.env` files while keeping `.env.example`."),
        ("How is the private ambulance driver contact protected?", "Public `/emergency` queries filter `is_public=True`, concealing private records like `AMB-DRV-103` while exposing them to authenticated admins."),
    ]),
    ("10. Difficult Evaluator Questions (96–105)", [
        ("Is CareIQ just a thin wrapper around Google Gemini?", "No. Every core workflow — referrals, atomic bed locks, discrepancies, discharge gates, infection clustering, Heart v2/Bed v2 ML, and deterministic 12-component Agentic AI — operates with zero Gemini API key."),
        ("Why is an agent needed instead of ordinary if-else automation?", "An agent combines live DB perception, allowlisted multi-tool orchestration, dynamic replanning when bed counts shift mid-run, persistent execution memory, and SHA-256 parameter-bound human approvals inside one inspectable trace."),
        ("Can CareIQ diagnose patients?", "No. It surfaces decision-support flags, extracted citations, and experimental ML probabilities strictly for human review."),
        ("Can CareIQ authorize medical transfers or discharges on its own?", "No. L2 state mutations require explicit administrator approval, and PS9 enforces hard server gates before discharge."),
        ("How do you prove model training genuinely occurred?", "Reproducible scripts in `01_APPLICATION/training/`, exact SHA-256 artifact hashes displayed live in AI Lab, measured JSON logs in `Evaluation_Results/`, and instant v1/v2/v3 switching."),
        ("Why are four research tracks left incomplete?", "Respecting hardware (RAM/disk/GPU), DUA legal agreements, and scientific validity is better than fabricating metrics or substituting incompatible datasets. All four reproducible Colab templates are included."),
        ("Can CareIQ be deployed in a real hospital tomorrow?", "No. Real deployment requires per-clinician OIDC/MFA RBAC, PostgreSQL + Redis, HTTPS/KMS off-host backups, FHIR/HL7, IRB-approved prospective clinical validation, and regulatory certification."),
        ("What are the top three limitations?", "(1) Synthetic operational data & historical 1988 UCI records; (2) single admin role with recorded clinician attribution (not multi-actor cryptographic signatures); (3) external dependencies (user Gemini key, optional Tesseract, GPU/DUA notebooks)."),
        ("What work came from external libraries vs CareIQ code?", "React, FastAPI, SQLAlchemy, Scikit-learn, PyMuPDF, ReportLab, and Gemini SDK are external frameworks/pretrained models. CareIQ implements the 53-table schema, all 5 operational workflows, atomic locks, security controls, 12-component orchestrator, verifier, ML registry, and training/evaluation scripts."),
        ("What parts can an evaluator independently reproduce?", "Run `INSTALL_CAREIQ.bat`, `RUN_TESTS.bat` (63/63), toggle Hospital A ICU beds to verify dynamic replanning, inspect v1 vs v2 metrics in `Evaluation_Results/`, and test tampered ZIP refusal."),
    ]),
]


def _footer(canvas, doc) -> None:
    canvas.saveState()
    if doc.page > 1:
        canvas.setStrokeColor(C_BORDER)
        canvas.line(1.8 * cm, A4[1] - 1.3 * cm, A4[0] - 1.8 * cm, A4[1] - 1.3 * cm)
        canvas.setFont("Helvetica-Bold", 7.5); canvas.setFillColor(C_DEEP)
        canvas.drawString(1.8 * cm, A4[1] - 1.1 * cm, "CareIQ — Viva Questions & Answers (105 Questions)")
    canvas.setStrokeColor(C_BORDER)
    canvas.line(1.8 * cm, 1.4 * cm, A4[0] - 1.8 * cm, 1.4 * cm)
    canvas.setFont("Helvetica", 7.5); canvas.setFillColor(C_MUTED)
    canvas.drawString(1.8 * cm, 0.95 * cm, "CareIQ Academic Prototype — Honest, Code-Grounded Viva Preparation")
    canvas.drawRightString(A4[0] - 1.8 * cm, 0.95 * cm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm, title="CareIQ Viva Questions & Answers")
    ss = getSampleStyleSheet()
    st_tag = ParagraphStyle("vt", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=10, textColor=C_PRIM, alignment=1, spaceAfter=12)
    st_cv = ParagraphStyle("vc", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=29, textColor=C_DEEP, alignment=1, spaceAfter=10)
    st_sub = ParagraphStyle("vs", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=13, textColor=C_TEXT, alignment=1, spaceAfter=10)
    st_meta = ParagraphStyle("vm", parent=ss["Normal"], fontSize=9.2, textColor=C_MUTED, alignment=1, leading=14)
    st_h1 = ParagraphStyle("vh", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=12.5, textColor=C_DEEP, spaceBefore=10, spaceAfter=5, keepWithNext=True)
    st_q = ParagraphStyle("vq", parent=ss["Normal"], fontName="Helvetica-Bold", fontSize=8.8, textColor=C_DEEP, spaceBefore=4, spaceAfter=1, leading=11.8)
    st_a = ParagraphStyle("va", parent=ss["Normal"], fontSize=8.5, textColor=C_TEXT, leftIndent=10, spaceAfter=3.5, leading=11.6)

    story = [
        Spacer(1, 5 * cm),
        Paragraph("VIVA VOCE PREPARATION BANK", st_tag),
        Paragraph("105 Questions &amp; Answers", st_cv),
        Paragraph("CareIQ — An Agentic AI-Based Healthcare Intelligence<br/>and Patient Management System", st_sub),
        Spacer(1, 4.5 * cm),
        Paragraph("10 Organized Categories • Straightforward, Technically Accurate Answers<br/>Zero misleading claims — grounded in the actual delivered codebase.", st_meta),
        PageBreak(),
    ]
    n = 0
    for sec_title, items in QA_SECTIONS:
        story.append(Paragraph(sec_title, st_h1))
        for q, a in items:
            n += 1
            story.append(Paragraph(f"Q{n}. {q}", st_q))
            story.append(Paragraph(f"<b>A:</b> {a}", st_a))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    print(f"[OK] {OUT} ({OUT.stat().st_size:,} bytes, {n} Q&As)")


if __name__ == "__main__":
    main()
