"""S2-IAM interface stub.

S2-IAM is the platform identity service (users, roles, data scopes). This
deliverable depends on it but ships before it, so the integration surface is
a thin protocol plus an in-process stub:

  * `S2IamStub.issue(claims) -> token`  -- stand-in for S2-IAM login.
  * `S2IamStub.verify(token) -> Claims` -- what the real adapter must do:
    verify the signature and return the claim set.

Integration point for the real S2-IAM: implement `IamBackend` with the HTTP
client of S2-IAM and register it with `set_backend()`. Nothing else in the
application (routes, repositories, services) knows S2-IAM exists.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import asdict, dataclass
from typing import Protocol

from .roles import ROLES


@dataclass(frozen=True)
class Claims:
    sub: str
    name: str
    org_id: str
    site_id: str
    role: str


class IamBackend(Protocol):
    def verify(self, token: str) -> Claims | None: ...


class S2IamStub:
    """HMAC signing key comes from the environment; no key is shipped."""

    def __init__(self, secret: str) -> None:
        self._secret = secret.encode("utf-8")

    def _sign(self, payload: bytes) -> str:
        return hmac.new(self._secret, payload, hashlib.sha256).hexdigest()

    def issue(self, claims: Claims) -> str:
        if claims.role not in ROLES:
            raise ValueError("unknown role: " + claims.role)
        payload = json.dumps(asdict(claims), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return payload.hex() + "." + self._sign(payload)

    def verify(self, token: str) -> Claims | None:
        try:
            blob, _, signature = token.partition(".")
            payload = bytes.fromhex(blob)
        except (ValueError, AttributeError):
            return None
        if not hmac.compare_digest(self._sign(payload), signature):
            return None
        data = json.loads(payload.decode("utf-8"))
        claims = Claims(**data)
        if claims.role not in ROLES:
            return None
        return claims


# The stub secret is a public, non-secret development constant; the real S2-IAM
# adapter must take its verification key from the environment instead.
STUB_SECRET = "s2-iam-stub-development-key"

_default = S2IamStub(secret=STUB_SECRET)
_backend: IamBackend = _default


def set_backend(backend: IamBackend) -> None:
    global _backend
    _backend = backend


def get_stub() -> IamBackend:
    return _backend


def reset_backend() -> None:
    set_backend(_default)


def get_default_stub() -> S2IamStub:
    return _default
