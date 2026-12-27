# CohortGuard — One-Page Design, Limits & AI Log

**Author:** Aditya Srivastava (IIIT Nagpur) · **Problem:** Dumroo.ai Hackathon 2026, Problem 3 (Mini Clinical Data Platform)

## 1. Architecture & Design
CohortGuard is a local-first modular monolith: **Python 3.12** streaming CSV normalization → **DuckDB** curated analytical store (`curated.duckdb`) → **FastAPI** aggregate-only API → **offline-ready HTML/JS dashboard**. Every pipeline run builds an isolated candidate database, validates foreign keys and row conservation, and atomically replaces the published store so a failed run never corrupts a valid snapshot.

## 2. Data Correctness & Normalization Rules
- **Calendar Dates:** Strict ISO `YYYY-MM-DD` or timestamp parsing preserves the **as-written calendar date** without UTC conversion. Invalid calendar dates (e.g., `2019-02-29`, `2020-04-30T25:00:00Z`) and `STOP < START` are rejected.
- **Age Arithmetic:** Exact completed calendar years at earliest valid metformin `START` date (Feb 29 clamped to Feb 28 in non-leap years).
- **Medications:** Whole-word, case-insensitive generic ingredient extraction (`\bmetformin\b` rejects false substrings like `metforminx`).
- **Lab Units & Precision:** One canonical unit per numeric LOINC code (`4548-4` → `%`); incompatible units (e.g., `mmol/mol`) are rejected as `WRONG_UNIT`. Values use `Decimal` / `DECIMAL(18, 6)` so `5.7` is strictly excluded.
- **Conservation & Oracle:** Every source logical row has one exclusive outcome (`ACCEPTED`, `REJECTED`, `REMOVED_DUPLICATE`) recorded in a redacted JSONL ledger. On the 1,891,032-row dataset (`12.11s` total), `medications.csv` had 70 `STOP_BEFORE_START` + 94 exact duplicates, and `observations.csv` had 14,650 `WRONG_UNIT` + 1,271 exact duplicates. Both DuckDB SQL (`18.17 ms`) and an independent Python oracle (`39.41 ms`) agreed on **66 distinct patients** with exact set equality.

## 3. Privacy, Thresholding & Repeated-Query Differencing
- **Pseudonymization:** Domain-separated HMAC-SHA256 (`patient\0id`) with a local `0600` key (`var/.hmac.key`). Direct identifiers (names, addresses, SSNs, raw IDs) are dropped before DuckDB write.
- **Minimum Cohort Policy:** Every count endpoint enforces `count >= 10`, returning HTTP `403 COHORT_TOO_SMALL` otherwise without echoing small counts or raw inputs.
- **Repeated-Query Differencing Risk:** A static threshold of 10 does not stop differencing attacks: if cohort A (`Diabetes`) returns `11` and cohort B (`Diabetes AND Drug X`) returns `10`, an attacker infers 1 person's drug status (`11 - 10 = 1`). Mitigations in production: authenticated requester query history, canonical filter normalization, set-overlap/difference auditing, query budgets, and formal differential privacy.

## 4. Originality & Omitted Features
- **Original Feature — Research Proof Card:** A machine-verifiable JSON & UI panel (`var/proof_card.json`) combining snapshot metadata, 4-table row conservation, oracle set-equality status, privacy policy status, and exact reproduction command. Inspired by the need for auditable, non-fabricated clinical evidence.
- **Omitted:** Optional date shifting was omitted to protect the 18th-birthday boundary invariant under constant day shifts without risking P0 stability; multi-tenant auth and differencing state were omitted per official brief ("you don't need to code that part").

## 5. Honest AI Usage Log Summary
- **AI Used For:** Scaffolding the modular Python pipeline, DuckDB SQL, independent oracle, FastAPI endpoints, offline dashboard, and 36-test pytest suite (Antigravity / Gemini Hydrogen Medium).
- **Errors Caught & Fixed:** (1) Initial `duckdb.executemany` and `read_csv` failed on 0-row filtered tables (caught by conflict/all-rejected tests; fixed with empty-table guards). (2) `pytest` initially failed collection without `pythonpath = ["."]` in `pyproject.toml`. (3) Ruff flagged `E501` line-length and unused imports; fixed and verified `36 passed` + `0 lint errors`.
- **Verification:** All counts, timings, and test passes (`36 passed in 0.57s`) were directly executed and observed locally.
