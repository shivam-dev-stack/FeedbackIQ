import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class OrganizationAIPolicy(Base):
    __tablename__ = "organization_ai_policies"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        primary_key=True,
    )

    allow_external_ai: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    allowed_providers: Mapped[list] = mapped_column(
        JSONB,
        nullable=False,
        default=lambda: ["local"],
        server_default='["local"]',
    )

    redact_pii_before_external: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    retain_raw_output: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class FeedbackEmbedding(Base):
    __tablename__ = "feedback_embeddings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )

    feedback_record_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("feedback_records.id", ondelete="CASCADE"),
        nullable=False,
    )

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    embedding: Mapped[list] = mapped_column(JSONB, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint("dimensions > 0", name="feedback_embeddings_dimensions_check"),
        UniqueConstraint(
            "feedback_record_id",
            "provider",
            "model_name",
            name="feedback_embeddings_record_provider_model_key",
        ),
        Index("idx_feedback_embeddings_project_id", "project_id"),
        Index("idx_feedback_embeddings_record_id", "feedback_record_id"),
    )


class FeedbackCluster(Base):
    __tablename__ = "feedback_clusters"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )

    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        nullable=False,
    )

    label: Mapped[str] = mapped_column(String(200), nullable=False)
    keywords: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    feedback_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sentiment_counts: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    avg_sentiment_score: Mapped[float | None] = mapped_column(Numeric(5, 4))
    representative_feedback_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        Index("idx_feedback_clusters_project_id", "project_id"),
        Index("idx_feedback_clusters_run_id", "analysis_run_id"),
    )


class TrendSnapshot(Base):
    __tablename__ = "trend_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )

    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        nullable=False,
    )

    topic: Mapped[str] = mapped_column(String(150), nullable=False)
    window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    previous_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delta_ratio: Mapped[float | None] = mapped_column(Numeric(8, 4))
    direction: Mapped[str] = mapped_column(String(20), nullable=False)
    negative_share: Mapped[float | None] = mapped_column(Numeric(5, 4))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "direction IN ('rising', 'falling', 'stable', 'new')",
            name="trend_snapshots_direction_check",
        ),
        CheckConstraint(
            "negative_share IS NULL OR (negative_share >= 0 AND negative_share <= 1)",
            name="trend_snapshots_negative_share_check",
        ),
        Index("idx_trend_snapshots_project_id", "project_id"),
        Index("idx_trend_snapshots_run_id", "analysis_run_id"),
    )
