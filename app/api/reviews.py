"""Review assignment queue (doc.review.assign), scope-filtered like contracts."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from app.deps import contract_repo, require_permission
from app.iam.permissions import DOC_REVIEW_ASSIGN
from app.iam.principal import Principal
from app.repositories.contracts import ContractRepository

router = APIRouter(prefix="/api/doc", tags=["review"])


@router.get("/review-queue")
def review_queue(
    principal: Principal = Depends(require_permission(DOC_REVIEW_ASSIGN)),
    repo: ContractRepository = Depends(contract_repo),
) -> dict[str, Any]:
    rows = repo.list(limit=200)
    return {"items": [{"contract_id": c.id, "status": c.status, "site_id": c.site_id} for c in rows]}
