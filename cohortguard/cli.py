"""Command-line interface for CohortGuard."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from cohortguard.config import (
    DEFAULT_MIN_COHORT_SIZE,
    CohortGuardConfig,
    load_or_create_hmac_key,
)
from cohortguard.errors import CohortGuardError, ExitCode
from cohortguard.ingestion import run_ingestion
from cohortguard.oracle import verify_research_agreement
from cohortguard.proof_card import write_proof_card
from cohortguard.research import OFFICIAL_QUESTION, run_research_sql


def _build_config(output_dir: Path, min_cohort_size: int, threads: int) -> CohortGuardConfig:
    key = load_or_create_hmac_key(output_dir)
    return CohortGuardConfig(
        output_dir=output_dir,
        hmac_key=key,
        min_cohort_size=min_cohort_size,
        duckdb_threads=threads,
    )


def _cmd_ingest(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    cfg = _build_config(Path(args.output_dir), args.min_cohort_size, args.threads)
    manifest = run_ingestion(Path(args.data_dir), cfg)
    elapsed = round(time.perf_counter() - t0, 2)
    print(json.dumps({"status": "ok", "run_id": manifest["run_id"], "elapsed_sec": elapsed, "tables": manifest["tables"]}, indent=2))
    return ExitCode.SUCCESS


def _cmd_research(args: argparse.Namespace) -> int:
    store_path = Path(args.store)
    res = run_research_sql(store_path, min_cohort_size=args.min_cohort_size, threads=args.threads)
    payload: dict[str, object] = {
        "question": OFFICIAL_QUESTION,
        "duration_ms": res.duration_ms,
    }
    if res.disclosure.allowed:
        payload["status"] = "ok"
        payload["count"] = res.disclosure.count
        payload["kind"] = "distinct_patients"
    else:
        payload["status"] = "suppressed"
        payload["code"] = res.disclosure.code
        payload["message"] = res.disclosure.message
    print(json.dumps(payload, indent=2))
    return ExitCode.SUCCESS


def _cmd_verify(args: argparse.Namespace) -> int:
    store_path = Path(args.store)
    oracle_res, internal_count = verify_research_agreement(
        store_path, min_cohort_size=args.min_cohort_size, threads=args.threads
    )
    out_dir = store_path.parent
    cfg = _build_config(out_dir, args.min_cohort_size, args.threads)
    card = write_proof_card(cfg, oracle_res, internal_count)
    print(json.dumps(card, indent=2))
    return ExitCode.SUCCESS if oracle_res.verified else ExitCode.INTEGRITY_ERROR


def _cmd_run(args: argparse.Namespace) -> int:
    t0 = time.perf_counter()
    out_dir = Path(args.output_dir)
    cfg = _build_config(out_dir, args.min_cohort_size, args.threads)
    manifest = run_ingestion(Path(args.data_dir), cfg)
    oracle_res, internal_count = verify_research_agreement(
        cfg.store_path, min_cohort_size=cfg.min_cohort_size, threads=cfg.duckdb_threads
    )
    card = write_proof_card(cfg, oracle_res, internal_count)
    elapsed = round(time.perf_counter() - t0, 2)
    output = {
        "status": "ok" if oracle_res.verified else "mismatch",
        "elapsed_sec": elapsed,
        "run_id": manifest["run_id"],
        "tables": manifest["tables"],
        "oracle_verification": card["oracle_verification"],
        "research_release": card["research_release"],
        "artifacts": {
            "store": str(cfg.store_path),
            "manifest": str(cfg.manifest_path),
            "ledger": str(cfg.ledger_path),
            "proof_card": str(cfg.proof_card_path),
        },
    }
    print(json.dumps(output, indent=2))
    return ExitCode.SUCCESS if oracle_res.verified else ExitCode.INTEGRITY_ERROR


def _cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from cohortguard.api.app import create_app

    app = create_app(
        store_path=Path(args.store),
        min_cohort_size=args.min_cohort_size,
        threads=args.threads,
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return ExitCode.SUCCESS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cohortguard",
        description="CohortGuard: Privacy-first clinical data pipeline and aggregate query API.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="Run full ingestion, normalization, research query, and oracle verification.")
    p_run.add_argument("--data-dir", required=True, help="Directory containing the 4 clinical CSV files.")
    p_run.add_argument("--output-dir", default="./var", help="Output directory for curated store and safe reports.")
    p_run.add_argument("--min-cohort-size", type=int, default=DEFAULT_MIN_COHORT_SIZE)
    p_run.add_argument("--threads", type=int, default=4)
    p_run.set_defaults(func=_cmd_run)

    p_ing = sub.add_parser("ingest", help="Ingest and normalize 4 CSVs into an atomic DuckDB store.")
    p_ing.add_argument("--data-dir", required=True)
    p_ing.add_argument("--output-dir", default="./var")
    p_ing.add_argument("--min-cohort-size", type=int, default=DEFAULT_MIN_COHORT_SIZE)
    p_ing.add_argument("--threads", type=int, default=4)
    p_ing.set_defaults(func=_cmd_ingest)

    p_res = sub.add_parser("research", help="Run the official research query on a curated store.")
    p_res.add_argument("--store", default="./var/curated.duckdb")
    p_res.add_argument("--min-cohort-size", type=int, default=DEFAULT_MIN_COHORT_SIZE)
    p_res.add_argument("--threads", type=int, default=4)
    p_res.set_defaults(func=_cmd_research)

    p_ver = sub.add_parser("verify", help="Verify SQL research result against independent Python oracle.")
    p_ver.add_argument("--store", default="./var/curated.duckdb")
    p_ver.add_argument("--min-cohort-size", type=int, default=DEFAULT_MIN_COHORT_SIZE)
    p_ver.add_argument("--threads", type=int, default=4)
    p_ver.set_defaults(func=_cmd_verify)

    p_srv = sub.add_parser("serve", help="Serve the aggregate-only FastAPI backend and dashboard.")
    p_srv.add_argument("--store", default="./var/curated.duckdb")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8000)
    p_srv.add_argument("--min-cohort-size", type=int, default=DEFAULT_MIN_COHORT_SIZE)
    p_srv.add_argument("--threads", type=int, default=4)
    p_srv.set_defaults(func=_cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except CohortGuardError as exc:
        print(json.dumps({"status": "error", "code": exc.error_code, "message": str(exc)}), file=sys.stderr)
        return int(exc.exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
