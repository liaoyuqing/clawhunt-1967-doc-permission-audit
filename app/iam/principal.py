"""Caller identity as resolved from the token, plus the permission check.

In production the token is verified by S2-IAM and the principal is built from
the JWT claims. In this deliverable S2-IAM is an interface stub (see
app/iam/s2_stub.py): a signed-off claim set is injected by the auth
dependency, and every permission decision still funnels through
`Principal.can()` -- no route inspects role names directly.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException

from .permissions import Scope, get_point
from .roles import ROLES
from .s2_stub import Claims, S2IamStub, get_stub


class PermissionDenied(HTTPException):
    def __init__(self, code: str) -> None:
        super().__init__(status_code=403, detail="permission denied")
        self.permission_code = code


@dataclass(frozen=True)
class Principal:
    user_id: str
    display_name: str
    org_id: str
    site_id: str
    role: str

    @property
    def permissions(self) -> frozenset[str]:
        return ROLES[self.role].permissions

    def can(self, permission: str) -> bool:
        """Single decision point. Unknown permission codes are denied."""
        get_point(permission)  # raises KeyError for unregistered codes
        return permission in self.permissions

    def require(self, permission: str) -> None:
        if not self.can(permission):
            raise PermissionDenied(permission)

    def scope_for_resource(self, resource: str) -> Scope:
        profile = ROLES[self.role]
        if resource == "audit_log":
            # Audit visibility follows the role's audit scope: 站点负责人 sees the
            # rows of their own site, 系统管理员 sees every site of the
            # organisation (the brief grants the audit query to both, with no
            # site restriction on the administrator).
            return profile.audit_scope
        if resource == "contract":
            return profile.contract_scope
        if resource == "quote":
            return profile.quote_scope
        if resource == "quote_rule":
            return profile.rule_scope
        return Scope.NONE


def principal_from_claims(claims: Claims) -> Principal:
    return Principal(
        user_id=claims.sub,
        display_name=claims.name,
        org_id=claims.org_id,
        site_id=claims.site_id,
        role=claims.role,
    )


def get_current_principal(
    x_clawhunt_token: str | None = Header(default=None, alias="X-ClawHunt-Token"),
    stub: S2IamStub = Depends(get_stub),
) -> Principal:
    if not x_clawhunt_token:
        raise HTTPException(status_code=401, detail="unauthenticated")
    claims = stub.verify(x_clawhunt_token)
    if claims is None:
        raise HTTPException(status_code=401, detail="unauthenticated")
    return principal_from_claims(claims)
