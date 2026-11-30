"""Token factory shared by the API tests."""

from __future__ import annotations

from app.iam.s2_stub import Claims, get_default_stub


def make_token(role: str, *, org: str, site: str, user_id: str | None = None) -> str:
    claims = Claims(sub=user_id or ROLE_USERS[role], name=role, org_id=org, site_id=site, role=role)
    return get_default_stub().issue(claims)


ROLE_USERS = {
    "operator": "u-operator",
    "finance": "u-finance",
    "officer": "u-officer",
    "site_lead": "u-site-lead",
    "sysadmin": "u-sysadmin",
    "officer_other": "u-officer-other",
}
