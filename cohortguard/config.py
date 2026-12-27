"""Configuration and local HMAC key lifecycle management."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from cohortguard.errors import ConfigurationError

RULES_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0.0"
DEFAULT_MIN_COHORT_SIZE = 10


@dataclass(frozen=True)
class CohortGuardConfig:
    """Resolved runtime configuration for pipeline or API execution."""

    output_dir: Path
    hmac_key: bytes
    min_cohort_size: int = DEFAULT_MIN_COHORT_SIZE
    duckdb_threads: int = 4
    rules_version: str = RULES_VERSION
    schema_version: str = SCHEMA_VERSION
    date_shift_enabled: bool = False

    @property
    def store_path(self) -> Path:
        return self.output_dir / "curated.duckdb"

    @property
    def manifest_path(self) -> Path:
        return self.output_dir / "manifest.json"

    @property
    def ledger_path(self) -> Path:
        return self.output_dir / "rejected_ledger.jsonl"

    @property
    def proof_card_path(self) -> Path:
        return self.output_dir / "proof_card.json"


def load_or_create_hmac_key(output_dir: Path, explicit_key: str | None = None) -> bytes:
    """Load HMAC key from argument/env/file or generate a secure local key (0600)."""
    env_key = explicit_key or os.environ.get("COHORTGUARD_HMAC_KEY", "").strip()
    if env_key:
        if len(env_key) < 16:
            raise ConfigurationError(
                "Configured HMAC key must be at least 16 characters.", "WEAK_HMAC_KEY"
            )
        return env_key.encode("utf-8")

    output_dir.mkdir(parents=True, exist_ok=True)
    key_file = output_dir / ".hmac.key"
    if key_file.exists():
        raw = key_file.read_text(encoding="utf-8").strip()
        if len(raw) < 16:
            raise ConfigurationError("Stored local HMAC key is invalid.", "INVALID_HMAC_KEY")
        return raw.encode("utf-8")

    generated = secrets.token_hex(32)
    fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, (generated + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    return generated.encode("utf-8")
