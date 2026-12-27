"""Independent Python oracle for verifying the official research cohort query."""

from __future__ import annotations

import calendar
import time
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from cohortguard.research import ResearchQueryParams, run_research_sql
from cohortguard.store import open_readonly


def _anniversary_date(birth_date: date, years: int) -> date:
    target_year = birth_date.year + years
    if birth_date.month == 2 and birth_date.day == 29 and not calendar.isleap(target_year):
        return date(target_year, 2, 28)
    return date(target_year, birth_date.month, birth_date.day)


@dataclass(frozen=True)
class OracleVerificationResult:
    """Safe verification summary comparing SQL and independent Python oracle."""

    verified: bool
    sql_count_matches_oracle: bool
    set_equality: bool
    sql_duration_ms: float
    oracle_duration_ms: float
    mismatch_count: int


def run_independent_oracle(
    store_path: Path,
    params: ResearchQueryParams | None = None,
    threads: int = 4,
) -> tuple[frozenset[str], float]:
    """Compute eligible patient_keys in pure Python without reusing research SQL."""
    p = params or ResearchQueryParams()
    t0 = time.perf_counter()
    con = open_readonly(store_path, threads=threads)
    try:
        patients: dict[str, date] = {
            row[0]: row[1]
            for row in con.execute("SELECT patient_key, birth_date FROM patients").fetchall()
        }
        diabetic_keys: set[str] = {
            row[0]
            for row in con.execute(
                "SELECT patient_key FROM conditions WHERE code = ?", [p.diabetes_code]
            ).fetchall()
        }
        first_metformin: dict[str, date] = {}
        for pkey, start_d in con.execute(
            "SELECT patient_key, start_date FROM medications WHERE is_metformin = TRUE"
        ).fetchall():
            prev = first_metformin.get(pkey)
            if prev is None or start_d < prev:
                first_metformin[pkey] = start_d

        # Pre-filter candidates who have both diabetes and adult first_metformin
        candidates: dict[str, date] = {}
        for pkey in diabetic_keys:
            fm_date = first_metformin.get(pkey)
            b_date = patients.get(pkey)
            if fm_date is None or b_date is None:
                continue
            if fm_date >= _anniversary_date(b_date, p.min_age):
                candidates[pkey] = fm_date

        eligible: set[str] = set()
        for pkey, obs_date, obs_type, num_val, unit in con.execute(
            "SELECT patient_key, observed_date, obs_type, numeric_value, canonical_unit "
            "FROM observations WHERE code = ?",
            [p.hba1c_code],
        ).fetchall():
            if pkey not in candidates:
                continue
            if obs_type != "numeric" or unit != p.hba1c_unit or num_val is None:
                continue
            dec_val = num_val if isinstance(num_val, Decimal) else Decimal(str(num_val))
            if dec_val > p.hba1c_threshold and obs_date > candidates[pkey]:
                eligible.add(pkey)
    finally:
        con.close()

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return frozenset(eligible), duration_ms


def verify_research_agreement(
    store_path: Path,
    params: ResearchQueryParams | None = None,
    min_cohort_size: int = 10,
    threads: int = 4,
) -> tuple[OracleVerificationResult, int]:
    """Compare SQL research result against independent Python oracle.

    Returns (OracleVerificationResult, internal_distinct_count).
    """
    sql_res = run_research_sql(
        store_path, params=params, min_cohort_size=min_cohort_size, threads=threads
    )
    oracle_keys, oracle_ms = run_independent_oracle(store_path, params=params, threads=threads)

    diff_count = len(sql_res.eligible_keys ^ oracle_keys)
    exact_match = diff_count == 0 and sql_res.distinct_count == len(oracle_keys)
    return (
        OracleVerificationResult(
            verified=exact_match,
            sql_count_matches_oracle=sql_res.distinct_count == len(oracle_keys),
            set_equality=diff_count == 0,
            sql_duration_ms=sql_res.duration_ms,
            oracle_duration_ms=oracle_ms,
            mismatch_count=diff_count,
        ),
        sql_res.distinct_count,
    )
