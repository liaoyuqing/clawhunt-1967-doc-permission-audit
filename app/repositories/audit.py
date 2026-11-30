"""Audit log repository: INSERT + SELECT only.

There is intentionally no update()/delete()/purge() method here and no ORM
cascade that could touch the rows -- the table is append-only at the database
level as well (see app/db_objects.py).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DocAuditLog

from .scope import DataScope, apply_scope


class AuditLogRepository:
    def __init__(self, session: Session, scope: DataScope) -> None:
        self.session = session
        self.scope = scope

    def append(self, row: DocAuditLog) -> DocAuditLog:
        if row.org_id != self.scope.org_id:
            raise ValueError("audit row outside the actor's organisation")
        self.session.add(row)
        self.session.flush()
        return row

    def list(self, limit: int = 100, offset: int = 0, action: str | None = None, target_id: str | None = None):
        crit = [DocAuditLog.org_id == self.scope.org_id, DocAuditLog.site_id == self.scope.site_id]
        q = apply_scope(select(DocAuditLog), crit)
        if action:
            q = q.where(DocAuditLog.action == action)
        if target_id:
            q = q.where(DocAuditLog.target_id == target_id)
        q = q.order_by(DocAuditLog.at.desc(), DocAuditLog.id.desc()).limit(limit).offset(offset)
        return list(self.session.execute(q).scalars().all())
