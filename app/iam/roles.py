"""Default role -> permission mapping and per-role read scope.

Roles (as named by the customer):

  operator   运营专员         upload, view own site, 核对 (doc.contract.review)
  finance    财务             view, confirm contracts, approve quotes
  officer    招商业务员       view contracts and create quotes ONLY for the member
                             enterprises they own -- no review/confirm/approve
  site_lead  站点负责人       everything for their own site
  sysadmin   系统管理员       manage the quote rule table, MAY NOT read contract
                             text (no doc.contract.view, read scope NONE)

The customer brief says 财务 confirms contracts; confirming therefore also
grants the review (核对) step required to reach a confirmable state. Similarly
operators, being the ones who tick fields off, own doc.review.assign. Those two
grants are marked in GRANT_RATIONALE because they are judgement calls, not
literal list items.

反过来的原则同样成立：凡是需求原文没有写出的权限，一律不授予。招商业务员
因此没有 doc.contract.review —— 原文只给了「查看自己负责企业的合同、可创建
报价」，核对与确认都留给运营专员与财务。test_ac1_matrix.py 的 SPEC_GRANTS
把这条写死为规格，代码矩阵与它不符时测试直接失败。
"""

from __future__ import annotations

from dataclasses import dataclass

from .permissions import (
    DOC_CONTRACT_CONFIRM,
    DOC_CONTRACT_REVIEW,
    DOC_CONTRACT_UPLOAD,
    DOC_CONTRACT_VIEW,
    DOC_QUOTE_APPROVE,
    DOC_QUOTE_CREATE,
    DOC_QUOTE_RULE_MANAGE,
    DOC_REVIEW_ASSIGN,
    PERMISSION_CODES,
    Scope,
)


@dataclass(frozen=True)
class RoleProfile:
    code: str
    label: str
    permissions: frozenset[str]
    contract_scope: Scope
    quote_scope: Scope
    rule_scope: Scope
    can_read_audit: bool
    audit_scope: Scope = Scope.NONE


ROLES: dict[str, RoleProfile] = {
    "operator": RoleProfile(
        code="operator",
        label="运营专员",
        permissions=frozenset({DOC_CONTRACT_UPLOAD, DOC_CONTRACT_VIEW, DOC_CONTRACT_REVIEW, DOC_REVIEW_ASSIGN}),
        contract_scope=Scope.SITE,
        quote_scope=Scope.SITE,
        rule_scope=Scope.NONE,
        can_read_audit=False,
    ),
    "finance": RoleProfile(
        code="finance",
        label="财务",
        permissions=frozenset({DOC_CONTRACT_VIEW, DOC_CONTRACT_CONFIRM, DOC_CONTRACT_REVIEW, DOC_QUOTE_APPROVE}),
        contract_scope=Scope.SITE,
        quote_scope=Scope.SITE,
        rule_scope=Scope.NONE,
        can_read_audit=False,
    ),
    "officer": RoleProfile(
        code="officer",
        label="招商业务员",
        permissions=frozenset({DOC_CONTRACT_VIEW, DOC_QUOTE_CREATE}),
        contract_scope=Scope.OWNED,
        quote_scope=Scope.OWNED,
        rule_scope=Scope.NONE,
        can_read_audit=False,
    ),
    "site_lead": RoleProfile(
        code="site_lead",
        label="站点负责人",
        permissions=frozenset(PERMISSION_CODES),
        contract_scope=Scope.SITE,
        quote_scope=Scope.SITE,
        rule_scope=Scope.SITE,
        can_read_audit=True,
        audit_scope=Scope.SITE,
    ),
    "sysadmin": RoleProfile(
        code="sysadmin",
        label="系统管理员",
        permissions=frozenset({DOC_QUOTE_RULE_MANAGE}),
        contract_scope=Scope.NONE,
        quote_scope=Scope.SITE,
        rule_scope=Scope.ORG,
        can_read_audit=True,
        audit_scope=Scope.ORG,
    ),
}

#: Exactly which grant is a literal reading of the brief and which is a
#: judgement call. Kept in code so the README and the delivery note can point
#: at a machine-readable source.
GRANT_RATIONALE: dict[tuple[str, str], str] = {
    ("operator", DOC_REVIEW_ASSIGN): "运营专员 负责核对，需要把合同派给自己/同事的审核队列",
    ("operator", DOC_CONTRACT_REVIEW): "运营专员 核对（需求原文）",
    ("finance", DOC_CONTRACT_REVIEW): "确认前必须完成核对，否则财务无法把合同推进到可确认状态",
    ("finance", DOC_CONTRACT_CONFIRM): "需求原文",
    ("finance", DOC_QUOTE_APPROVE): "需求原文",
    ("officer", DOC_QUOTE_CREATE): "需求原文",
    ("site_lead", "*"): "本 site 全部",
    ("sysadmin", DOC_QUOTE_RULE_MANAGE): "需求原文；注意管理员没有 doc.contract.view，不能查看合同正文",
}


def role(code: str) -> RoleProfile:
    return ROLES[code]


def permissions_for(role_code: str) -> frozenset[str]:
    return ROLES[role_code].permissions


def permission_matrix() -> list[dict[str, object]]:
    """Machine-readable matrix: one row per (permission point, role)."""
    rows: list[dict[str, object]] = []
    for pcode in PERMISSION_CODES:
        row: dict[str, object] = {"permission": pcode}
        for r in ROLES.values():
            row[r.code] = pcode in r.permissions
        rows.append(row)
    return rows
