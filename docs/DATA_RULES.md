# Data Normalization & Conservation Rules

## 1. Input Schema & CSV Parsing
- Required files: `patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`.
- Encoding: `utf-8-sig` (handles UTF-8 BOM, CRLF, quoted commas, embedded newlines). Physical blank lines are ignored; rows with wrong column count are rejected (`MALFORMED_ROW`).

## 2. Calendar Dates & Age
- Accepts ISO `YYYY-MM-DD` and ISO timestamps (`YYYY-MM-DDTHH:MM:SS[.ffffff][Z|±HH:MM]`).
- Preserves the **as-written calendar date** without UTC conversion.
- `STOP` before `START` is rejected (`STOP_BEFORE_START`).
- Age is completed calendar years at earliest valid metformin `START` date; Feb 29 birthdays clamp to Feb 28 in non-leap years.

## 3. Patient Integrity & Duplicates
- Conflicting `BIRTHDATE` for the same `Id` quarantines all records for that `Id` (`CONFLICTING_PATIENT_RECORD`), causing dependent events to reject as `ORPHAN_PATIENT`.
- Exact duplicates keep the first occurrence and log `REMOVED_DUPLICATE` (`EXACT_DUPLICATE`).

## 4. Medications & Lab Units
- Medications: whole-word case-insensitive generic ingredient extraction (`\bmetformin\b` required for metformin; rejects substrings like `metforminx`).
- Labs: one canonical unit per numeric LOINC code (most frequent unit, with `4548-4` fixed to `%`). Incompatible units are rejected (`WRONG_UNIT`). Numeric values parsed as exact `Decimal` (`NaN`/`Infinity` rejected). Qualitative (`text`) observations do not require numeric values or units.

## 5. Row Conservation
For every file: `source_logical_rows = accepted_rows + rejected_rows + removed_duplicate_rows`.
