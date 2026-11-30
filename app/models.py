"""SQLAlchemy 2 ORM models.

Business tables carry the platform-wide envelope: id (UUID string), org_id,
site_id, created_at, created_by, updated_at, deleted_at (soft delete).
Money is stored as integer cents. No PII / real company data is used: the
fixtures are entirely synthetic.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_uuid() -> str:
    return str(uuid.uuid4())


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    pass


class EnvelopeMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    deleted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MemberEnterprise(Base, EnvelopeMixin):
    """Member enterprise (the customer organisation behind a contract).

    `owner_id` is the 招商业务员 (investment officer) responsible for it.
    `uscc` is the 统一社会信用代码 and is NEVER returned unmasked by a list
    endpoint -- see app/services/masking.py.
    """

    __tablename__ = "member_enterprise"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    uscc: Mapped[str] = mapped_column(String(18), nullable=False)
    owner_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class Contract(Base, EnvelopeMixin):
    __tablename__ = "doc_contract"

    # Plain indexed string, not ForeignKey: the repository-level DataScope both
    # JOINs member_enterprise and filters on its ownership, and a declaration-
    # level FK would make SQLAlchemy raise AmbiguousForeignKeysError for any
    # query that honestly filters contracts by owner. Referential integrity is
    # still enforced by the migration (fk_doc_contract_enterprise, see
    # app/db_objects.py).
    enterprise_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    original_object_key: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Quote(Base, EnvelopeMixin):
    __tablename__ = "doc_quote"

    # Same reasoning as doc_contract.enterprise_id: the DataScope joins
    # member_enterprise explicitly, so the columns are plain indexed strings
    # and the database FKs are added by migration/DB bootstrap.
    enterprise_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    contract_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    total_cents: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")


class QuoteRule(Base, EnvelopeMixin):
    __tablename__ = "doc_quote_rule"

    rule_key: Mapped[str] = mapped_column(String(80), nullable=False)
    rule_value: Mapped[str] = mapped_column(String(255), nullable=False)
    enabled: Mapped[bool] = mapped_column("enabled", Integer, nullable=False, default=1)


class DocAuditLog(Base):
    """Append-only audit trail.

Rows are INSERTed by the service layer only. The database enforces
immutability: PostgreSQL triggers raise on UPDATE / DELETE / TRUNCATE
(alembic migration 0001 + app/db_objects.py), the SQLite fallback raises on
UPDATE / DELETE. There is deliberately no ORM update/delete path here.
"""

    __tablename__ = "doc_audit_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False, default="contract")
    target_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    before_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    after_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, server_default=func.now())
