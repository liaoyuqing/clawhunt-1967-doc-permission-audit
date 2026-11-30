"""Engine / session plumbing.

One engine per SQLite file or PostgreSQL DSN. The audit-log immutability
triggers are installed by Alembic (see alembic/versions) and, for the SQLite
test fallback, by app.models there is no such thing: the trigger DDL lives in
app/db_objects.py and is shared by both paths so there is a single source of
truth for the trigger text.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


def make_engine(dsn: str | None, echo: bool = False) -> Engine:
    if not dsn:
        # StaticPool: every session shares the single in-memory database,
        # otherwise each pooled connection would see its own empty schema.
        return create_engine(
            "sqlite+pysqlite:///:memory:",
            future=True,
            echo=echo,
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
    if dsn.startswith("sqlite"):
        return create_engine(dsn, future=True, echo=echo, connect_args={"check_same_thread": False})
    return create_engine(dsn, future=True, echo=echo, pool_pre_ping=True)


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
