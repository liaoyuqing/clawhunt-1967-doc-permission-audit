"""before_hash / after_hash for doc_audit_log.

Field-level normalisation: the mapped fields are taken in a fixed order,
values are normalised (strings stripped / NFC-ish whitespace collapsed, money
kept as integer cents, None -> null), serialised as canonical JSON and hashed
with SHA-256. Two records with the same normalised content always hash the
same; any field change changes the hash, which is what makes the audit trail
tamper-evident even though the rows themselves are append-only.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

#: Fields that participate in the hash, in canonical order.
HASH_FIELDS: tuple[str, ...] = (
    "title",
    "amount_cents",
    "status",
    "enterprise_id",
    "body_text",
    "original_object_key",
)


def normalise_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, Iterable) and not isinstance(value, (bytes, dict)):
        return [normalise_value(v) for v in value]
    return str(value)


def normalise(record: dict[str, Any], fields: Iterable[str] = HASH_FIELDS) -> dict[str, Any]:
    return {name: normalise_value(record.get(name)) for name in fields}


def canonical_json(record: dict[str, Any], fields: Iterable[str] = HASH_FIELDS) -> str:
    return json.dumps(normalise(record, fields), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def record_hash(record: dict[str, Any] | None, fields: Iterable[str] = HASH_FIELDS) -> str | None:
    if record is None:
        return None
    return hashlib.sha256(canonical_json(record, fields).encode("utf-8")).hexdigest()


def snapshot(obj: Any, fields: Iterable[str] = HASH_FIELDS) -> dict[str, Any]:
    return {name: getattr(obj, name, None) for name in fields}
