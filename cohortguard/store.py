"""DuckDB analytical store lifecycle, validation, and atomic publication."""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb

from cohortguard.config import SCHEMA_VERSION
from cohortguard.errors import StorageError

_SCHEMA_SQL_PATH = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def load_schema_sql() -> str:
    """Load the curated DuckDB schema SQL."""
    if not _SCHEMA_SQL_PATH.exists():
        raise StorageError("Schema SQL file is missing.", "MISSING_SCHEMA_SQL")
    return _SCHEMA_SQL_PATH.read_text(encoding="utf-8")


def open_readonly(store_path: Path, threads: int = 4) -> duckdb.DuckDBPyConnection:
    """Open an existing curated DuckDB store in read-only mode and validate readiness."""
    if not store_path.exists() or not store_path.is_file():
        raise StorageError("Curated store does not exist.", "STORE_NOT_FOUND")
    try:
        con = duckdb.connect(str(store_path), read_only=True)
        con.execute(f"SET threads={int(threads)}")
        meta = con.execute(
            "SELECT schema_version, status FROM snapshot_meta LIMIT 1"
        ).fetchone()
    except Exception as exc:
        raise StorageError("Curated store is corrupted or unreadable.", "STORE_CORRUPT") from exc

    if meta is None or meta[1] != "SUCCESS":
        con.close()
        raise StorageError("Curated store snapshot is not ready.", "STORE_NOT_READY")
    if meta[0] != SCHEMA_VERSION:
        con.close()
        raise StorageError("Unsupported curated store schema version.", "UNSUPPORTED_SCHEMA")
    return con


def validate_candidate_store(candidate_path: Path, threads: int = 4) -> None:
    """Verify relational invariants and metadata on a candidate DuckDB file before publish."""
    try:
        con = duckdb.connect(str(candidate_path), read_only=True)
        con.execute(f"SET threads={int(threads)}")
    except Exception as exc:
        raise StorageError("Candidate store could not be opened.", "CANDIDATE_CORRUPT") from exc

    try:
        meta = con.execute("SELECT schema_version, status FROM snapshot_meta LIMIT 1").fetchone()
        if meta is None or meta[0] != SCHEMA_VERSION or meta[1] != "SUCCESS":
            raise StorageError("Candidate metadata validation failed.", "CANDIDATE_INVALID_META")

        # Referential integrity: every event patient_key must exist in patients
        for table in ("conditions", "medications", "observations"):
            orphans = con.execute(
                f"SELECT COUNT(*) FROM {table} e "
                f"LEFT JOIN patients p ON e.patient_key = p.patient_key "
                f"WHERE p.patient_key IS NULL"
            ).fetchone()[0]
            if orphans > 0:
                raise StorageError(
                    f"Candidate store failed FK check on {table}.", "FK_INTEGRITY_ERROR"
                )

        # Row conservation check in normalization_summary
        unconserved = con.execute(
            "SELECT COUNT(*) FROM normalization_summary WHERE NOT conserved"
        ).fetchone()[0]
        if unconserved > 0:
            raise StorageError("Row conservation invariant failed.", "CONSERVATION_ERROR")
    finally:
        con.close()


def publish_candidate_store(candidate_path: Path, target_path: Path) -> None:
    """Atomically replace target_path with validated candidate_path."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    # Remove stale WAL/tmp if present for target only after candidate is validated
    wal_path = Path(str(target_path) + ".wal")
    if wal_path.exists():
        wal_path.unlink(missing_ok=True)
    os.replace(candidate_path, target_path)


def read_snapshot_summary(store_path: Path, threads: int = 4) -> dict[str, object]:
    """Return safe snapshot metadata and per-file normalization summary."""
    con = open_readonly(store_path, threads=threads)
    try:
        meta_row = con.execute(
            "SELECT schema_version, rules_version, run_id, input_fingerprint, "
            "executed_at, status, date_shifted, min_cohort_size "
            "FROM snapshot_meta LIMIT 1"
        ).fetchone()
        summary_rows = con.execute(
            "SELECT source_file, source_logical_rows, accepted_rows, rejected_rows, "
            "removed_duplicate_rows, conserved, reason_counts_json, transformation_counts_json "
            "FROM normalization_summary ORDER BY source_file"
        ).fetchall()
    finally:
        con.close()

    return {
        "schema_version": meta_row[0],
        "rules_version": meta_row[1],
        "run_id": meta_row[2],
        "input_fingerprint": meta_row[3],
        "executed_at": meta_row[4],
        "status": meta_row[5],
        "date_shifted": bool(meta_row[6]),
        "min_cohort_size": int(meta_row[7]),
        "tables": [
            {
                "source_file": r[0],
                "source_logical_rows": int(r[1]),
                "accepted_rows": int(r[2]),
                "rejected_rows": int(r[3]),
                "removed_duplicate_rows": int(r[4]),
                "conserved": bool(r[5]),
                "reason_counts": json.loads(r[6]),
                "transformation_counts": json.loads(r[7]),
            }
            for r in summary_rows
        ],
    }
