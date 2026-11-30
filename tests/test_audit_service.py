"""Audit writer: whitelist, hashes, /audit-logs access control."""

from __future__ import annotations

import pytest

from app.iam.permissions import AUDIT_ACTION_WHITELIST, Action
from app.services.audit import AuditWriter, UnknownAuditAction
from app.services.hashing import HASH_FIELDS, canonical_json, record_hash, snapshot


def test_whitelist_matches_the_brief() -> None:
    assert AUDIT_ACTION_WHITELIST == {
        "upload",
        "issue_download_url",
        "update_field",
        "confirm",
        "reject",
        "approve_quote",
        "export",
    }
    assert set(Action) == {Action.UPLOAD, Action.ISSUE_DOWNLOAD_URL, Action.UPDATE_FIELD, Action.CONFIRM, Action.REJECT, Action.APPROVE_QUOTE, Action.EXPORT}


def test_unknown_action_is_rejected(session_factory, seeded) -> None:
    with session_factory() as s:
        w = AuditWriter(s)
        with pytest.raises(UnknownAuditAction):
            w.record(actor="u", action="drop_table", target_type="contract", target_id=seeded["own_contract"], org_id=seeded["org"], site_id=seeded["site"])


def test_hash_is_stable_and_field_sensitive() -> None:
    base = {"title": "A  contract", "amount_cents": 100, "status": "draft", "enterprise_id": "e", "body_text": "b", "original_object_key": None}
    same = dict(base, title="A contract")  # whitespace normalised away
    other = dict(base, amount_cents=101)
    assert record_hash(base) == record_hash(same)
    assert record_hash(base) != record_hash(other)
    assert len(record_hash(base)) == 64
    assert record_hash(None) is None


def test_canonical_json_is_order_independent() -> None:
    a = {"amount_cents": 1, "title": "x"}
    b = {"title": "x", "amount_cents": 1}
    assert canonical_json(a) == canonical_json(b)


def test_snapshot_uses_the_declared_fields(seeded, session_factory) -> None:
    from app.models import Contract

    with session_factory() as s:
        c = s.get(Contract, seeded["own_contract"])
        snap = snapshot(c)
        assert tuple(snap.keys()) == HASH_FIELDS
        assert snap["amount_cents"] == 1234500


def test_audit_logs_only_for_site_lead_and_admin(client, auth, seeded) -> None:
    for role in ("operator", "finance", "officer"):
        r = client.get("/api/doc/audit-logs", headers=auth(role))
        assert r.status_code == 403, role
    for role in ("site_lead", "sysadmin"):
        r = client.get("/api/doc/audit-logs", headers=auth(role))
        assert r.status_code == 200, role


def test_reject_and_quote_approval_are_audited(client, auth, seeded) -> None:
    headers = auth("site_lead")
    assert client.post("/api/doc/contracts/" + seeded["own_contract"] + "/reject", headers=headers, json={"reason": "synthetic"}).status_code == 200
    assert client.post("/api/doc/quotes/" + seeded["own_quote"] + "/approve", headers=headers).status_code == 200
    actions = {row["action"] for row in client.get("/api/doc/audit-logs", headers=headers).json()["items"]}
    assert {"reject", "approve_quote"} <= actions


def test_export_is_audited(client, auth, seeded) -> None:
    headers = auth("site_lead")
    assert client.get("/api/doc/exports/enterprises.csv", headers=headers).status_code == 200
    rows = client.get("/api/doc/audit-logs", headers=headers, params={"action": "export"}).json()["items"]
    assert rows and rows[0]["action"] == "export"


def test_audit_rows_are_site_scoped(client, auth, seeded, session_factory) -> None:
    # an action at one site must not be visible to the lead of another site
    from tests.conftest import make_token

    site_headers = {"X-ClawHunt-Token": make_token("site_lead", org=seeded["org"], site=seeded["site"])}
    other_headers = {"X-ClawHunt-Token": make_token("site_lead", org=seeded["org"], site=seeded["other_site"], user_id="u-lead-2")}
    client.post("/api/doc/contracts/" + seeded["own_contract"] + "/confirm", headers=site_headers)
    other_rows = client.get("/api/doc/audit-logs", headers=other_headers).json()["items"]
    assert all(row["target_id"] != seeded["own_contract"] for row in other_rows)
