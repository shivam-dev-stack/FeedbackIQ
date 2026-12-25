"""Phase 4 analytics, organization roll-up, and recommendation evidence tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.services.analytics_service import AnalyticsService


@pytest.mark.asyncio
async def test_project_analytics_handles_no_analysis_run_without_fake_data():
    org_id = uuid4()
    proj_id = uuid4()
    project = SimpleNamespace(id=proj_id, organization_id=org_id, name="Empty Project")

    db = MagicMock()
    svc = AnalyticsService(db)
    svc.repo = MagicMock()
    svc.repo.get_project_feedback_stats = AsyncMock(return_value=(0, None))
    svc.repo.get_volume_by_day = AsyncMock(return_value=[])
    svc.repo.count_open_recommendations = AsyncMock(return_value=0)
    svc.repo.get_latest_completed_run = AsyncMock(return_value=None)

    from unittest.mock import patch

    with patch("app.services.analytics_service.ProjectService") as proj_svc_cls:
        proj_svc_cls.return_value.get_project = AsyncMock(return_value=project)
        res = await svc.get_project_analytics(proj_id, org_id)

    assert res.total_feedback == 0
    assert res.analyzed_feedback == 0
    assert res.average_rating is None
    assert res.executive_summary is None
    assert res.summary_is_model_generated is False
    assert res.latest_run is None
    assert res.clusters == []
    assert res.emerging_issues == []


@pytest.mark.asyncio
async def test_org_analytics_computes_weighted_average_rating():
    org_id = uuid4()
    p1 = SimpleNamespace(id=uuid4(), name="Proj 1")
    p2 = SimpleNamespace(id=uuid4(), name="Proj 2")

    db = MagicMock()
    svc = AnalyticsService(db)
    svc.repo = MagicMock()
    svc.repo.list_org_projects = AsyncMock(return_value=[p1, p2])
    svc.repo.get_project_feedback_stats = AsyncMock(side_effect=[(10, 4.0), (30, 2.0)])
    svc.repo.count_open_recommendations = AsyncMock(side_effect=[2, 3])
    svc.repo.get_latest_completed_run = AsyncMock(return_value=None)

    res = await svc.get_organization_analytics(org_id)
    assert res.project_count == 2
    assert res.total_feedback == 40
    assert res.open_recommendations == 5
    # Weighted: (10*4 + 30*2) / 40 = 2.5
    assert res.average_rating == 2.5


@pytest.mark.asyncio
async def test_recommendation_detail_returns_404_when_missing_or_cross_tenant():
    org_id = uuid4()
    proj_id = uuid4()
    project = SimpleNamespace(id=proj_id, organization_id=org_id, name="Proj")

    db = MagicMock()
    svc = AnalyticsService(db)
    svc.repo = MagicMock()
    svc.repo.get_recommendation = AsyncMock(return_value=None)

    from unittest.mock import patch

    with patch("app.services.analytics_service.ProjectService") as proj_svc_cls:
        proj_svc_cls.return_value.get_project = AsyncMock(return_value=project)
        with pytest.raises(HTTPException) as exc_info:
            await svc.get_recommendation_with_evidence(
                recommendation_id=uuid4(),
                project_id=proj_id,
                organization_id=org_id,
            )
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_recommendation_status_update_persists_new_status():
    now = datetime.now(timezone.utc)
    org_id = uuid4()
    proj_id = uuid4()
    rec_id = uuid4()
    run_id = uuid4()
    project = SimpleNamespace(id=proj_id, organization_id=org_id, name="Proj")
    rec = SimpleNamespace(
        id=rec_id,
        project_id=proj_id,
        analysis_run_id=run_id,
        title="Fix latency",
        description="Desc",
        category="performance",
        priority="high",
        status="open",
        impact_estimation="Observed in 3 of 5 records (60.0%).",
        confidence_score=0.52,
        evidence_count=3,
        is_model_generated=True,
        generated_at=now,
        updated_at=now,
    )

    db = MagicMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()

    svc = AnalyticsService(db)
    svc.repo = MagicMock()
    svc.repo.get_recommendation = AsyncMock(return_value=rec)

    from unittest.mock import patch

    with patch("app.services.analytics_service.ProjectService") as proj_svc_cls:
        proj_svc_cls.return_value.get_project = AsyncMock(return_value=project)
        updated = await svc.update_recommendation_status(
            recommendation_id=rec_id,
            project_id=proj_id,
            organization_id=org_id,
            new_status="accepted",
        )
    assert updated.status == "accepted"
    db.commit.assert_awaited_once()
