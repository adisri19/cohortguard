"""Redacted rejection ledger and row conservation accounting."""

from __future__ import annotations

import json
import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# Primary exclusive outcomes for every source logical row
OUTCOME_ACCEPTED = "ACCEPTED"
OUTCOME_REJECTED = "REJECTED"
OUTCOME_REMOVED_DUPLICATE = "REMOVED_DUPLICATE"


@dataclass(frozen=True)
class LedgerEntry:
    """Redacted per-row rejection/removal record (never stores raw PII or row text)."""

    run_id: str
    source_file: str
    logical_row_number: int
    outcome: str
    primary_reason: str
    reason_flags: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "run_id": self.run_id,
            "source_file": self.source_file,
            "logical_row_number": self.logical_row_number,
            "outcome": self.outcome,
            "primary_reason": self.primary_reason,
            "reason_flags": list(self.reason_flags),
        }


@dataclass
class TableAuditStats:
    """Exclusive row conservation and non-exclusive transformation counters for one CSV."""

    source_file: str
    source_logical_rows: int = 0
    accepted_rows: int = 0
    rejected_rows: int = 0
    removed_duplicate_rows: int = 0
    reason_counts: Counter[str] = field(default_factory=Counter)
    transformation_counts: Counter[str] = field(default_factory=Counter)

    @property
    def is_conserved(self) -> bool:
        return self.source_logical_rows == (
            self.accepted_rows + self.rejected_rows + self.removed_duplicate_rows
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "source_file": self.source_file,
            "source_logical_rows": self.source_logical_rows,
            "accepted_rows": self.accepted_rows,
            "rejected_rows": self.rejected_rows,
            "removed_duplicate_rows": self.removed_duplicate_rows,
            "conserved": self.is_conserved,
            "reason_counts": dict(sorted(self.reason_counts.items())),
            "transformation_counts": dict(sorted(self.transformation_counts.items())),
        }


def write_ledger_atomic(entries: list[LedgerEntry], target_path: Path) -> None:
    """Atomically write redacted ledger entries as JSONL."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".jsonl.tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        for entry in entries:
            fh.write(json.dumps(entry.to_dict(), separators=(",", ":")) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, target_path)


def write_json_atomic(payload: dict[str, object], target_path: Path) -> None:
    """Atomically write a JSON report file."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, sort_keys=False)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, target_path)
