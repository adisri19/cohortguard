# Reviewer Notes — CohortGuard (Problem 3: Mini Clinical Data Platform)

- **GitHub Repository:** https://github.com/adisri19/cohortguard
- **Live Public Demo (Synthetic Mode):** https://cohortguard.vercel.app
- **Local Official Dataset Run:**
  ```bash
  python -m cohortguard run --data-dir "/path/to/coherent-clinical-data-csv" --output-dir ./var
  python -m cohortguard serve --store ./var/curated.duckdb --host 127.0.0.1 --port 8000
  ```
- **Key Highlights:**
  - **100% Row Conservation** across all `1,891,032` source rows in `12.18 s` (catching `70` `STOP_BEFORE_START` + `94` duplicates in `medications.csv`, and `14,650` `WRONG_UNIT` + `1,271` duplicates in `observations.csv`).
  - **Independent Verification:** Parameterized DuckDB SQL (`18.62 ms`) and pure-Python oracle (`38.84 ms`) agree with exact `patient_key` set equality on **66 distinct patients**.
  - **Privacy & Safety:** Domain-separated HMAC-SHA256 pseudonymization, redacted rejection ledger, `< 10` suppression (`HTTP 403 COHORT_TOO_SMALL`), sanitized `422`s, 5 interactive bad-input demos, and `38/38` passing pytest tests.
  - **Note on Public URL:** `https://cohortguard.vercel.app` runs on an auto-generated 35-patient synthetic fixture (`SYNTHETIC DEMO MODE`) so zero organizer dataset records are uploaded or exposed publicly.
