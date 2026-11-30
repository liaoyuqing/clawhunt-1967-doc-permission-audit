"""Quote rule table: read + upsert, guarded by doc.quote.rule.manage."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.deps import quote_rule_repo
from app.iam.permissions import DOC_QUOTE_RULE_MANAGE
from app.iam.principal import Principal, get_current_principal
from app.repositories.quotes import QuoteRuleRepository

router = APIRouter(prefix="/api/doc", tags=["quote-rule"])


class RuleIn(BaseModel):
    rule_key: str
    rule_value: str


@router.get("/quote-rules")
def list_rules(
    principal: Principal = Depends(get_current_principal),
    repo: QuoteRuleRepository = Depends(quote_rule_repo),
) -> dict[str, Any]:
    principal.require(DOC_QUOTE_RULE_MANAGE)
    return {"items": [{"rule_key": r.rule_key, "rule_value": r.rule_value} for r in repo.list()]}


@router.post("/quote-rules", status_code=201)
def upsert_rule(
    payload: RuleIn,
    principal: Principal = Depends(get_current_principal),
    repo: QuoteRuleRepository = Depends(quote_rule_repo),
) -> dict[str, Any]:
    principal.require(DOC_QUOTE_RULE_MANAGE)
    row = repo.upsert(principal.org_id, principal.site_id, principal.user_id, payload.rule_key, payload.rule_value)
    return {"rule_key": row.rule_key, "rule_value": row.rule_value}
