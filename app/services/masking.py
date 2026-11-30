"""USCC (统一社会信用代码) masking -- the single implementation.

List endpoints and the export path both call `mask_uscc()`; there is no
second place that knows how a USCC is shortened. The rule is: keep the first
two characters and the last two characters, replace everything in between with
asterisks. The mask never shrinks with the input, and a value that is too short
to keep a prefix/suffix pair is masked completely, so no partial secret leaks.
"""

from __future__ import annotations

KEEP_PREFIX = 2
KEEP_SUFFIX = 2
MASK_CHAR = "*"


def mask_uscc(value: str | None) -> str:
    """Return the masked form used by every list / export response."""
    if value is None:
        return ""
    text = value.strip()
    if not text:
        return ""
    if len(text) <= KEEP_PREFIX + KEEP_SUFFIX:
        return MASK_CHAR * len(text)
    middle = len(text) - KEEP_PREFIX - KEEP_SUFFIX
    return text[:KEEP_PREFIX] + MASK_CHAR * middle + text[-KEEP_SUFFIX:]


def uscc_appears_masked(masked: str, original: str) -> bool:
    """Structural assertion used by the tests and by the export self-check."""
    if original is None or masked is None:
        return False
    if original == masked and len(original) > 0:
        return False
    if len(masked) != len(original):
        return False
    if not masked.startswith(original[:KEEP_PREFIX]):
        return False
    if not masked.endswith(original[-KEEP_SUFFIX:]):
        return False
    middle = masked[KEEP_PREFIX:len(masked) - KEEP_SUFFIX]
    return bool(middle) and set(middle) == {MASK_CHAR}


def redact_secrets(text: str, secrets: list[str] | None = None) -> str:
    """Defense in depth for evidence logs: never print a secret back out."""
    out = text
    for secret in secrets or []:
        if secret:
            out = out.replace(secret, "***")
    return out
