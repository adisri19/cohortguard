"""Deterministic synthetic clinical dataset fixture factory (no real patient data)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

TEST_HMAC_KEY = b"test-only-nonsecret-cohortguard-key-01"


@dataclass
class SyntheticDatasetBuilder:
    """Builds a valid 4-file CSV directory with customizable patients and events."""

    patients: list[list[str]] = field(default_factory=list)
    conditions: list[list[str]] = field(default_factory=list)
    medications: list[list[str]] = field(default_factory=list)
    observations: list[list[str]] = field(default_factory=list)

    def add_qualifying_patient(self, idx: int, birth_date: str = "1980-05-10") -> str:
        pid = f"SYN-PAT-{idx:04d}"
        self.patients.append([
            pid,
            birth_date,
            f"999-00-{idx:04d}",
            f"CanaryFirst{idx}",
            f"CanaryLast{idx}",
            f"{idx} Canary Lane",
        ])
        self.conditions.append(["2019-01-15", "", pid, "44054006", "Diabetes"])
        self.medications.append([
            "2020-06-15T09:00:00Z",
            "",
            pid,
            "860975",
            "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet",
        ])
        self.observations.append([
            "2020-09-01T10:30:00Z",
            pid,
            "4548-4",
            "Hemoglobin A1c/Hemoglobin.total in Blood",
            "6.4",
            "%",
            "numeric",
        ])
        return pid

    def write(self, data_dir: Path, newline: str = "\n", bom: bool = False) -> Path:
        data_dir.mkdir(parents=True, exist_ok=True)
        encoding = "utf-8-sig" if bom else "utf-8"

        files: list[tuple[str, list[str], list[list[str]]]] = [
            ("patients.csv", ["Id", "BIRTHDATE", "SSN", "FIRST", "LAST", "ADDRESS"], self.patients),
            ("conditions.csv", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"], self.conditions),
            ("medications.csv", ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"], self.medications),
            ("observations.csv", ["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"], self.observations),
        ]
        for fname, header, rows in files:
            with (data_dir / fname).open("w", encoding=encoding, newline="") as fh:
                writer = csv.writer(fh, lineterminator=newline)
                writer.writerow(header)
                writer.writerows(rows)
        return data_dir
