"""The 8 document-automation permission points, registered into S2-IAM.

`doc.contract.*` covers contracts, `doc.quote.*` covers quotes, and
`doc.review.assign` plus `doc.quote.rule.manage` are operational
permissions. The registry below is the single authority: role mappings,
route guards and the test matrix are all derived from it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Action(str, Enum):
    """Actions that must be written to doc_audit_log."""

    UPLOAD = "upload"
    ISSUE_DOWNLOAD_URL = "issue_download_url"
    UPDATE_FIELD = "update_field"
    CONFIRM = "confirm"
    REJECT = "reject"
    APPROVE_QUOTE = "approve_quote"
    EXPORT = "export"


#: Actions accepted by doc_audit_log.action (whitelist, enforced in the service).
AUDIT_ACTION_WHITELIST: frozenset[str] = frozenset(a.value for a in Action)


class Resource(str, Enum):
    CONTRACT = "contract"
    QUOTE = "quote"
    QUOTE_RULE = "quote_rule"
    AUDIT_LOG = "audit_log"
    REVIEW = "review"


class Scope(str, Enum):
    """How wide a role may read within its org.

    NONE     -- no read access at all (system administrator reads no contract text)
    OWNED    -- only member enterprises whose owner_id == caller user id
    SITE     -- every record of the caller's site
    ORG      -- every record of the caller's org (site负责人 is per-site in this
                deployment, so ORG is only used by the administrator for
                non-contract resources)
    """

    NONE = "none"
    OWNED = "owned"
    SITE = "site"
    ORG = "org"


@dataclass(frozen=True)
class PermissionPoint:
    code: str
    resource: Resource
    description: str


DOC_CONTRACT_UPLOAD = "doc.contract.upload"
DOC_CONTRACT_VIEW = "doc.contract.view"
DOC_CONTRACT_REVIEW = "doc.contract.review"
DOC_CONTRACT_CONFIRM = "doc.contract.confirm"
DOC_REVIEW_ASSIGN = "doc.review.assign"
DOC_QUOTE_CREATE = "doc.quote.create"
DOC_QUOTE_APPROVE = "doc.quote.approve"
DOC_QUOTE_RULE_MANAGE = "doc.quote.rule.manage"

PERMISSION_POINTS: tuple[PermissionPoint, ...] = (
    PermissionPoint(DOC_CONTRACT_UPLOAD, Resource.CONTRACT, "上传合同原件并登记字段"),
    PermissionPoint(DOC_CONTRACT_VIEW, Resource.CONTRACT, "查看合同正文与原件下载地址"),
    PermissionPoint(DOC_CONTRACT_REVIEW, Resource.CONTRACT, "核对合同字段（审核）"),
    PermissionPoint(DOC_CONTRACT_CONFIRM, Resource.CONTRACT, "确认合同"),
    PermissionPoint(DOC_REVIEW_ASSIGN, Resource.REVIEW, "分配审核任务"),
    PermissionPoint(DOC_QUOTE_CREATE, Resource.QUOTE, "创建报价单"),
    PermissionPoint(DOC_QUOTE_APPROVE, Resource.QUOTE, "审批报价单"),
    PermissionPoint(DOC_QUOTE_RULE_MANAGE, Resource.QUOTE_RULE, "维护报价规则表"),
)

PERMISSION_CODES: tuple[str, ...] = tuple(p.code for p in PERMISSION_POINTS)

_BY_CODE = {p.code: p for p in PERMISSION_POINTS}


def get_point(code: str) -> PermissionPoint:
    return _BY_CODE[code]


def is_registered(code: str) -> bool:
    return code in _BY_CODE
