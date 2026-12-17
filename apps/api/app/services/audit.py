"""Registro de auditoría de acciones relevantes.

Solo se guardan identificadores y nombres de campos modificados, nunca valores
con datos personales ni contenido de facturas.
"""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog


def record(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID | None,  # None = acción del sistema (p. ej. el worker)
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    changes: dict[str, Any] | None = None,
) -> None:
    session.add(
        AuditLog(
            organization_id=organization_id,
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            changes=changes or {},
        )
    )
