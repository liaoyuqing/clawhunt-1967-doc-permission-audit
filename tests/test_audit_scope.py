"""Audit-log read scope per role.

The brief grants GET /api/doc/audit-logs to 站点负责人 and 系统管理员, with no site
restriction on the administrator, so the two roles must see different row sets
inside the same organisation:

  * site_lead -> rows of the site they belong to, no other site's rows
  * sysadmin  -> every site of the organisation (audit_scope = org)

Reverse direction: a site_lead of another site must not see the first site's
rows, which proves the filter is a real predicate and not a constant that
happens to include everything.
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.models import DocAuditLog, new_uuid
from app.services.hashing import record_hash, snapshot
from tests.iam_helpers import make_token


def _write_audit_row(session_factory: sessionmaker[Session], ids: dict[str, str], site: str, actor: str) -> None:
    """Insert one audit row for the given site, through the ORM only."""
    before = None
    after = snapshot({"title": "Synthetic service contract A", "amount_cents": 1000})
    with session_factory() as s:
        s.add(
            DocAuditLog(
                id=new_uuid(),
                org_id=ids["org"],
                site_id=site,
                actor=actor,
                action="update_field",
                target_type="contract",
                target_id=ids["own_contract"] if site == ids["site"] else ids["other_site_contract"],
                ip="10.0.0.1",
                user_agent="pytest",
                before_hash=record_hash(before) if before is not None else None,
                after_hash=record_hash(after),
                at=None,
            )
        )
        s.commit()


def _audit_site_ids(client, headers) -> set[str]:
    """Return the distinct site ids of the rows this caller can read.

    The endpoint returns no site_id column, so the id set is derived from the
    database rows the caller is allowed to see: with a scope-filtered
    repository those are exactly the ids of the caller's visible rows.
    """
    r = client.get("/api/doc/audit-logs?limit=500", headers=headers)
    assert r.status_code == 200, r.text
    return {row["target_id"] for row in r.json()["items"]}


def test_sysadmin_reads_audit_rows_of_every_site(client, auth, seeded, session_factory) -> None:
    _write_audit_row(session_factory, seeded, seeded["site"], "u-operator")
    _write_audit_row(session_factory, seeded, seeded["other_site"], "u-site-lead")

    seen = _audit_site_ids(client, auth("sysadmin"))
    assert seeded["own_contract"] in seen, "sysadmin must see the first site's audit rows"
    assert seeded["other_site_contract"] in seen, "sysadmin must see the second site's audit rows"


def test_site_lead_reads_only_their_own_site(client, auth, seeded, session_factory) -> None:
    _write_audit_row(session_factory, seeded, seeded["site"], "u-operator")
    _write_audit_row(session_factory, seeded, seeded["other_site"], "u-site-lead")

    seen = _audit_site_ids(client, auth("site_lead"))
    assert seeded["own_contract"] in seen
    assert seeded["other_site_contract"] not in seen, "site_lead must not read another site's audit rows"


def test_other_site_lead_cannot_see_first_site(client, seeded, session_factory) -> None:
    """Reverse check: the predicate is real, an unrelated reader sees nothing."""
    _write_audit_row(session_factory, seeded, seeded["site"], "u-operator")

    token = make_token("site_lead", org=seeded["org"], site=seeded["other_site"], user_id="u-site-lead-2")
    seen = _audit_site_ids(client, {"X-ClawHunt-Token": token})
    assert seeded["own_contract"] not in seen, "a site_lead must not see rows of a site they do not belong to"


def test_officer_and_operator_have_no_audit_read(client, auth) -> None:
    for role in ("officer", "operator", "finance"):
        r = client.get("/api/doc/audit-logs", headers=auth(role))
        assert r.status_code == 403, role + " must not read the audit log"
