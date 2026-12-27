"""Stable error types and CLI exit codes for CohortGuard."""

from enum import IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0
    GENERAL_ERROR = 1
    INVALID_ARGS = 2
    INPUT_ERROR = 3
    SCHEMA_ERROR = 4
    INTEGRITY_ERROR = 5
    STORAGE_ERROR = 6
    CONFIG_ERROR = 7


class CohortGuardError(Exception):
    """Base exception carrying a safe, non-PII error code and exit status."""

    exit_code: ExitCode = ExitCode.GENERAL_ERROR
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, message: str, error_code: str | None = None) -> None:
        super().__init__(message)
        if error_code is not None:
            self.error_code = error_code


class InputFileError(CohortGuardError):
    exit_code = ExitCode.INPUT_ERROR
    error_code = "INPUT_FILE_ERROR"


class SchemaError(CohortGuardError):
    exit_code = ExitCode.SCHEMA_ERROR
    error_code = "SCHEMA_ERROR"


class IntegrityError(CohortGuardError):
    exit_code = ExitCode.INTEGRITY_ERROR
    error_code = "INTEGRITY_ERROR"


class StorageError(CohortGuardError):
    exit_code = ExitCode.STORAGE_ERROR
    error_code = "STORAGE_ERROR"


class ConfigurationError(CohortGuardError):
    exit_code = ExitCode.CONFIG_ERROR
    error_code = "CONFIGURATION_ERROR"
