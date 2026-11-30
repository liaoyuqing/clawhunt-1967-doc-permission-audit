"""Quote repository and quote-rule repository, both scope-filtered."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import MemberEnterprise, Quote, QuoteRule

from .scope import DataScope, apply_scope


class QuoteRepository:
    def __init__(self, session: Session, scope: DataScope) -> None:
        self.session = session
        self.scope = scope
        self._join_enterprise = any("member_enterprise" in str(c) for c in scope.quote_criteria())

    def _apply(self, q):
        crit = self.scope.quote_criteria()
        if self._join_enterprise:
            q = q.join(MemberEnterprise, Quote.enterprise_id == MemberEnterprise.id)
        return apply_scope(q, crit)

    def get(self, quote_id: str) -> Quote | None:
        return self.session.execute(self._apply(select(Quote).where(Quote.id == quote_id))).unique().scalars().first()

    def list(self, limit: int = 50, offset: int = 0) -> list[Quote]:
        q = self._apply(select(Quote)).order_by(Quote.created_at, Quote.id).limit(limit).offset(offset)
        return list(self.session.execute(q).scalars().unique().all())

    def add(self, quote: Quote) -> Quote:
        self.session.add(quote)
        self.session.flush()
        return quote

    def get_for_write(self, quote_id: str) -> Quote | None:
        return self.get(quote_id)


class QuoteRuleRepository:
    def __init__(self, session: Session, scope: DataScope) -> None:
        self.session = session
        self.scope = scope

    def list(self) -> list[QuoteRule]:
        q = apply_scope(select(QuoteRule), self.scope.quote_rule_criteria()).order_by(QuoteRule.rule_key)
        return list(self.session.execute(q).scalars().all())

    def upsert(self, org_id: str, site_id: str, actor: str, rule_key: str, rule_value: str) -> QuoteRule:
        q = apply_scope(select(QuoteRule), self.scope.quote_rule_criteria()).where(QuoteRule.rule_key == rule_key)
        row = self.session.execute(q).scalars().first()
        if row is None:
            row = QuoteRule(
                org_id=org_id,
                site_id=site_id,
                created_by=actor,
                rule_key=rule_key,
                rule_value=rule_value,
                enabled=1,
            )
            self.session.add(row)
        else:
            row.rule_value = rule_value
        self.session.flush()
        return row
