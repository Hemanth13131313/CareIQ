"""CareIQ FastAPI application factory."""

from __future__ import annotations

import logging
import os
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect

from app import APP_VERSION
from app.api import admin, auth, health
from app.core.config import BACKEND_DIR, PROJECT_ROOT, get_settings
from app.core.database import Base, get_engine, get_session_factory, init_db_runtime, utc_iso
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, request_id_var
from app.core.schema_triggers import install_audit_triggers
from app.services.audit import acting_clinician_var, acting_hospital_var

logger = logging.getLogger("careiq")


def _recover_interrupted_ai_jobs() -> None:
    """Mark any AI jobs or Agent executions left RUNNING/QUEUED during a crash/restart as FAILED."""
    try:
        from app.models import AIJob, AgentExecution

        factory = get_session_factory()
        now = utc_iso()
        with factory() as db:
            dirty = False
            stuck = db.query(AIJob).filter(AIJob.status.in_(["QUEUED", "RUNNING"])).all()
            for job in stuck:
                job.status = "FAILED"
                job.error_code = "INTERRUPTED_ON_RESTART"
                job.error_message = "Server restarted before this AI job completed. Safe to retry."
                job.completed_at_utc = now
                dirty = True
            stuck_agents = db.query(AgentExecution).filter(AgentExecution.status.in_(["QUEUED", "RUNNING"])).all()
            for ex in stuck_agents:
                ex.status = "FAILED"
                ex.error_message = "INTERRUPTED_ON_RESTART"
                ex.decision_summary = "Server restarted before this agent execution completed. Safe to rerun idempotently."
                ex.completed_at_utc = now
                ex.updated_at_utc = now
                dirty = True
            if dirty:
                db.commit()
    except Exception:
        # Tables may not exist before migrations run
        pass


def _ensure_serverless_db_ready() -> None:
    """Idempotently initialize schema and demo data on Vercel / auto-init environments."""
    settings = get_settings()
    if not (os.getenv("VERCEL") == "1" or os.getenv("CAREIQ_AUTO_INIT_DB", "").lower() == "true"):
        return
    try:
        import app.models  # noqa: F401
        from app.models import User

        engine = get_engine()
        inspector = inspect(engine)
        if not inspector.has_table("users"):
            Base.metadata.create_all(bind=engine)
            with engine.begin() as conn:
                install_audit_triggers(conn)
            logger.info("Initialized CareIQ database schema automatically.")

        if settings.careiq_demo_mode:
            factory = get_session_factory()
            with factory() as db:
                if db.query(User).count() == 0:
                    if str(BACKEND_DIR) not in sys.path:
                        sys.path.insert(0, str(BACKEND_DIR))
                    from seed import seed_database

                    seed_database(db)
                    db.commit()
                    logger.info("Seeded CareIQ synthetic demo database automatically.")
    except Exception:
        logger.exception("Automatic serverless database initialization failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.careiq_log_level)
    settings.ensure_runtime_dirs()
    init_db_runtime(settings.database_url)
    _ = get_engine()
    _ensure_serverless_db_ready()
    _recover_interrupted_ai_jobs()
    logger.info(
        "CareIQ backend started (version=%s, demo_mode=%s, postgres=%s)",
        APP_VERSION,
        settings.careiq_demo_mode,
        settings.is_postgres,
    )
    yield
    logger.info("CareIQ backend shutting down")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="CareIQ API (Academic Synthetic Prototype)",
        version=APP_VERSION,
        description=(
            "Decision-support API across PS-001 Referrals, PS-002 Bed Intelligence, "
            "PS-003 Record Discrepancies, PS9 Discharge Readiness, and PS10 Infection Surveillance. "
            "Synthetic data only — not for clinical use."
        ),
        lifespan=lifespan,
    )

    register_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
            "Idempotency-Key",
            "X-Request-ID",
            "X-Acting-Clinician",
            "X-Acting-Hospital-Id",
        ],
    )

    @app.middleware("http")
    async def request_id_and_security_headers(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req-{uuid.uuid4().hex[:16]}"
        clin_hdr = (request.headers.get("X-Acting-Clinician") or "").strip()[:160] or None
        hosp_hdr = (request.headers.get("X-Acting-Hospital-Id") or "").strip()[:64] or None
        token = request_id_var.set(req_id)
        ctok = acting_clinician_var.set(clin_hdr)
        htok = acting_hospital_var.set(hosp_hdr)
        try:
            response: Response = await call_next(request)
        finally:
            acting_hospital_var.reset(htok)
            acting_clinician_var.reset(ctok)
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "frame-ancestors 'none';"
        )
        return response

    # Core routers
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(admin.router)

    # Register domain routers dynamically as modules are added (Phases 03–09)
    for mod_name in (
        "patients",
        "documents",
        "ai",
        "referrals",
        "beds",
        "discrepancies",
        "discharge",
        "infection",
        "dashboards",
        "public",
        "registrations",
        "ambulances",
        "emergency",
        "notifications",
        "agents",
        "intelligence",
    ):
        try:
            mod = __import__(f"app.api.{mod_name}", fromlist=["router"])
            app.include_router(mod.router)
        except ModuleNotFoundError as exc:
            if exc.name == f"app.api.{mod_name}":
                continue
            raise

    # Serve built React SPA from frontend/dist when present
    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path.startswith("api/") or full_path == "health":
                return Response(status_code=404)
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir.resolve()):
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
