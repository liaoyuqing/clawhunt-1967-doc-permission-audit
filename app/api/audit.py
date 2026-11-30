"""Audit log read endpoint and the masked export endpoint.

GET /api/doc/audit-logs is restricted to 站点负责人 and 系统管理员 (both hold
`can_read_audit`), and its rows are scope-filtered by the repository. The
export endpoint is the second consumer of the single mask implementation.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.context import audit_meta
from app.deps import audit_repo, contract_repo, enterprise_repo, get_session, require_permission
from app.iam.permissions import Action, DOC_CONTRACT_CONFIRM, DOC_CONTRACT_VIEW
from app.iam.roles import ROLES
from app.iam.principal import Principal, get_current_principal
from app.repositories.audit import AuditLogRepository
from app.repositories.contracts import ContractRepository
from app.repositories.enterprises import EnterpriseRepository
from app.services.audit import AuditWriter
from app.services.documents import enterprise_public_row
from app.services.masking import mask_uscc

router = APIRouter(prefix="/api/doc", tags=["audit"])


def require_audit_reader(principal: Principal = Depends(get_current_principal)) -> Principal:

    if not ROLES[principal.role].can_read_audit:
        raise HTTPException(status_code=403, detail="permission denied")
    return principal


DEFAULT_USER_AGENT = "doc-audit-test"


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    target_id: str | None = Query(default=None),
    principal: Principal = Depends(require_audit_reader),
    repo: AuditLogRepository = Depends(audit_repo),
) -> dict[str, Any]:
    rows = repo.list(limit=limit, offset=offset, action=action, target_id=target_id)
    return {
        "items": [
            {
                "id": r.id,
                "actor": r.actor,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "ip": r.ip,
                "user_agent": r.user_agent,
                "before_hash": r.before_hash,
                "after_hash": r.after_hash,
                "at": r.at.isoformat() if r.at else None,
            }
            for r in rows
        ],
        "count": len(rows),
    }


@router.get("/exports/enterprises.csv")
def export_enterprises(
    request: Request,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW)),
    contracts: ContractRepository = Depends(contract_repo),
    enterprises: EnterpriseRepository = Depends(enterprise_repo),
    session: Session = Depends(get_session),
    audit: AuditLogRepository = Depends(audit_repo),
) -> StreamingResponse:
    lines = ["id,name,uscc,site_id,owner_id"]
    for e in enterprises.list(limit=10000):
        row = enterprise_public_row(e)
        lines.append(",".join([str(row["id"]), row["name"].replace(",", " "), row["uscc"], str(row["site_id"]), str(row["owner_id"])]))
    body = "\n".join(lines) + "\n"
    AuditWriter(session).record(
        actor=principal.user_id,
        action=Action.EXPORT.value,
        target_type="enterprise_export",
        target_id=principal.site_id,
        org_id=principal.org_id,
        site_id=principal.site_id,
        before=None,
        after={"rows": len(lines) - 1},
        fields=("rows",),
        **audit_meta(request),
    )
    return StreamingResponse(iter([body]), media_type="text/csv; charset=utf-8")


__all__ = ["router", "require_audit_reader", "DOC_CONTRACT_CONFIRM", "mask_uscc"]
