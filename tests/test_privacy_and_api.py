"""Privacy, pseudonymization, threshold suppression, and FastAPI HTTP contract tests."""

from __future__ import annotations

from pathlib import Path

import duckdb
from fastapi.testclient import TestClient

from cohortguard.api.app import create_app
from cohortguard.config import CohortGuardConfig
from cohortguard.ingestion import run_ingestion
from cohortguard.oracle import verify_research_agreement
from cohortguard.privacy import Pseudonymizer
from cohortguard.proof_card import write_proof_card
from tests.fixtures_factory import TEST_HMAC_KEY, SyntheticDatasetBuilder


def test_pseudonymizer_stability_and_namespace_separation() -> None:
    p = Pseudonymizer(TEST_HMAC_KEY)
    t1 = p.token("patient", "ABC-123")
    t2 = p.token("patient", "ABC-123")
    t_enc = p.token("encounter", "ABC-123")
    assert t1 == t2
    assert t1 != t_enc
    assert "ABC-123" not in t1


def test_api_suppression_threshold_and_canary_absence(tmp_path: Path) -> None:
    ds = SyntheticDatasetBuilder()
    # 10 qualifying patients with Diabetes + Metformin + HbA1c > 5.7
    for i in range(1, 11):
        ds.add_qualifying_patient(i)

    # 9 patients with a rare condition "9990001" (must be suppressed!)
    # Plus 1 patient with 15 observations for another rare code "8880001" (still 1 patient -> suppressed!)
    for i in range(1, 10):
        ds.conditions.append(["2020-01-01", "", f"SYN-PAT-{i:04d}", "9990001", "Rare Condition"])
    for k in range(15):
        ds.observations.append([f"2020-01-{k+1:02d}T08:00:00Z", "SYN-PAT-0001", "8880001", "Rare Lab", str(10 + k), "%", "numeric"])

    data_dir = ds.write(tmp_path / "data")
    out_dir = tmp_path / "out"
    cfg = CohortGuardConfig(output_dir=out_dir, hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    run_ingestion(data_dir, cfg)
    oracle_res, internal_count = verify_research_agreement(cfg.store_path, threads=1)
    write_proof_card(cfg, oracle_res, internal_count)

    # Verify curated DuckDB contains zero canary PII
    con = duckdb.connect(str(cfg.store_path), read_only=True)
    try:
        cols = [r[0] for r in con.execute("DESCRIBE patients").fetchall()]
        assert cols == ["patient_key", "birth_date"]
        keys = [r[0] for r in con.execute("SELECT patient_key FROM patients").fetchall()]
        assert all("SYN-PAT-" not in k for k in keys)
    finally:
        con.close()

    client = TestClient(create_app(cfg.store_path, min_cohort_size=10, threads=1))

    # Health check
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["ready"] is True

    # Research endpoint: exactly 10 -> allowed!
    r_res = client.get("/api/research")
    assert r_res.status_code == 200
    assert r_res.json()["count"] == 10
    assert r_res.json()["verification_status"] == "VERIFIED"

    # Diagnosis count = 10 -> allowed
    r_diag = client.post("/api/cohorts/count", json={"filters": [{"kind": "diagnosis", "code": "44054006"}]})
    assert r_diag.status_code == 200
    assert r_diag.json()["count"] == 10

    # Drug count = 10 -> allowed
    r_drug = client.post("/api/cohorts/count", json={"filters": [{"kind": "drug", "generic_name": "metformin"}]})
    assert r_drug.status_code == 200
    assert r_drug.json()["count"] == 10

    # Lab count = 10 -> allowed
    r_lab = client.post("/api/cohorts/count", json={"filters": [{"kind": "lab", "code": "4548-4", "operator": "gt", "value": "5.7", "unit": "%"}]})
    assert r_lab.status_code == 200
    assert r_lab.json()["count"] == 10

    # Rare condition (9 patients < 10) -> HTTP 403 COHORT_TOO_SMALL, no '9' in body
    r_small = client.post("/api/cohorts/count", json={"filters": [{"kind": "diagnosis", "code": "9990001"}]})
    assert r_small.status_code == 403
    assert r_small.json()["code"] == "COHORT_TOO_SMALL"
    assert "9" not in r_small.text

    # 15 observations for 1 patient -> still 1 distinct patient -> HTTP 403 COHORT_TOO_SMALL
    r_one = client.post("/api/cohorts/count", json={"filters": [{"kind": "lab", "code": "8880001", "operator": "gte", "value": "10"}]})
    assert r_one.status_code == 403
    assert r_one.json()["code"] == "COHORT_TOO_SMALL"

    # Zero matching -> HTTP 403 COHORT_TOO_SMALL, no '0' in body
    r_zero = client.post("/api/cohorts/count", json={"filters": [{"kind": "diagnosis", "code": "0000000"}]})
    assert r_zero.status_code == 403
    assert r_zero.json()["code"] == "COHORT_TOO_SMALL"

    # SQL injection / invalid input -> HTTP 422, no raw input echoed
    canary_inj = "44054006' OR 1=1 -- CANARY_ECHO"
    r_inj = client.post("/api/cohorts/count", json={"filters": [{"kind": "diagnosis", "code": canary_inj}]})
    assert r_inj.status_code == 422
    assert "CANARY_ECHO" not in r_inj.text

    # Extra unknown field -> HTTP 422
    r_extra = client.post("/api/cohorts/count", json={"filters": [{"kind": "diagnosis", "code": "44054006", "sql": "DROP TABLE"}]})
    assert r_extra.status_code == 422

    # Bad-input demo endpoints
    for scenario in ("wrong_unit", "impossible_date", "orphan_patient", "small_cohort", "sql_injection"):
        r_demo = client.post("/api/demo/bad-input", json={"scenario_id": scenario})
        assert r_demo.status_code == 200

    # Adversarial regression: single-letter or substring drug filter must NOT match via LIKE %a%
    r_sub_drug = client.post("/api/cohorts/count", json={"filters": [{"kind": "drug", "generic_name": "a"}]})
    assert r_sub_drug.status_code == 403
    assert r_sub_drug.json()["code"] == "COHORT_TOO_SMALL"

    # Adversarial regression: NaN, Infinity, empty filters, >5 filters, invalid operator -> 422 without echo
    for bad_payload in (
        {"filters": []},
        {"filters": [{"kind": "diagnosis", "code": "44054006"}] * 6},
        {"filters": [{"kind": "lab", "code": "4548-4", "operator": "gt", "value": "NaN"}]},
        {"filters": [{"kind": "lab", "code": "4548-4", "operator": "gt", "value": "Infinity"}]},
        {"filters": [{"kind": "lab", "code": "4548-4", "operator": "LIKE", "value": "5.7"}]},
    ):
        r_bad = client.post("/api/cohorts/count", json=bad_payload)
        assert r_bad.status_code == 422
        assert r_bad.json()["code"] == "VALIDATION_ERROR"

    # Multi-filter AND intersection (diagnosis + drug + lab = 10) + no-store header
    r_multi = client.post(
        "/api/cohorts/count",
        json={
            "filters": [
                {"kind": "diagnosis", "code": "44054006"},
                {"kind": "drug", "generic_name": "metformin"},
                {"kind": "lab", "code": "4548-4", "operator": "gt", "value": "5.7", "unit": "%"},
            ]
        },
    )
    assert r_multi.status_code == 200
    assert r_multi.json()["count"] == 10
    assert r_multi.headers.get("cache-control") == "no-store"


def test_api_not_ready_returns_503(tmp_path: Path) -> None:
    missing_store = tmp_path / "does_not_exist.duckdb"
    client = TestClient(create_app(missing_store, min_cohort_size=10, threads=1))
    r_health = client.get("/api/health")
    assert r_health.status_code == 503
    assert r_health.json()["ready"] is False
    assert not missing_store.exists()


def test_public_demo_bootstrap_and_security_headers(tmp_path: Path) -> None:
    from cohortguard.demo_bootstrap import ensure_public_demo_store

    store_path = ensure_public_demo_store(tmp_path / "demo")
    client = TestClient(create_app(store_path, min_cohort_size=10, threads=1, demo_mode=True))

    r_h = client.get("/api/health")
    assert r_h.status_code == 200
    assert r_h.json()["mode"] == "synthetic_demo"
    assert r_h.headers.get("x-content-type-options") == "nosniff"
    assert r_h.headers.get("x-frame-options") == "DENY"
    assert r_h.headers.get("referrer-policy") == "no-referrer"
    assert "default-src 'self'" in (r_h.headers.get("content-security-policy") or "")

    r_res = client.get("/api/research")
    assert r_res.status_code == 200
    assert r_res.json()["count"] == 22
    assert r_res.json()["verification_status"] == "VERIFIED"

    r_small = client.post("/api/cohorts/count", json={"filters": [{"kind": "diagnosis", "code": "9990001"}]})
    assert r_small.status_code == 403
    assert r_small.json()["code"] == "COHORT_TOO_SMALL"

    r_big = client.post(
        "/api/cohorts/count",
        content="{" + " " * 20000 + "}",
        headers={"Content-Type": "application/json", "Content-Length": "20002"},
    )
    assert r_big.status_code == 413
