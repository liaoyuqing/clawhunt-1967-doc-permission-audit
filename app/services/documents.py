"""Document service: the orchestration the routes call.

Kept separate from the routes so that the audit trail is written in exactly
one place per action and so the routes stay thin (permission -> service ->
response). Every mutating method takes the principal for audit attribution.
"""

from __future__ import annotations

from fastapi import HTTPException

from app.iam.permissions import Action
from app.iam.principal import Principal
from app.models import Contract, Quote
from app.repositories.contracts import ContractRepository
from app.repositories.quotes import QuoteRepository
from app.services.audit import AuditWriter, snapshot_contract
from app.services.hashing import HASH_FIELDS
from app.services.masking import mask_uscc

NOT_FOUND = "resource not found"


def contract_not_found() -> HTTPException:
    """The one response for both absent and out-of-scope contracts."""
    return HTTPException(status_code=404, detail=NOT_FOUND)


class ContractService:
    def __init__(self, repo: ContractRepository, principal: Principal, audit: AuditWriter) -> None:
        self.repo = repo
        self.principal = principal
        self.audit = audit

    def require_visible(self, contract_id: str) -> Contract:
        contract = self.repo.get(contract_id)
        if contract is None:
            raise contract_not_found()
        return contract

    def list_for_export(self) -> list[dict[str, object]]:
        rows = []
        for c in self.repo.list(limit=10000):
            rows.append(
                {
                    "id": c.id,
                    "title": c.title,
                    "amount_cents": c.amount_cents,
                    "status": c.status,
                    "site_id": c.site_id,
                }
            )
        return rows

    def update_field(self, contract_id: str, field: str, value, meta: dict[str, str]) -> Contract:
        contract = self.require_visible(contract_id)
        if field not in HASH_FIELDS:
            raise HTTPException(status_code=422, detail="field not editable")
        before = snapshot_contract(contract)
        setattr(contract, field, value)
        self.repo.session.flush()
        after = snapshot_contract(contract)
        self.audit.record(
            actor=self.principal.user_id,
            action=Action.UPDATE_FIELD.value,
            target_type="contract",
            target_id=contract.id,
            org_id=contract.org_id,
            site_id=contract.site_id,
            before=before,
            after=after,
            **meta,
        )
        return contract

    def confirm(self, contract_id: str, meta: dict[str, str]) -> Contract:
        contract = self.require_visible(contract_id)
        before = snapshot_contract(contract)
        contract.status = "confirmed"
        self.repo.session.flush()
        self.audit.record(
            actor=self.principal.user_id,
            action=Action.CONFIRM.value,
            target_type="contract",
            target_id=contract.id,
            org_id=contract.org_id,
            site_id=contract.site_id,
            before=before,
            after=snapshot_contract(contract),
            **meta,
        )
        return contract

    def reject(self, contract_id: str, reason: str, meta: dict[str, str]) -> Contract:
        contract = self.require_visible(contract_id)
        before = snapshot_contract(contract)
        contract.status = "rejected"
        self.repo.session.flush()
        self.audit.record(
            actor=self.principal.user_id,
            action=Action.REJECT.value,
            target_type="contract",
            target_id=contract.id,
            org_id=contract.org_id,
            site_id=contract.site_id,
            before=before,
            after=snapshot_contract(contract),
            **meta,
        )
        return contract

    def issue_download_url(self, contract_id: str, meta: dict[str, str]) -> str:
        contract = self.require_visible(contract_id)
        self.audit.record(
            actor=self.principal.user_id,
            action=Action.ISSUE_DOWNLOAD_URL.value,
            target_type="contract",
            target_id=contract.id,
            org_id=contract.org_id,
            site_id=contract.site_id,
            before=None,
            after={"object_key": contract.original_object_key},
            **meta,
        )
        key = contract.original_object_key or contract.id
        return "/files/" + key


class QuoteService:
    def __init__(self, repo: QuoteRepository, principal: Principal, audit: AuditWriter) -> None:
        self.repo = repo
        self.principal = principal
        self.audit = audit

    def require_visible(self, quote_id: str) -> Quote:
        quote = self.repo.get(quote_id)
        if quote is None:
            raise contract_not_found()
        return quote

    def approve(self, quote_id: str, meta: dict[str, str]) -> Quote:
        quote = self.require_visible(quote_id)
        before = {"status": quote.status, "total_cents": quote.total_cents}
        quote.status = "approved"
        self.repo.session.flush()
        self.audit.record(
            actor=self.principal.user_id,
            action=Action.APPROVE_QUOTE.value,
            target_type="quote",
            target_id=quote.id,
            org_id=quote.org_id,
            site_id=quote.site_id,
            before=before,
            after={"status": quote.status, "total_cents": quote.total_cents},
            fields=("status", "total_cents"),
            **meta,
        )
        return quote


def enterprise_public_row(enterprise) -> dict[str, object]:
    """List projection: the USCC NEVER appears in clear text here."""
    return {
        "id": enterprise.id,
        "name": enterprise.name,
        "uscc": mask_uscc(enterprise.uscc),
        "site_id": enterprise.site_id,
        "owner_id": enterprise.owner_id,
    }
