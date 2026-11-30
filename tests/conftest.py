"""Test harness.

Backend selection:

  * AUDIT_TEST_DSN is unset  -> in-memory SQLite (offline regression).
  * AUDIT_TEST_DSN is set    -> a real PostgreSQL server. Every test gets its
    own schema; teardown drops it with DROP SCHEMA ... CASCADE, because the
    audit table's trigger forbids DELETE and a row-by-row cleanup would
    (correctly) be rejected by the database.

The DSN never appears in output: it is read from the environment inside this
process only and is never written to a log, a report or a test id.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.bootstrap import bootstrap
from app.db import make_engine, make_sessionmaker
from app.iam.principal import Principal
from app.main import create_app
from app.models import Contract, MemberEnterprise, Quote, QuoteRule, new_uuid
from app.repositories.scope import DataScope
from app.services.hashing import record_hash, snapshot
from tests.iam_helpers import ROLE_USERS, make_token

ORG = "11111111-1111-4111-8111-111111111111"
OTHER_ORG = "22222222-2222-4222-8222-222222222222"
SITE = "33333333-3333-4333-8333-333333333333"
OTHER_SITE = "44444444-4444-4444-8444-444444444444"

USERS = {
    "operator": "u-operator",
    "finance": "u-finance",
    "officer": "u-officer",
    "site_lead": "u-site-lead",
    "sysadmin": "u-sysadmin",
    "officer_other": "u-officer-other",
}


def backend_kind() -> str:
    dsn = os.environ.get("AUDIT_TEST_DSN", "").strip()
    if not dsn:
        return "sqlite"
    return "postgresql" if dsn.startswith("postgres") else "sqlite"


@pytest.fixture(scope="session")
def engine():
    dsn = os.environ.get("AUDIT_TEST_DSN", "").strip() or None
    if not dsn:
        eng = make_engine(None)
        bootstrap(eng)
        yield eng
        return
    url = make_url(dsn)
    schema = "audit_test_" + uuid.uuid4().hex[:12]
    admin = make_engine(dsn)
    with admin.begin() as conn:
        conn.execute(text("CREATE SCHEMA " + schema))
    scoped = url.update_query_dict({"options": "-csearch_path=" + schema})
    eng = make_engine(scoped.render_as_string(hide_password=False))
    bootstrap(eng)
    try:
        yield eng
    finally:
        eng.dispose()
        with admin.begin() as conn:
            # DROP SCHEMA CASCADE is the only allowed cleanup: DELETE on
            # doc_audit_log is refused by the trigger by design.
            conn.execute(text("DROP SCHEMA " + schema + " CASCADE"))
        admin.dispose()


@pytest.fixture()
def seeded(engine) -> dict[str, str]:
    """Truncate-and-seed between tests.

    The audit table cannot be emptied with DELETE (the trigger forbids it), so
    the fixture never tries: each test works on its own freshly created
    organisation id, which keeps row counts independent without deleting
    anything."""
    factory = make_sessionmaker(engine)
    org = str(uuid.uuid4())
    site = str(uuid.uuid4())
    other_site = str(uuid.uuid4())
    ids: dict[str, str] = {
        "org": org,
        "site": site,
        "other_site": other_site,
        "own_enterprise": new_uuid(),
        "other_enterprise": new_uuid(),
        "other_site_enterprise": new_uuid(),
        "own_contract": new_uuid(),
        "other_contract": new_uuid(),
        "other_site_contract": new_uuid(),
        "own_quote": new_uuid(),
    }
    with factory() as s:
        # Enterprises first and flushed: doc_contract.enterprise_id carries a
        # real foreign key on PostgreSQL, and SQLAlchemy's unit of work does
        # not order rows across the two batches by itself.
        s.add_all(
            [
                MemberEnterprise(id=ids["own_enterprise"], org_id=org, site_id=site, created_by=USERS["officer"], name="Alpha Synthetic Trading", uscc="91330100MA2AB1CD5X", owner_id=USERS["officer"]),
                MemberEnterprise(id=ids["other_enterprise"], org_id=org, site_id=site, created_by=USERS["officer_other"], name="Beta Synthetic Logistics", uscc="91610113MA6TQ7RE9K", owner_id=USERS["officer_other"]),
                MemberEnterprise(id=ids["other_site_enterprise"], org_id=org, site_id=other_site, created_by=USERS["site_lead"], name="Gamma Synthetic Robotics", uscc="91530100MA6K5WXT3P", owner_id=USERS["site_lead"]),
            ]
        )
        s.flush()
        s.add_all(
            [
                Contract(id=ids["own_contract"], org_id=org, site_id=site, created_by=USERS["officer"], enterprise_id=ids["own_enterprise"], title="Synthetic service contract A", amount_cents=1234500, status="draft", body_text="clause one; clause two", original_object_key="obj/a.pdf"),
                Contract(id=ids["other_contract"], org_id=org, site_id=site, created_by=USERS["officer_other"], enterprise_id=ids["other_enterprise"], title="Synthetic service contract B", amount_cents=987600, status="draft", body_text="clause three", original_object_key="obj/b.pdf"),
                Contract(id=ids["other_site_contract"], org_id=org, site_id=other_site, created_by=USERS["site_lead"], enterprise_id=ids["other_site_enterprise"], title="Synthetic service contract C", amount_cents=55500, status="draft", body_text="clause four", original_object_key="obj/c.pdf"),
            ]
        )
        s.add(Quote(id=ids["own_quote"], org_id=org, site_id=site, created_by=USERS["officer"], enterprise_id=ids["own_enterprise"], title="Synthetic quote A", total_cents=200000, status="draft"))
        s.commit()
    ids["factory"] = factory  # type: ignore[assignment]
    return ids


@pytest.fixture()
def session_factory(seeded):
    return seeded["factory"]


@pytest.fixture()
def client(engine, seeded) -> Iterator[TestClient]:
    app = create_app(None)
    app.state.engine = engine
    app.state.session_factory = seeded["factory"]  # type: ignore[assignment]
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(seeded):
    org, site = seeded["org"], seeded["site"]

    def _headers(role: str, **kwargs) -> dict[str, str]:
        return {"X-ClawHunt-Token": make_token(role, org=org, site=site, **kwargs)}

    return _headers


def principal_for(role: str, seeded, *, site: str | None = None, user_id: str | None = None) -> Principal:
    return Principal(
        user_id=user_id or ROLE_USERS[role],
        display_name=role,
        org_id=seeded["org"],
        site_id=site or seeded["site"],
        role=role,
    )


__all__ = [
    "ORG",
    "OTHER_ORG",
    "SITE",
    "OTHER_SITE",
    "USERS",
    "backend_kind",
    "make_token",
    "principal_for",
    "record_hash",
    "snapshot",
    "DataScope",
    "QuoteRule",
]
