# AI Usage Log — CohortGuard

Chronological record of AI assistance, verification, errors caught, and design/code changes. All timestamps in IST (UTC+05:30).

| Timestamp (IST) | Tool / Model | Task | Outcome & Verification | Accepted / Modified / Rejected |
|---|---|---|---|---|
| 2026-12-27 19:49 | Antigravity (Gemini Hydrogen Medium) | Phase 0 preflight: repository clone, dataset extraction, header/row-count inspection, `.gitignore` & `pyproject.toml` setup | Verified exact CSV headers and 1,891,032 data rows across 4 files; isolated `.venv` with Python 3.12.13 | Accepted |
| 2026-12-27 19:53 | Antigravity (Gemini Hydrogen Medium) | Phase 1–2 implementation: `normalization.py`, `drug_mapping.py`, `lab_units.py`, `privacy.py`, `audit.py`, `store.py`, `ingestion.py`, `research.py`, `oracle.py`, `proof_card.py`, `cli.py` | Executed full 1.89M-row pipeline in `12.11s`; caught 70 `STOP_BEFORE_START` + 94 dups in meds, 14,650 `WRONG_UNIT` + 1,271 dups in obs; SQL & Python oracle matched on `66` distinct patients | Accepted (fixed typo `PRIMARY KEY_IGNORED_NOT_UNIQUE` in `sql/schema.sql`) |
| 2026-12-27 19:56 | Antigravity (Gemini Hydrogen Medium) | Phase 3–5 implementation: FastAPI aggregate API, offline dashboard (`frontend_static/`), and 36-test pytest suite | Caught 2 real bugs via tests: `duckdb.executemany` and `read_csv` failed on 0-row tables (added empty-table guards in `ingestion.py`); added `pythonpath = ["."]` in `pyproject.toml`; `pytest -v` 36/36 passed, `ruff check` 0 errors | Modified & Accepted |
| 2026-12-27 20:00 | Antigravity (Gemini Hydrogen Medium) | Phase 7–8 packaging: `Makefile`, `.github/workflows/ci.yml`, `README.md`, `ONE_PAGE.md`, `THREAT_MODEL.md`, `DATA_RULES.md`, `DEMO_SCRIPT.md`, `INTERVIEW_GUIDE.md`, `RELEASE_CHECKLIST.md` | Verified `git status`, `git check-ignore`, `pytest`, and `ruff` | Accepted |
| 2026-12-27 22:08 | Antigravity (Gemini Hydrogen Medium) | Redesigned `README.md` with 4 Mermaid diagrams, verified UI screenshots, full technical reference, evaluation rubric mapping, and pushed `main` to GitHub | Verified all internal links, `pytest -v` (36 passed), `ruff check` (0 errors), and clean `git ls-files` | Accepted |
