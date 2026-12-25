import logging
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import request_id_ctx
from app.core.rate_limit import get_client_ip
from app.repositories.governance_repository import GovernanceRepository

logger = logging.getLogger(__name__)


async def record_audit_event(
    db: AsyncSession,
    *,
    organization_id: UUID,
    actor_user_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict | None = None,
    request: Request | None = None,
) -> None:
    """Append an immutable audit log entry; never break caller flow on non-critical logging errors."""
    try:
        ip_address = get_client_ip(request) if request is not None else None
        await GovernanceRepository(db).create_audit_log(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=metadata,
            ip_address=ip_address,
            request_id=request_id_ctx.get(),
        )
    except Exception:
        logger.warning("Failed to record audit event %s", action, exc_info=True)
