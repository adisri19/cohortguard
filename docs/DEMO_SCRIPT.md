# CohortGuard Demo Script (2–4 Minutes)

Keep raw CSV files and `var/.hmac.key` closed during recording.

1. **Opening (15s):** Introduce CohortGuard—a privacy-first pipeline turning 4 clinical CSVs (1.89M rows) into an audited, pseudonymized DuckDB store with an aggregate-only API.
2. **One-Command Pipeline (35s):** Run:
   ```bash
   python -m cohortguard run --data-dir "/Users/adityasrivastava/Downloads/dumroo_hackathon/coherent-clinical-data-csv" --output-dir ./var
   ```
   Highlight: `12.11s` runtime, 100% row conservation across all 4 tables (including 70 `STOP_BEFORE_START` in medications and 14,650 `WRONG_UNIT` + 1,271 duplicates in observations), and `VERIFIED` oracle agreement on **66 distinct patients**.
3. **Dashboard & Research Proof Card (45s):** Run `python -m cohortguard serve --store ./var/curated.duckdb` and open `http://127.0.0.1:8000/`. Show **Research & Proof** (66 distinct patients + Proof Card) and **Data Quality** (per-file conservation table).
4. **Cohort Explorer & Privacy Suppression (40s):** Query Diabetes (`44054006`) -> shows distinct patient count. Query a rare code -> shows HTTP 403 `COHORT_TOO_SMALL` suppression without leaking the small count.
5. **Bad-Input Lab & Pytest (35s):** Click the 5 scenarios in **Privacy & Bad-Input Lab** (`wrong_unit`, `impossible_date`, `orphan_patient`, `small_cohort`, `sql_injection`) and show `pytest -v` (`37 passed`).
