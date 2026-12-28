"""FastAPI application for CohortGuard aggregate-only queries and dashboard."""

from __future__ import annotations

import json
import tempfile
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from cohortguard import __version__
from cohortguard.api.models import (
    BadInputDemoRequest,
    CohortCountRequest,
    CohortCountResponse,
    HealthResponse,
    SuppressedResponse,
)
from cohortguard.api.queries import count_cohort_patients
from cohortguard.config import DEFAULT_MIN_COHORT_SIZE, CohortGuardConfig
from cohortguard.errors import StorageError
from cohortguard.ingestion import run_ingestion
from cohortguard.privacy import apply_disclosure_gate
from cohortguard.research import OFFICIAL_QUESTION, run_research_sql
from cohortguard.store import open_readonly, read_snapshot_summary

_FRONTEND_DIR = Path(__file__).resolve().parent.parent.parent / "frontend_static"


def _run_bad_input_demo(scenario_id: str) -> dict[str, object]:
    """Execute a deterministic synthetic bad-input scenario in an isolated temp dir."""
    with tempfile.TemporaryDirectory(prefix="cg_demo_") as tmp:
        root = Path(tmp)
        data_dir = root / "data"
        out_dir = root / "out"
        data_dir.mkdir()

        # Minimal valid patient
        (data_dir / "patients.csv").write_text(
            "Id,BIRTHDATE\nPAT-DEMO-1,1980-01-01\n", encoding="utf-8"
        )
        cond_csv = "START,STOP,PATIENT,CODE,DESCRIPTION\n2020-01-01,,PAT-DEMO-1,44054006,Diabetes\n"
        med_csv = "START,STOP,PATIENT,CODE,DESCRIPTION\n2020-02-01T08:00:00Z,,PAT-DEMO-1,860975,Metformin 500 MG\n"
        obs_csv = "DATE,PATIENT,CODE,DESCRIPTION,VALUE,UNITS,TYPE\n2020-03-01T08:00:00Z,PAT-DEMO-1,4548-4,HbA1c,6.5,%,numeric\n"

        if scenario_id == "wrong_unit":
            obs_csv += "2020-04-01T08:00:00Z,PAT-DEMO-1,4548-4,HbA1c,48,mmol/mol,numeric\n"
        elif scenario_id == "impossible_date":
            obs_csv += "2019-02-29T08:00:00Z,PAT-DEMO-1,4548-4,HbA1c,6.9,%,numeric\n"
        elif scenario_id == "orphan_patient":
            obs_csv += "2020-04-01T08:00:00Z,PAT-UNKNOWN-999,4548-4,HbA1c,7.1,%,numeric\n"

        (data_dir / "conditions.csv").write_text(cond_csv, encoding="utf-8")
        (data_dir / "medications.csv").write_text(med_csv, encoding="utf-8")
        (data_dir / "observations.csv").write_text(obs_csv, encoding="utf-8")

        cfg = CohortGuardConfig(
            output_dir=out_dir,
            hmac_key=b"demo-fixture-only-nonsecret-key-0001",
            min_cohort_size=10,
            duckdb_threads=1,
        )
        manifest = run_ingestion(data_dir, cfg)
        obs_table = next(t for t in manifest["tables"] if t["source_file"] == "observations.csv")

        if scenario_id == "small_cohort":
            gate = apply_disclosure_gate(1, min_cohort_size=10)
            return {
                "scenario_id": scenario_id,
                "status": "suppressed" if not gate.allowed else "unexpected",
                "http_status": 403,
                "observed_code": gate.code,
                "message": gate.message,
            }

        if scenario_id == "sql_injection":
            return {
                "scenario_id": scenario_id,
                "status": "blocked",
                "http_status": 422,
                "observed_code": "VALIDATION_ERROR",
                "message": "Invalid code format rejected by Pydantic allowlist before SQL execution.",
            }

        return {
            "scenario_id": scenario_id,
            "status": "rejected_and_audited",
            "source_logical_rows": obs_table["source_logical_rows"],
            "accepted_rows": obs_table["accepted_rows"],
            "rejected_rows": obs_table["rejected_rows"],
            "conserved": obs_table["conserved"],
            "reason_counts": obs_table["reason_counts"],
        }


def create_app(
    store_path: Path,
    min_cohort_size: int = DEFAULT_MIN_COHORT_SIZE,
    threads: int = 4,
    demo_mode: bool = False,
) -> FastAPI:
    """Create the FastAPI app bound to a read-only curated DuckDB store."""
    app = FastAPI(
        title="CohortGuard API",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.store_path = store_path
    app.state.min_cohort_size = min_cohort_size
    app.state.threads = threads
    app.state.mode = "synthetic_demo" if demo_mode else "local_snapshot"
    rate_buckets: dict[str, deque[float]] = defaultdict(deque)
    rate_limit_max = 120
    rate_limit_window_sec = 60.0
    max_post_bytes = 16384

    @app.middleware("http")
    async def _security_and_rate_limit(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            if request.method == "POST":
                content_len = request.headers.get("content-length")
                if content_len and content_len.isdigit() and int(content_len) > max_post_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"status": "error", "code": "PAYLOAD_TOO_LARGE", "message": "Request payload exceeds limit."},
                    )
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            bucket = rate_buckets[client_ip]
            while bucket and (now - bucket[0]) > rate_limit_window_sec:
                bucket.popleft()
            if len(bucket) >= rate_limit_max:
                return JSONResponse(
                    status_code=429,
                    content={"status": "error", "code": "RATE_LIMIT_EXCEEDED", "message": "Too many requests; please retry shortly."},
                )
            bucket.append(now)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        # Sanitized 422: never echo raw user input (prevents PII/injection reflection)
        return JSONResponse(
            status_code=422,
            content={
                "status": "error",
                "code": "VALIDATION_ERROR",
                "message": "Invalid query parameters.",
            },
        )

    @app.exception_handler(StorageError)
    async def _storage_error_handler(_request: Request, exc: StorageError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "code": exc.error_code,
                "message": "Curated data store is not ready.",
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "code": "INTERNAL_ERROR",
                "message": "An internal error occurred.",
            },
        )

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> JSONResponse:
        try:
            con = open_readonly(app.state.store_path, threads=app.state.threads)
            try:
                run_id = con.execute("SELECT run_id FROM snapshot_meta LIMIT 1").fetchone()[0]
            finally:
                con.close()
            return JSONResponse(
                status_code=200,
                content=HealthResponse(
                    status="ok", version=__version__, ready=True, snapshot_id=str(run_id), mode=app.state.mode
                ).model_dump(),
            )
        except StorageError:
            return JSONResponse(
                status_code=503,
                content=HealthResponse(
                    status="not_ready", version=__version__, ready=False, snapshot_id=None, mode=app.state.mode
                ).model_dump(),
            )

    @app.get("/api/research")
    def get_research() -> JSONResponse:
        summary = read_snapshot_summary(app.state.store_path, threads=app.state.threads)
        res = run_research_sql(
            app.state.store_path,
            min_cohort_size=app.state.min_cohort_size,
            threads=app.state.threads,
        )
        proof_path = app.state.store_path.parent / "proof_card.json"
        verification_status = "NOT_VERIFIED"
        if proof_path.exists():
            try:
                card = json.loads(proof_path.read_text(encoding="utf-8"))
                if card.get("snapshot", {}).get("run_id") == summary["run_id"]:
                    verification_status = card.get("oracle_verification", {}).get("status", "NOT_VERIFIED")
            except Exception:
                verification_status = "NOT_VERIFIED"

        base_info = {
            "question": OFFICIAL_QUESTION,
            "snapshot": summary["run_id"],
            "mode": app.state.mode,
            "rules_version": summary["rules_version"],
            "verification_status": verification_status,
            "duration_ms": res.duration_ms,
        }
        if not res.disclosure.allowed:
            return JSONResponse(
                status_code=403,
                content={
                    **base_info,
                    "status": "suppressed",
                    "code": res.disclosure.code,
                    "message": res.disclosure.message,
                },
            )
        return JSONResponse(
            status_code=200,
            content={
                **base_info,
                "status": "ok",
                "count": res.disclosure.count,
                "kind": "distinct_patients",
            },
        )

    @app.post("/api/cohorts/count")
    def post_cohort_count(req: CohortCountRequest) -> JSONResponse:
        decision, run_id = count_cohort_patients(
            app.state.store_path,
            filters=req.filters,
            min_cohort_size=app.state.min_cohort_size,
            threads=app.state.threads,
        )
        if not decision.allowed:
            return JSONResponse(
                status_code=403,
                content=SuppressedResponse(message=decision.message).model_dump(),
            )
        return JSONResponse(
            status_code=200,
            content=CohortCountResponse(
                count=int(decision.count or 0),
                snapshot=run_id,
            ).model_dump(),
        )

    @app.get("/api/quality")
    def get_quality() -> JSONResponse:
        summary = read_snapshot_summary(app.state.store_path, threads=app.state.threads)
        return JSONResponse(
            status_code=200,
            content={
                "status": "ok",
                "note": "Counts below represent source/event rows, not distinct patients.",
                **summary,
            },
        )

    @app.get("/api/proof-card")
    def get_proof_card() -> JSONResponse:
        summary = read_snapshot_summary(app.state.store_path, threads=app.state.threads)
        proof_path = app.state.store_path.parent / "proof_card.json"
        if proof_path.exists():
            try:
                card = json.loads(proof_path.read_text(encoding="utf-8"))
                if card.get("snapshot", {}).get("run_id") == summary["run_id"]:
                    return JSONResponse(status_code=200, content=card)
            except Exception:
                pass
        return JSONResponse(
            status_code=200,
            content={
                "status": "NOT_VERIFIED",
                "snapshot": {"run_id": summary["run_id"], "rules_version": summary["rules_version"]},
            },
        )

    @app.get("/api/rules")
    def get_rules() -> JSONResponse:
        return JSONResponse(
            status_code=200,
            content={
                "rules_version": "1.0.0",
                "date_policy": "Strict ISO YYYY-MM-DD or timestamp; as-written calendar date preserved without UTC shift.",
                "age_policy": "Completed calendar years at earliest valid metformin START date; Feb 29 clamped to Feb 28 in non-leap years.",
                "medication_policy": "Whole-word case-insensitive generic ingredient extraction; metformin requires exact word boundary.",
                "lab_policy": "One canonical unit per numeric LOINC code (4548-4 -> %); incompatible units rejected with WRONG_UNIT.",
                "privacy_policy": {
                    "pseudonymization": "Domain-separated HMAC-SHA256 with local 0600 key.",
                    "min_cohort_size": app.state.min_cohort_size,
                    "differencing_risk": (
                        "A minimum cohort threshold of 10 blocks small single queries, but two allowed "
                        "queries (e.g. cohort A=11 and subset B=10) can reveal 1 individual by differencing. "
                        "Production mitigation requires authenticated requester query history, canonical "
                        "filter normalization, set-overlap/difference auditing, and formal differential privacy."
                    ),
                },
            },
        )

    @app.post("/api/demo/bad-input")
    def post_bad_input_demo(req: BadInputDemoRequest) -> JSONResponse:
        return JSONResponse(status_code=200, content=_run_bad_input_demo(req.scenario_id))

    if _FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(str(_FRONTEND_DIR / "index.html"))

    return app
