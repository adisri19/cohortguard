-- CohortGuard Official Research Cohort Query (Parameterized)
-- Question: Distinct patients aged >= min_age (18) at earliest metformin start_date,
-- with Type 2 Diabetes (SNOMED 44054006 on any date),
-- and >= 1 HbA1c (LOINC 4548-4, canonical unit '%') strictly > 5.7 on a strictly later calendar day.

WITH first_metformin AS (
    SELECT
        patient_key,
        MIN(start_date) AS first_metformin_date
    FROM medications
    WHERE is_metformin = TRUE
    GROUP BY patient_key
),
eligible_adults AS (
    SELECT
        fm.patient_key,
        fm.first_metformin_date
    FROM first_metformin fm
    INNER JOIN patients p
        ON p.patient_key = fm.patient_key
    WHERE fm.first_metformin_date >= MAKE_DATE(
        YEAR(p.birth_date) + ?,
        MONTH(p.birth_date),
        CASE
            WHEN MONTH(p.birth_date) = 2
             AND DAY(p.birth_date) = 29
             AND NOT (
                 (YEAR(p.birth_date) + ?) % 4 = 0
                 AND (
                     (YEAR(p.birth_date) + ?) % 100 != 0
                     OR (YEAR(p.birth_date) + ?) % 400 = 0
                 )
             )
            THEN 28
            ELSE DAY(p.birth_date)
        END
    )
),
diabetic_patients AS (
    SELECT DISTINCT patient_key
    FROM conditions
    WHERE code = ?
)
SELECT DISTINCT ea.patient_key
FROM eligible_adults ea
INNER JOIN diabetic_patients dp
    ON dp.patient_key = ea.patient_key
WHERE EXISTS (
    SELECT 1
    FROM observations o
    WHERE o.patient_key = ea.patient_key
      AND o.code = ?
      AND o.obs_type = 'numeric'
      AND o.canonical_unit = ?
      AND o.numeric_value > CAST(? AS DECIMAL(18, 6))
      AND o.observed_date > ea.first_metformin_date
);
