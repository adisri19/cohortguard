# Final Round Interview Guide (15-Minute Live Call)

## 5-Minute Code Tour
1. `cohortguard/ingestion.py`: Streams 4 CSVs, validates headers, quarantines conflicting patients, pseudonymizes IDs via `Pseudonymizer`, normalizes dates/drugs/units, writes redacted `rejected_ledger.jsonl`, and atomically publishes `curated.duckdb`.
2. `sql/research.sql` & `cohortguard/research.py`: Parameterized DuckDB SQL computing earliest metformin, exact 18th-birthday check, SNOMED `44054006`, and `4548-4` `> 5.7%` on a strictly later calendar day.
3. `cohortguard/oracle.py`: Independent pure-Python verifier comparing exact patient-key sets (`set_equality`).
4. `cohortguard/api/app.py` & `queries.py`: Typed Pydantic filters (`extra="forbid"`), `EXISTS` distinct-patient counting, and `apply_disclosure_gate` (`< 10` -> HTTP 403 `COHORT_TOO_SMALL`).

## Key Q&A Talking Points
- **Why DuckDB?** Fast analytical columnar scans (~18 ms on 1.48M observations), native `DECIMAL(18,6)`, and single-file atomic replacement.
- **Why HMAC-SHA256 instead of plain SHA-256?** Prevents dictionary/rainbow-table reversal of predictable IDs, and domain separation (`patient\0id`) prevents cross-namespace linkage.
- **Why as-written calendar dates?** Converting `2020-07-01T23:30:00-05:00` to UTC shifts it to `2020-07-02`, violating the brief's "calendar dates as written in the files" rule.
- **What is the differencing risk?** Two legal queries (`A=11`, `B=10`) can leak 1 person (`11 - 10 = 1`); mitigated in production via authenticated query history, set-overlap checks, and differential privacy.

## Live Question / Small Change Practice
- **New question:** Count distinct patients with Prediabetes (`15777000`) and HbA1c `>= 5.7%` -> already supported by `POST /api/cohorts/count` with two `AND` filters!
- **Small change:** Adjust `DEFAULT_MIN_COHORT_SIZE` in `cohortguard/config.py` or add a new unit alias in `cohortguard/lab_units.py` and re-run `pytest -v`.
