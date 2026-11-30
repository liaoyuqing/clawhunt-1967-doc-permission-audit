"""Contract endpoints.

Routes do three things only: declare the permission they need, call the
service, shape the response. Data filtering is in the repository, masking is
in app/services/masking.py -- neither is re-implemented here.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.context import audit_meta
from app.deps import (
    contract_repo,
    enterprise_repo,
    get_session,
    quote_repo,
    require_permission,
)
from app.iam.permissions import (
    Action,
    DOC_CONTRACT_CONFIRM,
    DOC_CONTRACT_REVIEW,
    DOC_CONTRACT_UPLOAD,
    DOC_CONTRACT_VIEW,
    DOC_REVIEW_ASSIGN,
    DOC_QUOTE_APPROVE,
    DOC_QUOTE_CREATE,
)
from app.iam.principal import Principal, get_current_principal
from app.models import Contract, new_uuid
from app.repositories.contracts import ContractRepository
from app.repositories.enterprises import EnterpriseRepository
from app.repositories.quotes import QuoteRepository
from app.services.audit import AuditWriter
from app.services.documents import ContractService, QuoteService, contract_not_found, enterprise_public_row
from app.services.hashing import snapshot
from app.services.masking import mask_uscc

router = APIRouter(prefix="/api/doc", tags=["doc"])


class ContractCreate(BaseModel):
    enterprise_id: str
    title: str = Field(min_length=1, max_length=200)
    amount_cents: int = Field(ge=0)
    body_text: str = ""
    original_object_key: str | None = None


class FieldUpdate(BaseModel):
    field: Literal["title", "amount_cents", "status", "body_text", "original_object_key"]
    value: Any


def _contract_detail(c: Contract) -> dict[str, Any]:
    return {
        "id": c.id,
        "title": c.title,
        "amount_cents": c.amount_cents,
        "status": c.status,
        "enterprise_id": c.enterprise_id,
        "site_id": c.site_id,
        "body_text": c.body_text,
        "original_object_key": c.original_object_key,
    }


def _contract_list_item(c: Contract) -> dict[str, Any]:
    # List projection deliberately omits body_text and the object key.
    return {
        "id": c.id,
        "title": c.title,
        "amount_cents": c.amount_cents,
        "status": c.status,
        "enterprise_id": c.enterprise_id,
        "site_id": c.site_id,
    }


# ------------------------------------------------------------------------ lists
@router.get("/contracts")
def list_contracts(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW)),
    repo: ContractRepository = Depends(contract_repo),
) -> dict[str, Any]:
    rows = repo.list(limit=limit, offset=offset)
    return {"items": [_contract_list_item(c) for c in rows], "count": repo.count()}


@router.get("/contracts/{contract_id}")
def get_contract(
    contract_id: str,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = ContractService(repo, principal, AuditWriter(session))
    return _contract_detail(svc.require_visible(contract_id))


@router.get("/enterprises")
def list_enterprises(
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW)),
    repo: EnterpriseRepository = Depends(enterprise_repo),
) -> dict[str, Any]:
    rows = repo.list(limit=limit)
    return {"items": [enterprise_public_row(e) for e in rows], "count": repo.count()}


# ----------------------------------------------------------------------- writes
@router.post("/contracts", status_code=201)
def create_contract(
    payload: ContractCreate,
    request: Request,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_UPLOAD)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    # The uploader may only file a contract for an enterprise they can see;
    # anything else is indistinguishable from a non-existent enterprise.
    enter = enterprise_repo(session, principal).get(payload.enterprise_id)
    if enter is None:
        raise contract_not_found()
    contract = Contract(
        id=new_uuid(),
        org_id=principal.org_id,
        site_id=enter.site_id,
        created_by=principal.user_id,
        enterprise_id=enter.id,
        title=payload.title,
        amount_cents=payload.amount_cents,
        body_text=payload.body_text,
        original_object_key=payload.original_object_key,
        status="draft",
    )
    repo.add(contract)
    AuditWriter(session).record(
        actor=principal.user_id,
        action=Action.UPLOAD.value,
        target_type="contract",
        target_id=contract.id,
        org_id=contract.org_id,
        site_id=contract.site_id,
        before=None,
        after=snapshot(contract),
        **audit_meta(request),
    )
    return _contract_detail(contract)


@router.patch("/contracts/{contract_id}")
def update_contract_field(
    contract_id: str,
    payload: FieldUpdate,
    request: Request,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_REVIEW)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = ContractService(repo, principal, AuditWriter(session))
    contract = svc.update_field(contract_id, payload.field, payload.value, audit_meta(request))
    return _contract_detail(contract)


@router.post("/contracts/{contract_id}/assign-review")
def assign_review(
    contract_id: str,
    request: Request,
    payload: dict[str, Any] | None = None,
    principal: Principal = Depends(require_permission(DOC_REVIEW_ASSIGN)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = ContractService(repo, principal, AuditWriter(session))
    contract = svc.require_visible(contract_id)
    reviewer = (payload or {}).get("reviewer_id") or principal.user_id
    return {"contract_id": contract.id, "assigned_to": reviewer, "site_id": contract.site_id}


@router.post("/contracts/{contract_id}/confirm")
def confirm_contract(
    contract_id: str,
    request: Request,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_CONFIRM)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = ContractService(repo, principal, AuditWriter(session))
    return _contract_detail(svc.confirm(contract_id, audit_meta(request)))


@router.post("/contracts/{contract_id}/reject")
def reject_contract(
    contract_id: str,
    request: Request,
    payload: dict[str, Any] | None = None,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_REVIEW)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = ContractService(repo, principal, AuditWriter(session))
    return _contract_detail(svc.reject(contract_id, (payload or {}).get("reason", ""), audit_meta(request)))


@router.post("/contracts/{contract_id}/download-url")
def issue_download_url(
    contract_id: str,
    request: Request,
    principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW)),
    repo: ContractRepository = Depends(contract_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = ContractService(repo, principal, AuditWriter(session))
    url = svc.issue_download_url(contract_id, audit_meta(request))
    return {"url": url}


# ----------------------------------------------------------------------- quotes
@router.get("/quotes")
def list_quotes(
    principal: Principal = Depends(require_permission(DOC_CONTRACT_VIEW)),
    repo: QuoteRepository = Depends(quote_repo),
) -> dict[str, Any]:
    return {"items": [{"id": q.id, "title": q.title, "total_cents": q.total_cents, "status": q.status} for q in repo.list()]}


@router.post("/quotes", status_code=201)
def create_quote(
    payload: dict[str, Any],
    request: Request,
    principal: Principal = Depends(require_permission(DOC_QUOTE_CREATE)),
    repo: QuoteRepository = Depends(quote_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    from app.models import Quote

    enter = enterprise_repo(session, principal).get(str(payload.get("enterprise_id", "")))
    if enter is None:
        raise contract_not_found()
    quote = Quote(
        id=new_uuid(),
        org_id=principal.org_id,
        site_id=enter.site_id,
        created_by=principal.user_id,
        enterprise_id=enter.id,
        contract_id=payload.get("contract_id"),
        title=str(payload.get("title", "")),
        total_cents=int(payload.get("total_cents", 0)),
        status="draft",
    )
    repo.add(quote)
    return {"id": quote.id, "title": quote.title, "total_cents": quote.total_cents}


@router.post("/quotes/{quote_id}/approve")
def approve_quote(
    quote_id: str,
    request: Request,
    principal: Principal = Depends(require_permission(DOC_QUOTE_APPROVE)),
    repo: QuoteRepository = Depends(quote_repo),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    svc = QuoteService(repo, principal, AuditWriter(session))
    q = svc.approve(quote_id, audit_meta(request))
    return {"id": q.id, "status": q.status}
