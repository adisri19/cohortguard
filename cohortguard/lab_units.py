"""Canonical lab unit normalization and validation rules."""

from __future__ import annotations

from dataclasses import dataclass

# Explicit, unambiguous unit aliases -> canonical unit
UNIT_ALIASES: dict[str, str] = {
    "%": "%",
    "percent": "%",
    "pct": "%",
    "[iu]/l": "U/L",
    "iu/l": "U/L",
    "u/l": "U/L",
}

# Fixed canonical units for critical/known clinical codes (extensible)
FIXED_CANONICAL_UNITS: dict[str, str] = {
    "4548-4": "%",  # HbA1c
}


@dataclass(frozen=True)
class UnitNormalizationResult:
    """Result of normalizing an observation's unit."""

    canonical_unit: str | None
    was_aliased: bool
    error_reason: str | None


def normalize_unit(
    raw_unit: str | None,
    expected_canonical: str | None,
    obs_type: str,
) -> UnitNormalizationResult:
    """Normalize and validate an observation unit against its code's canonical unit.

    - For non-numeric ('text') observations, empty units are permitted.
    - For numeric observations, empty/missing unit when a canonical unit is expected
      is rejected as MISSING_REQUIRED_UNIT (or WRONG_UNIT).
    """
    obs_type_norm = (obs_type or "").strip().lower()
    unit_trimmed = (raw_unit or "").strip()

    if obs_type_norm != "numeric":
        # Categorical / text observation: preserve trimmed unit if any, or None
        return UnitNormalizationResult(
            canonical_unit=unit_trimmed or None,
            was_aliased=False,
            error_reason=None,
        )

    if not unit_trimmed:
        if expected_canonical is not None:
            return UnitNormalizationResult(
                canonical_unit=None,
                was_aliased=False,
                error_reason="MISSING_REQUIRED_UNIT",
            )
        return UnitNormalizationResult(
            canonical_unit=None,
            was_aliased=False,
            error_reason=None,
        )

    alias_target = UNIT_ALIASES.get(unit_trimmed.lower(), unit_trimmed)
    was_aliased = alias_target != unit_trimmed

    if expected_canonical is not None and alias_target != expected_canonical:
        return UnitNormalizationResult(
            canonical_unit=None,
            was_aliased=was_aliased,
            error_reason="WRONG_UNIT",
        )

    return UnitNormalizationResult(
        canonical_unit=alias_target,
        was_aliased=was_aliased,
        error_reason=None,
    )
