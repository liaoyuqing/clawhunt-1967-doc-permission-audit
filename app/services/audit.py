"""Audit writer.

Every service action listed in the customer brief (upload, issue a download
URL, update a field, confirm, reject, approve a quote, export) calls
`AuditWriter.record()` exactly once. The writer validates the action against
the whitelist, computes before/after hashes through app/services/hashing.py and
INSERTs into doc_audit_log. It never updates or deletes: the table has no such
path, and the database refuses one even if a future change tries.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.iam.permissions import AUDIT_ACTION_WHITELIST, Action
from app.models import DocAuditLog

from .hashing import HASH_FIELDS, record_hash, snapshot


class UnknownAuditAction(ValueError):
    pass


class AuditWriter:
    def __init__(self, session: Session, actor: dict[str, str] | None = None) -> None:
        self.session = session
        self.actor_ctx = actor or {}

    def record(
        self,
        *,
        actor: str,
        action: str,
        target_type: str,
        target_id: str,
        org_id: str,
        site_id: str,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        ip: str | None = None,
        user_agent: str | None = None,
        fields: tuple[str, ...] = HASH_FIELDS,
    ) -> DocAuditLog:
        if action not in AUDIT_ACTION_WHITELIST:
            raise UnknownAuditAction("action outside the audit whitelist: " + str(action))
        row = DocAuditLog(
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            org_id=org_id,
            site_id=site_id,
            ip=ip,
            user_agent=(user_agent or "")[:255] or None,
            before_hash=record_hash(before, fields),
            after_hash=record_hash(after, fields),
        )
        self.session.add(row)
        self.session.flush()
        return row


def snapshot_contract(contract) -> dict[str, Any]:
    return snapshot(contract)


__all__ = ["AuditWriter", "UnknownAuditAction", "snapshot_contract", "Action"]
