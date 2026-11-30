"""Repository-level data scope.

`DataScope` is built from the authenticated principal and applied inside the
repository queries themselves (`criteria` returns SQLAlchemy criterion
expressions). Routes never filter: they resolve a permission, hand the scope
down, and every read path -- list, detail, export, existence check -- funnels
through the same `apply_scope()` call. A caller that talks to the repository
directly still gets filtered rows, which is what the reverse tests assert.

Scopes:

  none  -> a criterion that is always false (no rows can ever match)
  owned -> member_enterprise.owner_id == principal.user_id (AND org)
  site  -> site_id == principal.site_id (AND org)
  org   -> org_id == principal.org_id

Multi-tenancy (org_id) is always ANDed in, even for the widest scope.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import false

from app.iam.permissions import Scope
from app.iam.principal import Principal
from app.models import Contract, DocAuditLog, MemberEnterprise, Quote, QuoteRule


@dataclass(frozen=True)
class DataScope:
    user_id: str
    org_id: str
    site_id: str
    scope: Scope

    @classmethod
    def for_principal(cls, principal: Principal, resource: str) -> "DataScope":
        return cls(
            user_id=principal.user_id,
            org_id=principal.org_id,
            site_id=principal.site_id,
            scope=principal.scope_for_resource(resource),
        )

    @property
    def is_empty(self) -> bool:
        return self.scope is Scope.NONE

    # -- criteria ---------------------------------------------------------
    def contract_criteria(self):
        """doc_contract joined with member_enterprise (owner lives on the enterprise)."""
        if self.scope is Scope.NONE:
            return [false()]
        if self.scope is Scope.ORG:
            return [Contract.org_id == self.org_id]
        if self.scope is Scope.SITE:
            return [Contract.org_id == self.org_id, Contract.site_id == self.site_id]
        # OWNED
        return [
            Contract.org_id == self.org_id,
            Contract.enterprise_id == MemberEnterprise.id,
            MemberEnterprise.owner_id == self.user_id,
        ]

    def quote_criteria(self):
        if self.scope is Scope.NONE:
            return [false()]
        if self.scope is Scope.ORG:
            return [Quote.org_id == self.org_id]
        if self.scope is Scope.SITE:
            return [Quote.org_id == self.org_id, Quote.site_id == self.site_id]
        return [
            Quote.org_id == self.org_id,
            Quote.enterprise_id == MemberEnterprise.id,
            MemberEnterprise.owner_id == self.user_id,
        ]

    def quote_rule_criteria(self):
        if self.scope is Scope.NONE:
            return [false()]
        if self.scope is Scope.SITE:
            return [QuoteRule.org_id == self.org_id, QuoteRule.site_id == self.site_id]
        return [QuoteRule.org_id == self.org_id]

    def enterprise_criteria(self):
        """Member enterprise visibility follows the caller's contract rules."""
        if self.scope is Scope.NONE:
            return [false()]
        if self.scope is Scope.SITE:
            return [MemberEnterprise.org_id == self.org_id, MemberEnterprise.site_id == self.site_id]
        if self.scope is Scope.OWNED:
            return [MemberEnterprise.org_id == self.org_id, MemberEnterprise.owner_id == self.user_id]
        return [MemberEnterprise.org_id == self.org_id]

    def audit_criteria(self):
        """doc_audit_log scope: site -> own site, org -> every site of the org.

        The audit table carries no enterprise, so the OWNED rule does not apply
        -- an audit reader is either a site lead (site) or an administrator
        (org), and NONE yields no rows.
        """
        if self.scope is Scope.NONE:
            return [false()]
        if self.scope is Scope.SITE:
            return [DocAuditLog.org_id == self.org_id, DocAuditLog.site_id == self.site_id]
        return [DocAuditLog.org_id == self.org_id]

    def owned_only(self) -> bool:
        return self.scope is Scope.OWNED


def apply_scope(query, criteria):
    """Every repository read ends here -- there is no unfiltered escape hatch."""
    return query.where(*criteria)
