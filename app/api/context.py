"""Request metadata captured for the audit trail (ip / user_agent)."""

from __future__ import annotations

from fastapi import Request


def audit_meta(request: Request) -> dict[str, str]:
    # request.client is the peer address; the reverse proxy in the customer
    # deployment forwards the original address in X-Forwarded-For.
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "")
    return {"ip": ip or None, "user_agent": request.headers.get("user-agent")}
