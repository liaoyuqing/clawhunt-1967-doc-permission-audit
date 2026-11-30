"""FastAPI dependencies: session, principal, scope, repositories.

Dependency wiring only -- no business rule lives here. Routes declare the
permission they need with `require_permission(...)`, which is the same single
`Principal.require()` decision point used everywhere else.
"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.iam.permissions import DOC_CONTRACT_VIEW
from app.iam.principal import Principal, get_current_principal
from app.repositories.audit import AuditLogRepository
from app.repositories.contracts import ContractRepository
from app.repositories.enterprises import EnterpriseRepository
from app.repositories.quotes import QuoteRepository, QuoteRuleRepository
from app.repositories.scope import DataScope


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def require_permission(permission: str):
    def _dep(principal: Principal = Depends(get_current_principal)) -> Principal:
        principal.require(permission)
        return principal

    _dep.permission = permission  # introspectable by the tests
    return _dep


def contract_scope(principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW))) -> DataScope:
    return DataScope.for_principal(principal, "contract")


def contract_repo(
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_current_principal),
) -> ContractRepository:
    return ContractRepository(session, DataScope.for_principal(principal, "contract"))


def enterprise_repo(
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_current_principal),
) -> EnterpriseRepository:
    return EnterpriseRepository(session, DataScope.for_principal(principal, "contract"))


def quote_repo(
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_current_principal),
) -> QuoteRepository:
    return QuoteRepository(session, DataScope.for_principal(principal, "quote"))


def quote_rule_repo(
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_current_principal),
) -> QuoteRuleRepository:
    return QuoteRuleRepository(session, DataScope.for_principal(principal, "quote_rule"))


def audit_repo(
    session: Session = Depends(get_session),
    principal: Principal = Depends(get_current_principal),
) -> AuditLogRepository:
    return AuditLogRepository(session, DataScope.for_principal(principal, "audit_log"))
