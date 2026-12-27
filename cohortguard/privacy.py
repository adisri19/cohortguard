"""Pseudonymization (domain-separated HMAC-SHA256) and disclosure control."""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

from cohortguard.config import DEFAULT_MIN_COHORT_SIZE


class Pseudonymizer:
    """Deterministic keyed HMAC-SHA256 pseudonymizer with namespace separation."""

    def __init__(self, key: bytes) -> None:
        if not key:
            raise ValueError("HMAC key must be non-empty.")
        self._key = key

    def token(self, namespace: str, raw_value: str) -> str:
        """Return a stable 32-char hex pseudonym for (namespace, raw_value)."""
        msg = f"{namespace}\x00{raw_value}".encode()
        digest = hmac.new(self._key, msg, hashlib.sha256).hexdigest()
        return f"{namespace[:3]}_{digest[:32]}"


@dataclass(frozen=True)
class DisclosureDecision:
    """Result of applying the minimum cohort size threshold."""

    allowed: bool
    count: int | None
    code: str
    message: str


def apply_disclosure_gate(
    distinct_count: int,
    min_cohort_size: int = DEFAULT_MIN_COHORT_SIZE,
) -> DisclosureDecision:
    """Enforce minimum cohort threshold; never expose exact counts below threshold."""
    if distinct_count < min_cohort_size:
        return DisclosureDecision(
            allowed=False,
            count=None,
            code="COHORT_TOO_SMALL",
            message="Results are unavailable under the minimum cohort policy.",
        )
    return DisclosureDecision(
        allowed=True,
        count=distinct_count,
        code="OK",
        message="Aggregate distinct patient count released.",
    )
