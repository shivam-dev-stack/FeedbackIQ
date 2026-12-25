from __future__ import annotations

import asyncio
import logging
from collections import Counter
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.pipeline import AnalysisPipeline
from app.ai.providers.factory import build_provider_bundle
from app.ai.stages.preprocess import preprocess_feedback
from app.ai.types import (
    AIPolicyConfig,
    AspectSentiment,
    ExtractionResult,
    FeedbackInput,
    PreprocessResult,
    RecordAnalysisResult,
    SentimentResult,
)
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.ai_intelligence import FeedbackCluster, TrendSnapshot
from app.models.analysis import AnalysisRun
from app.models.feedback_analysis import FeedbackAnalysis
from app.models.project import Project
from app.models.project_analysis_summary import ProjectAnalysisSummary
from app.models.recommendation import Recommendation
from app.models.recommendation_evidence import RecommendationEvidence
from app.repositories.ai_repository import AIRepository
from app.services.billing_service import BillingService

logger = logging.getLogger(__name__)


class AnalysisService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AIRepository(db)

    async def get_effective_policy(self, organization_id: UUID) -> AIPolicyConfig:
        row = await self.repo.get_policy(organization_id)
        if row is None:
            return AIPolicyConfig()
        return AIPolicyConfig(
            allow_external_ai=bool(row.allow_external_ai),
            allowed_providers=tuple(str(p) for p in (row.allowed_providers or ["local"])),
            redact_pii_before_external=bool(row.redact_pii_before_external),
            retain_raw_output=bool(row.retain_raw_output),
        )

    async def queue_run(
        self,
        *,
        project_id: UUID,
        document_id: UUID | None,
        requested_by: UUID,
        reprocess_existing: bool,
    ) -> AnalysisRun:
        run = await self.repo.create_run(
            project_id=project_id,
            document_id=document_id,
            requested_by=requested_by,
            run_type="document" if document_id else "project",
            pipeline_version=settings.AI_PIPELINE_VERSION,
            prompt_version=settings.AI_PROMPT_VERSION,
            reprocess_existing=reprocess_existing,
        )
        await self.db.commit()
        await self.db.refresh(run)
        return run

    async def execute_run(
        self,
        *,
        run_id: UUID,
        prefer_external: bool = False,
    ) -> None:
        run = (
            await self.db.execute(select(AnalysisRun).where(AnalysisRun.id == run_id))
        ).scalar_one_or_none()
        if run is None or run.status not in ("queued", "failed"):
            return

        project = (
            await self.db.execute(select(Project).where(Project.id == run.project_id))
        ).scalar_one_or_none()
        if project is None:
            run.status = "failed"
            run.error_message = "Parent project not found."
            run.completed_at = datetime.now(timezone.utc)
            await self.db.commit()
            return

        policy = await self.get_effective_policy(project.organization_id)
        billing = BillingService(self.db)
        effective_prefer_external = prefer_external
        if prefer_external and policy.allow_external_ai:
            allowed_by_plan, reason = await billing.can_use_external_ai(project.organization_id)
            if not allowed_by_plan:
                logger.info(
                    "Falling back to local NLP for org %s: %s",
                    project.organization_id,
                    reason,
                )
                effective_prefer_external = False
        providers = build_provider_bundle(policy, prefer_external=effective_prefer_external)

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        run.model_provider = providers.extraction.provider_name
        run.model_name = providers.extraction.model_name
        run.embedding_provider = providers.embedding.provider_name
        run.embedding_model = providers.embedding.model_name
        run.external_ai_used = providers.external_ai_used
        await self.db.commit()

        try:
            records = await self.repo.list_feedback_for_run(
                project_id=project.id, document_id=run.document_id
            )
            run.total_records = len(records)

            if not records:
                run.status = "completed"
                run.processed_records = 0
                run.completed_at = datetime.now(timezone.utc)
                await self.db.commit()
                return

            record_ids = [r.id for r in records]
            cached_analyses_map: dict[tuple[UUID, str, str, str, str], RecordAnalysisResult] = {}
            cached_embeddings_map: dict[UUID, list[float]] = {}

            if not run.reprocess_existing:
                prev_analyses = await self.repo.load_cached_analyses(
                    record_ids=record_ids,
                    provider=providers.extraction.provider_name,
                    model_name=providers.extraction.model_name,
                    prompt_version=settings.AI_PROMPT_VERSION,
                )
                for pa in prev_analyses:
                    key = (
                        pa.feedback_record_id,
                        pa.content_hash or "",
                        pa.provider or "",
                        pa.model_name or "",
                        pa.prompt_version or "",
                    )
                    if key not in cached_analyses_map:
                        cached_analyses_map[key] = RecordAnalysisResult(
                            feedback_record_id=pa.feedback_record_id,
                            content_hash=pa.content_hash or "",
                            preprocess=PreprocessResult(
                                normalized_text=pa.normalized_text or "",
                                language=pa.language or "unknown",
                                redacted_text=pa.redacted_text or "",
                                pii_detected=bool(pa.pii_detected),
                                pii_entities=list(pa.pii_entities or []),
                                prompt_injection_flagged=bool(pa.prompt_injection_flagged),
                                injection_signals=list(pa.injection_signals or []),
                            ),
                            sentiment=SentimentResult(
                                sentiment=pa.sentiment,  # type: ignore[arg-type]
                                score=float(pa.sentiment_score or 0.5),
                                emotions=list(pa.emotions or []),
                                positives=list(pa.positives or []),
                                negatives=list(pa.negatives or []),
                            ),
                            extraction=ExtractionResult(
                                topics=list(pa.topics or []),
                                aspects=[
                                    AspectSentiment(
                                        aspect=str(a.get("aspect", "")),
                                        sentiment=a.get("sentiment", "neutral"),
                                        evidence_snippet=str(a.get("evidence_snippet", "")),
                                    )
                                    for a in (pa.aspects or [])
                                ],
                                improvements=list(pa.improvements or []),
                                suggestions=list(pa.suggestions or []),
                                summary=pa.summary or "",
                                raw_output=dict(pa.raw_output or {}),
                            ),
                            provider=pa.provider or "",
                            model_name=pa.model_name or "",
                            prompt_version=pa.prompt_version or "",
                            cache_hit=True,
                        )

                prev_embs = await self.repo.load_cached_embeddings(
                    record_ids=record_ids,
                    provider=providers.embedding.provider_name,
                    model_name=providers.embedding.model_name,
                )
                for pe in prev_embs:
                    cached_embeddings_map[pe.feedback_record_id] = [float(v) for v in pe.embedding]

            pipeline = AnalysisPipeline(
                policy=policy,
                providers=providers,
                prompt_version=settings.AI_PROMPT_VERSION,
            )
            inputs = [
                FeedbackInput(
                    id=r.id,
                    text=r.feedback_text,
                    rating=float(r.rating) if r.rating is not None else None,
                    feedback_date=r.feedback_date,
                    created_at=r.created_at,
                )
                for r in records
            ]

            output = await asyncio.to_thread(
                pipeline.run,
                inputs,
                cached_analyses=cached_analyses_map,
                cached_embeddings=cached_embeddings_map,
                reprocess_existing=run.reprocess_existing,
            )

            # Persist per-record analyses and build lookup map for evidence FK links
            analysis_ids_by_record: dict[UUID, UUID] = {}
            for a in output.analyses:
                row = FeedbackAnalysis(
                    feedback_record_id=a.feedback_record_id,
                    analysis_run_id=run.id,
                    sentiment=a.sentiment.sentiment,
                    sentiment_score=a.sentiment.score,
                    topics=a.extraction.topics,
                    positives=a.sentiment.positives,
                    negatives=a.sentiment.negatives,
                    improvements=a.extraction.improvements,
                    suggestions=a.extraction.suggestions,
                    summary=a.extraction.summary,
                    raw_output=a.extraction.raw_output if policy.retain_raw_output else None,
                    language=a.preprocess.language,
                    normalized_text=a.preprocess.normalized_text,
                    redacted_text=a.preprocess.redacted_text,
                    pii_detected=a.preprocess.pii_detected,
                    pii_entities=a.preprocess.pii_entities,
                    prompt_injection_flagged=a.preprocess.prompt_injection_flagged,
                    injection_signals=a.preprocess.injection_signals,
                    aspects=[
                        {
                            "aspect": asp.aspect,
                            "sentiment": asp.sentiment,
                            "evidence_snippet": asp.evidence_snippet,
                        }
                        for asp in a.extraction.aspects
                    ],
                    emotions=a.sentiment.emotions,
                    provider=a.provider,
                    model_name=a.model_name,
                    prompt_version=a.prompt_version,
                    content_hash=a.content_hash,
                )
                self.db.add(row)
                await self.db.flush()
                analysis_ids_by_record[a.feedback_record_id] = row.id

            # Persist newly generated embeddings
            hashes_by_id = {a.feedback_record_id: a.content_hash for a in output.analyses}
            for rid, vec in output.new_embeddings.items():
                await self.repo.upsert_embedding(
                    organization_id=project.organization_id,
                    project_id=project.id,
                    feedback_record_id=rid,
                    provider=output.embedding_provider,
                    model_name=output.embedding_model,
                    dimensions=output.embedding_dimensions,
                    content_hash=hashes_by_id.get(rid, ""),
                    embedding=vec,
                )

            # Persist clusters
            for c in output.clusters:
                self.db.add(
                    FeedbackCluster(
                        project_id=project.id,
                        analysis_run_id=run.id,
                        label=c.label,
                        keywords=c.keywords,
                        feedback_count=len(c.feedback_ids),
                        sentiment_counts=c.sentiment_counts,
                        avg_sentiment_score=c.avg_sentiment_score,
                        representative_feedback_ids=[str(fid) for fid in c.representative_feedback_ids],
                    )
                )

            # Persist trends
            for t in output.trends:
                self.db.add(
                    TrendSnapshot(
                        project_id=project.id,
                        analysis_run_id=run.id,
                        topic=t.topic,
                        window_start=t.window_start,
                        window_end=t.window_end,
                        current_count=t.current_count,
                        previous_count=t.previous_count,
                        delta_ratio=t.delta_ratio,
                        direction=t.direction,
                        negative_share=t.negative_share,
                    )
                )

            # Persist executive summary computed strictly from real counts
            sent_counts = Counter(a.sentiment.sentiment for a in output.analyses)
            topic_counts = Counter(t for a in output.analyses for t in a.extraction.topics)
            pos_counts = Counter(p for a in output.analyses for p in a.sentiment.positives)
            neg_counts = Counter(n for a in output.analyses for n in a.sentiment.negatives)
            imp_counts = Counter(i for a in output.analyses for i in a.extraction.improvements)
            ratings = [float(r.rating) for r in records if r.rating is not None]
            avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None

            self.db.add(
                ProjectAnalysisSummary(
                    project_id=project.id,
                    analysis_run_id=run.id,
                    total_feedback=len(output.analyses),
                    positive_count=sent_counts["positive"],
                    negative_count=sent_counts["negative"],
                    neutral_count=sent_counts["neutral"],
                    mixed_count=sent_counts["mixed"],
                    average_rating=avg_rating,
                    sentiment_distribution={
                        k: round(sent_counts[k] / len(output.analyses), 4)
                        for k in ("positive", "neutral", "negative", "mixed")
                    },
                    top_topics=[{"topic": t, "count": c} for t, c in topic_counts.most_common(10)],
                    common_positives=[{"term": t, "count": c} for t, c in pos_counts.most_common(10)],
                    common_negatives=[{"term": t, "count": c} for t, c in neg_counts.most_common(10)],
                    improvement_suggestions=[{"text": t, "count": c} for t, c in imp_counts.most_common(10)],
                    executive_summary=output.insights.executive_summary,
                )
            )

            # Persist evidence-backed recommendations (hard guard: skip any with 0 supporting evidence)
            for draft in output.insights.recommendations:
                supporting = [e for e in draft.evidence if e.evidence_type == "supporting"]
                if not supporting:
                    continue
                rec_row = Recommendation(
                    project_id=project.id,
                    analysis_run_id=run.id,
                    title=draft.title[:255],
                    description=draft.description,
                    category=draft.category[:100],
                    priority=draft.priority,
                    status="open",
                    impact_estimation=draft.impact_estimation,
                    confidence_score=draft.confidence_score,
                    evidence_count=len(supporting),
                    is_model_generated=draft.is_model_generated,
                )
                self.db.add(rec_row)
                await self.db.flush()

                seen_rec_evidence: set[UUID] = set()
                for ev in draft.evidence:
                    if ev.feedback_record_id in seen_rec_evidence:
                        continue
                    seen_rec_evidence.add(ev.feedback_record_id)
                    self.db.add(
                        RecommendationEvidence(
                            recommendation_id=rec_row.id,
                            feedback_record_id=ev.feedback_record_id,
                            feedback_analysis_id=analysis_ids_by_record.get(ev.feedback_record_id),
                            evidence_type=ev.evidence_type,
                            relevance_score=ev.relevance_score,
                            rationale=ev.rationale,
                        )
                    )

            credits_charged = 0
            if providers.external_ai_used and output.cache_misses > 0:
                credits_charged = await billing.charge_external_ai_credits(
                    organization_id=project.organization_id,
                    analysis_run_id=run.id,
                    uncached_records=output.cache_misses,
                    provider=providers.extraction.provider_name,
                    model_name=providers.extraction.model_name,
                )

            run.processed_records = len(output.analyses)
            run.failed_records = 0
            run.cache_hits = output.cache_hits
            run.cache_misses = output.cache_misses
            run.credits_charged = credits_charged
            run.status = "completed"
            run.completed_at = datetime.now(timezone.utc)
            await self.db.commit()

        except Exception:
            logger.exception("Analysis run %s failed", run_id)
            await self.db.rollback()
            failed_run = (
                await self.db.execute(select(AnalysisRun).where(AnalysisRun.id == run_id))
            ).scalar_one_or_none()
            if failed_run:
                failed_run.status = "failed"
                failed_run.error_message = "Analysis run failed unexpectedly."
                failed_run.completed_at = datetime.now(timezone.utc)
                await self.db.commit()


async def run_analysis_in_background(run_id: UUID, prefer_external: bool = False) -> None:
    async with AsyncSessionLocal() as db:
        await AnalysisService(db).execute_run(run_id=run_id, prefer_external=prefer_external)
