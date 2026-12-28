# Release Checklist — CohortGuard

- [x] **P0 Ingestion & Conservation:** 4-file ingestion verified on 1,891,032 real rows (`12.18s`, all 4 tables conserved).
- [x] **P0 Research & Oracle:** SQL (`18.62 ms`) and independent Python oracle (`38.84 ms`) agree with exact set equality (`66` distinct patients).
- [x] **P0 Privacy & Thresholding:** HMAC-SHA256 pseudonymization, redacted ledger, `< 10` suppression (HTTP 403 `COHORT_TOO_SMALL`), no raw PII in DB/ledger/API/422 errors.
- [x] **P0 Bad-Input Tests:** `pytest -v` (`38 passed in 0.80s`) + `/api/demo/bad-input` (5 scenarios).
- [x] **P0 Lint:** `ruff check cohortguard tests api scripts` (0 errors).
- [x] **P0 Docs:** `README.md`, `CohortGuard_Solution_Proposal.pdf` (1 page, `5.1 KB`), `docs/ONE_PAGE.md`, `docs/AI_LOG.md`, `docs/DATA_RULES.md`, `docs/THREAT_MODEL.md`, `docs/DEMO_SCRIPT.md`, `docs/INTERVIEW_GUIDE.md`.
- [x] **P0 Clean Repo:** `.gitignore` blocks raw CSVs, `.duckdb`, `.hmac.key`, `.venv`, and `var/`.
- [x] **P0 GitHub Push:** Verified commits pushed to `https://github.com/adisri19/cohortguard.git` (`main`).
- [x] **P1 Public Deployment:** Live at `https://cohortguard.vercel.app` (synthetic demo mode, verified in fresh browser session).
- [x] **P0 Demo Video:** Recorded live walkthrough of `https://cohortguard.vercel.app` as `CohortGuard_Demo.mp4` (`2.1 MB`, copied to `submission/CohortGuard_Demo.mp4`).
- [ ] **Owner Actions:** Attach your resume and the files in `submission/` (`CohortGuard_Demo.mp4`, `CohortGuard_Solution_Proposal.pdf`, `CohortGuard_Technical_Proposal.pdf`/`.docx`, `REVIEWER_NOTES.md`) to the submission form before `15:00 IST` early bonus deadline.
