"""Evidence-backed Research Proof Card (reproducibility & audit passport)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from cohortguard.audit import write_json_atomic
from cohortguard.config import CohortGuardConfig
from cohortguard.oracle import OracleVerificationResult
from cohortguard.privacy import apply_disclosure_gate
from cohortguard.store import read_snapshot_summary


def build_proof_card(
    config: CohortGuardConfig,
    oracle_result: OracleVerificationResult | None,
    internal_count: int | None,
) -> dict[str, object]:
    """Build a disclosure-safe Research Proof Card from verified snapshot metadata."""
    summary = read_snapshot_summary(config.store_path, threads=config.duckdb_threads)
    tables = summary["tables"]
    all_conserved = all(bool(t["conserved"]) for t in tables)

    if internal_count is not None:
        gate = apply_disclosure_gate(internal_count, min_cohort_size=config.min_cohort_size)
        research_release: dict[str, object] = (
            {"status": "ok", "distinct_patients": gate.count}
            if gate.allowed
            else {"status": "suppressed", "code": gate.code, "message": gate.message}
        )
    else:
        research_release = {"status": "not_evaluated"}

    if oracle_result is None:
        verification_block: dict[str, object] = {"status": "NOT_VERIFIED", "verified": False}
    elif oracle_result.verified:
        verification_block = {
            "status": "VERIFIED",
            "verified": True,
            "sql_count_matches_oracle": oracle_result.sql_count_matches_oracle,
            "set_equality": oracle_result.set_equality,
            "sql_duration_ms": oracle_result.sql_duration_ms,
            "oracle_duration_ms": oracle_result.oracle_duration_ms,
        }
    else:
        verification_block = {
            "status": "MISMATCH",
            "verified": False,
            "sql_count_matches_oracle": oracle_result.sql_count_matches_oracle,
            "set_equality": oracle_result.set_equality,
            "mismatch_count": oracle_result.mismatch_count,
        }

    return {
        "proof_card_version": "1.0.0",
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "snapshot": {
            "run_id": summary["run_id"],
            "schema_version": summary["schema_version"],
            "rules_version": summary["rules_version"],
            "input_fingerprint": summary["input_fingerprint"],
            "executed_at": summary["executed_at"],
            "date_shifted": summary["date_shifted"],
        },
        "data_integrity": {
            "all_tables_conserved": all_conserved,
            "table_count": len(tables),
            "source_logical_rows_total": sum(int(t["source_logical_rows"]) for t in tables),
            "accepted_rows_total": sum(int(t["accepted_rows"]) for t in tables),
            "rejected_rows_total": sum(int(t["rejected_rows"]) for t in tables),
            "removed_duplicate_rows_total": sum(
                int(t["removed_duplicate_rows"]) for t in tables
            ),
        },
        "privacy_policy": {
            "pseudonymization": "HMAC-SHA256 domain-separated",
            "min_cohort_size": config.min_cohort_size,
            "direct_identifiers_retained": False,
            "aggregate_only_api": True,
        },
        "oracle_verification": verification_block,
        "research_release": research_release,
        "reproduce_command": "python -m cohortguard run --data-dir <DATA_DIR> --output-dir <OUTPUT_DIR>",
    }


def write_proof_card(
    config: CohortGuardConfig,
    oracle_result: OracleVerificationResult | None,
    internal_count: int | None,
    target_path: Path | None = None,
) -> dict[str, object]:
    """Build and atomically write the Research Proof Card JSON."""
    card = build_proof_card(config, oracle_result, internal_count)
    write_json_atomic(card, target_path or config.proof_card_path)
    return card
