"""Unit and boundary tests for normalization, drug mapping, lab units, and research semantics."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from cohortguard.config import CohortGuardConfig
from cohortguard.drug_mapping import normalize_medication_description
from cohortguard.ingestion import run_ingestion
from cohortguard.lab_units import normalize_unit
from cohortguard.normalization import is_adult_at, parse_calendar_date, parse_finite_decimal
from cohortguard.oracle import verify_research_agreement
from cohortguard.research import run_research_sql
from tests.fixtures_factory import TEST_HMAC_KEY, SyntheticDatasetBuilder


@pytest.mark.parametrize(
    ("raw", "expected_date", "expected_err"),
    [
        ("2020-01-31", date(2020, 1, 31), None),
        ("2020-01-31T23:59:59Z", date(2020, 1, 31), None),
        ("2020-01-31T00:15:00+05:30", date(2020, 1, 31), None),
        ("2020-01-31T23:55:00-08:00", date(2020, 1, 31), None),
        ("2020-01-31T12:00:00.123456Z", date(2020, 1, 31), None),
        (" 2020-02-29 ", date(2020, 2, 29), None),
        ("2019-02-29", None, "INVALID_DATE"),
        ("2020-13-01", None, "INVALID_DATE"),
        ("2020-04-31", None, "INVALID_DATE"),
        ("2020-04-30T25:00:00Z", None, "INVALID_DATE"),
        ("2020-04-30T10:00:00+25:00", None, "INVALID_DATE"),
        ("04/05/2020", None, "INVALID_DATE"),
        ("   ", None, "MISSING_REQUIRED_DATE"),
    ],
)
def test_calendar_date_parsing(raw: str, expected_date: date | None, expected_err: str | None) -> None:
    parsed, _trimmed, err = parse_calendar_date(raw)
    assert parsed == expected_date
    assert err == expected_err


def test_age_and_leap_birthday_boundaries() -> None:
    # Exact 18th birthday vs day before
    assert is_adult_at(date(2002, 6, 15), date(2020, 6, 15)) is True
    assert is_adult_at(date(2002, 6, 15), date(2020, 6, 14)) is False
    # Year boundary
    assert is_adult_at(date(2002, 12, 31), date(2020, 1, 1)) is False
    # Leap birthday Feb 29 clamped to Feb 28 in non-leap 2022
    assert is_adult_at(date(2004, 2, 29), date(2022, 2, 28)) is True
    assert is_adult_at(date(2004, 2, 29), date(2022, 2, 27)) is False


@pytest.mark.parametrize(
    ("raw", "expected_val", "expected_err"),
    [
        ("5.7", Decimal("5.7"), None),
        ("5.70001", Decimal("5.70001"), None),
        (" 6.1 ", Decimal("6.1"), None),
        ("+6.0", Decimal("6.0"), None),
        ("6e0", Decimal("6"), None),
        ("NaN", None, "NONFINITE_VALUE"),
        ("Infinity", None, "NONFINITE_VALUE"),
        ("-Infinity", None, "NONFINITE_VALUE"),
        ("6,1", None, "INVALID_NUMERIC_VALUE"),
        ("high", None, "INVALID_NUMERIC_VALUE"),
        ("", None, "MISSING_REQUIRED_VALUE"),
    ],
)
def test_finite_decimal_parsing(raw: str, expected_val: Decimal | None, expected_err: str | None) -> None:
    val, _trimmed, err = parse_finite_decimal(raw)
    assert val == expected_val
    assert err == expected_err


def test_drug_mapping_and_metformin_boundaries() -> None:
    assert normalize_medication_description("metformin").is_metformin is True
    assert normalize_medication_description("METFORMIN").is_metformin is True
    res_er = normalize_medication_description(
        "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet"
    )
    assert res_er.is_metformin is True
    assert "metformin" in res_er.generic_name

    combo1 = normalize_medication_description("Metformin 500 MG / Sitagliptin 50 MG Oral Tablet")
    combo2 = normalize_medication_description("Sitagliptin 50 MG / Metformin 500 MG Oral Tablet")
    assert combo1.is_metformin is True
    assert combo1.generic_name == combo2.generic_name

    # Substring false positive must NOT match
    assert normalize_medication_description("metforminx 500 MG").is_metformin is False
    assert normalize_medication_description("Insulin Glargine 100 UNT/ML").is_metformin is False


def test_lab_unit_normalization() -> None:
    assert normalize_unit("%", "%", "numeric").canonical_unit == "%"
    assert normalize_unit("percent", "%", "numeric").canonical_unit == "%"
    assert normalize_unit("mmol/mol", "%", "numeric").error_reason == "WRONG_UNIT"
    assert normalize_unit("mg/dL", "%", "numeric").error_reason == "WRONG_UNIT"
    assert normalize_unit("", "%", "numeric").error_reason == "MISSING_REQUIRED_UNIT"
    # Categorical / text observation does not require unit
    assert normalize_unit("", None, "text").error_reason is None


def test_research_semantics_and_oracle_agreement(tmp_path: Path) -> None:
    """Test R-01..R-32 boundary cases against both DuckDB SQL and independent Python oracle."""
    ds = SyntheticDatasetBuilder()

    # 1-10: 10 qualifying control patients
    for i in range(1, 11):
        ds.add_qualifying_patient(i, birth_date="1980-05-10")

    # 11 (R-03): Diagnosis AFTER all events -> QUALIFIES (+1 => 11)
    p11 = "SYN-PAT-0011"
    ds.patients.append([p11, "1985-01-01", "", "F11", "L11", "Addr11"])
    ds.medications.append(["2020-01-10T08:00:00Z", "", p11, "860975", "Metformin 500 MG"])
    ds.observations.append(["2020-02-01T08:00:00Z", p11, "4548-4", "HbA1c", "5.70001", "%", "numeric"])
    ds.conditions.append(["2021-01-01", "", p11, "44054006", "Diabetes"])

    # 12 (R-07 + R-28): Leap birthday 2004-02-29, first metformin 2022-02-28 -> QUALIFIES (+1 => 12)
    p12 = "SYN-PAT-0012"
    ds.patients.append([p12, "2004-02-29", "", "F12", "L12", "Addr12"])
    ds.conditions.append(["2022-01-01", "", p12, "44054006", "Diabetes"])
    ds.medications.append(["2022-02-28T08:00:00Z", "", p12, "860975", "Metformin 500 MG"])
    ds.observations.append(["2022-03-01T08:00:00Z", p12, "4548-4", "HbA1c", "6.0", "%", "numeric"])

    # 13 (R-29): Offset crosses UTC boundary, written day is later -> QUALIFIES (+1 => 13)
    p13 = "SYN-PAT-0013"
    ds.patients.append([p13, "1980-01-01", "", "F13", "L13", "Addr13"])
    ds.conditions.append(["2020-01-01", "", p13, "44054006", "Diabetes"])
    ds.medications.append(["2020-07-01T23:30:00-05:00", "", p13, "860975", "Metformin 500 MG"])
    ds.observations.append(["2020-07-02T00:15:00+05:00", p13, "4548-4", "HbA1c", "6.2", "%", "numeric"])

    # Excluded cases (must NOT increase count above 13):
    # 14 (R-05): Wrong diabetes code (15777000 Prediabetes)
    p14 = "SYN-PAT-0014"
    ds.patients.append([p14, "1980-01-01", "", "F14", "L14", "Addr14"])
    ds.conditions.append(["2020-01-01", "", p14, "15777000", "Prediabetes"])
    ds.medications.append(["2020-02-01T08:00:00Z", "", p14, "860975", "Metformin 500 MG"])
    ds.observations.append(["2020-03-01T08:00:00Z", p14, "4548-4", "HbA1c", "7.0", "%", "numeric"])

    # 15 (R-09): First metformin at 17, another at 19 -> EXCLUDED
    p15 = "SYN-PAT-0015"
    ds.patients.append([p15, "2002-06-15", "", "F15", "L15", "Addr15"])
    ds.conditions.append(["2020-01-01", "", p15, "44054006", "Diabetes"])
    ds.medications.append(["2020-06-14T08:00:00Z", "", p15, "860975", "Metformin 500 MG"])
    ds.medications.append(["2021-06-16T08:00:00Z", "", p15, "860975", "Metformin 500 MG"])
    ds.observations.append(["2022-01-01T08:00:00Z", p15, "4548-4", "HbA1c", "7.5", "%", "numeric"])

    # 16 (R-12): Same-day timestamp later clock time -> EXCLUDED
    p16 = "SYN-PAT-0016"
    ds.patients.append([p16, "1980-01-01", "", "F16", "L16", "Addr16"])
    ds.conditions.append(["2020-01-01", "", p16, "44054006", "Diabetes"])
    ds.medications.append(["2020-07-01T08:00:00Z", "", p16, "860975", "Metformin 500 MG"])
    ds.observations.append(["2020-07-01T23:59:59Z", p16, "4548-4", "HbA1c", "8.0", "%", "numeric"])

    # 17 (R-15 + R-17): Exact 5.7 and 5.69999 -> EXCLUDED
    p17 = "SYN-PAT-0017"
    ds.patients.append([p17, "1980-01-01", "", "F17", "L17", "Addr17"])
    ds.conditions.append(["2020-01-01", "", p17, "44054006", "Diabetes"])
    ds.medications.append(["2020-07-01T08:00:00Z", "", p17, "860975", "Metformin 500 MG"])
    ds.observations.append(["2020-08-01T08:00:00Z", p17, "4548-4", "HbA1c", "5.7", "%", "numeric"])
    ds.observations.append(["2020-09-01T08:00:00Z", p17, "4548-4", "HbA1c", "5.69999", "%", "numeric"])

    # 18 (R-23): Wrong HbA1c unit (mmol/mol) -> REJECTED & EXCLUDED
    p18 = "SYN-PAT-0018"
    ds.patients.append([p18, "1980-01-01", "", "F18", "L18", "Addr18"])
    ds.conditions.append(["2020-01-01", "", p18, "44054006", "Diabetes"])
    ds.medications.append(["2020-07-01T08:00:00Z", "", p18, "860975", "Metformin 500 MG"])
    ds.observations.append(["2020-08-01T08:00:00Z", p18, "4548-4", "HbA1c", "50", "mmol/mol", "numeric"])

    data_dir = ds.write(tmp_path / "data")
    out_dir = tmp_path / "out"
    cfg = CohortGuardConfig(output_dir=out_dir, hmac_key=TEST_HMAC_KEY, duckdb_threads=1)
    run_ingestion(data_dir, cfg)

    sql_res = run_research_sql(cfg.store_path, threads=1)
    oracle_res, internal_count = verify_research_agreement(cfg.store_path, threads=1)
    assert sql_res.distinct_count == 13
    assert internal_count == 13
    assert oracle_res.verified is True
    assert oracle_res.set_equality is True
