"""Official research query execution via parameterized DuckDB SQL."""

from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from cohortguard.config import DEFAULT_MIN_COHORT_SIZE
from cohortguard.errors import StorageError
from cohortguard.privacy import DisclosureDecision, apply_disclosure_gate
from cohortguard.store import open_readonly

_RESEARCH_SQL_PATH = Path(__file__).resolve().parent.parent / "sql" / "research.sql"

OFFICIAL_QUESTION = (
    "How many patients aged 18 or over when they started metformin, with type 2 diabetes "
    "(SNOMED 44054006), had at least one HbA1c (LOINC 4548-4) above 5.7% after their "
    "first metformin date?"
)


@dataclass(frozen=True)
class ResearchQueryParams:
    min_age: int = 18
    diabetes_code: str = "44054006"
    hba1c_code: str = "4548-4"
    hba1c_unit: str = "%"
    hba1c_threshold: Decimal = Decimal("5.7")


@dataclass(frozen=True)
class InternalResearchResult:
    """Internal result holding exact keys for oracle verification; never expose keys publicly."""

    eligible_keys: frozenset[str]
    distinct_count: int
    duration_ms: float
    disclosure: DisclosureDecision


def run_research_sql(
    store_path: Path,
    params: ResearchQueryParams | None = None,
    min_cohort_size: int = DEFAULT_MIN_COHORT_SIZE,
    threads: int = 4,
) -> InternalResearchResult:
    """Execute the parameterized research SQL against a read-only curated store."""
    if not _RESEARCH_SQL_PATH.exists():
        raise StorageError("Research SQL file is missing.", "MISSING_RESEARCH_SQL")

    p = params or ResearchQueryParams()
    sql = _RESEARCH_SQL_PATH.read_text(encoding="utf-8")
    t0 = time.perf_counter()
    con = open_readonly(store_path, threads=threads)
    try:
        rows = con.execute(
            sql,
            [
                p.min_age,
                p.min_age,
                p.min_age,
                p.min_age,
                p.diabetes_code,
                p.hba1c_code,
                p.hba1c_unit,
                str(p.hba1c_threshold),
            ],
        ).fetchall()
    finally:
        con.close()

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    keys = frozenset(r[0] for r in rows)
    disclosure = apply_disclosure_gate(len(keys), min_cohort_size=min_cohort_size)
    return InternalResearchResult(
        eligible_keys=keys,
        distinct_count=len(keys),
        duration_ms=duration_ms,
        disclosure=disclosure,
    )
