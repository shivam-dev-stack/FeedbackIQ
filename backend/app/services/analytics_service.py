from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.analytics_repository import AnalyticsRepository
from app.schemas.analytics import (
    ClusterItemResponse,
    LatestRunSummary,
    OrganizationAnalyticsResponse,
    ProjectAnalyticsResponse,
    ProjectBreakdownItem,
    RecommendationEvidenceDetail,
    RecommendationResponse,
    SentimentCounts,
    TermCount,
    TopicCount,
    TrendItemResponse,
    VolumePoint,
)
from app.services.project_service import ProjectService


class AnalyticsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = AnalyticsRepository(db)

    async def get_project_analytics(
        self, project_id: UUID, organization_id: UUID
    ) -> ProjectAnalyticsResponse:
        project = await ProjectService(self.db).get_project(project_id, organization_id)
        total_feedback, avg_rating = await self.repo.get_project_feedback_stats(project.id)
        volume_rows = await self.repo.get_volume_by_day(project.id)
        open_recs = await self.repo.count_open_recommendations(project.id)
        latest_run = await self.repo.get_latest_completed_run(project.id)

        sentiment_counts = SentimentCounts()
        sentiment_dist: dict[str, float] = {
            "positive": 0.0,
            "neutral": 0.0,
            "negative": 0.0,
            "mixed": 0.0,
        }
        top_topics: list[TopicCount] = []
        common_positives: list[TermCount] = []
        pain_points: list[TermCount] = []
        emerging_issues: list[TrendItemResponse] = []
        clusters: list[ClusterItemResponse] = []
        executive_summary: str | None = None
        analyzed_feedback = 0

        if latest_run is not None:
            summary = await self.repo.get_summary_for_run(project.id, latest_run.id)
            if summary is not None:
                analyzed_feedback = summary.total_feedback
                sentiment_counts = SentimentCounts(
                    positive=summary.positive_count,
                    neutral=summary.neutral_count,
                    negative=summary.negative_count,
                    mixed=summary.mixed_count,
                )
                sentiment_dist = dict(summary.sentiment_distribution or sentiment_dist)
                top_topics = [
                    TopicCount(topic=str(t.get("topic", "")), count=int(t.get("count", 0)))
                    for t in (summary.top_topics or [])
                ]
                common_positives = [
                    TermCount(term=str(t.get("term", "")), count=int(t.get("count", 0)))
                    for t in (summary.common_positives or [])
                ]
                pain_points = [
                    TermCount(term=str(t.get("term", "")), count=int(t.get("count", 0)))
                    for t in (summary.common_negatives or [])
                ]
                executive_summary = summary.executive_summary

            cluster_rows = await self.repo.get_clusters_for_run(project.id, latest_run.id)
            clusters = [ClusterItemResponse.model_validate(c) for c in cluster_rows]

            trend_rows = await self.repo.get_trends_for_run(project.id, latest_run.id)
            emerging_issues = [TrendItemResponse.model_validate(t) for t in trend_rows]

        return ProjectAnalyticsResponse(
            project_id=project.id,
            project_name=project.name,
            total_feedback=total_feedback,
            analyzed_feedback=analyzed_feedback,
            average_rating=avg_rating,
            open_recommendations=open_recs,
            sentiment_counts=sentiment_counts,
            sentiment_distribution=sentiment_dist,
            top_topics=top_topics,
            common_positives=common_positives,
            pain_points=pain_points,
            volume_by_day=[VolumePoint(date=d, count=c) for d, c in volume_rows],
            emerging_issues=emerging_issues,
            clusters=clusters,
            executive_summary=executive_summary,
            summary_is_model_generated=executive_summary is not None,
            latest_run=LatestRunSummary.model_validate(latest_run) if latest_run else None,
        )

    async def get_organization_analytics(
        self, organization_id: UUID
    ) -> OrganizationAnalyticsResponse:
        projects = await self.repo.list_org_projects(organization_id)
        total_feedback = 0
        analyzed_feedback = 0
        open_recs = 0
        pos = neu = neg = mix = 0
        weighted_rating_sum = 0.0
        rated_weight = 0
        breakdown: list[ProjectBreakdownItem] = []

        for project in projects:
            p_total, p_avg = await self.repo.get_project_feedback_stats(project.id)
            p_open = await self.repo.count_open_recommendations(project.id)
            total_feedback += p_total
            open_recs += p_open
            if p_avg is not None and p_total > 0:
                weighted_rating_sum += p_avg * p_total
                rated_weight += p_total

            latest_run = await self.repo.get_latest_completed_run(project.id)
            if latest_run is not None:
                summary = await self.repo.get_summary_for_run(project.id, latest_run.id)
                if summary is not None:
                    analyzed_feedback += summary.total_feedback
                    pos += summary.positive_count
                    neu += summary.neutral_count
                    neg += summary.negative_count
                    mix += summary.mixed_count

            breakdown.append(
                ProjectBreakdownItem(
                    project_id=project.id,
                    project_name=project.name,
                    total_feedback=p_total,
                    average_rating=p_avg,
                    open_recommendations=p_open,
                )
            )

        org_avg_rating = (
            round(weighted_rating_sum / rated_weight, 2) if rated_weight > 0 else None
        )
        return OrganizationAnalyticsResponse(
            organization_id=organization_id,
            project_count=len(projects),
            total_feedback=total_feedback,
            analyzed_feedback=analyzed_feedback,
            average_rating=org_avg_rating,
            open_recommendations=open_recs,
            sentiment_counts=SentimentCounts(
                positive=pos, neutral=neu, negative=neg, mixed=mix
            ),
            projects=breakdown,
        )

    async def list_recommendations(
        self,
        *,
        project_id: UUID,
        organization_id: UUID,
        status_filter: str | None = None,
        priority_filter: str | None = None,
        run_id: UUID | None = None,
    ) -> list[RecommendationResponse]:
        await ProjectService(self.db).get_project(project_id, organization_id)
        rows = await self.repo.list_recommendations(
            project_id=project_id,
            status_filter=status_filter,
            priority_filter=priority_filter,
            run_id=run_id,
        )
        return [RecommendationResponse.model_validate(r) for r in rows]

    async def get_recommendation_with_evidence(
        self,
        *,
        recommendation_id: UUID,
        project_id: UUID,
        organization_id: UUID,
    ) -> RecommendationResponse:
        await ProjectService(self.db).get_project(project_id, organization_id)
        rec = await self.repo.get_recommendation(recommendation_id, project_id)
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recommendation not found",
            )
        evidence_rows = await self.repo.get_evidence_details(rec.id, project_id)
        details = [
            RecommendationEvidenceDetail(
                id=ev.id,
                feedback_record_id=fb.id,
                evidence_type=ev.evidence_type,
                relevance_score=float(ev.relevance_score) if ev.relevance_score is not None else None,
                rationale=ev.rationale,
                feedback_text=fb.feedback_text,
                source_type=fb.source_type,
                customer_name=fb.customer_name,
                external_id=fb.external_id,
                rating=float(fb.rating) if fb.rating is not None else None,
                feedback_date=fb.feedback_date,
                sentiment=fa.sentiment if fa else None,
                sentiment_score=float(fa.sentiment_score) if (fa and fa.sentiment_score is not None) else None,
                language=fa.language if fa else None,
                pii_detected=bool(fa.pii_detected) if fa else False,
                prompt_injection_flagged=bool(fa.prompt_injection_flagged) if fa else False,
            )
            for ev, fb, fa in evidence_rows
        ]
        response = RecommendationResponse.model_validate(rec)
        response.evidence = details
        return response

    async def update_recommendation_status(
        self,
        *,
        recommendation_id: UUID,
        project_id: UUID,
        organization_id: UUID,
        new_status: str,
    ) -> RecommendationResponse:
        await ProjectService(self.db).get_project(project_id, organization_id)
        rec = await self.repo.get_recommendation(recommendation_id, project_id)
        if rec is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recommendation not found",
            )
        rec.status = new_status
        await self.db.commit()
        await self.db.refresh(rec)
        return RecommendationResponse.model_validate(rec)
