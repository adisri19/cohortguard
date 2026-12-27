# Threat Model — CohortGuard

## 1. Assets & Trust Boundaries
- **Raw CSVs (`patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`):** Untrusted local inputs; read-only, never modified, never uploaded.
- **Local HMAC Key (`var/.hmac.key`):** `0600` file-permissioned 256-bit secret; never logged or committed.
- **Curated Store (`var/curated.duckdb`):** Contains pseudonymized `patient_key`s and normalized clinical events; opened read-only by FastAPI.
- **Public API Boundary:** Exposes only aggregate distinct-patient counts (`>= 10`), safe row-conservation totals, and schema/rules metadata.

## 2. Direct & Quasi-Identifier Handling
- **Dropped:** `FIRST`, `LAST`, `MAIDEN`, `PREFIX`, `SUFFIX`, `SSN`, `DRIVERS`, `PASSPORT`, `ADDRESS`, `CITY`, `STATE`, `COUNTY`, `ZIP`, `LAT`, `LON`, `BIRTHPLACE`, `ENCOUNTER`, `PAYER`.
- **Pseudonymized:** `Id`/`PATIENT` → domain-separated `HMAC-SHA256(key, "patient\0" + id)[:32]`.
- **Restricted:** `birth_date` is retained privately in `curated.duckdb` for age-at-first-metformin calculation and is never exposed by any API endpoint.

## 3. Repeated-Query Differencing Threat & Mitigations
- **Attack:** Even with `min_cohort_size = 10`, two individually legal queries (`Q1 = 11`, `Q2 = 10` where `Q2 ⊂ Q1`) reveal the exact attribute of 1 patient (`11 - 10 = 1`).
- **Mitigations (for production):**
  1. Authenticated requester identities (preventing trivial cross-session evasion).
  2. Canonical filter normalization + query-set overlap/difference auditing (`|A Δ B| < 10` blocked).
  3. Per-user privacy budgets and formal Differential Privacy (e.g., Laplace/Gaussian mechanism) for repeated interactive queries.

## 4. Remaining Risks
- Pseudonymization is not anonymization; someone possessing `var/.hmac.key` and raw IDs could re-link records.
- This is a synthetic-data hackathon prototype, not HIPAA/GDPR certified software.
