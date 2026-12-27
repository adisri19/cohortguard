"""Four-table CSV ingestion, normalization, pseudonymization, and atomic DuckDB build."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from cohortguard.audit import (
    OUTCOME_REJECTED,
    OUTCOME_REMOVED_DUPLICATE,
    LedgerEntry,
    TableAuditStats,
    write_json_atomic,
    write_ledger_atomic,
)
from cohortguard.config import CohortGuardConfig
from cohortguard.drug_mapping import normalize_medication_description
from cohortguard.errors import InputFileError, SchemaError, StorageError
from cohortguard.lab_units import FIXED_CANONICAL_UNITS, UNIT_ALIASES, normalize_unit
from cohortguard.normalization import parse_calendar_date, parse_finite_decimal
from cohortguard.privacy import Pseudonymizer
from cohortguard.store import load_schema_sql, publish_candidate_store, validate_candidate_store

REQUIRED_FILES = ("patients.csv", "conditions.csv", "medications.csv", "observations.csv")

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "patients.csv": ("Id", "BIRTHDATE"),
    "conditions.csv": ("PATIENT", "CODE", "START"),
    "medications.csv": ("PATIENT", "CODE", "DESCRIPTION", "START"),
    "observations.csv": ("PATIENT", "CODE", "DATE", "VALUE", "UNITS"),
}


def _compute_input_fingerprint(data_dir: Path) -> str:
    """Compute a safe SHA-256 fingerprint of the 4 input files' sizes and mtimes."""
    h = hashlib.sha256()
    for fname in REQUIRED_FILES:
        st = (data_dir / fname).stat()
        h.update(f"{fname}:{st.st_size}:{st.st_mtime_ns}\n".encode())
    return h.hexdigest()[:32]


def _validate_directories(data_dir: Path, output_dir: Path) -> None:
    if not data_dir.exists() or not data_dir.is_dir():
        raise InputFileError("Data directory does not exist or is not a directory.", "MISSING_DATA_DIR")

    resolved_data = data_dir.resolve()
    resolved_out = output_dir.resolve()
    if resolved_out == resolved_data or resolved_data in resolved_out.parents:
        raise InputFileError(
            "Output directory must be distinct from and outside the data directory.",
            "OUTPUT_OVERLAPS_SOURCE",
        )

    for fname in REQUIRED_FILES:
        fpath = data_dir / fname
        if not fpath.exists():
            raise InputFileError(f"Missing required input file: {fname}.", "MISSING_INPUT_FILE")
        if not fpath.is_file():
            raise InputFileError(f"Expected regular file but found directory/other: {fname}.", "INVALID_INPUT_FILE")

    if output_dir.exists() and not output_dir.is_dir():
        raise InputFileError("Output path exists and is not a directory.", "INVALID_OUTPUT_DIR")
    output_dir.mkdir(parents=True, exist_ok=True)


def _open_csv_with_header(
    file_path: Path, filename: str
) -> tuple[object, csv.reader, dict[str, int]]:
    """Open CSV with UTF-8 BOM support, validate header uniqueness and required columns."""
    try:
        fh = file_path.open("r", encoding="utf-8-sig", newline="")
        reader = csv.reader(fh)
        header = next(reader, None)
    except UnicodeDecodeError as exc:
        raise InputFileError(f"Invalid UTF-8 encoding in {filename}.", "INVALID_ENCODING") from exc
    except csv.Error as exc:
        raise InputFileError(f"Malformed CSV header in {filename}.", "MALFORMED_CSV") from exc

    if not header:
        fh.close()
        raise SchemaError(f"Empty file or missing header in {filename}.", "EMPTY_FILE")

    col_index: dict[str, int] = {}
    for idx, col_name in enumerate(header):
        clean_name = col_name.strip()
        if clean_name in col_index:
            fh.close()
            raise SchemaError(f"Duplicate header column in {filename}: {clean_name}.", "DUPLICATE_HEADER")
        col_index[clean_name] = idx

    for req in REQUIRED_COLUMNS[filename]:
        if req not in col_index:
            fh.close()
            raise SchemaError(f"Missing required column '{req}' in {filename}.", "MISSING_REQUIRED_COLUMN")

    return fh, reader, col_index


def _iter_csv_rows(file_path: Path, filename: str):
    """Yield (logical_row_number, col_index, row_values, expected_len)."""
    fh, reader, col_index = _open_csv_with_header(file_path, filename)
    expected_len = len(col_index)
    logical_num = 0
    try:
        while True:
            try:
                row = next(reader)
            except StopIteration:
                break
            except UnicodeDecodeError as exc:
                raise InputFileError(f"Invalid UTF-8 encoding in {filename}.", "INVALID_ENCODING") from exc
            except csv.Error as exc:
                raise InputFileError(f"Malformed CSV record in {filename}.", "MALFORMED_CSV") from exc

            if not row:
                # Physical blank line (e.g., trailing newline) is not a logical record.
                continue
            logical_num += 1
            yield logical_num, col_index, row, expected_len
    finally:
        fh.close()


def _ingest_patients(
    data_dir: Path,
    run_id: str,
    pseudonymizer: Pseudonymizer,
    ledger: list[LedgerEntry],
) -> tuple[dict[str, str], list[tuple[str, str]], TableAuditStats]:
    """Parse and validate patients.csv, resolving duplicates and identity conflicts."""
    stats = TableAuditStats(source_file="patients.csv")
    fpath = data_dir / "patients.csv"

    # Collect parsed candidate rows first (patients.csv is small: ~3.5k rows)
    parsed_candidates: list[tuple[int, str, str, tuple[str, ...]]] = []
    id_birthdates: dict[str, set[str]] = defaultdict(set)

    for row_num, cols, row, expected_len in _iter_csv_rows(fpath, "patients.csv"):
        stats.source_logical_rows += 1
        if len(row) != expected_len:
            stats.rejected_rows += 1
            stats.reason_counts["MALFORMED_ROW"] += 1
            ledger.append(
                LedgerEntry(run_id, "patients.csv", row_num, OUTCOME_REJECTED, "MALFORMED_ROW")
            )
            continue

        raw_id = row[cols["Id"]]
        trimmed_id = raw_id.strip()
        flags: list[str] = []
        if trimmed_id != raw_id:
            flags.append("TRIMMED_ID")
            stats.transformation_counts["TRIMMED_ID"] += 1

        if not trimmed_id:
            stats.rejected_rows += 1
            stats.reason_counts["MISSING_REQUIRED_ID"] += 1
            ledger.append(
                LedgerEntry(
                    run_id, "patients.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_ID", tuple(flags)
                )
            )
            continue

        raw_birth = row[cols["BIRTHDATE"]]
        birth_date, birth_trimmed, birth_err = parse_calendar_date(raw_birth)
        if birth_trimmed:
            flags.append("TRIMMED_DATE")
            stats.transformation_counts["TRIMMED_DATE"] += 1
        if birth_err or birth_date is None:
            reason = birth_err or "INVALID_DATE"
            stats.rejected_rows += 1
            stats.reason_counts[reason] += 1
            ledger.append(
                LedgerEntry(run_id, "patients.csv", row_num, OUTCOME_REJECTED, reason, tuple(flags))
            )
            continue

        birth_iso = birth_date.isoformat()
        id_birthdates[trimmed_id].add(birth_iso)
        parsed_candidates.append((row_num, trimmed_id, birth_iso, tuple(flags)))

    conflicting_ids = {pid for pid, bdates in id_birthdates.items() if len(bdates) > 1}
    seen_ids: set[str] = set()
    seen_pkeys: set[str] = set()
    patient_key_map: dict[str, str] = {}
    accepted_rows: list[tuple[str, str]] = []

    for row_num, trimmed_id, birth_iso, _flags in parsed_candidates:
        if trimmed_id in conflicting_ids:
            stats.rejected_rows += 1
            stats.reason_counts["CONFLICTING_PATIENT_RECORD"] += 1
            ledger.append(
                LedgerEntry(
                    run_id, "patients.csv", row_num, OUTCOME_REJECTED, "CONFLICTING_PATIENT_RECORD"
                )
            )
            continue

        if trimmed_id in seen_ids:
            stats.removed_duplicate_rows += 1
            stats.reason_counts["EXACT_DUPLICATE"] += 1
            ledger.append(
                LedgerEntry(
                    run_id, "patients.csv", row_num, OUTCOME_REMOVED_DUPLICATE, "EXACT_DUPLICATE"
                )
            )
            continue

        seen_ids.add(trimmed_id)
        pkey = pseudonymizer.token("patient", trimmed_id)
        if pkey in seen_pkeys:
            raise StorageError("HMAC collision detected on patient key.", "KEY_COLLISION")
        seen_pkeys.add(pkey)
        patient_key_map[trimmed_id] = pkey
        accepted_rows.append((pkey, birth_iso))
        stats.accepted_rows += 1

    return patient_key_map, accepted_rows, stats


def _validate_start_stop(
    raw_start: str,
    raw_stop: str | None,
    stats: TableAuditStats,
    flags: list[str],
) -> tuple[str | None, str | None, str | None]:
    """Validate required START and optional STOP dates."""
    start_d, start_trimmed, start_err = parse_calendar_date(raw_start)
    if start_trimmed:
        flags.append("TRIMMED_DATE")
        stats.transformation_counts["TRIMMED_DATE"] += 1
    if start_err or start_d is None:
        return None, None, start_err or "INVALID_DATE"

    stop_iso: str | None = None
    if raw_stop is not None and raw_stop.strip() != "":
        stop_d, stop_trimmed, stop_err = parse_calendar_date(raw_stop)
        if stop_trimmed:
            flags.append("TRIMMED_DATE")
            stats.transformation_counts["TRIMMED_DATE"] += 1
        if stop_err or stop_d is None:
            return None, None, stop_err or "INVALID_DATE"
        if stop_d < start_d:
            return None, None, "STOP_BEFORE_START"
        # Same-day timestamp clock check if both look like full ISO timestamps
        s_t = raw_start.strip()
        e_t = raw_stop.strip()
        if stop_d == start_d and len(s_t) >= 19 and len(e_t) >= 19 and s_t[10] in ("T", " ") and e_t[10] in ("T", " "):
            if e_t[11:19] < s_t[11:19] and (len(s_t) == 20 and len(e_t) == 20 and s_t.endswith("Z") and e_t.endswith("Z")):
                return None, None, "STOP_BEFORE_START"
        stop_iso = stop_d.isoformat()

    return start_d.isoformat(), stop_iso, None


def _ingest_conditions(
    data_dir: Path,
    run_id: str,
    patient_key_map: dict[str, str],
    stage_csv: Path,
    ledger: list[LedgerEntry],
) -> TableAuditStats:
    stats = TableAuditStats(source_file="conditions.csv")
    seen_hashes: set[bytes] = set()

    with stage_csv.open("w", encoding="utf-8", newline="") as out_fh:
        writer = csv.writer(out_fh)
        for row_num, cols, row, expected_len in _iter_csv_rows(data_dir / "conditions.csv", "conditions.csv"):
            stats.source_logical_rows += 1
            if len(row) != expected_len:
                stats.rejected_rows += 1
                stats.reason_counts["MALFORMED_ROW"] += 1
                ledger.append(LedgerEntry(run_id, "conditions.csv", row_num, OUTCOME_REJECTED, "MALFORMED_ROW"))
                continue

            flags: list[str] = []
            raw_pid = row[cols["PATIENT"]]
            pid = raw_pid.strip()
            if pid != raw_pid:
                flags.append("TRIMMED_ID")
                stats.transformation_counts["TRIMMED_ID"] += 1
            if not pid:
                stats.rejected_rows += 1
                stats.reason_counts["MISSING_REQUIRED_ID"] += 1
                ledger.append(LedgerEntry(run_id, "conditions.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_ID", tuple(flags)))
                continue

            pkey = patient_key_map.get(pid)
            if pkey is None:
                stats.rejected_rows += 1
                stats.reason_counts["ORPHAN_PATIENT"] += 1
                ledger.append(LedgerEntry(run_id, "conditions.csv", row_num, OUTCOME_REJECTED, "ORPHAN_PATIENT", tuple(flags)))
                continue

            code = row[cols["CODE"]].strip()
            if not code:
                stats.rejected_rows += 1
                stats.reason_counts["MISSING_REQUIRED_CODE"] += 1
                ledger.append(LedgerEntry(run_id, "conditions.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_CODE", tuple(flags)))
                continue

            raw_stop = row[cols["STOP"]] if "STOP" in cols else None
            start_iso, stop_iso, date_err = _validate_start_stop(row[cols["START"]], raw_stop, stats, flags)
            if date_err or start_iso is None:
                stats.rejected_rows += 1
                stats.reason_counts[date_err or "INVALID_DATE"] += 1
                ledger.append(LedgerEntry(run_id, "conditions.csv", row_num, OUTCOME_REJECTED, date_err or "INVALID_DATE", tuple(flags)))
                continue

            dedup_key = hashlib.blake2b(
                f"{pkey}\x00{code}\x00{start_iso}\x00{stop_iso or ''}".encode(),
                digest_size=16,
            ).digest()
            if dedup_key in seen_hashes:
                stats.removed_duplicate_rows += 1
                stats.reason_counts["EXACT_DUPLICATE"] += 1
                ledger.append(LedgerEntry(run_id, "conditions.csv", row_num, OUTCOME_REMOVED_DUPLICATE, "EXACT_DUPLICATE"))
                continue

            seen_hashes.add(dedup_key)
            writer.writerow([pkey, code, start_iso, stop_iso or ""])
            stats.accepted_rows += 1

    return stats


def _ingest_medications(
    data_dir: Path,
    run_id: str,
    patient_key_map: dict[str, str],
    stage_csv: Path,
    ledger: list[LedgerEntry],
) -> TableAuditStats:
    stats = TableAuditStats(source_file="medications.csv")
    seen_hashes: set[bytes] = set()

    with stage_csv.open("w", encoding="utf-8", newline="") as out_fh:
        writer = csv.writer(out_fh)
        for row_num, cols, row, expected_len in _iter_csv_rows(data_dir / "medications.csv", "medications.csv"):
            stats.source_logical_rows += 1
            if len(row) != expected_len:
                stats.rejected_rows += 1
                stats.reason_counts["MALFORMED_ROW"] += 1
                ledger.append(LedgerEntry(run_id, "medications.csv", row_num, OUTCOME_REJECTED, "MALFORMED_ROW"))
                continue

            flags: list[str] = []
            raw_pid = row[cols["PATIENT"]]
            pid = raw_pid.strip()
            if pid != raw_pid:
                flags.append("TRIMMED_ID")
                stats.transformation_counts["TRIMMED_ID"] += 1
            if not pid:
                stats.rejected_rows += 1
                stats.reason_counts["MISSING_REQUIRED_ID"] += 1
                ledger.append(LedgerEntry(run_id, "medications.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_ID", tuple(flags)))
                continue

            pkey = patient_key_map.get(pid)
            if pkey is None:
                stats.rejected_rows += 1
                stats.reason_counts["ORPHAN_PATIENT"] += 1
                ledger.append(LedgerEntry(run_id, "medications.csv", row_num, OUTCOME_REJECTED, "ORPHAN_PATIENT", tuple(flags)))
                continue

            code = row[cols["CODE"]].strip()
            if not code:
                stats.rejected_rows += 1
                stats.reason_counts["MISSING_REQUIRED_CODE"] += 1
                ledger.append(LedgerEntry(run_id, "medications.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_CODE", tuple(flags)))
                continue

            raw_stop = row[cols["STOP"]] if "STOP" in cols else None
            start_iso, stop_iso, date_err = _validate_start_stop(row[cols["START"]], raw_stop, stats, flags)
            if date_err or start_iso is None:
                stats.rejected_rows += 1
                stats.reason_counts[date_err or "INVALID_DATE"] += 1
                ledger.append(LedgerEntry(run_id, "medications.csv", row_num, OUTCOME_REJECTED, date_err or "INVALID_DATE", tuple(flags)))
                continue

            drug_res = normalize_medication_description(row[cols["DESCRIPTION"]])
            if drug_res.status == "MAPPED":
                stats.transformation_counts["GENERIC_DRUG_NORMALIZED"] += 1
            else:
                stats.transformation_counts["UNMAPPED_DRUG_DESCRIPTION"] += 1

            dedup_key = hashlib.blake2b(
                f"{pkey}\x00{code}\x00{drug_res.generic_name}\x00{start_iso}\x00{stop_iso or ''}".encode(),
                digest_size=16,
            ).digest()
            if dedup_key in seen_hashes:
                stats.removed_duplicate_rows += 1
                stats.reason_counts["EXACT_DUPLICATE"] += 1
                ledger.append(LedgerEntry(run_id, "medications.csv", row_num, OUTCOME_REMOVED_DUPLICATE, "EXACT_DUPLICATE"))
                continue

            seen_hashes.add(dedup_key)
            writer.writerow([pkey, code, drug_res.generic_name, "true" if drug_res.is_metformin else "false", start_iso, stop_iso or ""])
            stats.accepted_rows += 1

    return stats


def _determine_canonical_units(data_dir: Path) -> dict[str, str]:
    """Scan observations.csv once to determine the dominant canonical unit per numeric code."""
    code_unit_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for _row_num, cols, row, expected_len in _iter_csv_rows(data_dir / "observations.csv", "observations.csv"):
        if len(row) != expected_len:
            continue
        obs_type = (row[cols["TYPE"]] if "TYPE" in cols else "numeric").strip().lower()
        if obs_type != "numeric":
            continue
        code = row[cols["CODE"]].strip()
        raw_unit = row[cols["UNITS"]].strip()
        if code and raw_unit:
            norm_u = UNIT_ALIASES.get(raw_unit.lower(), raw_unit)
            code_unit_counts[code][norm_u] += 1

    canonical: dict[str, str] = {}
    for code, counts in code_unit_counts.items():
        if code in FIXED_CANONICAL_UNITS:
            canonical[code] = FIXED_CANONICAL_UNITS[code]
        else:
            canonical[code] = counts.most_common(1)[0][0]
    for code, unit in FIXED_CANONICAL_UNITS.items():
        canonical.setdefault(code, unit)
    return canonical


def _ingest_observations(
    data_dir: Path,
    run_id: str,
    patient_key_map: dict[str, str],
    stage_csv: Path,
    ledger: list[LedgerEntry],
) -> TableAuditStats:
    canonical_units = _determine_canonical_units(data_dir)
    stats = TableAuditStats(source_file="observations.csv")
    seen_hashes: set[bytes] = set()

    with stage_csv.open("w", encoding="utf-8", newline="") as out_fh:
        writer = csv.writer(out_fh)
        for row_num, cols, row, expected_len in _iter_csv_rows(data_dir / "observations.csv", "observations.csv"):
            stats.source_logical_rows += 1
            if len(row) != expected_len:
                stats.rejected_rows += 1
                stats.reason_counts["MALFORMED_ROW"] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, "MALFORMED_ROW"))
                continue

            flags: list[str] = []
            raw_pid = row[cols["PATIENT"]]
            pid = raw_pid.strip()
            if pid != raw_pid:
                flags.append("TRIMMED_ID")
                stats.transformation_counts["TRIMMED_ID"] += 1
            if not pid:
                stats.rejected_rows += 1
                stats.reason_counts["MISSING_REQUIRED_ID"] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_ID", tuple(flags)))
                continue

            pkey = patient_key_map.get(pid)
            if pkey is None:
                stats.rejected_rows += 1
                stats.reason_counts["ORPHAN_PATIENT"] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, "ORPHAN_PATIENT", tuple(flags)))
                continue

            code = row[cols["CODE"]].strip()
            if not code:
                stats.rejected_rows += 1
                stats.reason_counts["MISSING_REQUIRED_CODE"] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, "MISSING_REQUIRED_CODE", tuple(flags)))
                continue

            obs_date, date_trimmed, date_err = parse_calendar_date(row[cols["DATE"]])
            if date_trimmed:
                flags.append("TRIMMED_DATE")
                stats.transformation_counts["TRIMMED_DATE"] += 1
            if date_err or obs_date is None:
                stats.rejected_rows += 1
                stats.reason_counts[date_err or "INVALID_DATE"] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, date_err or "INVALID_DATE", tuple(flags)))
                continue

            obs_type = (row[cols["TYPE"]] if "TYPE" in cols else "numeric").strip().lower() or "numeric"
            raw_val = row[cols["VALUE"]]
            raw_unit = row[cols["UNITS"]]

            expected_unit = canonical_units.get(code)
            unit_res = normalize_unit(raw_unit, expected_unit, obs_type)
            if unit_res.was_aliased:
                stats.transformation_counts["UNIT_ALIAS_NORMALIZED"] += 1
            if unit_res.error_reason is not None:
                stats.rejected_rows += 1
                stats.reason_counts[unit_res.error_reason] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, unit_res.error_reason, tuple(flags)))
                continue

            num_val_str = ""
            text_val_str = ""
            if obs_type == "numeric":
                dec_val, val_trimmed, val_err = parse_finite_decimal(raw_val)
                if val_trimmed:
                    stats.transformation_counts["TRIMMED_VALUE"] += 1
                if val_err or dec_val is None:
                    stats.rejected_rows += 1
                    stats.reason_counts[val_err or "INVALID_NUMERIC_VALUE"] += 1
                    ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REJECTED, val_err or "INVALID_NUMERIC_VALUE", tuple(flags)))
                    continue
                num_val_str = str(dec_val)
            else:
                text_val_str = raw_val.strip()

            obs_date_iso = obs_date.isoformat()
            raw_ts_key = row[cols["DATE"]].strip()
            dedup_key = hashlib.blake2b(
                f"{pkey}\x00{code}\x00{raw_ts_key}\x00{obs_type}\x00{num_val_str}\x00{text_val_str}\x00{unit_res.canonical_unit or ''}".encode(),
                digest_size=16,
            ).digest()
            if dedup_key in seen_hashes:
                stats.removed_duplicate_rows += 1
                stats.reason_counts["EXACT_DUPLICATE"] += 1
                ledger.append(LedgerEntry(run_id, "observations.csv", row_num, OUTCOME_REMOVED_DUPLICATE, "EXACT_DUPLICATE"))
                continue

            seen_hashes.add(dedup_key)
            writer.writerow([pkey, code, obs_date_iso, obs_type, num_val_str, text_val_str, unit_res.canonical_unit or ""])
            stats.accepted_rows += 1

    return stats


def run_ingestion(data_dir: Path, config: CohortGuardConfig) -> dict[str, object]:
    """Execute full 4-table ingestion, normalization, pseudonymization, and atomic publication."""
    _validate_directories(data_dir, config.output_dir)
    initial_fingerprint = _compute_input_fingerprint(data_dir)
    run_id = uuid.uuid4().hex[:16]
    executed_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    pseudonymizer = Pseudonymizer(config.hmac_key)
    ledger: list[LedgerEntry] = []

    candidate_path = config.output_dir / f".candidate_{run_id}.duckdb"
    schema_sql = load_schema_sql()

    try:
        with tempfile.TemporaryDirectory(prefix="cg_stage_") as tmp_dir_str:
            os.chmod(tmp_dir_str, 0o700)
            tmp_dir = Path(tmp_dir_str)
            cond_csv = tmp_dir / "conditions.csv"
            meds_csv = tmp_dir / "medications.csv"
            obs_csv = tmp_dir / "observations.csv"

            patient_key_map, accepted_patients, pat_stats = _ingest_patients(
                data_dir, run_id, pseudonymizer, ledger
            )
            cond_stats = _ingest_conditions(data_dir, run_id, patient_key_map, cond_csv, ledger)
            meds_stats = _ingest_medications(data_dir, run_id, patient_key_map, meds_csv, ledger)
            obs_stats = _ingest_observations(data_dir, run_id, patient_key_map, obs_csv, ledger)

            all_stats = [pat_stats, cond_stats, meds_stats, obs_stats]
            for st in all_stats:
                if not st.is_conserved:
                    raise StorageError(
                        f"Row conservation failed for {st.source_file}.", "CONSERVATION_ERROR"
                    )

            con = duckdb.connect(str(candidate_path))
            try:
                con.execute(f"SET threads={int(config.duckdb_threads)}")
                con.execute(schema_sql)
                if accepted_patients:
                    con.executemany(
                        "INSERT INTO patients (patient_key, birth_date) VALUES (?, CAST(? AS DATE))",
                        accepted_patients,
                    )
                if cond_stats.accepted_rows > 0:
                    con.execute(
                        f"INSERT INTO conditions SELECT patient_key, code, start_date, stop_date "
                        f"FROM read_csv('{cond_csv.as_posix()}', header=false, "
                        f"columns={{'patient_key':'VARCHAR','code':'VARCHAR','start_date':'DATE','stop_date':'DATE'}}, "
                        f"nullstr='')"
                    )
                if meds_stats.accepted_rows > 0:
                    con.execute(
                        f"INSERT INTO medications SELECT patient_key, code, generic_name, is_metformin, start_date, stop_date "
                        f"FROM read_csv('{meds_csv.as_posix()}', header=false, "
                        f"columns={{'patient_key':'VARCHAR','code':'VARCHAR','generic_name':'VARCHAR','is_metformin':'BOOLEAN','start_date':'DATE','stop_date':'DATE'}}, "
                        f"nullstr='')"
                    )
                if obs_stats.accepted_rows > 0:
                    con.execute(
                        f"INSERT INTO observations SELECT patient_key, code, observed_date, obs_type, numeric_value, text_value, canonical_unit "
                        f"FROM read_csv('{obs_csv.as_posix()}', header=false, "
                        f"columns={{'patient_key':'VARCHAR','code':'VARCHAR','observed_date':'DATE','obs_type':'VARCHAR','numeric_value':'DECIMAL(18,6)','text_value':'VARCHAR','canonical_unit':'VARCHAR'}}, "
                        f"nullstr='')"
                    )
                for st in all_stats:
                    con.execute(
                        "INSERT INTO normalization_summary VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        [
                            st.source_file,
                            st.source_logical_rows,
                            st.accepted_rows,
                            st.rejected_rows,
                            st.removed_duplicate_rows,
                            st.is_conserved,
                            json.dumps(dict(sorted(st.reason_counts.items()))),
                            json.dumps(dict(sorted(st.transformation_counts.items()))),
                        ],
                    )
                con.execute(
                    "INSERT INTO snapshot_meta VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        config.schema_version,
                        config.rules_version,
                        run_id,
                        initial_fingerprint,
                        executed_at,
                        "SUCCESS",
                        False,
                        config.min_cohort_size,
                    ],
                )
            finally:
                con.close()

        # Verify source files did not change during ingestion (I-26)
        if _compute_input_fingerprint(data_dir) != initial_fingerprint:
            raise InputFileError("Source files modified during ingestion.", "SOURCE_MODIFIED_DURING_RUN")

        validate_candidate_store(candidate_path, threads=config.duckdb_threads)
        publish_candidate_store(candidate_path, config.store_path)
        write_ledger_atomic(ledger, config.ledger_path)

        manifest: dict[str, object] = {
            "schema_version": config.schema_version,
            "rules_version": config.rules_version,
            "run_id": run_id,
            "input_fingerprint": initial_fingerprint,
            "executed_at": executed_at,
            "status": "SUCCESS",
            "tables": [st.to_dict() for st in all_stats],
        }
        write_json_atomic(manifest, config.manifest_path)
        return manifest
    except Exception:
        if candidate_path.exists():
            candidate_path.unlink(missing_ok=True)
        wal = Path(str(candidate_path) + ".wal")
        if wal.exists():
            wal.unlink(missing_ok=True)
        raise
