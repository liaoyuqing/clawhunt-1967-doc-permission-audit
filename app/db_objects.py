"""DDL for the objects SQLAlchemy cannot express: the audit-log triggers.

The same statement text is used by Alembic migration 0001 and by the test
bootstrap, so PostgreSQL and the SQLite fallback can never drift apart.

PostgreSQL: one plpgsql function `doc_audit_log_immutable()` that RAISEs, wired
through BEFORE UPDATE / BEFORE DELETE / BEFORE TRUNCATE row-level triggers.
SQLite: RAISE(ABORT, ...) triggers, same three events.
"""

from __future__ import annotations

PG_TRIGGER_DDL: tuple[str, ...] = (
    """
    CREATE OR REPLACE FUNCTION doc_audit_log_immutable()
    RETURNS trigger
    LANGUAGE plpgsql
    AS $$
    BEGIN
        RAISE EXCEPTION
            'doc_audit_log is append-only: % is forbidden on %',
            TG_OP, TG_TABLE_NAME
            USING ERRCODE = 'insufficient_privilege',
                  HINT = 'audit records must never be altered or removed';
    END;
    $$
    """.strip(),
    """
    CREATE TRIGGER trg_doc_audit_log_no_update
    BEFORE UPDATE ON doc_audit_log
    FOR EACH ROW EXECUTE FUNCTION doc_audit_log_immutable()
    """.strip(),
    """
    CREATE TRIGGER trg_doc_audit_log_no_delete
    BEFORE DELETE ON doc_audit_log
    FOR EACH ROW EXECUTE FUNCTION doc_audit_log_immutable()
    """.strip(),
    """
    CREATE TRIGGER trg_doc_audit_log_no_truncate
    BEFORE TRUNCATE ON doc_audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION doc_audit_log_immutable()
    """.strip(),
)

SQLITE_TRIGGER_DDL: tuple[str, ...] = (
    """
    CREATE TRIGGER IF NOT EXISTS trg_doc_audit_log_no_update
    BEFORE UPDATE ON doc_audit_log
    BEGIN
        SELECT RAISE(ABORT, 'doc_audit_log is append-only: UPDATE is forbidden');
    END
    """.strip(),
    """
    CREATE TRIGGER IF NOT EXISTS trg_doc_audit_log_no_delete
    BEFORE DELETE ON doc_audit_log
    BEGIN
        SELECT RAISE(ABORT, 'doc_audit_log is append-only: DELETE is forbidden');
    END
    """.strip(),
)

PG_DROP_TRIGGER_DDL: tuple[str, ...] = (
    "DROP TRIGGER IF EXISTS trg_doc_audit_log_no_update ON doc_audit_log",
    "DROP TRIGGER IF EXISTS trg_doc_audit_log_no_delete ON doc_audit_log",
    "DROP TRIGGER IF EXISTS trg_doc_audit_log_no_truncate ON doc_audit_log",
    "DROP FUNCTION IF EXISTS doc_audit_log_immutable()",
)

SQLITE_DROP_TRIGGER_DDL: tuple[str, ...] = (
    "DROP TRIGGER IF EXISTS trg_doc_audit_log_no_update",
    "DROP TRIGGER IF EXISTS trg_doc_audit_log_no_delete",
)


# Referential integrity that is declared on the migration side (the ORM leaves
# these columns FK-free on purpose so a DataScope JOIN is unambiguous).
PG_FK_DDL: tuple[str, ...] = (
    """
    ALTER TABLE doc_contract
      ADD CONSTRAINT fk_doc_contract_enterprise
      FOREIGN KEY (enterprise_id) REFERENCES member_enterprise(id) NOT VALID
    """.strip(),
    """
    ALTER TABLE doc_quote
      ADD CONSTRAINT fk_doc_quote_enterprise
      FOREIGN KEY (enterprise_id) REFERENCES member_enterprise(id) NOT VALID
    """.strip(),
)


def foreign_key_ddl(dialect: str) -> tuple[str, ...]:
    return PG_FK_DDL if dialect == "postgresql" else ()


def trigger_ddl(dialect: str) -> tuple[str, ...]:
    return PG_TRIGGER_DDL if dialect == "postgresql" else SQLITE_TRIGGER_DDL


def drop_trigger_ddl(dialect: str) -> tuple[str, ...]:
    return PG_DROP_TRIGGER_DDL if dialect == "postgresql" else SQLITE_DROP_TRIGGER_DDL
