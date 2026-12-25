"""Audit service for recording immutable sensitive-action events."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import correlation_id_ctx, redact_sensitive
from app.modules.audit.models import AuditLog


def record_audit_event(
    db: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | str | None = None,
    actor_id: uuid.UUID | None = None,
    before_data: dict[str, Any] | None = None,
    after_data: dict[str, Any] | None = None,
    reason: str | None = None,
) -> AuditLog:
    """Append an audit entry inside the caller's database transaction.

    Automatically redacts sensitive keys and captures the current request correlation ID.
    """
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        before_data=redact_sensitive(before_data) if before_data is not None else None,
        after_data=redact_sensitive(after_data) if after_data is not None else None,
        reason=reason,
        correlation_id=correlation_id_ctx.get(),
    )
    db.add(entry)
    return entry
