# Release Checklist — CohortGuard

- [x] **P0 Ingestion & Conservation:** 4-file ingestion verified on 1,891,032 real rows (`12.11s`, all 4 tables conserved).
- [x] **P0 Research & Oracle:** SQL (`18.17 ms`) and independent Python oracle (`39.41 ms`) agree with exact set equality (`66` distinct patients).
- [x] **P0 Privacy & Thresholding:** HMAC-SHA256 pseudonymization, redacted ledger, `< 10` suppression (HTTP 403 `COHORT_TOO_SMALL`), no raw PII in DB/API/422 errors.
- [x] **P0 Bad-Input Tests:** `pytest -v` (`37 passed in 0.88s`) + `/api/demo/bad-input` (5 scenarios).
- [x] **P0 Lint:** `ruff check cohortguard tests` (0 errors).
- [x] **P0 Docs:** `README.md`, `docs/ONE_PAGE.md`, `docs/AI_LOG.md`, `docs/DATA_RULES.md`, `docs/THREAT_MODEL.md`, `docs/DEMO_SCRIPT.md`, `docs/INTERVIEW_GUIDE.md`.
- [x] **P0 Clean Repo:** `.gitignore` blocks raw CSVs, `.duckdb`, `.hmac.key`, `.venv`, and `var/`.
- [x] **P0 GitHub Push:** Verified commits pushed to `https://github.com/adisri19/cohortguard.git` (`main`).
- [ ] **Owner Actions:** Record 2–4 min demo video using `docs/DEMO_SCRIPT.md`, verify GitHub repo visibility/access, and submit before 15:00 IST freeze.
