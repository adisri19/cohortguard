# CohortGuard Execution Checkpoint

- **Start time (IST):** 2026-12-27 19:49 IST
- **Last updated (IST):** 2026-12-27 20:00 IST
- **Personal target:** 2026-12-28 14:00 IST
- **Code freeze:** 2026-12-28 15:00 IST
- **Repository:** https://github.com/adisri19/cohortguard.git (branch: `main`)

## Phase Status
- [x] Phase 0: Preflight, repo clone, dataset extraction & header inspection, `.gitignore` & `pyproject.toml`
- [x] Phase 1: Ingestion, normalization, pseudonymization, rejection ledger, atomic DuckDB store
- [x] Phase 2: Research SQL + independent Python oracle + boundary tests + full dataset run (`66` distinct patients, `VERIFIED`)
- [x] Phase 3: Privacy-enforced FastAPI count API + negative/suppression tests + threat model
- [x] Phase 4: Clean accessible offline-ready frontend dashboard (served via FastAPI)
- [x] Phase 5: Comprehensive verification (`36 passed`, `ruff` 0 errors) & 5 bad-input demonstrations
- [x] Phase 6: Original feature — Evidence-backed Research Proof Card (`var/proof_card.json` + `/api/proof-card`)
- [x] Phase 7: Documentation (`README.md`, `ONE_PAGE.md`, `AI_LOG.md`, `DATA_RULES.md`, `THREAT_MODEL.md`, `DEMO_SCRIPT.md`, `INTERVIEW_GUIDE.md`)
- [x] Phase 8: Release audit, ignore verification, and commit readiness

## Exact Resume / Run Commands
```bash
./.venv/bin/python -m cohortguard run --data-dir "/Users/adityasrivastava/Downloads/dumroo_hackathon/coherent-clinical-data-csv" --output-dir ./var
./.venv/bin/python -m cohortguard serve --store ./var/curated.duckdb --host 127.0.0.1 --port 8000
./.venv/bin/pytest -v
```
