"""Vercel serverless entrypoint running CohortGuard in synthetic public-demo mode."""

from pathlib import Path

from cohortguard.api.app import create_app
from cohortguard.demo_bootstrap import ensure_public_demo_store

_STORE_PATH = ensure_public_demo_store(Path("/tmp/cohortguard_demo"))
app = create_app(
    store_path=_STORE_PATH,
    min_cohort_size=10,
    threads=2,
    demo_mode=True,
)
