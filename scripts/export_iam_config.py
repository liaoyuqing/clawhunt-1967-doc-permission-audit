"""Export (and verify) the S2-IAM registration payload.

    python scripts/export_iam_config.py            -> prints the YAML
    python scripts/export_iam_config.py --check    -> exit 1 if code and YAML differ
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import json
import sys
from pathlib import Path

from app.iam.permissions import PERMISSION_CODES, PERMISSION_POINTS
from app.iam.roles import ROLES

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "config" / "iam-role-mapping.yaml"


def build() -> dict:
    return {
        "module": "doc-automation",
        "owner_ticket": "S5-DOC-028",
        "permission_points": [
            {"code": p.code, "resource": p.resource.value, "description": p.description} for p in PERMISSION_POINTS
        ],
        "roles": {
            code: {
                "label": r.label,
                "permissions": sorted(r.permissions, key=PERMISSION_CODES.index),
                "data_scope": {
                    "contract": r.contract_scope.value,
                    "quote": r.quote_scope.value,
                    "quote_rule": r.rule_scope.value,
                },
                "can_read_audit": r.can_read_audit,
            }
            for code, r in ROLES.items()
        },
    }


def main(argv: list[str]) -> int:
    if "--check" in argv:
        import yaml

        doc = yaml.safe_load(TARGET.read_text(encoding="utf-8"))
        built = build()
        problems = []
        if [p["code"] for p in doc["permission_points"]] != list(PERMISSION_CODES):
            problems.append("permission point list differs")
        for code, role in built["roles"].items():
            y = doc["roles"][code]
            if sorted(y["permissions"]) != sorted(role["permissions"]):
                problems.append("permissions differ for " + code)
            for key, value in role["data_scope"].items():
                if y["data_scope"][key] != value:
                    problems.append("scope differs for " + code + "/" + key)
        if problems:
            print("MISMATCH: " + "; ".join(problems))
            return 1
        print("OK: config/iam-role-mapping.yaml matches app/iam/roles.py (" + str(len(ROLES)) + " roles, " + str(len(PERMISSION_CODES)) + " points)")
        return 0
    print(json.dumps(build(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
