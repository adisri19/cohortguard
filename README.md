# CohortGuard — Mini Clinical Data Platform

**CohortGuard** is a privacy-first clinical data normalization, audit, and aggregate query platform built for **Dumroo.ai Hackathon 2026 (Problem 3: Mini Clinical Data Platform)**.

It ingests the four provided synthetic CSV files (`patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`), normalizes dates, generic drug ingredients, and lab units, records every rejected or deduplicated row in a redacted ledger with full row conservation, pseudonymizes identifiers with domain-separated HMAC-SHA256, answers the research question via both parameterized DuckDB SQL and an independent Python oracle, and serves an aggregate-only FastAPI + web dashboard that suppresses cohorts smaller than 10.

---

## Quickstart

### Prerequisites
- Python **3.11 or 3.12** (tested on Python 3.12.13, macOS arm64)
- Local copy of the organizer's synthetic dataset (`coherent-clinical-data-csv/`), placed **outside** the repository (or in an ignored directory like `./data/`). Never commit raw CSVs or `.duckdb` files.

### 1. Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Run the Full Pipeline (One Command)
```bash
python -m cohortguard run --data-dir "/path/to/coherent-clinical-data-csv" --output-dir ./var
```
This single command executes:
1. Four-table CSV ingestion, normalization, and pseudonymization into an atomic candidate DuckDB store (`./var/curated.duckdb`)
2. Redacted rejection ledger (`./var/rejected_ledger.jsonl`) and manifest (`./var/manifest.json`)
3. Parameterized research SQL + independent Python oracle verification
4. Evidence-backed Research Proof Card (`./var/proof_card.json`)

### 3. Serve the Aggregate-Only API & Dashboard
```bash
python -m cohortguard serve --store ./var/curated.duckdb --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000/` for the dashboard, or `http://127.0.0.1:8000/api/docs` for OpenAPI docs.

### 4. Run Tests & Linter
```bash
pytest -v
ruff check cohortguard tests
```

---

## Dataset Acquisition & Attribution
- **Source:** [Coherent Data Set, MITRE](https://registry.opendata.aws/synthea-coherent-data/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Contest Archive:** Download the organizer-provided 4-CSV ZIP from the official hackathon brief and unzip it locally. Do **not** upload raw CSVs, `.duckdb` files, or `.hmac.key` to GitHub.

---

## API Examples (Aggregate-Only)

- **Health:** `GET /api/health` -> `{"status":"ok","version":"0.1.0","ready":true,"snapshot_id":"..."}`
- **Official Research Question:** `GET /api/research` -> returns distinct patient count (or HTTP 403 `COHORT_TOO_SMALL` if `< 10`).
- **Cohort Count:**
  ```bash
  curl -s -X POST http://127.0.0.1:8000/api/cohorts/count \
    -H "Content-Type: application/json" \
    -d '{"filters":[{"kind":"diagnosis","code":"44054006"}]}'
  ```
  - If `count >= 10`: `200 OK` `{"status":"ok","count":12,"kind":"distinct_patients","snapshot":"..."}`
  - If `count < 10`: `403 Forbidden` `{"status":"suppressed","code":"COHORT_TOO_SMALL","message":"Results are unavailable under the minimum cohort policy."}`
- **Bad-Input Lab:** `POST /api/demo/bad-input` with `{"scenario_id":"wrong_unit"}` (or `impossible_date`, `orphan_patient`, `small_cohort`, `sql_injection`).

---

## Observed Full-Dataset Run (Local)
Measured on macOS arm64 (Python 3.12.13, DuckDB 2.0.1):
- **Wall time:** `12.11s` total (`run` command: ingest + SQL + Python oracle + proof card)
- **Row conservation:** Verified across all 4 tables (`1,891,032` source logical rows):
  - `patients.csv`: 3,539 source → 3,539 accepted
  - `conditions.csv`: 35,874 source → 35,874 accepted
  - `medications.csv`: 371,210 source → 371,046 accepted, 70 rejected (`STOP_BEFORE_START`), 94 duplicates removed
  - `observations.csv`: 1,480,409 source → 1,464,488 accepted, 14,650 rejected (`WRONG_UNIT`), 1,271 duplicates removed
- **Research Answer:** `66` distinct patients (`VERIFIED` by independent Python oracle with exact set equality; SQL `18.17 ms`, Oracle `39.41 ms`).

---

## Privacy & Limitations
- Pseudonymization uses a local `0600` HMAC-SHA256 key (`var/.hmac.key` or `COHORTGUARD_HMAC_KEY`) with domain separation; no names, addresses, SSNs, or raw UUIDs are stored in `curated.duckdb` or API outputs.
- Minimum cohort size 10 blocks small single-query releases, but repeated overlapping queries can still leak individuals via set differencing (documented in `docs/THREAT_MODEL.md`).
- Built for single-user local hackathon evaluation; production multi-tenant deployment would require authentication, query budgeting, and formal differential privacy.
