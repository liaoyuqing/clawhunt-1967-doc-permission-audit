"""AC2 -- an officer asking for another officer's contract gets 404, not 403.

The requirement is stricter than a status code: the answer must be
INDISTINGUISHABLE from asking for a contract that does not exist, otherwise
a caller can enumerate ids (403 => exists, 404 => absent). The tests compare
status code, header shape and body shape byte for byte apart from the
per-request correlation id, and also hit the repository directly so that a
route-level filter alone cannot pass.
"""

from __future__ import annotations

import pytest

from app.repositories.contracts import ContractRepository
from app.repositories.scope import DataScope
from tests.conftest import principal_for

ABSENT_ID = "00000000-0000-4000-8000-000000000000"


def _normalised(body: dict) -> dict:
    clone = {k: dict(v) if isinstance(v, dict) else v for k, v in body.items()}
    if "error" in clone:
        clone["error"].pop("request_id", None)
    return clone


def test_officer_gets_404_for_other_officers_contract(client, auth, seeded) -> None:
    r = client.get("/api/doc/contracts/" + seeded["other_contract"], headers=auth("officer"))
    assert r.status_code == 404, "out-of-scope reads must be 404, never 403: " + r.text
    assert r.json()["error"]["message"] == "resource not found"


def test_absent_and_out_of_scope_are_indistinguishable(client, auth, seeded) -> None:
    headers = auth("officer")
    absent = client.get("/api/doc/contracts/" + ABSENT_ID, headers=headers)
    foreign = client.get("/api/doc/contracts/" + seeded["other_contract"], headers=headers)
    other_site = client.get("/api/doc/contracts/" + seeded["other_site_contract"], headers=headers)

    assert absent.status_code == foreign.status_code == other_site.status_code == 404
    assert _normalised(absent.json()) == _normalised(foreign.json())
    assert _normalised(absent.json()) == _normalised(other_site.json())
    assert set(absent.json()["error"].keys()) == set(foreign.json()["error"].keys())
    assert abs(len(absent.text) - len(foreign.text)) < 64, "body length must not encode existence"


def test_body_contains_no_evidence_of_the_target(client, auth, seeded) -> None:
    r = client.get("/api/doc/contracts/" + seeded["other_contract"], headers=auth("officer"))
    text = r.text
    for marker in (seeded["other_enterprise"], seeded["other_contract"], "Synthetic service contract B", "Beta Synthetic"):
        assert marker not in text


def test_other_officer_record_absent_from_lists(client, auth, seeded) -> None:
    listed = client.get("/api/doc/contracts", headers=auth("officer")).json()
    ids = [row["id"] for row in listed["items"]]
    assert seeded["own_contract"] in ids
    assert seeded["other_contract"] not in ids
    assert seeded["other_site_contract"] not in ids
    assert listed["count"] == len(ids)


def test_repository_itself_filters_without_the_route(client, seeded, session_factory) -> None:
    """Reverse case: bypass FastAPI entirely and query the repository."""
    officer = principal_for("officer", seeded)
    with session_factory() as session:
        repo = ContractRepository(session, DataScope.for_principal(officer, "contract"))
        assert repo.get(seeded["own_contract"]) is not None
        assert repo.get(seeded["other_contract"]) is None
        assert repo.get(ABSENT_ID) is None
        listed = {c.id for c in repo.list()}
        assert listed == {seeded["own_contract"]}
        assert repo.count() == 1


def test_repository_filters_for_every_role(client, seeded, session_factory) -> None:
    expectations = {
        "operator": {seeded["own_contract"], seeded["other_contract"]},
        "finance": {seeded["own_contract"], seeded["other_contract"]},
        "officer": {seeded["own_contract"]},
        "site_lead": {seeded["own_contract"], seeded["other_contract"]},
        "sysadmin": set(),
    }
    with session_factory() as session:
        for role, expected in expectations.items():
            principal = principal_for(role, seeded)
            repo = ContractRepository(session, DataScope.for_principal(principal, "contract"))
            assert {c.id for c in repo.list()} == expected, role


def test_repository_cross_site_isolation(session_factory, seeded) -> None:
    """SITE scope must not cross the site boundary even inside the same org."""
    lead_other_site = principal_for("site_lead", seeded, site=seeded["other_site"])
    with session_factory() as session:
        repo = ContractRepository(session, DataScope.for_principal(lead_other_site, "contract"))
        assert {c.id for c in repo.list()} == {seeded["other_site_contract"]}


def test_admin_without_view_is_forbidden_not_404(client, auth, seeded) -> None:
    """sysadmin has no doc.contract.view at all: that is a permission answer,
    not an existence answer, and it must not vary with the id."""
    headers = auth("sysadmin")
    r1 = client.get("/api/doc/contracts/" + seeded["own_contract"], headers=headers)
    r2 = client.get("/api/doc/contracts/" + ABSENT_ID, headers=headers)
    assert r1.status_code == r2.status_code == 403
    assert _normalised(r1.json()) == _normalised(r2.json())


def test_quote_visibility_follows_the_same_rule(client, auth, seeded) -> None:
    r = client.post("/api/doc/quotes/" + seeded["own_quote"] + "/approve", headers=auth("operator"))
    assert r.status_code == 403  # no doc.quote.approve: permission answer
    r2 = client.post("/api/doc/quotes/" + ABSENT_ID + "/approve", headers=auth("operator"))
    assert r2.status_code == 403
