from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

RecommendationStatus = Literal["open", "accepted", "rejected", "implemented", "archived"]
RecommendationPriority = Literal["low", "medium", "high", "critical"]


class SentimentCounts(BaseModel):
    positive: int = 0
    neutral: int = 0
    negative: int = 0
    mixed: int = 0


class TopicCount(BaseModel):
    topic: str
    count: int


class TermCount(BaseModel):
    term: str
    count: int


class VolumePoint(BaseModel):
    date: str
    count: int


class TrendItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    topic: str
    current_count: int
    previous_count: int
    delta_ratio: float | None
    direction: str
    negative_share: float | None


class ClusterItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str
    keywords: list[str]
    feedback_count: int
    sentiment_counts: dict[str, int]
    avg_sentiment_score: float | None
    representative_feedback_ids: list[str]


class LatestRunSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    model_provider: str | None
    model_name: str | None
    embedding_provider: str | None
    embedding_model: str | None
    pipeline_version: str | None
    external_ai_used: bool
    cache_hits: int
    cache_misses: int
    processed_records: int
    completed_at: datetime | None


class ProjectAnalyticsResponse(BaseModel):
    project_id: UUID
    project_name: str
    total_feedback: int
    analyzed_feedback: int
    average_rating: float | None
    open_recommendations: int
    sentiment_counts: SentimentCounts
    sentiment_distribution: dict[str, float]
    top_topics: list[TopicCount]
    common_positives: list[TermCount]
    pain_points: list[TermCount]
    volume_by_day: list[VolumePoint]
    emerging_issues: list[TrendItemResponse]
    clusters: list[ClusterItemResponse]
    executive_summary: str | None
    summary_is_model_generated: bool
    latest_run: LatestRunSummary | None


class ProjectBreakdownItem(BaseModel):
    project_id: UUID
    project_name: str
    total_feedback: int
    average_rating: float | None
    open_recommendations: int


class OrganizationAnalyticsResponse(BaseModel):
    organization_id: UUID
    project_count: int
    total_feedback: int
    analyzed_feedback: int
    average_rating: float | None
    open_recommendations: int
    sentiment_counts: SentimentCounts
    projects: list[ProjectBreakdownItem]


class RecommendationEvidenceDetail(BaseModel):
    id: UUID
    feedback_record_id: UUID
    evidence_type: str
    relevance_score: float | None
    rationale: str | None
    feedback_text: str
    source_type: str
    customer_name: str | None
    external_id: str | None
    rating: float | None
    feedback_date: datetime | None
    sentiment: str | None
    sentiment_score: float | None
    language: str | None
    pii_detected: bool
    prompt_injection_flagged: bool


class RecommendationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    analysis_run_id: UUID
    title: str
    description: str
    category: str | None
    priority: str | None
    status: str
    impact_estimation: str | None
    confidence_score: float | None
    evidence_count: int
    is_model_generated: bool
    generated_at: datetime
    updated_at: datetime
    evidence: list[RecommendationEvidenceDetail] | None = None


class RecommendationStatusUpdate(BaseModel):
    status: RecommendationStatus
