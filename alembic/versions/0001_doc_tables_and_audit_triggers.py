"""doc tables + append-only triggers on doc_audit_log

Revision ID: 0001_doc_tables
Revises:
Create Date: 2026-11-30

The tables are created with SQLAlchemy metadata (single source of truth in
app/models.py) and the audit guards with app/db_objects.py, so the migration
and the test bootstrap can never install different trigger text.
"""
from __future__ import annotations

from alembic import op

from app.bootstrap import create_all, drop_triggers, install_foreign_keys, install_triggers

revision = "0001_doc_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    create_all(bind)
    install_foreign_keys(bind)
    install_triggers(bind)


def downgrade() -> None:
    bind = op.get_bind()
    drop_triggers(bind)
    from app.models import Base

    Base.metadata.drop_all(bind)
