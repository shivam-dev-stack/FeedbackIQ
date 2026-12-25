from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_intelligence import (
    FeedbackCluster,
    FeedbackEmbedding,
    OrganizationAIPolicy,
    TrendSnapshot,
)
from app.models.analysis import AnalysisRun
from app.models.feedback import FeedbackRecord
from app.models.feedback_analysis import FeedbackAnalysis
from app.models.project_analysis_summary import ProjectAnalysisSummary
from app.models.recommendation import Recommendation
from app.models.recommendation_evidence import RecommendationEvidence


class AIRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_policy(self, organization_id: UUID) -> OrganizationAIPolicy | None:
        result = await self.db.execute(
            select(OrganizationAIPolicy).where(
                OrganizationAIPolicy.organization_id == organization_id
            )
        )
        return result.scalar_one_or_none()

    async def upsert_policy(
        self,
        *,
        organization_id: UUID,
        updated_by: UUID,
        updates: dict,
    ) -> OrganizationAIPolicy:
        policy = await self.get_policy(organization_id)
        if policy is None:
            policy = OrganizationAIPolicy(
                organization_id=organization_id,
                allow_external_ai=False,
                allowed_providers=["local"],
                redact_pii_before_external=True,
                retain_raw_output=True,
                updated_by=updated_by,
            )
            self.db.add(policy)
        for key, value in updates.items():
            if value is not None:
                setattr(policy, key, value)
        policy.updated_by = updated_by
        await self.db.flush()
        return policy

    async def create_run(
        self,
        *,
        project_id: UUID,
        document_id: UUID | None,
        requested_by: UUID,
        run_type: str,
        pipeline_version: str,
        prompt_version: str,
        reprocess_existing: bool,
    ) -> AnalysisRun:
        run = AnalysisRun(
            project_id=project_id,
            document_id=document_id,
            requested_by=requested_by,
            run_type=run_type,
            pipeline_version=pipeline_version,
            prompt_version=prompt_version,
            reprocess_existing=reprocess_existing,
            status="queued",
        )
        self.db.add(run)
        await self.db.flush()
        return run

    async def get_run(self, run_id: UUID, project_id: UUID) -> AnalysisRun | None:
        result = await self.db.execute(
            select(AnalysisRun).where(
                AnalysisRun.id == run_id,
                AnalysisRun.project_id == project_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_runs(self, project_id: UUID, limit: int = 20) -> list[AnalysisRun]:
        result = await self.db.execute(
            select(AnalysisRun)
            .where(AnalysisRun.project_id == project_id)
            .order_by(AnalysisRun.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_latest_completed_run(self, project_id: UUID) -> AnalysisRun | None:
        result = await self.db.execute(
            select(AnalysisRun)
            .where(
                AnalysisRun.project_id == project_id,
                AnalysisRun.status.in_(("completed", "partially_completed")),
            )
            .order_by(AnalysisRun.completed_at.desc().nullslast(), AnalysisRun.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_feedback_for_run(
        self, project_id: UUID, document_id: UUID | None = None
    ) -> list[FeedbackRecord]:
        stmt = select(FeedbackRecord).where(FeedbackRecord.project_id == project_id)
        if document_id is not None:
            stmt = stmt.where(FeedbackRecord.document_id == document_id)
        result = await self.db.execute(stmt.order_by(FeedbackRecord.created_at.asc()))
        return list(result.scalars().all())

    async def load_cached_analyses(
        self,
        *,
        record_ids: list[UUID],
        provider: str,
        model_name: str,
        prompt_version: str,
    ) -> list[FeedbackAnalysis]:
        if not record_ids:
            return []
        result = await self.db.execute(
            select(FeedbackAnalysis)
            .where(
                FeedbackAnalysis.feedback_record_id.in_(record_ids),
                FeedbackAnalysis.provider == provider,
                FeedbackAnalysis.model_name == model_name,
                FeedbackAnalysis.prompt_version == prompt_version,
            )
            .order_by(FeedbackAnalysis.created_at.desc())
        )
        return list(result.scalars().all())

    async def load_cached_embeddings(
        self,
        *,
        record_ids: list[UUID],
        provider: str,
        model_name: str,
    ) -> list[FeedbackEmbedding]:
        if not record_ids:
            return []
        result = await self.db.execute(
            select(FeedbackEmbedding).where(
                FeedbackEmbedding.feedback_record_id.in_(record_ids),
                FeedbackEmbedding.provider == provider,
                FeedbackEmbedding.model_name == model_name,
            )
        )
        return list(result.scalars().all())

    async def upsert_embedding(
        self,
        *,
        organization_id: UUID,
        project_id: UUID,
        feedback_record_id: UUID,
        provider: str,
        model_name: str,
        dimensions: int,
        content_hash: str,
        embedding: list[float],
    ) -> FeedbackEmbedding:
        existing = (
            await self.db.execute(
                select(FeedbackEmbedding).where(
                    FeedbackEmbedding.feedback_record_id == feedback_record_id,
                    FeedbackEmbedding.provider == provider,
                    FeedbackEmbedding.model_name == model_name,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.embedding = embedding
            existing.dimensions = dimensions
            existing.content_hash = content_hash
            emb_row = existing
        else:
            emb_row = FeedbackEmbedding(
                organization_id=organization_id,
                project_id=project_id,
                feedback_record_id=feedback_record_id,
                provider=provider,
                model_name=model_name,
                dimensions=dimensions,
                content_hash=content_hash,
                embedding=embedding,
            )
            self.db.add(emb_row)
            await self.db.flush()

        # Sync native pgvector column when installed and embedding matches 64 dims.
        if dimensions == 64:
            await self._try_sync_pgvector_64(emb_row.id, embedding)
        return emb_row

    async def _try_sync_pgvector_64(self, embedding_id: UUID, vector: list[float]) -> None:
        try:
            has_col = (
                await self.db.execute(
                    text(
                        "SELECT 1 FROM information_schema.columns "
                        "WHERE table_schema='public' AND table_name='feedback_embeddings' "
                        "AND column_name='vector_64'"
                    )
                )
            ).scalar_one_or_none()
            if has_col:
                vec_literal = "[" + ",".join(f"{float(v):.6f}" for v in vector) + "]"
                await self.db.execute(
                    text(
                        "UPDATE public.feedback_embeddings "
                        "SET vector_64 = CAST(:vec AS vector) WHERE id = :id"
                    ),
                    {"vec": vec_literal, "id": embedding_id},
                )
        except Exception:
            # Keep JSONB embedding intact if pgvector column is unavailable.
            pass

    async def get_latest_analysis_for_feedback(
        self, feedback_id: UUID, project_id: UUID
    ) -> FeedbackAnalysis | None:
        result = await self.db.execute(
            select(FeedbackAnalysis)
            .join(FeedbackRecord, FeedbackRecord.id == FeedbackAnalysis.feedback_record_id)
            .where(
                FeedbackAnalysis.feedback_record_id == feedback_id,
                FeedbackRecord.project_id == project_id,
            )
            .order_by(FeedbackAnalysis.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_clusters(self, project_id: UUID, run_id: UUID) -> list[FeedbackCluster]:
        result = await self.db.execute(
            select(FeedbackCluster)
            .where(
                FeedbackCluster.project_id == project_id,
                FeedbackCluster.analysis_run_id == run_id,
            )
            .order_by(FeedbackCluster.feedback_count.desc())
        )
        return list(result.scalars().all())

    async def list_trends(self, project_id: UUID, run_id: UUID) -> list[TrendSnapshot]:
        result = await self.db.execute(
            select(TrendSnapshot)
            .where(
                TrendSnapshot.project_id == project_id,
                TrendSnapshot.analysis_run_id == run_id,
            )
            .order_by(TrendSnapshot.current_count.desc())
        )
        return list(result.scalars().all())

    def add_records(self, objs: list) -> None:
        self.db.add_all(objs)
