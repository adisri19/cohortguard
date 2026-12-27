"""Deterministic generic medication name normalization and ingredient extraction."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Whole-word metformin token (case-insensitive); rejects substrings like "metforminx".
_METFORMIN_WORD_RE = re.compile(r"\bmetformin\b", re.IGNORECASE)

# Common Synthea/RxNorm dose, salt, and dosage-form tokens to strip when deriving generic name.
_STRIP_TOKENS_RE = re.compile(
    r"\b(?:"
    r"\d+(?:\.\d+)?\s*(?:hr|h|mg|mcg|ug|g|ml|l|meq|iu|unt|actuat|%)|"
    r"\d+(?:\.\d+)?(?:/\d+(?:\.\d+)?)?|"
    r"extended[\s-]+release|delayed[\s-]+release|sustained[\s-]+release|chewable|"
    r"hydrochloride|hcl|sodium|potassium|calcium|maleate|tartrate|fumarate|mesylate|"
    r"oral\s+tablet|oral\s+capsule|oral\s+solution|oral\s+suspension|"
    r"injectable\s+solution|injection|prefilled\s+syringe|auto-injector|"
    r"tablet|capsule|solution|suspension|cream|ointment|patch|inhaler|spray|"
    r"24\s*hr|12\s*hr|er|xr|sr|dr"
    r")\b",
    re.IGNORECASE,
)

_MULTISPACE_RE = re.compile(r"\s+")
_COMBO_SPLIT_RE = re.compile(r"\s*(?:/|\+|,|&|\band\b)\s*", re.IGNORECASE)


@dataclass(frozen=True)
class DrugNormalizationResult:
    """Normalized generic medication representation."""

    generic_name: str
    ingredients: tuple[str, ...]
    is_metformin: bool
    status: str  # "MAPPED" | "UNMAPPED"


def normalize_medication_description(description: str) -> DrugNormalizationResult:
    """Extract canonical generic name and sorted ingredients from a medication description."""
    raw = description.strip()
    if not raw:
        return DrugNormalizationResult(
            generic_name="unmapped",
            ingredients=(),
            is_metformin=False,
            status="UNMAPPED",
        )

    parts = _COMBO_SPLIT_RE.split(raw)
    ingredients: list[str] = []
    for part in parts:
        cleaned = _STRIP_TOKENS_RE.sub(" ", part)
        cleaned = re.sub(r"[^a-zA-Z0-9\s-]", " ", cleaned)
        cleaned = _MULTISPACE_RE.sub(" ", cleaned).strip().lower()
        if cleaned:
            ingredients.append(cleaned)

    if not ingredients:
        return DrugNormalizationResult(
            generic_name="unmapped",
            ingredients=(),
            is_metformin=False,
            status="UNMAPPED",
        )

    unique_sorted = tuple(sorted(set(ingredients)))
    is_metformin = any(bool(_METFORMIN_WORD_RE.search(ing)) for ing in unique_sorted)
    # Canonicalize salt/alias if exact metformin token is present in an ingredient
    canonical_ings: list[str] = []
    for ing in unique_sorted:
        if _METFORMIN_WORD_RE.search(ing) and ing == "metformin":
            canonical_ings.append("metformin")
        else:
            canonical_ings.append(ing)

    final_ings = tuple(sorted(set(canonical_ings)))
    generic_name = " + ".join(final_ings)
    return DrugNormalizationResult(
        generic_name=generic_name,
        ingredients=final_ings,
        is_metformin=is_metformin,
        status="MAPPED",
    )
