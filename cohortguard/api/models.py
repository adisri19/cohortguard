"""Typed Pydantic request and response schemas for the CohortGuard API."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CODE_RE = re.compile(r"^[A-Za-z0-9._-]{1,32}$")
_DRUG_RE = re.compile(r"^[A-Za-z0-9 +.-]{1,64}$")
_UNIT_RE = re.compile(r"^[A-Za-z0-9%/\[\]{}._-]{1,32}$")


class DiagnosisFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["diagnosis"]
    code: str = Field(..., min_length=1, max_length=32)

    @field_validator("code")
    @classmethod
    def _validate_code(cls, v: str) -> str:
        s = v.strip()
        if not _CODE_RE.match(s):
            raise ValueError("Invalid diagnosis code format.")
        return s


class DrugFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["drug"]
    generic_name: str = Field(..., min_length=1, max_length=64)

    @field_validator("generic_name")
    @classmethod
    def _validate_drug(cls, v: str) -> str:
        s = " ".join(v.strip().lower().split())
        if not _DRUG_RE.match(s):
            raise ValueError("Invalid generic drug name format.")
        return s


class LabFilter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["lab"]
    code: str = Field(..., min_length=1, max_length=32)
    operator: Literal["gt", "gte", "lt", "lte", "eq"]
    value: Decimal
    unit: str | None = Field(default=None, max_length=32)

    @field_validator("code")
    @classmethod
    def _validate_code(cls, v: str) -> str:
        s = v.strip()
        if not _CODE_RE.match(s):
            raise ValueError("Invalid lab code format.")
        return s

    @field_validator("value")
    @classmethod
    def _validate_finite(cls, v: Decimal) -> Decimal:
        if not v.is_finite():
            raise ValueError("Lab threshold must be finite.")
        return v

    @field_validator("unit")
    @classmethod
    def _validate_unit(cls, v: str | None) -> str | None:
        if v is None:
            return None
        s = v.strip()
        if not s:
            return None
        if not _UNIT_RE.match(s):
            raise ValueError("Invalid unit format.")
        return s


CohortFilter = Annotated[
    DiagnosisFilter | DrugFilter | LabFilter,
    Field(discriminator="kind"),
]


class CohortCountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filters: list[CohortFilter] = Field(..., min_length=1, max_length=5)


class CohortCountResponse(BaseModel):
    status: Literal["ok"] = "ok"
    count: int
    kind: Literal["distinct_patients"] = "distinct_patients"
    snapshot: str


class SuppressedResponse(BaseModel):
    status: Literal["suppressed"] = "suppressed"
    code: Literal["COHORT_TOO_SMALL"] = "COHORT_TOO_SMALL"
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok", "not_ready"]
    version: str
    ready: bool
    snapshot_id: str | None = None
    mode: Literal["local_snapshot", "synthetic_demo"] = "local_snapshot"


class BadInputDemoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: Literal[
        "wrong_unit",
        "impossible_date",
        "orphan_patient",
        "small_cohort",
        "sql_injection",
    ]
