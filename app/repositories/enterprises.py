"""Member enterprise repository (supplies the ownership used by OWNED scope)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import MemberEnterprise

from .scope import DataScope, apply_scope


class EnterpriseRepository:
    def __init__(self, session: Session, scope: DataScope) -> None:
        self.session = session
        self.scope = scope

    def get(self, enterprise_id: str) -> MemberEnterprise | None:
        q = apply_scope(
            select(MemberEnterprise).where(MemberEnterprise.id == enterprise_id),
            self.scope.enterprise_criteria(),
        )
        return self.session.execute(q).scalars().first()

    def list(self, limit: int = 50, offset: int = 0) -> list[MemberEnterprise]:
        q = apply_scope(select(MemberEnterprise), self.scope.enterprise_criteria())
        q = q.order_by(MemberEnterprise.name, MemberEnterprise.id).limit(limit).offset(offset)
        return list(self.session.execute(q).scalars().all())

    def count(self) -> int:
        q = apply_scope(select(func.count(MemberEnterprise.id)), self.scope.enterprise_criteria())
        return int(self.session.execute(q).scalar_one())

    def owned_by(self, owner_id: str) -> list[MemberEnterprise]:
        q = apply_scope(select(MemberEnterprise), self.scope.enterprise_criteria())
        q = q.where(MemberEnterprise.owner_id == owner_id)
        return list(self.session.execute(q).scalars().all())
