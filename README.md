<div align="center">

# CohortGuard

**Privacy-First Clinical Data Normalization, Audit & Aggregate Query Platform**

*Built for Dumroo.ai Hackathon 2026 · Problem 3: Mini Clinical Data Platform*

**Live Public Demo (Synthetic Mode):** https://cohortguard.vercel.app &nbsp;|&nbsp; **Demo Video:** [Google Drive](https://drive.google.com/file/d/1_o3ThIB6oZMQjhO1wOncu53s4IOCx2Oi/view?usp=sharing) / [Local MP4](submission/CohortGuard_Demo.mp4) &nbsp;|&nbsp; **Repository:** https://github.com/adisri19/cohortguard

![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-2.0.1-FFF000?logo=duckdb&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-0.169-009688?logo=fastapi&logoColor=white)
![Tests](https://img.shields.io/badge/pytest-37%20passed-2ea44f)
![Lint](https://img.shields.io/badge/ruff-0%20errors-0f766e)
![Dataset](https://img.shields.io/badge/Dataset-MITRE%20Coherent%20(CC%20BY%204.0)-blue)

</div>

---

## Executive Summary

**CohortGuard** is a local-first clinical data pipeline and aggregate-only query service that transforms raw, multi-file synthetic clinical CSVs into a pseudonymized, row-conserved analytical store. Every source record is deterministically classified (`ACCEPTED`, `REJECTED`, or `REMOVED_DUPLICATE`) into a redacted audit ledger, direct identifiers are dropped or replaced with domain-separated `HMAC-SHA256` tokens before touching disk, and every aggregate query enforces a strict minimum cohort threshold (`>= 10` distinct patients).

### 30-Second Verification Summary (Observed Local Run)
Executed on macOS `arm64` (Python `3.12.13`, DuckDB `2.0.1`) against the full `1,891,032`-row organizer dataset:
- **One-Command Pipeline (`cohortguard run`):** Completed in **`12.18 s`** (ingestion + normalization + SQL query + independent Python oracle + proof card).
- **100% Row Conservation:** Verified across all 4 tables (`patients.csv`: `3,539`; `conditions.csv`: `35,874`; `medications.csv`: `371,210` including `70` `STOP_BEFORE_START` + `94` exact duplicates; `observations.csv`: `1,480,409` including `14,650` `WRONG_UNIT` + `1,271` exact duplicates).
- **Research Answer:** **`66` distinct patients** — independently verified with exact `patient_key` set equality between parameterized DuckDB SQL (`18.62 ms`) and a pure-Python oracle (`38.84 ms`).
- **Automated Test Suite:** `37 passed in 0.88s` (`pytest -v`) and `0` lint issues (`ruff check`).

---

## Table of Contents

1. [Problem Statement & Research Semantics](#1-problem-statement--research-semantics)
2. [System Architecture & Trust Boundaries](#2-system-architecture--trust-boundaries)
3. [Data Ingestion, Normalization & Row Conservation](#3-data-ingestion-normalization--row-conservation)
4. [Pseudonymization, Privacy & Differencing Analysis](#4-pseudonymization-privacy--differencing-analysis)
5. [Research Query & Independent Oracle Verification](#5-research-query--independent-oracle-verification)
6. [Aggregate-Only API & Frontend Dashboard](#6-aggregate-only-api--frontend-dashboard)
7. [Developer Experience & Quickstart](#7-developer-experience--quickstart)
8. [Testing, Performance & Operational Reliability](#8-testing-performance--operational-reliability)
9. [Hackathon Evaluation Readiness](#9-hackathon-evaluation-readiness)
10. [Attribution & Documentation Index](#10-attribution--documentation-index)

---

## 1. Problem Statement & Research Semantics

CohortGuard answers the official research question over any same-layout 4-CSV clinical folder without hardcoded patient IDs, magic constants, or local path assumptions:

> *"How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?"*

| Clinical Predicate | Non-Negotiable Implementation Rule | Source Module |
|---|---|---|
| **Type 2 Diabetes** | Exact SNOMED code `44054006` in `conditions.csv` on **any** calendar date (diagnosis may precede or follow metformin/lab). | [`sql/research.sql`](sql/research.sql) |
| **First Metformin Date** | Earliest valid `START` calendar date across all metformin prescriptions (`\bmetformin\b` whole-word match) for a patient. | [`cohortguard/drug_mapping.py`](cohortguard/drug_mapping.py) |
| **Age ≥ 18 at Start** | Exact completed calendar years at `first_metformin_date` (Feb 29 birthdays clamped to Feb 28 in non-leap years). | [`cohortguard/normalization.py`](cohortguard/normalization.py) |
| **HbA1c > 5.7%** | Exact LOINC `4548-4`, `obs_type = 'numeric'`, canonical unit `%`, `DECIMAL(18,6)` strictly `> 5.7` (`5.7` excluded). | [`cohortguard/lab_units.py`](cohortguard/lab_units.py) |
| **Strict Later Day** | `observed_date > first_metformin_date` using **as-written** calendar dates (no UTC offset conversion). | [`cohortguard/normalization.py`](cohortguard/normalization.py) |
| **Distinct Patients** | `COUNT(DISTINCT patient_key)` with `EXISTS` semijoins so multiple labs/prescriptions never multiply the count. | [`cohortguard/research.py`](cohortguard/research.py) |

---

## 2. System Architecture & Trust Boundaries

CohortGuard is structured as a local-first modular monolith with strict boundary separation between untrusted raw CSVs, ephemeral staging, pseudonymized analytical storage, and the public aggregate-only API.

```mermaid
flowchart TB
    subgraph TB1["Trust Boundary 1: Untrusted Local Raw Data (Read-Only)"]
        RAW_P["patients.csv"]
        RAW_C["conditions.csv"]
        RAW_M["medications.csv"]
        RAW_O["observations.csv"]
    end

    subgraph TB2["Trust Boundary 2: Ephemeral Restricted Processing (0700 Temp Dir)"]
        ING["cohortguard/ingestion.py<br/>Streaming CSV Reader & Schema Check"]
        NORM["normalization.py / drug_mapping.py / lab_units.py<br/>ISO Dates, Exact Decimals, Generic Drugs, Units"]
        PRIV["cohortguard/privacy.py<br/>Domain-Separated HMAC-SHA256 + Local 0600 Key"]
        LEDGER["cohortguard/audit.py<br/>Redacted Rejection Ledger (No Raw PII)"]
    end

    subgraph TB3["Trust Boundary 3: Curated Analytical Store (Atomic Publish)"]
        CAND[".candidate_run_id.duckdb<br/>FK & Conservation Validation"]
        DB["var/curated.duckdb<br/>Read-Only Published Snapshot"]
        CARD["var/proof_card.json<br/>Research Proof Card"]
    end

    subgraph TB4["Trust Boundary 4: Aggregate-Only Public API & UI"]
        API["cohortguard/api/app.py<br/>FastAPI + Pydantic (extra='forbid')"]
        GATE["apply_disclosure_gate<br/>Min Cohort >= 10 (Else HTTP 403)"]
        UI["frontend_static/<br/>Offline-Ready Dashboard"]
    end

    RAW_P & RAW_C & RAW_M & RAW_O --> ING
    ING --> NORM --> PRIV
    NORM --> LEDGER
    PRIV --> CAND
    CAND -->|"os.replace after validation"| DB
    DB --> API --> GATE --> UI
    DB --> CARD --> UI
```

### Repository Organization

```text
cohortguard/
├── cohortguard/
│   ├── __init__.py          # Package version
│   ├── __main__.py          # `python -m cohortguard` entrypoint
│   ├── cli.py               # Subcommands: run, ingest, research, verify, serve
│   ├── config.py            # Config dataclass & 0600 local HMAC key lifecycle
│   ├── errors.py            # Safe exception hierarchy & stable exit codes
│   ├── ingestion.py         # 4-CSV streaming ingestion, FK checks & atomic build
│   ├── normalization.py     # Strict ISO calendar dates, 18th-birthday & Decimal parser
│   ├── drug_mapping.py      # Whole-word generic ingredient extraction
│   ├── lab_units.py         # Per-LOINC canonical unit rules & aliases
│   ├── privacy.py           # Domain-separated HMAC-SHA256 & disclosure gate (<10)
│   ├── audit.py             # Redacted JSONL ledger & row conservation counters
│   ├── store.py             # DuckDB read-only access, FK checks & atomic publish
│   ├── research.py          # Parameterized official research SQL runner
│   ├── oracle.py            # Independent pure-Python set-equality verifier
│   ├── proof_card.py        # Evidence-backed Research Proof Card generator
│   └── api/
│       ├── app.py           # FastAPI routes, sanitized 422/500/503 handlers & static mount
│       ├── models.py        # Typed Pydantic request/response DTOs (extra="forbid")
│       └── queries.py       # Parameterized EXISTS cohort count builder
├── sql/
│   ├── schema.sql           # Curated DuckDB DDL (no direct identifiers)
│   └── research.sql         # Parameterized research cohort SQL
├── frontend_static/         # Zero-CDN HTML/CSS/JS dashboard
├── tests/                   # 36 unit, integration, privacy & HTTP contract tests
├── docs/                    # ONE_PAGE.md, AI_LOG.md, THREAT_MODEL.md, etc.
├── Makefile                 # Convenience targets (install, run, serve, test, lint)
└── pyproject.toml           # Dependencies, pytest & ruff configuration
```

---

## 3. Data Ingestion, Normalization & Row Conservation

Every source logical row is assigned **exactly one** exclusive outcome (`ACCEPTED`, `REJECTED`, or `REMOVED_DUPLICATE`), guaranteeing the invariant:

```text
source_logical_rows = accepted_rows + rejected_rows + removed_duplicate_rows
```

```mermaid
flowchart LR
    ROW["Source Logical Row"] --> LEN{"Column count<br/>== header?"}
    LEN -- No --> REJ_MAL["REJECTED:<br/>MALFORMED_ROW"]
    LEN -- Yes --> ID_CHK{"PATIENT / Id<br/>present & valid?"}
    ID_CHK -- Blank --> REJ_ID["REJECTED:<br/>MISSING_REQUIRED_ID"]
    ID_CHK -- "Unknown / Conflicting" --> REJ_ORP["REJECTED:<br/>ORPHAN_PATIENT"]
    ID_CHK -- Valid --> VAL_CHK{"Dates, Code,<br/>Unit & Value valid?"}
    VAL_CHK -- "STOP < START" --> REJ_STOP["REJECTED:<br/>STOP_BEFORE_START"]
    VAL_CHK -- "Bad Date" --> REJ_DATE["REJECTED:<br/>INVALID_DATE"]
    VAL_CHK -- "Bad Unit" --> REJ_UNIT["REJECTED:<br/>WRONG_UNIT"]
    VAL_CHK -- Valid --> DEDUP{"blake2b 16-byte<br/>semantic hash seen?"}
    DEDUP -- Yes --> REM_DUP["REMOVED_DUPLICATE:<br/>EXACT_DUPLICATE"]
    DEDUP -- No --> ACC["ACCEPTED:<br/>Write to Curated Stage"]
```

### Curated Store Entity-Relationship Schema

All direct identifiers (`FIRST`, `LAST`, `MAIDEN`, `SSN`, `DRIVERS`, `PASSPORT`, `ADDRESS`, `ZIP`, `LAT`, `LON`, `ENCOUNTER`, `PAYER`) are dropped prior to database loading.

```mermaid
erDiagram
    PATIENTS ||--o{ CONDITIONS : "patient_key (FK)"
    PATIENTS ||--o{ MEDICATIONS : "patient_key (FK)"
    PATIENTS ||--o{ OBSERVATIONS : "patient_key (FK)"

    PATIENTS {
        varchar patient_key PK "HMAC-SHA256(key, 'patient\0' + Id)[:32]"
        date birth_date "Restricted quasi-identifier (never exposed via API)"
    }
    CONDITIONS {
        varchar patient_key
        varchar code "SNOMED code"
        date start_date
        date stop_date "Nullable"
    }
    MEDICATIONS {
        varchar patient_key
        varchar code "RxNorm code"
        varchar generic_name "Sorted normalized ingredients"
        boolean is_metformin "Whole-word metformin match"
        date start_date
        date stop_date "Nullable"
    }
    OBSERVATIONS {
        varchar patient_key
        varchar code "LOINC code"
        date observed_date
        varchar obs_type "'numeric' or 'text'"
        decimal numeric_value "DECIMAL(18,6) when numeric"
        varchar text_value "When non-numeric"
        varchar canonical_unit "One canonical unit per numeric code"
    }
```

### Key Normalization Decisions
- **Conflicting Patient Records:** If the same `Id` appears in `patients.csv` with contradictory `BIRTHDATE` values, **all** rows for that `Id` are quarantined (`CONFLICTING_PATIENT_RECORD`), and dependent events are rejected as `ORPHAN_PATIENT` rather than guessing an age.
- **Calendar Dates vs. Timezones:** `parse_calendar_date` validates full ISO syntax (rejecting e.g. `2020-04-30T25:00:00Z` and `2019-02-29`) and extracts the **as-written** `YYYY-MM-DD` date without converting offsets to UTC.
- **Medications:** `normalize_medication_description` strips strength/salt/form tokens (`24 HR`, `500 MG`, `hydrochloride`, `Extended Release Oral Tablet`), sorts combination ingredients alphabetically, and requires `\bmetformin\b` (rejecting false substrings like `metforminx`).
- **Lab Units:** Dominant canonical units are determined per numeric LOINC code (with `4548-4` pinned to `%`). Unambiguous aliases (`percent`, `pct` → `%`; `[iU]/L` → `U/L`) are normalized; incompatible units (e.g., `mmol/mol` for HbA1c, or `g/dL` vs `g/L`) are rejected as `WRONG_UNIT`. Qualitative (`text`) observations do not require numeric values or units.

---

## 4. Pseudonymization, Privacy & Differencing Analysis

- **Key Management:** `load_or_create_hmac_key` reads `COHORTGUARD_HMAC_KEY` from the environment or generates a 256-bit key in `var/.hmac.key` with `0600` permissions (gitignored, never printed).
- **Domain Separation:** `Pseudonymizer.token("patient", raw_id)` computes `HMAC-SHA256(key, "patient\x00" + raw_id)[:32]`, preventing cross-namespace linkage.
- **Redacted Audit Ledger:** `var/rejected_ledger.jsonl` records only `(run_id, source_file, logical_row_number, outcome, primary_reason, reason_flags)` — never raw IDs, names, or row text.
- **Minimum Cohort Suppression:** Every count endpoint calls `apply_disclosure_gate(count, min_cohort_size=10)`. Counts `0` through `9` return `HTTP 403` with `{"status":"suppressed","code":"COHORT_TOO_SMALL","message":"Results are unavailable under the minimum cohort policy."}` without exposing the small count in body, headers, or logs.

### Repeated-Query Differencing Risk (Written Analysis)
A static threshold of `10` blocks small single queries, but **two individually legal queries can reveal one person**:
> If `POST /api/cohorts/count` for `Diabetes (44054006)` returns `11`, and `Diabetes AND Drug X` returns `10`, an attacker learns that **1** diabetic patient takes Drug X (`11 - 10 = 1`).

**Production Mitigations (documented in [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md)):**
1. Authenticated requester identities to prevent cross-session evasion.
2. Canonical filter normalization + query-history set-overlap auditing (`|A Δ B| < 10` blocked).
3. Per-requester privacy budgets and formal Differential Privacy (calibrated noise).

---

## 5. Research Query & Independent Oracle Verification

To eliminate single-implementation bias, CohortGuard computes the official research cohort twice and asserts **exact `patient_key` set equality**:

```mermaid
flowchart TB
    DB["var/curated.duckdb<br/>(Read-Only)"]
    SQL["sql/research.sql<br/>DuckDB Parameterized SQL<br/>(MIN start_date + MAKE_DATE + EXISTS)"]
    PY["cohortguard/oracle.py<br/>Pure-Python Dict/Set/Decimal<br/>Independent Control Flow"]
    CMP{"sql_keys == oracle_keys<br/>(diff_count == 0)?"}
    CARD["var/proof_card.json<br/>status: VERIFIED"]
    ERR["ExitCode.INTEGRITY_ERROR<br/>status: MISMATCH"]

    DB --> SQL --> CMP
    DB --> PY --> CMP
    CMP -- Yes --> CARD
    CMP -- No --> ERR
```

---

## 6. Aggregate-Only API & Frontend Dashboard

```mermaid
sequenceDiagram
    actor Researcher
    participant UI as Offline Dashboard (/)
    participant API as FastAPI (app.py)
    participant DB as DuckDB (read-only)

    Researcher->>UI: Submit cohort filter or Research Query
    UI->>API: POST /api/cohorts/count (Pydantic extra="forbid")
    alt Malformed JSON / Invalid Code / NaN
        API-->>UI: HTTP 422 VALIDATION_ERROR (no raw input echoed)
    else Valid Filter
        API->>DB: SELECT COUNT(DISTINCT p.patient_key) WHERE EXISTS (...)
        DB-->>API: raw_count
        alt raw_count < 10
            API-->>UI: HTTP 403 COHORT_TOO_SMALL
        else raw_count >= 10
            API-->>UI: HTTP 200 {status: "ok", count, snapshot}
        end
    end
```

### API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Liveness & readiness (`503` if store missing/corrupt; never creates empty DB) |
| `GET` | `/api/research` | Official research question, verification status & count (`403` if `< 10`) |
| `POST` | `/api/cohorts/count` | Bounded (`1..5`) AND-combined `diagnosis` / `drug` / `lab` distinct-patient count |
| `GET` | `/api/quality` | Per-file row conservation & reason breakdown (event rows, not patients) |
| `GET` | `/api/proof-card` | Evidence-backed Research Proof Card JSON |
| `GET` | `/api/rules` | Normalization policies & differencing-risk documentation |
| `POST` | `/api/demo/bad-input` | Isolated synthetic bad-input scenarios (`wrong_unit`, `impossible_date`, `orphan_patient`, `small_cohort`, `sql_injection`) |

### Live Dashboard Screenshots

<details>
<summary>View live production &amp; Privacy Lab screenshots (captured from https://cohortguard.vercel.app and local server)</summary>

| Live Production (`https://cohortguard.vercel.app`) | Privacy Lab: Wrong HbA1c Unit | Privacy Lab: Small Cohort (`< 10`) |
|---|---|---|
| ![Live Production](docs/assets/production_live.png) | ![Wrong Unit Demo](docs/assets/privacy_lab_wrong_unit.png) | ![Small Cohort Suppression](docs/assets/privacy_lab_small_cohort.png) |

</details>

---

## 7. Developer Experience & Quickstart

### Prerequisites
- Python **3.11 or 3.12** (verified on Python `3.12.13`, macOS `arm64`)
- Local copy of the 4 organizer CSVs (`patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`) placed **outside** the repository or in an ignored directory.

### 1. Clone & Install
```bash
git clone https://github.com/adisri19/cohortguard.git
cd cohortguard
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Run the Full Pipeline (One Command)
```bash
python -m cohortguard run --data-dir "/path/to/coherent-clinical-data-csv" --output-dir ./var
```
Or via `Makefile`:
```bash
make run DATA_DIR="/path/to/coherent-clinical-data-csv" OUTPUT_DIR=./var
```

### 3. Serve the API & Dashboard
```bash
python -m cohortguard serve --store ./var/curated.duckdb --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000/` for the dashboard or `http://127.0.0.1:8000/api/docs` for OpenAPI.

### 4. API Usage Examples
```bash
# Allowed cohort (Diagnosis: Type 2 Diabetes SNOMED 44054006)
curl -s -X POST http://127.0.0.1:8000/api/cohorts/count \
  -H "Content-Type: application/json" \
  -d '{"filters":[{"kind":"diagnosis","code":"44054006"}]}'
# -> {"status":"ok","count":382,"kind":"distinct_patients","snapshot":"..."}

# Suppressed cohort (< 10 patients)
curl -s -X POST http://127.0.0.1:8000/api/cohorts/count \
  -H "Content-Type: application/json" \
  -d '{"filters":[{"kind":"diagnosis","code":"0000000"}]}'
# -> HTTP 403 {"status":"suppressed","code":"COHORT_TOO_SMALL","message":"Results are unavailable under the minimum cohort policy."}
```

### Environment Variables (`.env.example`)
| Variable | Default | Purpose |
|---|---|---|
| `COHORTGUARD_HMAC_KEY` | *(auto-generated in `var/.hmac.key`)* | 16+ char secret key for HMAC-SHA256 pseudonymization |
| `COHORTGUARD_HOST` | `127.0.0.1` | FastAPI bind host |
| `COHORTGUARD_PORT` | `8000` | FastAPI bind port |
| `COHORTGUARD_MIN_COHORT_SIZE` | `10` | Minimum distinct-patient release threshold |
| `COHORTGUARD_DUCKDB_THREADS` | `4` | DuckDB worker threads |

### Troubleshooting
- **503 Store Not Ready:** Run `python -m cohortguard run --data-dir ...` before `serve`.
- **Output overlaps source:** `--output-dir` must be outside `--data-dir`.
- **Port 8000 busy:** Pass `--port 8010` to `cohortguard serve`.

---

## 8. Testing, Performance & Operational Reliability

### Automated Test Suite (`37 passed in 0.88s`)
```bash
pytest -v
ruff check cohortguard tests
```
- [`tests/test_normalization_and_research.py`](tests/test_normalization_and_research.py): Calendar date/offset parsing, Feb 29 leap-year age boundaries, `Decimal` precision (`5.7` vs `5.70001`), metformin word-boundary vs `metforminx`, lab unit rules, and SQL vs. Python oracle set equality.
- [`tests/test_ingestion_and_recovery.py`](tests/test_ingestion_and_recovery.py): Spaces in paths, UTF-8 BOM, CRLF, quoted commas/embedded newlines, conflicting patient quarantine, missing-header failure preserving previous valid `curated.duckdb`, and redacted ledger checks.
- [`tests/test_privacy_and_api.py`](tests/test_privacy_and_api.py): Cross-table HMAC stability, namespace separation, canary PII absence, `0`/`1`/`9` suppression vs. `10` release, sanitized `422` errors (no SQL-injection reflection), `503` readiness, and 5 bad-input demo scenarios.

### Atomic Publication & Public Vercel Deployment Architecture

```mermaid
flowchart LR
    subgraph Local["Local Official Dataset Mode"]
        RAW["4 CSVs (1.89M rows)"] --> CAND[".candidate_run_id.duckdb<br/>FK & Conservation Check"]
        CAND -->|"os.replace (atomic)"| CUR["var/curated.duckdb"]
        CAND -. "Validation Error" .-> CLEAN["Unlink Candidate<br/>Keep Prior Snapshot"]
    end

    subgraph Cloud["Public Synthetic Demo (https://cohortguard.vercel.app)"]
        EDGE["Vercel HTTPS Edge"] --> ASGI["api/index.py (FastAPI)<br/>CSP + Rate Limit + 16KB Cap"]
        ASGI --> BOOT["demo_bootstrap.py<br/>35-Patient Synthetic Fixture"]
        BOOT --> TMP["/tmp/cohortguard_demo/curated.duckdb"]
    end
```

### Atomic Publication & Crash Recovery
Candidate stores are built at `var/.candidate_<run_id>.duckdb`, validated for foreign-key integrity and 4-table row conservation, checked for mid-run source file changes, and atomically swapped via `os.replace`. Any failure cleans up the candidate and leaves the prior valid `curated.duckdb` intact.

---

## 9. Hackathon Evaluation Readiness

| Rubric Category | Weight | Implemented & Verified Evidence |
|---|---|---|
| **Data Correctness** | 25 | 4-file ingestion, `100%` row conservation (`1,891,032` rows in `12.18s`), exact calendar dates/age/units/generic drugs, SQL (`18.62 ms`) & Python oracle (`38.84 ms`) set equality (`66` distinct patients). |
| **Privacy & Safety** | 25 | Domain-separated HMAC-SHA256, `0600` local key, zero PII in DB/ledger/API/422 errors, `< 10` suppression (`HTTP 403`), 5 bad-input demos, written differencing analysis. |
| **Code Quality** | 20 | Modular Python 3.12 package, typed Pydantic DTOs, parameterized SQL, `37/37` passing pytest tests, `0` ruff errors, CI workflow ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)). |
| **Original Thinking** | 15 | **Research Proof Card** (`var/proof_card.json` + `/api/proof-card`) binding snapshot metadata, conservation, oracle verification, and reproduction command. *(Optional date shifting intentionally omitted to protect 18th-birthday boundary invariants.)* |
| **Demo & Explanation** | 15 | Live offline-ready dashboard, [`docs/ONE_PAGE.md`](docs/ONE_PAGE.md), chronological [`docs/AI_LOG.md`](docs/AI_LOG.md), [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md), [`docs/INTERVIEW_GUIDE.md`](docs/INTERVIEW_GUIDE.md). |

---

## 10. Attribution & Documentation Index

- **Dataset Attribution:** [Coherent Data Set, MITRE](https://registry.opendata.aws/synthea-coherent-data/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Raw CSVs, `.duckdb` stores, and `.hmac.key` files are strictly gitignored and never uploaded.
- **Research Manuscripts & Submission Artifacts:**
  - [IEEE-Style Two-Column Research Paper (PDF)](CohortGuard_Technical_Proposal.pdf) &nbsp;|&nbsp; [Editable DOCX](CohortGuard_Technical_Proposal.docx)
  - [Official One-Page Hackathon Proposal (PDF)](CohortGuard_Solution_Proposal.pdf)
  - [Playable End-to-End Demo Video (MP4)](submission/CohortGuard_Demo.mp4)
- **Supporting Docs:**
  - [One-Page Design, Limits & AI Summary](docs/ONE_PAGE.md)
  - [Chronological AI Usage Log](docs/AI_LOG.md)
  - [Data Normalization & Conservation Rules](docs/DATA_RULES.md)
  - [Threat Model & Differencing Analysis](docs/THREAT_MODEL.md)
  - [Demo Script](docs/DEMO_SCRIPT.md) & [Interview Guide](docs/INTERVIEW_GUIDE.md)
  - [Release Checklist](docs/RELEASE_CHECKLIST.md)
