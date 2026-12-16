"""CareIQ SQLAlchemy ORM models — full relational core matching docs/ERD.md."""

from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, utc_iso


def new_id(prefix: str = "") -> str:
    uid = str(uuid.uuid4())
    return f"{prefix}-{uid}" if prefix else uid


# ---------------------------------------------------------------------------
# 1. Organization & Identity
# ---------------------------------------------------------------------------


class Hospital(Base):
    __tablename__ = "hospitals"
    __table_args__ = (
        CheckConstraint("level IN ('LOCAL','DISTRICT','SPECIALIST')", name="ck_hospital_level"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    latitude: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    distance_km_from_rural: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    has_emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_icu: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_isolation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_updated_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)

    departments: Mapped[list["Department"]] = relationship(back_populates="hospital")
    wards: Mapped[list["Ward"]] = relationship(back_populates="hospital")


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("hospital_id", "code", name="uq_dept_hospital_code"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    hospital: Mapped[Hospital] = relationship(back_populates="departments")


class Ward(Base):
    __tablename__ = "wards"
    __table_args__ = (
        UniqueConstraint("hospital_id", "code", name="uq_ward_hospital_code"),
        CheckConstraint(
            "bed_type IN ('GENERAL','ICU','PEDIATRIC','MATERNITY','ISOLATION','EMERGENCY')",
            name="ck_ward_bed_type",
        ),
        CheckConstraint("protected_emergency_count >= 0", name="ck_ward_prot_emg"),
        CheckConstraint("protected_isolation_count >= 0", name="ck_ward_prot_iso"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    bed_type: Mapped[str] = mapped_column(String(20), nullable=False)
    floor: Mapped[str] = mapped_column(String(32), default="1", nullable=False)
    protected_emergency_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    protected_isolation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    hospital: Mapped[Hospital] = relationship(back_populates="wards")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("failed_login_count >= 0", name="ck_user_failed_count"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("usr"))
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    department_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_demo_account: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)

    roles: Mapped[list["UserRole"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role", "hospital_id", name="uq_user_role_hosp"),
        CheckConstraint(
            "role IN ('sending_clinician','receiving_clinician','bed_manager',"
            "'discharge_clinician','infection_reviewer','admin')",
            name="ck_user_role_enum",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("role"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)

    user: Mapped[User] = relationship(back_populates="roles")


class UserSession(Base):
    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("sess"))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    csrf_token: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at_utc: Mapped[str] = mapped_column(String(40), nullable=False)
    revoked_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    last_seen_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 2. Patients, Encounters, Observations, Notes, Documents, Extracted Facts
# ---------------------------------------------------------------------------


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (
        CheckConstraint("age >= 0 AND age <= 130", name="ck_patient_age"),
        CheckConstraint("sex IN ('M','F','O','UNKNOWN')", name="ck_patient_sex"),
        CheckConstraint("preferred_language IN ('en','te')", name="ck_patient_lang"),
        CheckConstraint("is_synthetic = 1", name="ck_patient_synthetic_only"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("pat"))
    mrn: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    dob_iso: Mapped[str | None] = mapped_column(String(20), nullable=True)
    sex: Mapped[str] = mapped_column(String(16), nullable=False)
    phone_synthetic: Mapped[str | None] = mapped_column(String(40), nullable=True)
    address_synthetic: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(4), default="en", nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    known_allergies_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    medical_history_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    origin_hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class Encounter(Base):
    __tablename__ = "encounters"
    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN','REFERRED','ADMITTED','DISCHARGE_READY','DISCHARGED','CLOSED')",
            name="ck_encounter_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("enc"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"), nullable=True)
    ward_id: Mapped[str | None] = mapped_column(ForeignKey("wards.id"), nullable=True)
    bed_id: Mapped[str | None] = mapped_column(ForeignKey("beds.id", ondelete="SET NULL", use_alter=True), nullable=True)
    attending_clinician_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    chief_complaint: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", nullable=False)
    admitted_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    expected_discharge_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    discharged_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("patient_id", "sha256", name="uq_doc_patient_sha"),
        CheckConstraint(
            "doc_type IN ('BLOOD_TEST','ECG','IMAGING_REPORT','PRESCRIPTION',"
            "'DOCTOR_NOTE','PREVIOUS_RECORD','DISCHARGE_SUMMARY','REFERRAL_PACKET','OTHER')",
            name="ck_doc_type",
        ),
        CheckConstraint("size_bytes > 0", name="ck_doc_size_pos"),
        CheckConstraint(
            "extraction_status IN ('EXTRACTED','OCR_UNAVAILABLE','PARTIAL','FAILED')",
            name="ck_doc_extract_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("doc"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    original_filename_sanitized: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(24), nullable=False)
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    document_date_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)

    pages: Mapped[list["DocumentPage"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentPage.page_number"
    )


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        UniqueConstraint("document_id", "page_number", name="uq_doc_page"),
        CheckConstraint("page_number >= 1", name="ck_doc_page_num"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dpg"))
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    text_content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    char_offset_start: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    char_offset_end: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_manual_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    document: Mapped[Document] = relationship(back_populates="pages")


class ClinicalNote(Base):
    __tablename__ = "clinical_notes"
    __table_args__ = (
        CheckConstraint(
            "note_type IN ('PROGRESS','ADMISSION','PRESCRIPTION','SCAN_SUMMARY','DISCHARGE_DRAFT','PREVIOUS_RECORD')",
            name="ck_note_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("note"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    note_type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    authored_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    authored_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    is_immutable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        CheckConstraint(
            "category IN ('VITAL','LAB','SYMPTOM','ALLERGY','DIAGNOSIS','MEDICATION','LATERALITY','DEMOGRAPHIC')",
            name="ck_obs_category",
        ),
        CheckConstraint(
            "laterality IS NULL OR laterality IN ('LEFT','RIGHT','BILATERAL')",
            name="ck_obs_laterality",
        ),
        CheckConstraint(
            "source_type IN ('MANUAL','EXTRACTED','CLINICIAN_CORRECTION')",
            name="ck_obs_source_type",
        ),
        CheckConstraint(
            "verification_status IN ('UNVERIFIED','VERIFIED','SUPERSEDED','REJECTED')",
            name="ck_obs_verify_status",
        ),
        Index("idx_obs_patient_concept", "patient_id", "concept_code", "observed_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("obs"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    concept_code: Mapped[str] = mapped_column(String(64), nullable=False)
    concept_label: Mapped[str] = mapped_column(String(160), nullable=False)
    value_text: Mapped[str] = mapped_column(Text, nullable=False)
    value_numeric: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    normalized_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    normalized_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    laterality: Mapped[str | None] = mapped_column(String(16), nullable=True)
    negated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    observed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_type: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False)
    source_label: Mapped[str] = mapped_column(String(160), default="Manual Entry", nullable=False)
    source_doc_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    source_note_id: Mapped[str | None] = mapped_column(ForeignKey("clinical_notes.id", ondelete="SET NULL"), nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), default="UNVERIFIED", nullable=False)
    supersedes_obs_id: Mapped[str | None] = mapped_column(ForeignKey("observations.id", ondelete="SET NULL"), nullable=True)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 3. AI Jobs & Artifacts
# ---------------------------------------------------------------------------


class AIJob(Base):
    __tablename__ = "ai_jobs"
    __table_args__ = (
        CheckConstraint(
            "task_type IN ('EXTRACT_DOCUMENT','SUMMARIZE_PATIENT','DRAFT_REFERRAL',"
            "'EXPLAIN_DISCREPANCY','DRAFT_DISCHARGE','SUMMARIZE_CLUSTER','PATIENT_STATUS_NOTE')",
            name="ck_ai_job_task",
        ),
        CheckConstraint("mode IN ('LIVE','MANUAL_TEMPLATE','TEST_MOCK')", name="ck_ai_job_mode"),
        CheckConstraint(
            "status IN ('QUEUED','RUNNING','SUCCEEDED','FAILED','CANCELLED')",
            name="ck_ai_job_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_ai_job_attempts"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aij"))
    task_type: Mapped[str] = mapped_column(String(32), nullable=False)
    mode: Mapped[str] = mapped_column(String(24), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    source_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="QUEUED", nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    completed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class AIArtifact(Base):
    __tablename__ = "ai_artifacts"
    __table_args__ = (
        CheckConstraint("review_status IN ('DRAFT','APPROVED','EDITED','REJECTED')", name="ck_ai_art_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("art"))
    ai_job_id: Mapped[str] = mapped_column(ForeignKey("ai_jobs.id", ondelete="CASCADE"), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    output_json: Mapped[str] = mapped_column(Text, nullable=False)
    validation_report_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False)
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class ExtractedFact(Base):
    __tablename__ = "extracted_facts"
    __table_args__ = (
        CheckConstraint("review_status IN ('DRAFT','APPROVED','EDITED','REJECTED')", name="ck_ext_fact_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ef"))
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    ai_job_id: Mapped[str | None] = mapped_column(ForeignKey("ai_jobs.id", ondelete="SET NULL"), nullable=True)
    concept: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    observed_at_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    missing_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    extraction_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="DRAFT", nullable=False)
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 4. PS-001 Referrals
# ---------------------------------------------------------------------------


class Referral(Base):
    __tablename__ = "referrals"
    __table_args__ = (
        CheckConstraint("required_care_level IN ('LOCAL','DISTRICT','SPECIALIST')", name="ck_ref_care_level"),
        CheckConstraint(
            "required_bed_type IN ('GENERAL','ICU','PEDIATRIC','MATERNITY','ISOLATION','EMERGENCY')",
            name="ck_ref_bed_type",
        ),
        CheckConstraint(
            "priority_suggested IS NULL OR priority_suggested IN ('CRITICAL','HIGH','MODERATE','ROUTINE')",
            name="ck_ref_prio_sugg",
        ),
        CheckConstraint(
            "priority_final IS NULL OR priority_final IN ('CRITICAL','HIGH','MODERATE','ROUTINE')",
            name="ck_ref_prio_final",
        ),
        CheckConstraint(
            "state IN ('DRAFT','REVIEWED','SENT','NEEDS_INFO','ACCEPTED','REJECTED',"
            "'TRANSFER_STARTED','ARRIVED','TREATMENT_COMPLETE','COUNTER_REFERRAL_SENT',"
            "'CLOSED','CANCELLED')",
            name="ck_ref_state",
        ),
        Index("idx_referrals_send_state", "sending_hospital_id", "state", "is_emergency_escalated", "created_at_utc"),
        Index("idx_referrals_recv_state", "receiving_hospital_id", "state", "is_emergency_escalated", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ref"))
    referral_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), nullable=False, index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), nullable=False)
    sending_hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    receiving_hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospitals.id"), nullable=True)
    required_department_code: Mapped[str] = mapped_column(String(40), nullable=False)
    required_care_level: Mapped[str] = mapped_column(String(20), default="DISTRICT", nullable=False)
    required_bed_type: Mapped[str] = mapped_column(String(20), default="GENERAL", nullable=False)
    needs_emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_icu: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_isolation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority_suggested: Mapped[str | None] = mapped_column(String(20), nullable=True)
    priority_final: Mapped[str | None] = mapped_column(String(20), nullable=True)
    priority_reasons_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    missing_info_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    is_emergency_escalated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    intake_snapshot_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    referral_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    treatment_given_so_far: Mapped[str | None] = mapped_column(Text, nullable=True)
    reason_for_referral: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    approver_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    active_reservation_id: Mapped[str | None] = mapped_column(
        ForeignKey("bed_reservations.id", ondelete="SET NULL", use_alter=True), nullable=True
    )
    counter_referral_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    public_status_token_hash: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class ReferralEvent(Base):
    __tablename__ = "referral_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rev"))
    referral_id: Mapped[str] = mapped_column(ForeignKey("referrals.id", ondelete="CASCADE"), nullable=False, index=True)
    from_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(40), nullable=False)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class InfoRequest(Base):
    __tablename__ = "info_requests"
    __table_args__ = (
        CheckConstraint("status IN ('OPEN','ANSWERED','CANCELLED')", name="ck_info_req_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("infq"))
    referral_id: Mapped[str] = mapped_column(ForeignKey("referrals.id", ondelete="CASCADE"), nullable=False, index=True)
    requested_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    requested_item: Mapped[str] = mapped_column(Text, nullable=False)
    response_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    responded_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    responded_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


# ---------------------------------------------------------------------------
# 5. PS-002 Beds & Forecasts
# ---------------------------------------------------------------------------


class Bed(Base):
    __tablename__ = "beds"
    __table_args__ = (
        UniqueConstraint("hospital_id", "bed_code", name="uq_bed_hosp_code"),
        CheckConstraint(
            "bed_type IN ('GENERAL','ICU','PEDIATRIC','MATERNITY','ISOLATION','EMERGENCY')",
            name="ck_bed_type",
        ),
        CheckConstraint(
            "status IN ('AVAILABLE','RESERVED','OCCUPIED','CLEANING','MAINTENANCE')",
            name="ck_bed_status",
        ),
        Index("idx_beds_hosp_type_status", "hospital_id", "bed_type", "status"),
        Index(
            "uq_bed_occupied_encounter",
            "current_encounter_id",
            unique=True,
            sqlite_where=text("current_encounter_id IS NOT NULL"),
            postgresql_where=text("current_encounter_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    ward_id: Mapped[str] = mapped_column(ForeignKey("wards.id", ondelete="CASCADE"), nullable=False)
    bed_code: Mapped[str] = mapped_column(String(40), nullable=False)
    bed_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE", nullable=False)
    current_encounter_id: Mapped[str | None] = mapped_column(
        ForeignKey("encounters.id", ondelete="SET NULL", use_alter=True), nullable=True
    )
    active_reservation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cleaning_started_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    expected_ready_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_protected_emergency: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_protected_isolation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class BedReservation(Base):
    __tablename__ = "bed_reservations"
    __table_args__ = (
        CheckConstraint(
            "reservation_type IN ('REFERRAL','PLANNED_ADMISSION','EMERGENCY_HOLD','ISOLATION_HOLD')",
            name="ck_res_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE','CONSUMED','RELEASED','EXPIRED')",
            name="ck_res_status",
        ),
        Index(
            "uq_bed_active_reservation",
            "bed_id",
            unique=True,
            sqlite_where=text("status = 'ACTIVE'"),
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index(
            "uq_referral_active_reservation",
            "referral_id",
            unique=True,
            sqlite_where=text("status = 'ACTIVE' AND referral_id IS NOT NULL"),
            postgresql_where=text("status = 'ACTIVE' AND referral_id IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("bres"))
    bed_id: Mapped[str] = mapped_column(ForeignKey("beds.id", ondelete="CASCADE"), nullable=False)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    referral_id: Mapped[str | None] = mapped_column(ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    reservation_type: Mapped[str] = mapped_column(String(28), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at_utc: Mapped[str] = mapped_column(String(40), nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    closed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class BedEvent(Base):
    __tablename__ = "bed_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("bev"))
    bed_id: Mapped[str] = mapped_column(ForeignKey("beds.id", ondelete="CASCADE"), nullable=False, index=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20), nullable=False)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    referral_id: Mapped[str | None] = mapped_column(ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class DemandInput(Base):
    __tablename__ = "demand_inputs"
    __table_args__ = (
        UniqueConstraint("hospital_id", "bed_type", "target_date_iso", name="uq_demand_hosp_type_date"),
        CheckConstraint(
            "bed_type IN ('GENERAL','ICU','PEDIATRIC','MATERNITY','ISOLATION','EMERGENCY')",
            name="ck_demand_bed_type",
        ),
        CheckConstraint("expected_discharges >= 0", name="ck_demand_disch"),
        CheckConstraint("planned_admissions >= 0", name="ck_demand_adm"),
        CheckConstraint("expected_emergencies >= 0", name="ck_demand_emg"),
        CheckConstraint("expected_isolation >= 0", name="ck_demand_iso"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("din"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    bed_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_date_iso: Mapped[str] = mapped_column(String(20), nullable=False)
    expected_discharges: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    planned_admissions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_emergencies: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_isolation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    entered_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class ForecastRun(Base):
    __tablename__ = "forecast_runs"
    __table_args__ = (
        CheckConstraint("horizon_days >= 1 AND horizon_days <= 7", name="ck_forecast_horizon"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("frun"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    run_date_iso: Mapped[str] = mapped_column(String(20), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    method_version: Mapped[str] = mapped_column(String(40), nullable=False)
    results_json: Mapped[str] = mapped_column(Text, nullable=False)
    assumptions_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class ReservationRecommendation(Base):
    __tablename__ = "reservation_recommendations"
    __table_args__ = (
        CheckConstraint("recommended_hold_count >= 0", name="ck_rec_hold_count"),
        CheckConstraint("review_status IN ('PENDING','ACCEPTED','OVERRIDDEN')", name="ck_rec_review_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rrec"))
    forecast_run_id: Mapped[str] = mapped_column(ForeignKey("forecast_runs.id", ondelete="CASCADE"), nullable=False)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    bed_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_date_iso: Mapped[str] = mapped_column(String(20), nullable=False)
    recommended_hold_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    actions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    override_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class CapacityHistory(Base):
    __tablename__ = "capacity_history"
    __table_args__ = (
        UniqueConstraint("hospital_id", "bed_type", "snapshot_date_iso", name="uq_cap_hist"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ch"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False)
    bed_type: Mapped[str] = mapped_column(String(20), nullable=False)
    snapshot_date_iso: Mapped[str] = mapped_column(String(20), nullable=False)
    total_beds: Mapped[int] = mapped_column(Integer, nullable=False)
    occupied: Mapped[int] = mapped_column(Integer, nullable=False)
    available: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved: Mapped[int] = mapped_column(Integer, nullable=False)
    cleaning: Mapped[int] = mapped_column(Integer, nullable=False)


# ---------------------------------------------------------------------------
# 6. PS-003 Record Discrepancies
# ---------------------------------------------------------------------------


class Discrepancy(Base):
    __tablename__ = "discrepancies"
    __table_args__ = (
        CheckConstraint(
            "discrepancy_type IN ('LAB_VALUE','SCAN_LATERALITY','MEDICATION','ALLERGY_CONCERN',"
            "'DIAGNOSIS','OUTDATED_INFO','PATIENT_INFO','MISSING_INFO','UNIT_MISMATCH')",
            name="ck_discrep_type",
        ),
        CheckConstraint("severity IN ('CRITICAL','HIGH','MODERATE','MINOR')", name="ck_discrep_severity"),
        CheckConstraint("newer_side IN ('A','B','EQUAL','UNKNOWN')", name="ck_discrep_newer"),
        CheckConstraint(
            "status IN ('OPEN','IN_REVIEW','CONFIRMED','CORRECTED','DISMISSED','REOPENED')",
            name="ck_discrep_status",
        ),
        Index("idx_discrep_patient_status", "patient_id", "status", "severity"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("disc"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    discrepancy_type: Mapped[str] = mapped_column(String(28), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    concept_code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    explanation_deterministic: Mapped[str] = mapped_column(Text, nullable=False)
    possible_explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_explanation_artifact_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    source_a_ref_json: Mapped[str] = mapped_column(Text, nullable=False)
    source_b_ref_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    newer_side: Mapped[str] = mapped_column(String(12), default="UNKNOWN", nullable=False)
    temporal_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    detection_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)
    blocks_before_you_act: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class DiscrepancyReview(Base):
    __tablename__ = "discrepancy_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('START_REVIEW','CONFIRM_REPORT','CORRECT','DISMISS','REOPEN')",
            name="ck_discrep_review_decision",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("drev"))
    discrepancy_id: Mapped[str] = mapped_column(ForeignKey("discrepancies.id", ondelete="CASCADE"), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_observation_id: Mapped[str | None] = mapped_column(
        ForeignKey("observations.id", ondelete="SET NULL"), nullable=True
    )
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 7. PS9 Discharge Readiness
# ---------------------------------------------------------------------------


class DischargePlan(Base):
    __tablename__ = "discharge_plans"
    __table_args__ = (
        CheckConstraint("status IN ('IN_PROGRESS','READY_FOR_REVIEW','FINALIZED')", name="ck_discharge_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dpl"))
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id", ondelete="CASCADE"), unique=True, nullable=False)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), nullable=False)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="IN_PROGRESS", nullable=False)
    expected_discharge_date: Mapped[str | None] = mapped_column(String(20), nullable=True)
    investigations_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    medications_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    instructions_reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    followup_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    no_followup_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    checklist_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    confirmation_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    finalized_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    finalized_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    summary_snapshot_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_pdf_storage_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class DischargeInvestigation(Base):
    __tablename__ = "discharge_investigations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','COMPLETED','FOLLOW_UP_NEEDED','NOT_REQUIRED')",
            name="ck_dinv_status",
        ),
        CheckConstraint("priority IN ('ROUTINE','HIGH')", name="ck_dinv_prio"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dinv"))
    discharge_plan_id: Mapped[str] = mapped_column(ForeignKey("discharge_plans.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="LAB", nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="ROUTINE", nullable=False)
    requested_date_iso: Mapped[str] = mapped_column(String(20), nullable=False)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_doc_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    not_required_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class MedicationPlanItem(Base):
    __tablename__ = "medication_plan_items"
    __table_args__ = (CheckConstraint("action IN ('CONTINUE','STOP','CHANGE')", name="ck_med_action"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("med"))
    discharge_plan_id: Mapped[str] = mapped_column(ForeignKey("discharge_plans.id", ondelete="CASCADE"), nullable=False)
    medicine_name: Mapped[str] = mapped_column(String(160), nullable=False)
    dose: Mapped[str] = mapped_column(String(80), nullable=False)
    frequency: Mapped[str] = mapped_column(String(80), nullable=False)
    timing: Mapped[str] = mapped_column(String(80), nullable=False)
    duration: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(16), default="CONTINUE", nullable=False)
    patient_instructions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class FollowupAppointment(Base):
    __tablename__ = "followup_appointments"
    __table_args__ = (
        CheckConstraint("status IN ('BOOKED','CANCELLED','COMPLETED')", name="ck_fup_status"),
        Index(
            "uq_clinician_slot_active",
            "clinician_id",
            "slot_date_iso",
            "slot_time_hhmm",
            unique=True,
            sqlite_where=text("status = 'BOOKED'"),
            postgresql_where=text("status = 'BOOKED'"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("fup"))
    discharge_plan_id: Mapped[str] = mapped_column(
        ForeignKey("discharge_plans.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    department_code: Mapped[str] = mapped_column(String(40), nullable=False)
    clinician_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    slot_date_iso: Mapped[str] = mapped_column(String(20), nullable=False)
    slot_time_hhmm: Mapped[str] = mapped_column(String(10), nullable=False)
    visit_reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="BOOKED", nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 8. PS10 Infection Surveillance
# ---------------------------------------------------------------------------


class InfectionEvent(Base):
    __tablename__ = "infection_events"
    __table_args__ = (
        CheckConstraint(
            "category IN ('FEVER_CLUSTER','RESPIRATORY','WOUND_SSI','GI_DIARRHEA',"
            "'URINARY_CAUTI','BLOODSTREAM_CLABSI','OTHER')",
            name="ck_inf_category",
        ),
        CheckConstraint("severity IN ('LOW','MODERATE','HIGH','URGENT')", name="ck_inf_severity"),
        CheckConstraint("review_status IN ('NEEDS_REVIEW','REVIEWED')", name="ck_inf_rev_status"),
        CheckConstraint(
            "review_decision IS NULL OR review_decision IN "
            "('NO_CONCERN','CONTINUE_MONITORING','INVESTIGATE_FURTHER','URGENT_REVIEW')",
            name="ck_inf_rev_decision",
        ),
        Index("idx_inf_events_hosp_ward_time", "hospital_id", "ward_id", "category", "occurred_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ie"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    ward_id: Mapped[str] = mapped_column(ForeignKey("wards.id"), nullable=False)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    event_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at_utc: Mapped[str] = mapped_column(String(40), nullable=False)
    source_obs_id: Mapped[str | None] = mapped_column(ForeignKey("observations.id", ondelete="SET NULL"), nullable=True)
    review_status: Mapped[str] = mapped_column(String(20), default="NEEDS_REVIEW", nullable=False)
    review_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class ClinicalProcedure(Base):
    __tablename__ = "clinical_procedures"
    __table_args__ = (
        CheckConstraint(
            "review_status IN ('NOT_FLAGGED','NEEDS_INVESTIGATION','REVIEWED')",
            name="ck_proc_rev_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("proc"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    ward_id: Mapped[str] = mapped_column(ForeignKey("wards.id"), nullable=False)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    encounter_id: Mapped[str | None] = mapped_column(ForeignKey("encounters.id", ondelete="SET NULL"), nullable=True)
    procedure_category: Mapped[str] = mapped_column(String(64), nullable=False)
    procedure_name: Mapped[str] = mapped_column(String(200), nullable=False)
    performed_at_utc: Mapped[str] = mapped_column(String(40), nullable=False)
    performer_synthetic: Mapped[str] = mapped_column(String(120), default="Clinical Team", nullable=False)
    review_status: Mapped[str] = mapped_column(String(24), default="NOT_FLAGGED", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class InfectionCluster(Base):
    __tablename__ = "infection_clusters"
    __table_args__ = (
        CheckConstraint(
            "priority IN ('MONITOR','REVIEW_NEEDED','HIGH_PRIORITY','URGENT_REVIEW')",
            name="ck_cluster_prio",
        ),
        CheckConstraint("status IN ('OPEN','MONITORING','URGENT_REVIEW','RESOLVED')", name="ck_cluster_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("clu"))
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.id"), nullable=False)
    ward_id: Mapped[str] = mapped_column(ForeignKey("wards.id"), nullable=False)
    cluster_fingerprint: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    window_start_utc: Mapped[str] = mapped_column(String(40), nullable=False)
    window_end_utc: Mapped[str] = mapped_column(String(40), nullable=False)
    distinct_patient_count: Mapped[int] = mapped_column(Integer, nullable=False)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_version: Mapped[str] = mapped_column(String(32), default="1.0", nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)
    why_flagged: Mapped[str] = mapped_column(Text, nullable=False)
    common_details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    assigned_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    next_review_date_iso: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ai_summary_artifact_id: Mapped[str | None] = mapped_column(
        ForeignKey("ai_artifacts.id", ondelete="SET NULL"), nullable=True
    )
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class ClusterMember(Base):
    __tablename__ = "cluster_members"
    __table_args__ = (UniqueConstraint("cluster_id", "infection_event_id", name="uq_cluster_event"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("clm"))
    cluster_id: Mapped[str] = mapped_column(ForeignKey("infection_clusters.id", ondelete="CASCADE"), nullable=False)
    infection_event_id: Mapped[str] = mapped_column(ForeignKey("infection_events.id", ondelete="CASCADE"), nullable=False)
    procedure_id: Mapped[str | None] = mapped_column(
        ForeignKey("clinical_procedures.id", ondelete="SET NULL"), nullable=True
    )


class ClusterReview(Base):
    __tablename__ = "cluster_reviews"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('MONITOR','INVESTIGATE_FURTHER','URGENT_REVIEW','RESOLVE')",
            name="ck_cluster_rev_decision",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("crv"))
    cluster_id: Mapped[str] = mapped_column(ForeignKey("infection_clusters.id", ondelete="CASCADE"), nullable=False)
    decision: Mapped[str] = mapped_column(String(28), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    actions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    next_review_date_iso: Mapped[str | None] = mapped_column(String(20), nullable=True)
    assigned_reviewer_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 9. Idempotency & Append-Only Audit Events
# ---------------------------------------------------------------------------


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("key", "actor_id", "route", name="uq_idemp_key_actor_route"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("idk"))
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(64), nullable=False)
    route: Mapped[str] = mapped_column(String(160), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("idx_audit_entity", "entity_type", "entity_id", "created_at_utc"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    actor_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actor_role: Mapped[str | None] = mapped_column(String(64), nullable=True)
    hospital_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    on_behalf_of_clinician: Mapped[str | None] = mapped_column(String(160), nullable=True)
    on_behalf_of_hospital_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sanitized_diff_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 10. Client Requirement Update (CR-02..CR-08): Public Registrations,
#     Doctor Directory, Ambulance Directory, Emergency Cases, Notifications,
#     Consent Records
# ---------------------------------------------------------------------------


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    __table_args__ = (
        CheckConstraint(
            "subject_type IN ('PATIENT_REG','DOCTOR_REG','EMERGENCY_REQ')",
            name="ck_consent_subject_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("con"))
    subject_type: Mapped[str] = mapped_column(String(24), nullable=False)
    subject_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    consent_version: Mapped[str] = mapped_column(String(32), default="1.0-academic", nullable=False)
    privacy_acknowledged: Mapped[bool] = mapped_column(Boolean, nullable=False)
    emergency_disclaimer_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class PatientRegistration(Base):
    __tablename__ = "patient_registrations"
    __table_args__ = (
        CheckConstraint("age >= 0 AND age <= 130", name="ck_preg_age"),
        CheckConstraint("gender IN ('M','F','O','PREFER_NOT_TO_SAY')", name="ck_preg_gender"),
        CheckConstraint(
            "status IN ('PENDING_REVIEW','UNDER_REVIEW','APPROVED','REJECTED','ADDITIONAL_INFO_REQUIRED')",
            name="ck_preg_status",
        ),
        Index("idx_preg_status_created", "status", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("preg"))
    reference_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dob_iso: Mapped[str | None] = mapped_column(String(20), nullable=True)
    age: Mapped[int] = mapped_column(Integer, nullable=False)
    gender: Mapped[str] = mapped_column(String(24), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    city_or_village: Mapped[str] = mapped_column(String(120), nullable=False)
    district: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    pin_code: Mapped[str] = mapped_column(String(16), nullable=False)
    preferred_hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    emergency_contact_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    emergency_contact_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    registration_purpose: Mapped[str] = mapped_column(String(160), nullable=False)
    brief_health_concern: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING_REVIEW", nullable=False)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_admin_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    converted_patient_id: Mapped[str | None] = mapped_column(ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class DoctorDirectory(Base):
    __tablename__ = "doctor_directory"
    __table_args__ = (
        CheckConstraint(
            "availability_status IN ('AVAILABLE','ON_CALL','BUSY','ON_LEAVE','UNKNOWN')",
            name="ck_docdir_avail",
        ),
        CheckConstraint("years_experience >= 0 AND years_experience <= 80", name="ck_docdir_exp"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("docd"))
    source_registration_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    qualification: Mapped[str] = mapped_column(String(160), nullable=False)
    specialization: Mapped[str] = mapped_column(String(160), nullable=False)
    medical_registration_number: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    registration_council: Mapped[str] = mapped_column(String(160), nullable=False)
    hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    hospital_or_clinic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    years_experience: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    professional_address: Mapped[str] = mapped_column(Text, default="", nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    availability_status: Mapped[str] = mapped_column(String(24), default="UNKNOWN", nullable=False)
    availability_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_availability_update_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), default="ADMIN_REVIEWED_ACADEMIC", nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class DoctorRegistration(Base):
    __tablename__ = "doctor_registrations"
    __table_args__ = (
        CheckConstraint("years_experience >= 0 AND years_experience <= 80", name="ck_dreg_exp"),
        CheckConstraint(
            "status IN ('PENDING_VERIFICATION','UNDER_REVIEW','APPROVED','REJECTED','ADDITIONAL_INFO_REQUIRED')",
            name="ck_dreg_status",
        ),
        Index("idx_dreg_status_created", "status", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("dreg"))
    reference_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mobile_number: Mapped[str] = mapped_column(String(32), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    state: Mapped[str] = mapped_column(String(120), nullable=False)
    qualification: Mapped[str] = mapped_column(String(160), nullable=False)
    specialization: Mapped[str] = mapped_column(String(160), nullable=False)
    medical_registration_number: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    registration_council: Mapped[str] = mapped_column(String(160), nullable=False)
    hospital_or_clinic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str] = mapped_column(String(120), nullable=False)
    years_experience: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    professional_address: Mapped[str] = mapped_column(Text, nullable=False)
    availability_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    proof_storage_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    proof_filename_sanitized: Mapped[str | None] = mapped_column(String(255), nullable=True)
    proof_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    proof_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING_VERIFICATION", nullable=False)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_admin_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    directory_doctor_id: Mapped[str | None] = mapped_column(ForeignKey("doctor_directory.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class RegistrationVerificationHistory(Base):
    __tablename__ = "registration_verification_history"
    __table_args__ = (
        CheckConstraint("registration_type IN ('PATIENT','DOCTOR')", name="ck_reghist_type"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("rvh"))
    registration_type: Mapped[str] = mapped_column(String(16), nullable=False)
    registration_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    actor_admin_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class Ambulance(Base):
    __tablename__ = "ambulances"
    __table_args__ = (
        CheckConstraint(
            "ambulance_type IN ('BLS','ALS','PATIENT_TRANSPORT','CRITICAL_CARE','OTHER')",
            name="ck_amb_type",
        ),
        CheckConstraint(
            "availability_status IN ('AVAILABLE','ASSIGNED','ON_TRIP','UNAVAILABLE','UNDER_MAINTENANCE','UNKNOWN')",
            name="ck_amb_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("amb"))
    driver_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    driver_name: Mapped[str] = mapped_column(String(160), nullable=False)
    primary_phone: Mapped[str] = mapped_column(String(40), nullable=False)
    alt_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    vehicle_reg_no: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    service_provider: Mapped[str] = mapped_column(String(160), nullable=False)
    hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    service_area: Mapped[str] = mapped_column(String(160), nullable=False)
    city_or_district: Mapped[str] = mapped_column(String(120), nullable=False)
    ambulance_type: Mapped[str] = mapped_column(String(28), default="BLS", nullable=False)
    availability_status: Mapped[str] = mapped_column(String(28), default="UNKNOWN", nullable=False)
    is_publicly_listed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_synthetic_demo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    admin_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_availability_update_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class EmergencyCase(Base):
    __tablename__ = "emergency_cases"
    __table_args__ = (
        CheckConstraint("source_type IN ('PUBLIC_REQUEST','ADMIN_CREATED')", name="ck_emg_source"),
        CheckConstraint("reported_urgency IN ('CRITICAL','HIGH','MODERATE','LOW')", name="ck_emg_urgency"),
        CheckConstraint(
            "clinician_reviewed_priority IS NULL OR clinician_reviewed_priority IN ('CRITICAL','HIGH','MODERATE','ROUTINE')",
            name="ck_emg_rev_prio",
        ),
        CheckConstraint(
            "status IN ('CREATED','UNDER_REVIEW','AMBULANCE_ASSIGNED','AMBULANCE_UNAVAILABLE',"
            "'HOSPITAL_IDENTIFIED','HOSPITAL_UNABLE_TO_ACCEPT','HOSPITAL_ACCEPTED',"
            "'ADDITIONAL_INFO_REQUIRED','TRANSFER_STARTED','TRANSFER_NOT_REQUIRED',"
            "'PATIENT_ARRIVED','CLOSED','CANCELLED','REOPENED')",
            name="ck_emg_status",
        ),
        Index("idx_emg_status_created", "status", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("emg"))
    case_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    source_type: Mapped[str] = mapped_column(String(24), default="PUBLIC_REQUEST", nullable=False)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    requester_name: Mapped[str] = mapped_column(String(160), nullable=False)
    contact_number: Mapped[str] = mapped_column(String(40), nullable=False)
    preferred_contact_method: Mapped[str] = mapped_column(String(32), default="PHONE", nullable=False)
    location_text: Mapped[str] = mapped_column(Text, nullable=False)
    reported_concern: Mapped[str] = mapped_column(Text, nullable=False)
    reported_urgency: Mapped[str] = mapped_column(String(20), default="HIGH", nullable=False)
    system_suggested_priority: Mapped[str | None] = mapped_column(String(20), nullable=True)
    clinician_reviewed_priority: Mapped[str | None] = mapped_column(String(20), nullable=True)
    responsible_clinician_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    assigned_ambulance_id: Mapped[str | None] = mapped_column(ForeignKey("ambulances.id", ondelete="SET NULL"), nullable=True)
    destination_hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    referral_id: Mapped[str | None] = mapped_column(ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="CREATED", nullable=False)
    last_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    closed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class EmergencyStatusHistory(Base):
    __tablename__ = "emergency_status_history"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("esh"))
    emergency_case_id: Mapped[str] = mapped_column(ForeignKey("emergency_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_admin_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    responsible_clinician_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class AmbulanceAssignment(Base):
    __tablename__ = "ambulance_assignments"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE','ON_TRIP','COMPLETED','CANCELLED')", name="ck_amb_asg_status"),
        Index(
            "uq_ambulance_active_assignment",
            "ambulance_id",
            unique=True,
            sqlite_where=text("status IN ('ACTIVE', 'ON_TRIP')"),
            postgresql_where=text("status IN ('ACTIVE', 'ON_TRIP')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aasg"))
    ambulance_id: Mapped[str] = mapped_column(ForeignKey("ambulances.id", ondelete="CASCADE"), nullable=False, index=True)
    emergency_case_id: Mapped[str | None] = mapped_column(ForeignKey("emergency_cases.id", ondelete="SET NULL"), nullable=True)
    referral_id: Mapped[str | None] = mapped_column(ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    assigned_by_admin_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    dispatch_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    closed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "category IN ('PATIENT_REGISTRATION','DOCTOR_REGISTRATION','EMERGENCY_CASE',"
            "'AMBULANCE','REFERRAL','BED_SHORTAGE','DISCREPANCY','DISCHARGE','INFECTION','SYSTEM')",
            name="ck_notif_category",
        ),
        CheckConstraint("severity IN ('INFO','WARNING','URGENT','CRITICAL')", name="ck_notif_severity"),
        Index("idx_notif_read_created", "is_read", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ntf"))
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="INFO", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    action_url: Mapped[str | None] = mapped_column(String(240), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    read_by_admin_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    read_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


# ---------------------------------------------------------------------------
# 11. Supervised Agentic AI Engine (Master Directive Part 09)
# ---------------------------------------------------------------------------


class AgentExecution(Base):
    __tablename__ = "agent_executions"
    __table_args__ = (
        CheckConstraint(
            "agent_capability IN ('REFERRAL_INTELLIGENCE','BED_ALLOCATION','MEDICAL_DOCUMENT_ANALYSIS',"
            "'DISCHARGE_READINESS','INFECTION_SURVEILLANCE','EMERGENCY_COORDINATION')",
            name="ck_agent_capability",
        ),
        CheckConstraint(
            "status IN ('QUEUED','RUNNING','AWAITING_APPROVAL','COMPLETED','TERMINATED_NO_ELIGIBLE_OPTION',"
            "'TERMINATED_MISSING_INFO','TERMINATED_LIMIT_REACHED','FAILED','CANCELLED')",
            name="ck_agent_exec_status",
        ),
        CheckConstraint(
            "reasoning_mode IN ('GEMINI_LIVE','DETERMINISTIC_SUPERVISED')",
            name="ck_agent_reasoning_mode",
        ),
        Index("idx_agent_exec_status_created", "status", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("agx"))
    agent_capability: Mapped[str] = mapped_column(String(40), nullable=False)
    scenario_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    goal_text: Mapped[str] = mapped_column(Text, nullable=False)
    reasoning_mode: Mapped[str] = mapped_column(String(32), default="DETERMINISTIC_SUPERVISED", nullable=False)
    patient_id: Mapped[str | None] = mapped_column(ForeignKey("patients.id", ondelete="SET NULL"), nullable=True)
    referral_id: Mapped[str | None] = mapped_column(ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True)
    emergency_case_id: Mapped[str | None] = mapped_column(ForeignKey("emergency_cases.id", ondelete="SET NULL"), nullable=True)
    hospital_id: Mapped[str | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    input_context_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    state_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="QUEUED", nullable=False)
    step_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_steps: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    tool_call_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_tool_calls: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    replan_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    decision_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_outcome_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    actor_admin_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    updated_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    completed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)


class AgentToolCall(Base):
    __tablename__ = "agent_tool_calls"
    __table_args__ = (
        CheckConstraint("permission_tier IN ('READ_ONLY','DRAFT_ONLY','STATE_CHANGING')", name="ck_agent_tool_tier"),
        CheckConstraint("status IN ('SUCCEEDED','FAILED','BLOCKED','REJECTED')", name="ck_agent_tool_status"),
        UniqueConstraint("execution_id", "idempotency_key", name="uq_agent_tool_idemp"),
        Index("idx_agent_tool_exec_step", "execution_id", "step_index"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("atc"))
    execution_id: Mapped[str] = mapped_column(ForeignKey("agent_executions.id", ondelete="CASCADE"), nullable=False)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    permission_tier: Mapped[str] = mapped_column(String(20), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    arguments_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    output_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    observation_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_replan_trigger: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)


class AgentApprovalRequest(Base):
    __tablename__ = "agent_approval_requests"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING','APPROVED','REJECTED','EXECUTED','CONFLICT_REPLAN_REQUIRED')", name="ck_agent_appr_status"),
        Index("idx_agent_appr_status_created", "status", "created_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aap"))
    execution_id: Mapped[str] = mapped_column(ForeignKey("agent_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(80), nullable=False)
    proposed_action_summary: Mapped[str] = mapped_column(Text, nullable=False)
    parameters_json: Mapped[str] = mapped_column(Text, nullable=False)
    parameters_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    responsible_clinician_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reviewed_by_admin_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_result_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at_utc: Mapped[str] = mapped_column(String(40), default=utc_iso, nullable=False)
    reviewed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
    executed_at_utc: Mapped[str | None] = mapped_column(String(40), nullable=True)
