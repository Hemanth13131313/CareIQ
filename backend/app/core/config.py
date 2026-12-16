"""Application configuration loaded from environment / .env file."""

from __future__ import annotations

import os
import secrets
import shutil
import tempfile
from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _is_vercel_deployed() -> bool:
    return os.getenv("VERCEL") == "1" and os.getenv("VERCEL_ENV") in {"production", "preview"}


def _default_runtime_path(rel: str) -> str:
    if _is_vercel_deployed():
        return str(Path(tempfile.gettempdir()) / "careiq" / rel)
    return rel


def _normalize_postgres_url(raw_url: str) -> str:
    if raw_url.startswith("postgres://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgres://")
    if raw_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw_url.removeprefix("postgresql://")
    return raw_url


class Settings(BaseSettings):
    """Strongly typed runtime settings for CareIQ (academic synthetic prototype)."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    careiq_host: str = "127.0.0.1"
    careiq_port: int = 8000
    careiq_db_path: str = Field(default_factory=lambda: _default_runtime_path("data/careiq.db"))
    careiq_upload_dir: str = Field(default_factory=lambda: _default_runtime_path("data/uploads"))
    careiq_backup_dir: str = Field(default_factory=lambda: _default_runtime_path("data/backups"))
    careiq_log_level: str = "INFO"

    # Security
    careiq_session_secret: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    careiq_session_ttl_hours: int = 8
    careiq_cookie_secure: bool = Field(default_factory=_is_vercel_deployed)
    careiq_cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    careiq_login_rate_limit_attempts: int = 5
    careiq_login_rate_limit_window_seconds: int = 900

    # Demo controls
    careiq_demo_mode: bool = True
    demo_reference_date: str = "2026-12-15"

    # Uploads
    careiq_max_upload_mb: int = 10

    # GenAI (BACKEND ONLY — never exposed to browser)
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    # gemini-2.5-flash was deprecated Dec 1, 2026 and auto-routes to gemini-3.5-flash-lite
    gemini_model: str = "gemini-3.5-flash-lite"
    ai_timeout_seconds: int = 30
    ai_max_retries: int = 2
    ai_max_output_tokens: int = 4096
    ai_rate_limit_per_minute: int = 15

    # Optional OCR
    tesseract_cmd: str = ""

    # Configurable active ML model versions (supports rollback without replacing artifacts)
    # Promoted to v2 after rigorous LOHO CV & 9-scenario bed stress testing; v1 & v3 remain staged for rollback.
    careiq_heart_model_version: str = "v2"
    careiq_bed_model_version: str = "v2"
    careiq_strict_model_compat: bool = False

    @property
    def db_path(self) -> Path:
        p = Path(self.careiq_db_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def upload_dir(self) -> Path:
        p = Path(self.careiq_upload_dir)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def backup_dir(self) -> Path:
        p = Path(self.careiq_backup_dir)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def database_url(self) -> str:
        for env_key in ("DATABASE_URL_POOLED", "DATABASE_URL", "POSTGRES_URL"):
            raw = (os.getenv(env_key) or "").strip()
            if raw:
                return _normalize_postgres_url(raw)
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def models_dir(self) -> Path:
        bundled = BACKEND_DIR / "models"
        return bundled if bundled.is_dir() else PROJECT_ROOT / "models"

    @property
    def datasets_dir(self) -> Path:
        bundled = BACKEND_DIR / "datasets"
        return bundled if bundled.is_dir() else PROJECT_ROOT / "datasets"

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.careiq_max_upload_mb) * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.careiq_cors_origins.split(",") if o.strip()]

    @property
    def reference_date(self) -> date:
        try:
            return date.fromisoformat(self.demo_reference_date)
        except ValueError:
            return date(2026, 12, 15)

    @property
    def resolved_tesseract_cmd(self) -> str | None:
        if self.tesseract_cmd and Path(self.tesseract_cmd).is_file():
            return self.tesseract_cmd
        found = shutil.which("tesseract")
        if found:
            return found
        # Check standard Windows installation directories
        candidates = [
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ]
        for cand in candidates:
            if cand.is_file():
                return str(cand)
        return None

    def ensure_runtime_dirs(self) -> None:
        try:
            if not self.is_postgres:
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self.upload_dir.mkdir(parents=True, exist_ok=True)
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            os.makedirs(self.upload_dir, exist_ok=True)
        except OSError:
            # Serverless runtimes with read-only bundles fall back to Blob / external DB
            if not _is_vercel_deployed():
                raise


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_runtime_dirs()
    return settings
