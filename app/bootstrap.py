"""Schema bootstrap shared by the app, the Alembic migration and the tests.

`create_all()` builds tables; `install_triggers()` installs the append-only
guards. Alembic migration 0001 calls exactly these two functions so the
migration and the test bootstrap cannot drift.

DDL is executed through a psycopg cursor directly (not through SQLAlchemy's
text() layer) because plpgsql bodies contain `%` RAISE format specifiers that
the DBAPI parameter style would otherwise try to interpret.
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.db_objects import drop_trigger_ddl, foreign_key_ddl, trigger_ddl
from app.models import Base


def create_all(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def _run_ddl(engine: Engine, statements: tuple[str, ...]) -> None:
    raw = engine.raw_connection()
    try:
        cur = raw.cursor()
        try:
            for stmt in statements:
                cur.execute(stmt)
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            cur.close()
    finally:
        raw.close()


def _dialect(engine: Engine) -> str:
    return "postgresql" if engine.dialect.name == "postgresql" else "sqlite"


def install_triggers(engine: Engine) -> list[str]:
    ddl = trigger_ddl(_dialect(engine))
    _run_ddl(engine, ddl)
    return list(ddl)


def drop_triggers(engine: Engine) -> None:
    _run_ddl(engine, drop_trigger_ddl(_dialect(engine)))


def install_foreign_keys(engine: Engine) -> None:
    ddl = foreign_key_ddl(_dialect(engine))
    if ddl:
        _run_ddl(engine, ddl)


def bootstrap(engine: Engine) -> None:
    create_all(engine)
    install_foreign_keys(engine)
    install_triggers(engine)


def schema_exists(engine: Engine) -> bool:
    with engine.connect() as conn:
        if engine.dialect.name == "postgresql":
            row = conn.execute(text("select count(*) from information_schema.tables where table_name = 'doc_audit_log'"))
        else:
            row = conn.execute(text("select count(*) from sqlite_master where type='table' and name='doc_audit_log'"))
        return bool(row.scalar_one())
