import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class FeedbackRecord(Base):
    __tablename__ = "feedback_records"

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

    document_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
    )

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    source_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="document",
        server_default="document",
    )

    row_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    external_id: Mapped[str | None] = mapped_column(
        String(255),
    )

    feedback_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    content_hash: Mapped[str | None] = mapped_column(
        String(64),
    )

    customer_id: Mapped[str | None] = mapped_column(
        String(255),
    )

    customer_name: Mapped[str | None] = mapped_column(
        String(255),
    )

    rating: Mapped[float | None] = mapped_column(
        Numeric(3, 2),
    )

    feedback_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
    )

    metadata_: Mapped[dict] = mapped_column(
        "metadata",
        JSONB,
        nullable=False,
        default=dict,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "source_type IN ('document', 'manual', 'api')",
            name="feedback_records_source_type_check",
        ),
        UniqueConstraint(
            "document_id",
            "row_number",
            name="feedback_records_document_id_row_number_key",
        ),
        Index("idx_feedback_records_organization_id", "organization_id"),
        Index("idx_feedback_records_project_id", "project_id"),
        Index("idx_feedback_records_source_type", "source_type"),
        Index("idx_feedback_records_project_created_at", "project_id", created_at.desc()),
        Index(
            "uq_feedback_records_project_content_hash",
            "project_id",
            "content_hash",
            unique=True,
            postgresql_where=text("content_hash IS NOT NULL"),
        ),
        Index("idx_feedback_records_document_id", "document_id"),
        Index("idx_feedback_records_external_id", "external_id"),
    )
