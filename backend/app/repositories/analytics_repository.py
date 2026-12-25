from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_intelligence import FeedbackCluster, TrendSnapshot
from app.models.analysis import AnalysisRun
from app.models.feedback import FeedbackRecord
from app.models.feedback_analysis import FeedbackAnalysis
from app.models.project import Project
from app.models.project_analysis_summary import ProjectAnalysisSummary
from app.models.recommendation import Recommendation
from app.models.recommendation_evidence import RecommendationEvidence


class AnalyticsRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_project_feedback_stats(self, project_id: UUID) -> tuple[int, float | None]:
        result = await self.db.execute(
            select(
                func.count(FeedbackRecord.id),
                func.avg(FeedbackRecord.rating),
            ).where(FeedbackRecord.project_id == project_id)
        )
        total, avg_rating = result.one()
        return int(total or 0), (round(float(avg_rating), 2) if avg_rating is not None else None)

    async def get_volume_by_day(self, project_id: UUID, limit_days: int = 30) -> list[tuple[str, int]]:
        day_expr = func.date(func.coalesce(FeedbackRecord.feedback_date, FeedbackRecord.created_at))
        result = await self.db.execute(
            select(day_expr.label("day"), func.count(FeedbackRecord.id))
            .where(FeedbackRecord.project_id == project_id)
            .group_by(day_expr)
            .order_by(day_expr.desc())
            .limit(limit_days)
        )
        rows = [(str(row[0]), int(row[1])) for row in result.all()]
        rows.reverse()
        return rows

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

    async def get_summary_for_run(
        self, project_id: UUID, run_id: UUID
    ) -> ProjectAnalysisSummary | None:
        result = await self.db.execute(
            select(ProjectAnalysisSummary).where(
                ProjectAnalysisSummary.project_id == project_id,
                ProjectAnalysisSummary.analysis_run_id == run_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_clusters_for_run(
        self, project_id: UUID, run_id: UUID
    ) -> list[FeedbackCluster]:
        result = await self.db.execute(
            select(FeedbackCluster)
            .where(
                FeedbackCluster.project_id == project_id,
                FeedbackCluster.analysis_run_id == run_id,
            )
            .order_by(FeedbackCluster.feedback_count.desc())
        )
        return list(result.scalars().all())

    async def get_trends_for_run(
        self, project_id: UUID, run_id: UUID
    ) -> list[TrendSnapshot]:
        result = await self.db.execute(
            select(TrendSnapshot)
            .where(
                TrendSnapshot.project_id == project_id,
                TrendSnapshot.analysis_run_id == run_id,
            )
            .order_by(TrendSnapshot.current_count.desc())
        )
        return list(result.scalars().all())

    async def count_open_recommendations(self, project_id: UUID) -> int:
        result = await self.db.execute(
            select(func.count(Recommendation.id)).where(
                Recommendation.project_id == project_id,
                Recommendation.status == "open",
            )
        )
        return int(result.scalar_one() or 0)

    async def list_recommendations(
        self,
        *,
        project_id: UUID,
        status_filter: str | None = None,
        priority_filter: str | None = None,
        run_id: UUID | None = None,
    ) -> list[Recommendation]:
        stmt = select(Recommendation).where(Recommendation.project_id == project_id)
        if status_filter:
            stmt = stmt.where(Recommendation.status == status_filter)
        if priority_filter:
            stmt = stmt.where(Recommendation.priority == priority_filter)
        if run_id:
            stmt = stmt.where(Recommendation.analysis_run_id == run_id)
        result = await self.db.execute(stmt.order_by(Recommendation.generated_at.desc()))
        return list(result.scalars().all())

    async def get_recommendation(
        self, recommendation_id: UUID, project_id: UUID
    ) -> Recommendation | None:
        result = await self.db.execute(
            select(Recommendation).where(
                Recommendation.id == recommendation_id,
                Recommendation.project_id == project_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_evidence_details(
        self, recommendation_id: UUID, project_id: UUID
    ) -> list[tuple[RecommendationEvidence, FeedbackRecord, FeedbackAnalysis | None]]:
        result = await self.db.execute(
            select(RecommendationEvidence, FeedbackRecord, FeedbackAnalysis)
            .join(
                FeedbackRecord,
                FeedbackRecord.id == RecommendationEvidence.feedback_record_id,
            )
            .outerjoin(
                FeedbackAnalysis,
                FeedbackAnalysis.id == RecommendationEvidence.feedback_analysis_id,
            )
            .where(
                RecommendationEvidence.recommendation_id == recommendation_id,
                FeedbackRecord.project_id == project_id,
            )
            .order_by(
                RecommendationEvidence.evidence_type.asc(),
                RecommendationEvidence.relevance_score.desc().nullslast(),
            )
        )
        return list(result.all())

    async def list_org_projects(self, organization_id: UUID) -> list[Project]:
        result = await self.db.execute(
            select(Project)
            .where(Project.organization_id == organization_id)
            .order_by(Project.created_at.desc())
        )
        return list(result.scalars().all())
