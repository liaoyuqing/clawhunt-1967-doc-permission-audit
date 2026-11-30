"""Run the pytest suite and write the evidence logs under docs/evidence/.

Usage:

    python scripts/run_suite.py [--sqlite|--postgres] [--out DIR]

The DSN is taken from AUDIT_TEST_DSN only. It is passed to the child pytest
process as an environment variable and is never echoed, logged or written to
any file: every captured line passes through `redact()` before it lands on
disk, and the report records only the backend name plus the server banner the
tests themselves print (host and port are not recorded).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "evidence"
# Rework 2: the PostgreSQL runs of AC1 are also copied to docs/checks/ on their
# own, so the rework evidence can be cited without opening the whole suite.
CHECKS = ROOT / "docs" / "checks"

LOG_TARGETS = {
    "ac1-matrix.log": ["tests/test_ac1_matrix.py"],
    "ac2-notfound.log": ["tests/test_ac2_notfound.py"],
    "ac3-trigger.log": ["tests/test_ac3_audit_immutable.py"],
    "ac4-uscc-mask.log": ["tests/test_ac4_uscc_mask.py"],
    "audit-service.log": ["tests/test_audit_service.py"],
    "audit-scope.log": ["tests/test_audit_scope.py"],
    "full-suite.log": [],
}

#: Evidence files that are additionally copied into docs/checks/ for a
#: PostgreSQL run (rework 2 evidence: the 8x5 matrix on a real PostgreSQL 16).
CHECKS_COPIES = {
    "ac1-matrix.log": "postgres-ac1-matrix.log",
    "full-suite.log": "postgres-full-suite.log",
}


def redact(text: str) -> str:
    dsn = os.environ.get("AUDIT_TEST_DSN", "")
    out = text
    if dsn:
        out = out.replace(dsn, "<dsn>")
        m = re.search(r"//([^:@/]+):([^@/]+)@", dsn)
        if m:
            out = out.replace(m.group(2), "***")
    # belt and braces: strip any URL-encoded or raw password-looking token
    out = re.sub(r"(password=)[^\s&']+", r"\1***", out)
    return out


def run_pytest(args: list[str], env: dict[str, str]) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-v", "--durations=0", "-o", "addopts=", *args],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, redact(proc.stdout + proc.stderr)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sqlite", action="store_true")
    parser.add_argument("--postgres", action="store_true")
    parser.add_argument("--out", default=str(EVIDENCE))
    ns = parser.parse_args()

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    if ns.sqlite:
        env.pop("AUDIT_TEST_DSN", None)
    backend = "postgresql" if env.get("AUDIT_TEST_DSN", "").startswith("postgres") else "sqlite"

    # One schema for the whole evidence run; dropped (CASCADE) in `finally`.
    schema = ""
    banner = ""
    if backend == "postgresql":
        schema = subprocess.check_output(
            [sys.executable, str(ROOT / "scripts" / "pg_schema.py"), env["AUDIT_TEST_DSN"], "create"],
            text=True,
        ).strip()
        banner = subprocess.check_output(
            [sys.executable, str(ROOT / "scripts" / "pg_schema.py"), env["AUDIT_TEST_DSN"], "banner"],
            text=True,
        ).strip()
        sep = "&" if "?" in env["AUDIT_TEST_DSN"] else "?"
        env["AUDIT_TEST_DSN"] = env["AUDIT_TEST_DSN"] + sep + "options=" + quote("-csearch_path=" + schema)

    out_dir = Path(ns.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, object] = {
        "backend": backend,
        "server_banner": banner,
        "isolated_schema": bool(schema),
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "runs": {},
    }
    overall = 0
    try:
        overall = _run_all(env, backend, banner, out_dir, summary)
    finally:
        if schema:
            subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "pg_schema.py"), os.environ["AUDIT_TEST_DSN"], "drop", schema],
                check=False,
                capture_output=True,
            )
    summary["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (out_dir / "run-summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return overall


def _run_all(env: dict[str, str], backend: str, banner: str, out_dir: Path, summary: dict[str, object]) -> int:
    overall = 0
    for name, targets in LOG_TARGETS.items():
        code, log = run_pytest(targets, env)
        header = [
            "# evidence: " + name,
            "# backend: " + backend + (" (" + banner + ")" if banner else ""),
            "# generated_at: " + dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "# command: python -m pytest -v --durations=0 " + " ".join(targets or ["(all tests)"]),
            "#" + "-" * 70,
            "",
        ]
        text = "\n".join(header) + log + "\n"
        (out_dir / name).write_text(text, encoding="utf-8")
        if backend == "postgresql" and name in CHECKS_COPIES:
            CHECKS.mkdir(parents=True, exist_ok=True)
            (CHECKS / CHECKS_COPIES[name]).write_text(text, encoding="utf-8")
        tail = [line for line in log.splitlines() if re.search(r"\d+ (passed|failed|error)", line)]
        summary["runs"][name] = {"exit_code": code, "summary_line": tail[-1] if tail else ""}
        overall = overall or code
        print(name + ": " + (tail[-1] if tail else "no summary line") + " (exit " + str(code) + ")")
    return overall


if __name__ == "__main__":
    raise SystemExit(main())
