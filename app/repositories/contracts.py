"""Contract repository -- the ONLY place doc_contract rows are read.

Every method takes a `DataScope` and applies it; there is no method that
returns unfiltered rows. `get()` returns None both for "does not exist" and
for "exists but out of scope", so the API layer cannot accidentally leak
existence by answering 403 for one and 404 for the other.

`with_enterprise` reflects the low-level criterion: OWNED scopes reference
member_enterprise, SITE/NONE do not. It is derived from the criteria text once
per instance, never from the role name.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Contract, MemberEnterprise

from .scope import DataScope, apply_scope


def _needs_enterprise_join(scope: DataScope) -> bool:
    return any("member_enterprise" in str(c) for c in scope.contract_criteria())


class ContractRepository:
    def __init__(self, session: Session, scope: DataScope) -> None:
        self.session = session
        self.scope = scope
        self._join_enterprise = _needs_enterprise_join(scope)

    def _apply(self, q):
        crit = self.scope.contract_criteria()
        if self._join_enterprise:
            q = q.join(MemberEnterprise, Contract.enterprise_id == MemberEnterprise.id)
        return apply_scope(q, crit)

    def get(self, contract_id: str) -> Contract | None:
        q = self._apply(select(Contract).where(Contract.id == contract_id))
        return self.session.execute(q).unique().scalars().first()

    def list(self, limit: int = 50, offset: int = 0) -> list[Contract]:
        q = self._apply(select(Contract)).order_by(Contract.created_at, Contract.id).limit(limit).offset(offset)
        return list(self.session.execute(q).scalars().unique().all())

    def count(self) -> int:
        q = self._apply(select(func.count(Contract.id)))
        return int(self.session.execute(q).scalar_one())

    def add(self, contract: Contract) -> Contract:
        self.session.add(contract)
        self.session.flush()
        return contract

    def get_for_write(self, contract_id: str) -> Contract | None:
        """Same visibility rule as `get`; a write never bypasses the scope."""
        return self.get(contract_id)
