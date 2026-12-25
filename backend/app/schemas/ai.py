from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

AllowedAIProvider = Literal["local", "gemini"]


class AIPolicyResponse(BaseModel):
    organization_id: UUID
    allow_external_ai: bool
    allowed_providers: list[AllowedAIProvider]
    redact_pii_before_external: bool
    retain_raw_output: bool
    updated_at: datetime | None = None


class AIPolicyUpdate(BaseModel):
    allow_external_ai: bool | None = None
    allowed_providers: list[AllowedAIProvider] | None = None
    redact_pii_before_external: bool | None = None
    retain_raw_output: bool | None = None

    @field_validator("allowed_providers")
    @classmethod
    def ensure_non_empty_unique(cls, value: list[AllowedAIProvider] | None):
        if value is None:
            return None
        deduped = list(dict.fromkeys(value))
        if not deduped:
            raise ValueError("allowed_providers cannot be empty")
        return deduped


class AnalysisRunCreate(BaseModel):
    document_id: UUID | None = None
    prefer_external: bool = False
    reprocess_existing: bool = False


class AnalysisRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    document_id: UUID | None
    run_type: str
    model_provider: str | None
    model_name: str | None
    embedding_provider: str | None
    embedding_model: str | None
    prompt_version: str | None
    pipeline_version: str | None
    external_ai_used: bool
    reprocess_existing: bool
    total_records: int
    processed_records: int
    failed_records: int
    cache_hits: int
    cache_misses: int
    status: str
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class FeedbackAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    feedback_record_id: UUID
    analysis_run_id: UUID
    sentiment: str
    sentiment_score: float | None
    language: str | None
    normalized_text: str | None
    redacted_text: str | None
    pii_detected: bool
    pii_entities: list[dict[str, Any]]
    prompt_injection_flagged: bool
    injection_signals: list[str]
    topics: list[str]
    aspects: list[dict[str, Any]]
    emotions: list[str]
    positives: list[str]
    negatives: list[str]
    improvements: list[str]
    suggestions: list[str]
    summary: str | None
    provider: str | None
    model_name: str | None
    prompt_version: str | None
    created_at: datetime


class ClusterResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    analysis_run_id: UUID
    label: str
    keywords: list[str]
    feedback_count: int
    sentiment_counts: dict[str, int]
    avg_sentiment_score: float | None
    representative_feedback_ids: list[str]
    created_at: datetime


class TrendSnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    analysis_run_id: UUID
    topic: str
    window_start: datetime | None
    window_end: datetime | None
    current_count: int
    previous_count: int
    delta_ratio: float | None
    direction: str
    negative_share: float | None
    created_at: datetime
