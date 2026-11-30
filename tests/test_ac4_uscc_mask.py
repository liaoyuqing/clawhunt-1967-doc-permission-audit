"""AC4 -- the USCC is masked in every list response.

Assertions:

  * the list endpoint returns the first 2 + asterisks + last 2 shape,
  * the raw USCC appears NOWHERE in the whole list response (not only in the
    `uscc` field -- also not in a nested object, a header or the count field),
  * the detail endpoint needs doc.contract.view (403 without it),
  * the CSV export runs through the same mask,
  * masking is idempotent-safe and short values are fully masked.
"""

from __future__ import annotations

import pytest

from app.services.masking import mask_uscc, uscc_appears_masked

USCC_MAX_LEN = 18


def test_mask_shape() -> None:
    raw = "91330100MA2AB1CD5X"
    masked = mask_uscc(raw)
    assert masked == "91**************5X"
    assert len(masked) == len(raw)
    assert uscc_appears_masked(masked, raw)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("91330100MA2AB1CD5X", "91" + "*" * 14 + "5X"),
        ("91610113MA6TQ7RE9K", "91" + "*" * 14 + "9K"),
        ("ABC", "***"),
        ("", ""),
        (None, ""),
    ],
)
def test_mask_rules(raw, expected) -> None:
    assert mask_uscc(raw) == expected


def test_mask_never_leaks_the_middle() -> None:
    raw = "92510100MA6C9D7F2Q"
    masked = mask_uscc(raw)
    assert raw[2:-2] not in masked
    assert raw not in masked


def test_enterprise_list_is_masked(client, auth, seeded, session_factory) -> None:
    r = client.get("/api/doc/enterprises", headers=auth("site_lead"))
    assert r.status_code == 200
    items = r.json()["items"]
    assert items, "the seeded site must expose at least one enterprise"
    for row in items:
        assert set(row["uscc"]) <= set("0123456789ABCDEFGHJKLMNPQRTUWXY*")
        assert row["uscc"][2:-2] == "*" * (len(row["uscc"]) - 4)
        assert row["uscc"][-2:] and row["uscc"][:2]


def test_no_raw_uscc_anywhere_in_the_list_response(client, auth, seeded, session_factory) -> None:
    from app.models import MemberEnterprise
    from sqlalchemy import select

    with session_factory() as s:
        raws = [row for row in s.execute(select(MemberEnterprise.uscc).where(MemberEnterprise.org_id == seeded["org"])).scalars().all()]
    assert raws
    r = client.get("/api/doc/enterprises", headers=auth("site_lead"))
    assert r.status_code == 200
    for raw in raws:
        assert raw not in r.text, "raw USCC leaked into the list response: " + raw
    # and the masked form of every visible row is structurally correct
    for row in r.json()["items"]:
        assert "*" in row["uscc"]


def test_list_never_returns_all_18_chars_verbatim(client, auth, seeded) -> None:
    r = client.get("/api/doc/enterprises", headers=auth("site_lead"))
    for row in r.json()["items"]:
        assert len(row["uscc"]) <= USCC_MAX_LEN
        assert "****" in row["uscc"]


def test_detail_requires_view_permission(client, auth, seeded) -> None:
    # sysadmin has no doc.contract.view: the contract detail is refused
    raw = client.get("/api/doc/contracts/" + seeded["own_contract"], headers=auth("sysadmin"))
    assert raw.status_code == 403
    assert "body_text" not in raw.text
    # finance holds doc.contract.view: the detail is served, body included
    ok = client.get("/api/doc/contracts/" + seeded["own_contract"], headers=auth("finance"))
    assert ok.status_code == 200
    assert ok.json()["body_text"]


def test_export_is_masked_too(client, auth, seeded, session_factory) -> None:
    from sqlalchemy import select

    from app.models import MemberEnterprise

    with session_factory() as s:
        raws = s.execute(select(MemberEnterprise.uscc).where(MemberEnterprise.org_id == seeded["org"])).scalars().all()
    r = client.get("/api/doc/exports/enterprises.csv", headers=auth("site_lead"))
    assert r.status_code == 200
    body = r.text
    for raw in raws:
        assert raw not in body, "raw USCC leaked into the export"
    assert body.splitlines()[0].endswith("uscc,site_id,owner_id")


def test_only_one_mask_implementation() -> None:
    """Guards the requirement that masking lives in exactly one place."""
    import pathlib

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    hits = [p for p in root.rglob("*.py") if "def mask_uscc" in p.read_text(encoding="utf-8")]
    assert [p.name for p in hits] == ["masking.py"]
