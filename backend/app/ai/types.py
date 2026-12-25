from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

SentimentLabel = Literal["positive", "negative", "neutral", "mixed"]


@dataclass(frozen=True)
class AIPolicyConfig:
    allow_external_ai: bool = False
    allowed_providers: tuple[str, ...] = ("local",)
    redact_pii_before_external: bool = True
    retain_raw_output: bool = True


@dataclass(frozen=True)
class FeedbackInput:
    id: UUID
    text: str
    rating: float | None = None
    feedback_date: datetime | None = None
    created_at: datetime | None = None


@dataclass(frozen=True)
class PreprocessResult:
    normalized_text: str
    language: str
    redacted_text: str
    pii_detected: bool
    pii_entities: list[dict[str, Any]]
    prompt_injection_flagged: bool
    injection_signals: list[str]


@dataclass(frozen=True)
class SentimentResult:
    sentiment: SentimentLabel
    score: float  # 0.0 (strongly negative) .. 1.0 (strongly positive); matches DB CHECK constraint.
    emotions: list[str] = field(default_factory=list)
    positives: list[str] = field(default_factory=list)
    negatives: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AspectSentiment:
    aspect: str
    sentiment: SentimentLabel
    evidence_snippet: str


@dataclass(frozen=True)
class ExtractionResult:
    topics: list[str]
    aspects: list[AspectSentiment]
    improvements: list[str]
    suggestions: list[str]
    summary: str
    raw_output: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RecordAnalysisResult:
    feedback_record_id: UUID
    content_hash: str
    preprocess: PreprocessResult
    sentiment: SentimentResult
    extraction: ExtractionResult
    provider: str
    model_name: str
    prompt_version: str
    cache_hit: bool = False


@dataclass(frozen=True)
class ClusterResult:
    label: str
    keywords: list[str]
    feedback_ids: list[UUID]
    sentiment_counts: dict[str, int]
    avg_sentiment_score: float | None
    representative_feedback_ids: list[UUID]


@dataclass(frozen=True)
class TrendItem:
    topic: str
    window_start: datetime | None
    window_end: datetime | None
    current_count: int
    previous_count: int
    delta_ratio: float | None
    direction: Literal["rising", "falling", "stable", "new"]
    negative_share: float | None


@dataclass(frozen=True)
class EvidenceLinkDraft:
    feedback_record_id: UUID
    evidence_type: Literal["supporting", "contradicting", "contextual"]
    relevance_score: float
    rationale: str


@dataclass(frozen=True)
class RecommendationDraft:
    title: str
    description: str
    category: str
    priority: Literal["low", "medium", "high", "critical"]
    impact_estimation: str
    confidence_score: float | None
    evidence: list[EvidenceLinkDraft]
    is_model_generated: bool = True


@dataclass(frozen=True)
class InsightSummaryResult:
    executive_summary: str
    recommendations: list[RecommendationDraft]
    raw_output: dict[str, Any] = field(default_factory=dict)
