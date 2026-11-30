"""Independent probe of the doc_audit_log guards (not through pytest).

Opens its own PostgreSQL connection, replays the migration DDL in a scratch
schema, inserts one audit row, then attempts UPDATE / DELETE / TRUNCATE and
prints the exact SQLSTATE + message returned by the server plus the row count
before and after. Writes docs/evidence/ac3-trigger-probe.txt and drops the
scratch schema with CASCADE.

The DSN comes from AUDIT_TEST_DSN and is never printed; every captured line
passes through a redaction step.
"""

from __future__ import annotations

import datetime as dt
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.bootstrap import create_all, install_foreign_keys, install_triggers  # noqa: E402

OUT = ROOT / "docs" / "evidence" / "ac3-trigger-probe.txt"


def redact(line: str, dsn: str) -> str:
    out = line.replace(dsn, "<dsn>")
    m = make_url(dsn)
    if m.password:
        out = out.replace(m.password, "***")
    return out


def main() -> int:
    dsn = os.environ.get("AUDIT_TEST_DSN", "").strip()
    if not dsn.startswith("postgres"):
        print("AUDIT_TEST_DSN is not a PostgreSQL DSN; nothing to probe.")
        return 1
    lines: list[str] = []
    def emit(msg: str) -> None:
        print(msg)
        lines.append(redact(msg, dsn))

    admin = create_engine(dsn, future=True)
    schema = "probe_" + uuid.uuid4().hex[:10]
    with admin.begin() as conn:
        conn.execute(text("CREATE SCHEMA " + schema))
        banner = conn.execute(text("select version()")).scalar_one().split(" on ")[0]
    url = make_url(dsn).update_query_dict({"options": "-csearch_path=" + schema})
    eng = create_engine(url.render_as_string(hide_password=False), future=True)
    try:
        create_all(eng)
        install_foreign_keys(eng)
        install_triggers(eng)
        emit("target: " + banner)
        emit("schema: " + schema)
        with eng.begin() as conn:
            triggers = conn.execute(text(
                "select tgname, case when tgtype & 2 > 0 then 'BEFORE' else 'AFTER' end,"
                " case when tgtype & 16 > 0 then 'ROW' when tgtype & 1 > 0 then 'ROW' else 'STATEMENT' end,"
                " tgenabled from pg_trigger where tgrelid = 'doc_audit_log'::regclass and not tgisinternal order by tgname"
            )).all()
        for name, timing, level, enabled in triggers:
            emit("trigger installed: " + name + " (" + timing + " " + level + ", enabled=" + enabled + ")")
        rid = str(uuid.uuid4())
        with eng.begin() as conn:
            conn.execute(text(
                "insert into doc_audit_log (id, actor, action, target_type, target_id, org_id, site_id, ip, user_agent, before_hash, after_hash, at)"
                " values (:id, 'u-probe', 'confirm', 'contract', :tid, :org, :site, '10.0.0.9', 'probe', null, repeat('b', 64), now())"
            ), {"id": rid, "tid": str(uuid.uuid4()), "org": str(uuid.uuid4()), "site": str(uuid.uuid4())})
        emit("insert: 1 row accepted (append path works)")

        for label, sql in (
            ("UPDATE", "update doc_audit_log set actor = 'tamper' where id = :id"),
            ("DELETE", "delete from doc_audit_log where id = :id"),
            ("TRUNCATE", "truncate table doc_audit_log"),
        ):
            with eng.connect() as conn:
                before = conn.execute(text("select count(*) from doc_audit_log")).scalar_one()
                try:
                    conn.execute(text(sql), {"id": rid})
                    conn.commit()
                    emit(label + ": ACCEPTED (guard missing!) -- TEST FAILED")
                    return 1
                except Exception as exc:  # noqa: BLE001 - we want the raw server error
                    orig = getattr(exc, "orig", exc)
                    emit(label + ": refused by server -- " + str(exc).splitlines()[0])
                    emit("    sqlstate=" + str(getattr(orig, "sqlstate", "?")) + "  detail=" + str(getattr(orig, "diag", None) and orig.diag.message_primary))
                conn.rollback()
                after = conn.execute(text("select count(*) from doc_audit_log")).scalar_one()
                emit("    rows before=" + str(before) + " rows after rollback=" + str(after))
        with eng.begin() as conn:
            if conn.execute(text("select count(*) from doc_audit_log")).scalar_one() != 1:
                emit("row count changed after the refusals -- TEST FAILED")
                return 1
        emit("RESULT: OK -- UPDATE, DELETE and TRUNCATE all refused by the database; the audit row is intact")
    finally:
        eng.dispose()
        with admin.begin() as conn:
            conn.execute(text("DROP SCHEMA " + schema + " CASCADE"))
        admin.dispose()
    header = [
        "# evidence: ac3-trigger-probe.txt (independent of pytest)",
        "# generated_at: " + dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "# command: python scripts/ac3_trigger_probe.py",
        "#" + "-" * 70,
        "",
    ]
    OUT.write_text("\n".join(header + lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
