"""Strict Pydantic structured output schemas for CareIQ GenAI tasks."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PROMPT_VERSION = "careiq-prompts-v1.0"
SCHEMA_VERSION = "1.0"

TaskType = Literal[
    "EXTRACT_DOCUMENT",
    "SUMMARIZE_PATIENT",
    "DRAFT_REFERRAL",
    "EXPLAIN_DISCREPANCY",
    "DRAFT_DISCHARGE",
    "SUMMARIZE_CLUSTER",
    "PATIENT_STATUS_NOTE",
]


class ExtractedFactItem(BaseModel):
    concept: str = Field(min_length=1, max_length=80)
    value: str | None = Field(default=None, max_length=300)
    unit: str | None = Field(default=None, max_length=40)
    observed_at: str | None = Field(default=None, max_length=60)
    laterality: Literal["LEFT", "RIGHT", "BILATERAL"] | None = None
    negated: bool = False
    source_id: str = Field(min_length=1, max_length=80)
    page: int = Field(ge=1)
    evidence_quote: str = Field(min_length=1, max_length=500)


class StructuredAIOutput(BaseModel):
    facts: list[ExtractedFactItem] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    summary: str | None = None
    draft_text: str | None = None
