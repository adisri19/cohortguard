-- CohortGuard Curated Analytical Store Schema (v1.0.0)
-- Contains NO direct identifiers (no names, addresses, SSNs, or raw patient UUIDs).

CREATE TABLE IF NOT EXISTS snapshot_meta (
    schema_version VARCHAR NOT NULL,
    rules_version VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    input_fingerprint VARCHAR NOT NULL,
    executed_at VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    date_shifted BOOLEAN NOT NULL DEFAULT FALSE,
    min_cohort_size INTEGER NOT NULL DEFAULT 10
);

CREATE TABLE IF NOT EXISTS patients (
    patient_key VARCHAR PRIMARY KEY,
    birth_date DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS conditions (
    patient_key VARCHAR NOT NULL,
    code VARCHAR NOT NULL,
    start_date DATE NOT NULL,
    stop_date DATE
);

CREATE TABLE IF NOT EXISTS medications (
    patient_key VARCHAR NOT NULL,
    code VARCHAR NOT NULL,
    generic_name VARCHAR NOT NULL,
    is_metformin BOOLEAN NOT NULL,
    start_date DATE NOT NULL,
    stop_date DATE
);

CREATE TABLE IF NOT EXISTS observations (
    patient_key VARCHAR NOT NULL,
    code VARCHAR NOT NULL,
    observed_date DATE NOT NULL,
    obs_type VARCHAR NOT NULL,
    numeric_value DECIMAL(18, 6),
    text_value VARCHAR,
    canonical_unit VARCHAR
);

CREATE TABLE IF NOT EXISTS normalization_summary (
    source_file VARCHAR NOT NULL,
    source_logical_rows BIGINT NOT NULL,
    accepted_rows BIGINT NOT NULL,
    rejected_rows BIGINT NOT NULL,
    removed_duplicate_rows BIGINT NOT NULL,
    conserved BOOLEAN NOT NULL,
    reason_counts_json VARCHAR NOT NULL,
    transformation_counts_json VARCHAR NOT NULL
);
