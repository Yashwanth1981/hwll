from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.security_event import SecurityEvent


class AuditService:
    @staticmethod
    async def log_audit(
        db: AsyncSession,
        action: str,
        entity_type: str,
        user_id: int | None = None,
        entity_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        log_entry = AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            log_metadata=metadata,
        )
        db.add(log_entry)
        await db.flush()
        return log_entry

    @staticmethod
    async def log_security_event(
        db: AsyncSession,
        user_id: int,
        event_type: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> SecurityEvent:
        event = SecurityEvent(
            user_id=user_id,
            event_type=event_type,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(event)
        await db.flush()
        return event


audit_service = AuditService()
