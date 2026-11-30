"""AC3 -- UPDATE / DELETE on doc_audit_log is refused by the DATABASE.

On PostgreSQL 16 the refusal comes from plpgsql triggers installed by Alembic
migration 0001 (BEFORE UPDATE / BEFORE DELETE raise, BEFORE TRUNCATE raises).
The SQLite fallback uses RAISE(ABORT, ...). Either way the test asserts:

  1. the statement raises a database-level error (not an application check),
  2. the raised message names the table and the operation,
  3. after rollback the row is still there, unchanged.

Connections are opened with the engine directly -- deliberately below the
ORM, so no application guard could be the thing that stopped the write.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError, IntegrityError, OperationalError

from app.models import DocAuditLog

DB_EXCEPTIONS = (IntegrityError, OperationalError, DatabaseError)


def _seed_audit_rows(session_factory, seeded, count: int = 2) -> list[str]:
    ids: list[str] = []
    with session_factory() as s:
        for i in range(count):
            row = DocAuditLog(
                actor="u-finance",
                action="confirm",
                target_type="contract",
                target_id=seeded["own_contract"],
                org_id=seeded["org"],
                site_id=seeded["site"],
                ip="10.0.0.1",
                user_agent="pytest",
                before_hash="a" * 64,
                after_hash="b" * 64,
            )
            s.add(row)
            s.flush()
            ids.append(row.id)
        s.commit()
    return ids


def _count(engine, org_id: str) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text("select count(*) from doc_audit_log where org_id = :o"), {"o": org_id}).scalar_one())


def test_triggers_exist_in_the_database(engine) -> None:
    with engine.connect() as conn:
        if engine.dialect.name == "postgresql":
            rows = conn.execute(
                text("select tgname from pg_trigger where tgrelid = 'doc_audit_log'::regclass and not tgisinternal")
            ).scalars().all()
            assert {"trg_doc_audit_log_no_update", "trg_doc_audit_log_no_delete", "trg_doc_audit_log_no_truncate"} <= set(rows)
            # the function lives in this test's own schema (search_path), which
            # is what `regproc` resolves to
            fn = conn.execute(text("select count(*) from pg_proc where oid = 'doc_audit_log_immutable'::regproc")).scalar_one()
            assert int(fn) == 1
            enabled = conn.execute(text(
                "select count(*) from pg_trigger where tgrelid = 'doc_audit_log'::regclass and tgenabled = 'O'"
            )).scalar_one()
            assert int(enabled) == 3, "all three guards must be active, not merely defined"
        else:
            rows = conn.execute(text("select name from sqlite_master where type = 'trigger'")).scalars().all()
            assert {"trg_doc_audit_log_no_update", "trg_doc_audit_log_no_delete"} <= set(rows)


def test_update_is_refused_and_row_survives(engine, session_factory, seeded) -> None:
    ids = _seed_audit_rows(session_factory, seeded)
    before = _count(engine, seeded["org"])
    with pytest.raises(DB_EXCEPTIONS) as excinfo:
        with engine.begin() as conn:
            conn.execute(text("update doc_audit_log set actor = 'tamper' where id = :id"), {"id": ids[0]})
    assert "doc_audit_log" in str(excinfo.value)
    assert "UPDATE" in str(excinfo.value).upper()
    assert _count(engine, seeded["org"]) == before
    with engine.connect() as conn:
        actor = conn.execute(text("select actor from doc_audit_log where id = :id"), {"id": ids[0]}).scalar_one()
    assert actor == "u-finance"


def test_delete_is_refused_and_row_survives(engine, session_factory, seeded) -> None:
    ids = _seed_audit_rows(session_factory, seeded)
    before = _count(engine, seeded["org"])
    with pytest.raises(DB_EXCEPTIONS) as excinfo:
        with engine.begin() as conn:
            conn.execute(text("delete from doc_audit_log where id = :id"), {"id": ids[0]})
    assert "doc_audit_log" in str(excinfo.value)
    assert "DELETE" in str(excinfo.value).upper()
    assert _count(engine, seeded["org"]) == before


def test_bulk_delete_is_refused(engine, session_factory, seeded) -> None:
    _seed_audit_rows(session_factory, seeded)
    before = _count(engine, seeded["org"])
    with pytest.raises(DB_EXCEPTIONS):
        with engine.begin() as conn:
            conn.execute(text("delete from doc_audit_log where org_id = :o"), {"o": seeded["org"]})
    assert _count(engine, seeded["org"]) == before


def test_orm_bulk_update_is_refused(engine, session_factory, seeded) -> None:
    """A future developer using the ORM gets the same wall as raw SQL."""
    _seed_audit_rows(session_factory, seeded)
    before = _count(engine, seeded["org"])
    from sqlalchemy import update

    with pytest.raises(DB_EXCEPTIONS):
        with engine.begin() as conn:
            conn.execute(update(DocAuditLog).where(DocAuditLog.org_id == seeded["org"]).values(actor="tamper"))
    assert _count(engine, seeded["org"]) == before


def test_truncate_is_refused_on_postgresql(engine, session_factory, seeded) -> None:
    """The statement-level TRUNCATE guard only exists where TRUNCATE does."""
    _seed_audit_rows(session_factory, seeded)
    before = _count(engine, seeded["org"])
    with pytest.raises(DB_EXCEPTIONS) as excinfo:
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE TABLE doc_audit_log"))
    assert "TRUNCATE" in str(excinfo.value).upper()
    assert _count(engine, seeded["org"]) == before


def test_insert_still_works_after_refusals(engine, session_factory, seeded) -> None:
    ids = _seed_audit_rows(session_factory, seeded, count=1)
    with pytest.raises(DB_EXCEPTIONS):
        with engine.begin() as conn:
            conn.execute(text("delete from doc_audit_log where id = :id"), {"id": ids[0]})
    more = _seed_audit_rows(session_factory, seeded, count=1)
    assert more[0] != ids[0]
    assert _count(engine, seeded["org"]) == 2


def test_service_actions_write_audit_rows(client, auth, seeded, engine) -> None:
    """The whitelisted actions actually land in doc_audit_log."""
    headers = auth("site_lead")
    r = client.post(
        "/api/doc/contracts",
        headers=headers,
        json={"enterprise_id": seeded["own_enterprise"], "title": "Audit probe", "amount_cents": 10, "body_text": "x"},
    )
    assert r.status_code == 201
    cid = r.json()["id"]
    assert client.patch("/api/doc/contracts/" + cid, headers=headers, json={"field": "title", "value": "Audit probe 2"}).status_code == 200
    assert client.post("/api/doc/contracts/" + cid + "/confirm", headers=headers).status_code == 200
    assert client.post("/api/doc/contracts/" + cid + "/download-url", headers=headers).status_code == 200
    logs = client.get("/api/doc/audit-logs", headers=headers, params={"target_id": cid}).json()["items"]
    actions = {row["action"] for row in logs}
    assert {"upload", "update_field", "confirm", "issue_download_url"} <= actions
    for row in logs:
        assert row["actor"] == "u-site-lead"
        assert row["ip"] is not None
        assert row["user_agent"]
        assert row["at"]
    upload_row = next(r for r in logs if r["action"] == "upload")
    assert upload_row["before_hash"] is None
    assert upload_row["after_hash"] and len(upload_row["after_hash"]) == 64
