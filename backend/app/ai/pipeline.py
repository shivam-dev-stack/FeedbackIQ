from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Callable
from uuid import UUID

from app.ai.providers.factory import ProviderBundle, build_provider_bundle
from app.ai.stages.clustering import cluster_feedback_embeddings
from app.ai.stages.preprocess import preprocess_feedback
from app.ai.stages.trends import detect_trends
from app.ai.types import (
    AIPolicyConfig,
    ClusterResult,
    FeedbackInput,
    InsightSummaryResult,
    RecordAnalysisResult,
    TrendItem,
)


def _content_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.strip().lower().split()).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class PipelineRunOutput:
    analyses: list[RecordAnalysisResult]
    new_embeddings: dict[UUID, list[float]]
    clusters: list[ClusterResult]
    trends: list[TrendItem]
    insights: InsightSummaryResult
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    extraction_provider: str
    extraction_model: str
    external_ai_used: bool
    cache_hits: int
    cache_misses: int


class AnalysisPipeline:
    """Modular 12-stage idempotent feedback intelligence pipeline.

    Stages:
      1. Text normalization
      2. Language detection
      3. PII detection & redaction
      4. Prompt-injection detection & delimiting
      5. Sentiment & emotion analysis
      6. Aspect-based sentiment analysis
      7. Topic extraction
      8. Semantic embedding generation (cached by record + provider + model)
      9. Semantic clustering
      10. Statistical trend detection
      11. Executive insight generation
      12. Evidence-backed recommendation generation (never emits 0-evidence items)
    """

    def __init__(
        self,
        *,
        policy: AIPolicyConfig | None = None,
        providers: ProviderBundle | None = None,
        prefer_external: bool = False,
        prompt_version: str = "v1",
    ) -> None:
        self.policy = policy or AIPolicyConfig()
        self.providers = providers or build_provider_bundle(
            self.policy, prefer_external=prefer_external
        )
        self.prompt_version = prompt_version

    def run(
        self,
        records: list[FeedbackInput],
        *,
        cached_analyses: dict[tuple[UUID, str, str, str, str], RecordAnalysisResult] | None = None,
        cached_embeddings: dict[UUID, list[float]] | None = None,
        reprocess_existing: bool = False,
    ) -> PipelineRunOutput:
        cached_analyses = cached_analyses or {}
        cached_embeddings = cached_embeddings or {}

        analyses: list[RecordAnalysisResult] = []
        cache_hits = 0
        cache_misses = 0

        provider_name = self.providers.extraction.provider_name
        model_name = self.providers.extraction.model_name

        # Stages 1–7: preprocess, sentiment, aspects, topics (with analysis cache lookup)
        for rec in records:
            c_hash = _content_hash(rec.text)
            cache_key = (rec.id, c_hash, provider_name, model_name, self.prompt_version)
            if not reprocess_existing and cache_key in cached_analyses:
                cached = cached_analyses[cache_key]
                analyses.append(
                    RecordAnalysisResult(
                        feedback_record_id=cached.feedback_record_id,
                        content_hash=cached.content_hash,
                        preprocess=cached.preprocess,
                        sentiment=cached.sentiment,
                        extraction=cached.extraction,
                        provider=cached.provider,
                        model_name=cached.model_name,
                        prompt_version=cached.prompt_version,
                        cache_hit=True,
                    )
                )
                cache_hits += 1
                continue

            prep = preprocess_feedback(rec.text)
            # Never send unredacted PII to an external provider when redaction policy is active.
            text_for_ai = (
                prep.redacted_text
                if (self.providers.external_ai_used and self.policy.redact_pii_before_external)
                else prep.normalized_text
            )
            sentiment = self.providers.sentiment.analyze_sentiment(text_for_ai, rating=rec.rating)
            extraction = self.providers.extraction.extract(text_for_ai, sentiment)

            analyses.append(
                RecordAnalysisResult(
                    feedback_record_id=rec.id,
                    content_hash=c_hash,
                    preprocess=prep,
                    sentiment=sentiment,
                    extraction=extraction,
                    provider=provider_name,
                    model_name=model_name,
                    prompt_version=self.prompt_version,
                    cache_hit=False,
                )
            )
            cache_misses += 1

        # Stage 8: Embeddings (reusing cached vectors when available)
        all_embeddings: dict[UUID, list[float]] = {}
        new_embeddings: dict[UUID, list[float]] = {}
        missing_indices: list[UUID] = []
        missing_texts: list[str] = []

        for analysis in analyses:
            rid = analysis.feedback_record_id
            if not reprocess_existing and rid in cached_embeddings:
                all_embeddings[rid] = cached_embeddings[rid]
            else:
                missing_indices.append(rid)
                missing_texts.append(
                    analysis.preprocess.redacted_text
                    if (self.providers.external_ai_used and self.policy.redact_pii_before_external)
                    else analysis.preprocess.normalized_text
                )

        if missing_texts:
            generated = self.providers.embedding.embed_texts(missing_texts)
            for rid, vec in zip(missing_indices, generated):
                all_embeddings[rid] = vec
                new_embeddings[rid] = vec

        # Stage 9: Semantic clustering
        clusters = cluster_feedback_embeddings(
            analyses=analyses,
            embeddings_by_id=all_embeddings,
        )

        # Stage 10: Statistical trend detection
        timestamps_by_id = {
            r.id: (r.feedback_date or r.created_at) for r in records
        }
        trends = detect_trends(
            analyses=analyses,
            timestamps_by_id=timestamps_by_id,
        )

        # Stages 11–12: Grounded executive summary & evidence-backed recommendations
        ratings_by_id = {r.id: r.rating for r in records}
        insights = self.providers.insight.generate_insights(
            analyses=analyses,
            clusters=clusters,
            trends=trends,
            ratings_by_id=ratings_by_id,
        )

        return PipelineRunOutput(
            analyses=analyses,
            new_embeddings=new_embeddings,
            clusters=clusters,
            trends=trends,
            insights=insights,
            embedding_provider=self.providers.embedding.provider_name,
            embedding_model=self.providers.embedding.model_name,
            embedding_dimensions=self.providers.embedding.dimensions,
            extraction_provider=provider_name,
            extraction_model=model_name,
            external_ai_used=self.providers.external_ai_used,
            cache_hits=cache_hits,
            cache_misses=cache_misses,
        )
