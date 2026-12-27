"""Parameterized aggregate-only cohort query builder."""

from __future__ import annotations

from pathlib import Path

from cohortguard.api.models import CohortFilter, DiagnosisFilter, DrugFilter, LabFilter
from cohortguard.config import DEFAULT_MIN_COHORT_SIZE
from cohortguard.privacy import DisclosureDecision, apply_disclosure_gate
from cohortguard.store import open_readonly

_OP_MAP: dict[str, str] = {
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
    "eq": "=",
}


def count_cohort_patients(
    store_path: Path,
    filters: list[CohortFilter],
    min_cohort_size: int = DEFAULT_MIN_COHORT_SIZE,
    threads: int = 4,
) -> tuple[DisclosureDecision, str]:
    """Compute distinct patient count for bounded AND-combined filters using EXISTS.

    Returns (DisclosureDecision, snapshot_run_id).
    """
    where_clauses: list[str] = []
    params: list[object] = []

    for flt in filters:
        if isinstance(flt, DiagnosisFilter):
            where_clauses.append(
                "EXISTS (SELECT 1 FROM conditions c WHERE c.patient_key = p.patient_key AND c.code = ?)"
            )
            params.append(flt.code)
        elif isinstance(flt, DrugFilter):
            if flt.generic_name == "metformin":
                where_clauses.append(
                    "EXISTS (SELECT 1 FROM medications m WHERE m.patient_key = p.patient_key AND m.is_metformin = TRUE)"
                )
            else:
                where_clauses.append(
                    "EXISTS (SELECT 1 FROM medications m WHERE m.patient_key = p.patient_key "
                    "AND list_contains(string_split(m.generic_name, ' + '), ?))"
                )
                params.append(flt.generic_name)
        elif isinstance(flt, LabFilter):
            sql_op = _OP_MAP[flt.operator]
            if flt.unit is not None:
                where_clauses.append(
                    f"EXISTS (SELECT 1 FROM observations o WHERE o.patient_key = p.patient_key "
                    f"AND o.code = ? AND o.obs_type = 'numeric' AND o.canonical_unit = ? "
                    f"AND o.numeric_value {sql_op} CAST(? AS DECIMAL(18, 6)))"
                )
                params.extend([flt.code, flt.unit, str(flt.value)])
            else:
                where_clauses.append(
                    f"EXISTS (SELECT 1 FROM observations o WHERE o.patient_key = p.patient_key "
                    f"AND o.code = ? AND o.obs_type = 'numeric' "
                    f"AND o.numeric_value {sql_op} CAST(? AS DECIMAL(18, 6)))"
                )
                params.extend([flt.code, str(flt.value)])

    sql = "SELECT COUNT(DISTINCT p.patient_key) FROM patients p WHERE " + " AND ".join(where_clauses)
    con = open_readonly(store_path, threads=threads)
    try:
        run_id = con.execute("SELECT run_id FROM snapshot_meta LIMIT 1").fetchone()[0]
        raw_count = int(con.execute(sql, params).fetchone()[0])
    finally:
        con.close()

    return apply_disclosure_gate(raw_count, min_cohort_size=min_cohort_size), str(run_id)
