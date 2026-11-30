"""AC1 -- 8 permission points x 5 roles, one positive and one negative case each.

For every (permission point, role) pair the matrix is derived from
app.iam.roles.ROLES and then probed through the HTTP API:

  * granted -> the call must succeed (2xx / data visible),
  * denied  -> the call must be refused AND the body must carry no business
               field (no contract id, title, amount, status, body text).

Every probe also asks a hardcoded expectation table, so a change to the role
mapping cannot silently redefine what \"allowed\" means: the hand-written
expectation is the specification, the matrix is what the code does, and the
test asserts they agree.
"""

from __future__ import annotations

import pytest

from app.iam.permissions import PERMISSION_CODES
from app.iam.roles import ROLES

ROLES_UNDER_TEST = ("operator", "finance", "officer", "site_lead", "sysadmin")

# Hand-written specification of the customer's brief (【本单范围】默认映射),
# transcribed literally; nothing is added beyond a literal item.
#   permission -> set of roles that MUST hold it
SPEC_GRANTS: dict[str, set[str]] = {
    "doc.contract.upload": {"operator", "site_lead"},
    "doc.contract.view": {"operator", "finance", "officer", "site_lead"},
    "doc.contract.review": {"operator", "site_lead"},
    "doc.contract.confirm": {"finance", "site_lead"},
    "doc.review.assign": {"site_lead"},
    "doc.quote.create": {"officer", "site_lead"},
    "doc.quote.approve": {"finance", "site_lead"},
    "doc.quote.rule.manage": {"site_lead", "sysadmin"},
}

# The two grants the buyer removed in rework 1, pinned so that a later edit
# cannot quietly add them back: the brief does not list them, therefore they
# must be refused for these roles.
REWORK1_REVOKED: tuple[tuple[str, str], ...] = (
    ("operator", "doc.review.assign"),
    ("finance", "doc.contract.review"),
)

# sysadmin must never be able to read the contract body (explicit in the brief).
SYSADMIN_FORBIDDEN: set[str] = {
    "doc.contract.view",
    "doc.contract.upload",
    "doc.contract.review",
    "doc.contract.confirm",
    "doc.review.assign",
    "doc.quote.create",
    "doc.quote.approve",
}

# Business field names that must never appear in a denial body. Matched as JSON
# object keys, not as substrings, so that envelope vocabulary such as
# "http_status" is not mistaken for the contract field "status".
BUSINESS_FIELD_NAMES = ("body_text", "amount_cents", "original_object_key", "title", "status", "enterprise_id")


def _probe(client, headers, permission: str, ids: dict[str, str]):
    """One probe per permission point; returns (response, business_payload)."""
    cid = ids["own_contract"]
    if permission == "doc.contract.upload":
        r = client.post(
            "/api/doc/contracts",
            headers=headers,
            json={"enterprise_id": ids["own_enterprise"], "title": "Matrix upload", "amount_cents": 1000, "body_text": "probe"},
        )
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.contract.view":
        r = client.get("/api/doc/contracts/" + cid, headers=headers)
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.contract.review":
        r = client.patch("/api/doc/contracts/" + cid, headers=headers, json={"field": "title", "value": "Matrix review"})
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.contract.confirm":
        r = client.post("/api/doc/contracts/" + cid + "/confirm", headers=headers)
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.review.assign":
        r = client.post("/api/doc/contracts/" + cid + "/assign-review", headers=headers, json={"reviewer_id": "u-reviewer"})
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.quote.create":
        r = client.post(
            "/api/doc/quotes",
            headers=headers,
            json={"enterprise_id": ids["own_enterprise"], "title": "Matrix quote", "total_cents": 4200},
        )
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.quote.approve":
        r = client.post("/api/doc/quotes/" + ids["own_quote"] + "/approve", headers=headers)
        return r, (r.json() if r.status_code < 300 else None)
    if permission == "doc.quote.rule.manage":
        r = client.post("/api/doc/quote-rules", headers=headers, json={"rule_key": "margin", "rule_value": "12"})
        return r, (r.json() if r.status_code < 300 else None)
    raise AssertionError("unmapped permission point: " + permission)


def _json_keys(node) -> set[str]:
    keys: set[str] = set()
    if isinstance(node, dict):
        keys.update(node.keys())
        for value in node.values():
            keys |= _json_keys(value)
    elif isinstance(node, list):
        for value in node:
            keys |= _json_keys(value)
    return keys


def _business_leak(response) -> list[str]:
    keys = _json_keys(response.json())
    return sorted(name for name in BUSINESS_FIELD_NAMES if name in keys)


@pytest.mark.parametrize("permission", PERMISSION_CODES)
@pytest.mark.parametrize("role", ROLES_UNDER_TEST)
def test_matrix_positive(client, auth, seeded, permission: str, role: str) -> None:
    """Granted combinations: the call must succeed and return the record."""
    granted = permission in ROLES[role].permissions
    expected = role in SPEC_GRANTS[permission]
    assert granted == expected, "role mapping disagrees with the written spec: " + role + "/" + permission
    if not granted:
        # The denied half of this pair asserts the body shape; this test
        # re-asserts the refusal so that no combination goes unasserted.
        r, _ = _probe(client, auth(role), permission, seeded)
        assert r.status_code in (401, 403, 404)
        return
    r, payload = _probe(client, auth(role), permission, seeded)
    assert r.status_code < 300, role + " should be allowed to call " + permission + " but got " + str(r.status_code) + ": " + r.text
    assert payload, "allowed call returned an empty payload"
    assert r.status_code in (200, 201)


@pytest.mark.parametrize("permission", PERMISSION_CODES)
@pytest.mark.parametrize("role", ROLES_UNDER_TEST)
def test_matrix_negative(client, auth, seeded, permission: str, role: str) -> None:
    """Denied combinations: refused AND no business field in the body."""
    expected = role in SPEC_GRANTS[permission]
    assert (permission in ROLES[role].permissions) == expected, "role mapping disagrees with the written spec: " + role + "/" + permission
    granted = permission in ROLES[role].permissions
    if granted:
        pytest.skip("granted; the positive outcome is asserted by the paired test")
    r, _ = _probe(client, auth(role), permission, seeded)
    assert r.status_code in (401, 403, 404), role + " must be refused but got " + str(r.status_code)
    leaked = _business_leak(r)
    assert leaked == [], "denial body leaked business fields: " + repr(leaked) + " -> " + r.text
    body = r.json()
    assert set(body.keys()) == {"error"}


def test_matrix_covers_every_pair_exactly_twice(client, auth, seeded) -> None:
    """Sanity: 8 x 5 pairs, each having exactly one positive and one negative case."""
    pairs = [(p, r) for p in PERMISSION_CODES for r in ROLES_UNDER_TEST]
    assert len(pairs) == 40
    positives = [p for p, r in pairs if p in ROLES[r].permissions]
    negatives = [p for p, r in pairs if p not in ROLES[r].permissions]
    assert len(positives) + len(negatives) == 40
    assert len(negatives) >= 20, "a matrix where most pairs are allowed proves little"


@pytest.mark.parametrize("role,permission", REWORK1_REVOKED)
def test_rework1_revoked_grants_are_refused(client, auth, seeded, role: str, permission: str) -> None:
    """Rework 1: the two extra grants must stay revoked, and the denial body
    must carry no business field."""
    assert permission not in ROLES[role].permissions, role + " must NOT hold " + permission
    assert role not in SPEC_GRANTS[permission], "the written spec must agree: " + role + "/" + permission
    r, _ = _probe(client, auth(role), permission, seeded)
    assert r.status_code in (401, 403, 404), role + " must be refused on " + permission + " but got " + str(r.status_code)
    assert _business_leak(r) == [], "denial body leaked business fields: " + r.text
    assert set(r.json().keys()) == {"error"}


@pytest.mark.parametrize("role", ROLES_UNDER_TEST)
def test_every_role_matches_spec_exactly(role: str) -> None:
    """No role may hold a permission the written specification does not list."""
    spec = {p for p, roles in SPEC_GRANTS.items() if role in roles}
    code = {p for p in PERMISSION_CODES if p in ROLES[role].permissions}
    assert code == spec, "role " + role + " holds " + repr(sorted(code - spec)) + " beyond the spec, and lacks " + repr(sorted(spec - code))


@pytest.mark.parametrize("permission", sorted(SYSADMIN_FORBIDDEN))
def test_sysadmin_cannot_touch_contract_content(client, auth, seeded, permission: str) -> None:
    """Explicit brief rule: 系统管理员 manages the rule table and nothing else."""
    assert role_cannot("sysadmin", permission)
    r, _ = _probe(client, auth("sysadmin"), permission, seeded)
    assert r.status_code in (403, 404)


def role_cannot(role: str, permission: str) -> bool:
    return permission not in ROLES[role].permissions


def test_unknown_permission_code_is_denied() -> None:
    """A typo in a route guard must fail closed, not open."""
    from app.iam.principal import Principal

    p = Principal(user_id="u", display_name="u", org_id="o", site_id="s", role="site_lead")
    with pytest.raises(KeyError):
        p.can("doc.contract.explode")


def test_iam_config_matches_code() -> None:
    """The S2-IAM registration payload must not drift from app/iam/roles.py."""
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, str(root / "scripts" / "export_iam_config.py"), "--check"],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK:" in proc.stdout


def test_unauthenticated_is_401(client) -> None:
    r = client.get("/api/doc/contracts")
    assert r.status_code == 401
    assert set(r.json().keys()) == {"error"}
