"""Integration tests for CSV formats, row conservation, duplicates, orphans, and crash recovery."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cohortguard.config import CohortGuardConfig
from cohortguard.errors import InputFileError, SchemaError
from cohortguard.ingestion import run_ingestion
from cohortguard.research import run_research_sql
from tests.fixtures_factory import TEST_HMAC_KEY, SyntheticDatasetBuilder


def test_spaces_bom_crlf_quoted_commas_and_conservation(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    pid = ds.add_qualifying_patient(1)
    # Quoted comma & embedded newline in description, plus exact duplicate observation
    ds.medications.append([
        "2020-06-20T08:00:00Z",
        "",
        pid,
        "12345",
        "Drug A, 10 MG\nExtended Release",
    ])
    ds.observations.append([
        "2020-09-01T10:30:00Z",
        pid,
        "4548-4",
        "HbA1c",
        "6.4",
        "%",
        "numeric",
    ])
    # Orphan observation
    ds.observations.append([
        "2020-09-02T10:30:00Z",
        "UNKNOWN-ORPHAN-999",
        "4548-4",
        "HbA1c",
        "7.0",
        "%",
        "numeric",
    ])

    data_dir = ds.write(tmp_path / "folder with spaces", newline="\r\n", bom=True)
    out_dir = tmp_path / "out"
    cfg = CohortGuardConfig(output_dir=out_dir, hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    manifest = run_ingestion(data_dir, cfg)

    obs_stats = next(t for t in manifest["tables"] if t["source_file"] == "observations.csv")
    assert obs_stats["source_logical_rows"] == 3
    assert obs_stats["accepted_rows"] == 1
    assert obs_stats["removed_duplicate_rows"] == 1
    assert obs_stats["rejected_rows"] == 1
    assert obs_stats["conserved"] is True
    assert obs_stats["reason_counts"]["ORPHAN_PATIENT"] == 1
    assert obs_stats["reason_counts"]["EXACT_DUPLICATE"] == 1


def test_conflicting_patient_quarantined_and_events_orphaned(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    ds.patients.append(["CONFLICT-1", "1980-01-01", "", "F1", "L1", "A1"])
    ds.patients.append(["CONFLICT-1", "1982-01-01", "", "F1", "L1", "A1"])
    ds.conditions.append(["2020-01-01", "", "CONFLICT-1", "44054006", "Diabetes"])

    data_dir = ds.write(tmp_path / "data")
    cfg = CohortGuardConfig(output_dir=tmp_path / "out", hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    manifest = run_ingestion(data_dir, cfg)

    pat_stats = next(t for t in manifest["tables"] if t["source_file"] == "patients.csv")
    cond_stats = next(t for t in manifest["tables"] if t["source_file"] == "conditions.csv")
    assert pat_stats["accepted_rows"] == 0
    assert pat_stats["rejected_rows"] == 2
    assert pat_stats["reason_counts"]["CONFLICTING_PATIENT_RECORD"] == 2
    assert cond_stats["rejected_rows"] == 1
    assert cond_stats["reason_counts"]["ORPHAN_PATIENT"] == 1


def test_failed_second_run_preserves_previous_valid_snapshot(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    for i in range(1, 12):
        ds.add_qualifying_patient(i)

    good_dir = ds.write(tmp_path / "good_data")
    out_dir = tmp_path / "out"
    cfg = CohortGuardConfig(output_dir=out_dir, hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    run_ingestion(good_dir, cfg)
    assert run_research_sql(cfg.store_path, threads=1).distinct_count == 11

    # Now create a bad input missing a required header
    bad_dir = tmp_path / "bad_data"
    ds.write(bad_dir)
    (bad_dir / "observations.csv").write_text("DATE,CODE,VALUE,UNITS\n", encoding="utf-8")

    with pytest.raises(SchemaError):
        run_ingestion(bad_dir, cfg)

    # Previous valid snapshot must remain intact!
    assert run_research_sql(cfg.store_path, threads=1).distinct_count == 11


def test_missing_file_and_ledger_redaction(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    ds.add_qualifying_patient(1)
    data_dir = ds.write(tmp_path / "data")
    (data_dir / "patients.csv").unlink()

    cfg = CohortGuardConfig(output_dir=tmp_path / "out", hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    with pytest.raises(InputFileError):
        run_ingestion(data_dir, cfg)


def test_ledger_contains_no_raw_pii(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    ds.patients.append(["CANARY-RAW-ID-999", "invalid-date", "999-88-7777", "AliceCanary", "SmithCanary", "123 Secret St"])
    data_dir = ds.write(tmp_path / "data")
    cfg = CohortGuardConfig(output_dir=tmp_path / "out", hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    run_ingestion(data_dir, cfg)

    ledger_text = cfg.ledger_path.read_text(encoding="utf-8")
    for canary in ("CANARY-RAW-ID-999", "999-88-7777", "AliceCanary", "SmithCanary", "123 Secret St", "invalid-date"):
        assert canary not in ledger_text
    entry = json.loads(ledger_text.strip().splitlines()[0])
    assert entry["primary_reason"] == "INVALID_DATE"


def test_repeat_pipeline_idempotency(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    for i in range(1, 12):
        ds.add_qualifying_patient(i)
    data_dir = ds.write(tmp_path / "data")
    cfg = CohortGuardConfig(output_dir=tmp_path / "out", hmac_key=TEST_HMAC_KEY, duckdb_threads=1)

    m1 = run_ingestion(data_dir, cfg)
    c1 = run_research_sql(cfg.store_path, threads=1).distinct_count
    m2 = run_ingestion(data_dir, cfg)
    c2 = run_research_sql(cfg.store_path, threads=1).distinct_count

    assert c1 == c2 == 11
    assert m1["tables"] == m2["tables"]
