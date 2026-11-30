"""Default role -> permission mapping and per-role read scope.

唯一原则：凡是订单【本单范围】默认映射没有写出的权限，一律不授予。
The customer brief's default mapping is taken literally and nothing is added:

    运营专员   upload, 查看本 site, 核对 (doc.contract.review)
    财务       查看, 确认合同, 审批报价
    招商业务员 查看 + 创建报价，且仅限本人负责的会员企业
    站点负责人 本 site 全部
    系统管理员 维护报价规则表，但不能查看合同正文

没有"判断性授权"：`doc.review.assign` 只给站点负责人，财务不持有
`doc.contract.review`（订单把核对交给运营专员、确认交给财务，两者分工不合并），
招商业务员也没有核对与确认。test_ac1_matrix.py 的 SPEC_GRANTS 把这条写死为
规格，代码矩阵与它不符时测试直接失败。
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
        permissions=frozenset({DOC_CONTRACT_UPLOAD, DOC_CONTRACT_VIEW, DOC_CONTRACT_REVIEW}),
        contract_scope=Scope.SITE,
        quote_scope=Scope.SITE,
        rule_scope=Scope.NONE,
        can_read_audit=False,
    ),
    "finance": RoleProfile(
        code="finance",
        label="财务",
        permissions=frozenset({DOC_CONTRACT_VIEW, DOC_CONTRACT_CONFIRM, DOC_QUOTE_APPROVE}),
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

#: Why each grant exists. Every entry is a literal item of the brief's default
#: mapping -- no judgement calls are left (see the module docstring). Kept in
#: code so the README can point at a machine-readable source.
GRANT_RATIONALE: dict[tuple[str, str], str] = {
    ("operator", DOC_CONTRACT_REVIEW): "运营专员 核对（需求原文）",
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
