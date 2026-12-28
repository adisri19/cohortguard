"""Deterministic synthetic public-demo dataset bootstrap (zero organizer data)."""

from __future__ import annotations

import csv
from pathlib import Path

from cohortguard.config import CohortGuardConfig
from cohortguard.ingestion import run_ingestion
from cohortguard.oracle import verify_research_agreement
from cohortguard.proof_card import write_proof_card


def ensure_public_demo_store(demo_root: Path) -> Path:
    """Create and verify a synthetic 35-patient demo store if not already present.

    Never uses or exposes organizer dataset records.
    """
    out_dir = demo_root / "var"
    store_path = out_dir / "curated.duckdb"
    if store_path.exists() and (out_dir / "proof_card.json").exists():
        return store_path

    data_dir = demo_root / "synthetic_data"
    data_dir.mkdir(parents=True, exist_ok=True)

    patients: list[list[str]] = []
    conditions: list[list[str]] = []
    medications: list[list[str]] = []
    observations: list[list[str]] = []

    # 22 qualifying adult diabetic patients on metformin with later HbA1c > 5.7%
    for i in range(1, 23):
        pid = f"DEMO-PAT-{i:04d}"
        patients.append([pid, f"{1965 + (i % 25)}-04-12", f"000-00-{i:04d}", f"Demo{i}", "Synthetic", "000 Demo Ave"])
        conditions.append(["2019-03-10", "", pid, "44054006", "Diabetes"])
        medications.append([
            "2020-05-01T09:00:00Z",
            "",
            pid,
            "860975",
            "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
        ])
        observations.append([
            "2020-08-15T10:30:00Z",
            pid,
            "4548-4",
            "Hemoglobin A1c/Hemoglobin.total in Blood",
            f"{6.0 + (i % 5) * 0.4:.1f}",
            "%",
            "numeric",
        ])

    # 8 diabetic patients with HbA1c <= 5.7% (non-qualifying for research, >= 10 total diabetics)
    for i in range(23, 31):
        pid = f"DEMO-PAT-{i:04d}"
        patients.append([pid, "1978-07-20", f"000-00-{i:04d}", f"Demo{i}", "Synthetic", "000 Demo Ave"])
        conditions.append(["2019-06-01", "", pid, "44054006", "Diabetes"])
        medications.append(["2020-06-01T08:00:00Z", "", pid, "860975", "Metformin 500 MG Oral Tablet"])
        observations.append(["2020-09-01T08:00:00Z", pid, "4548-4", "HbA1c", "5.5", "%", "numeric"])

    # 5 patients with a rare condition "9990001" to demonstrate <10 suppression
    for i in range(31, 36):
        pid = f"DEMO-PAT-{i:04d}"
        patients.append([pid, "1988-02-14", f"000-00-{i:04d}", f"Demo{i}", "Synthetic", "000 Demo Ave"])
        conditions.append(["2021-01-10", "", pid, "9990001", "Rare Synthetic Condition"])

    # Intentional bad-input & duplicate rows for realistic Data Quality reconciliation
    observations.append(["2020-08-15T10:30:00Z", "DEMO-PAT-0001", "4548-4", "HbA1c", "6.4", "%", "numeric"])  # exact dup
    observations.append(["2020-09-10T08:00:00Z", "DEMO-PAT-0002", "4548-4", "HbA1c", "52", "mmol/mol", "numeric"])  # wrong unit
    observations.append(["2019-02-29T08:00:00Z", "DEMO-PAT-0003", "4548-4", "HbA1c", "6.8", "%", "numeric"])  # invalid date
    observations.append(["2020-09-15T08:00:00Z", "UNKNOWN-DEMO-999", "4548-4", "HbA1c", "7.1", "%", "numeric"])  # orphan
    medications.append(["2020-05-10T08:00:00Z", "2020-05-01T08:00:00Z", "DEMO-PAT-0004", "860975", "Metformin 500 MG"])  # stop < start

    files = [
        ("patients.csv", ["Id", "BIRTHDATE", "SSN", "FIRST", "LAST", "ADDRESS"], patients),
        ("conditions.csv", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"], conditions),
        ("medications.csv", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"], medications),
        ("observations.csv", ["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"], observations),
    ]
    for fname, header, rows in files:
        with (data_dir / fname).open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)

    cfg = CohortGuardConfig(
        output_dir=out_dir,
        hmac_key=b"public-synthetic-demo-only-nonsecret-key",
        min_cohort_size=10,
        duckdb_threads=1,
    )
    run_ingestion(data_dir, cfg)
    oracle_res, internal_count = verify_research_agreement(cfg.store_path, min_cohort_size=10, threads=1)
    write_proof_card(cfg, oracle_res, internal_count)
    return store_path
