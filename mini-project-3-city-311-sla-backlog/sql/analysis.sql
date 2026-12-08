-- ============================================================================
-- City 311 Service Request SLA & Backlog Check (Austin, TX - Oct 2026)
-- Engine: DuckDB SQL (queries data/raw/austin_311_oct2026.csv directly)
-- ============================================================================

-- 1. Raw Data Quality & Intake Audit
WITH raw_sr AS (
    SELECT
        sr_number,
        TRIM(sr_type_desc) AS sr_type,
        TRIM(sr_department_desc) AS department,
        TRIM(sr_method_received_desc) AS intake_channel,
        TRIM(sr_status_desc) AS status_desc,
        CAST(sr_created_date AS TIMESTAMP) AS created_ts,
        CAST(sr_closed_date AS TIMESTAMP) AS closed_ts,
        sr_location_council_district AS council_district
    FROM read_csv_auto('data/raw/austin_311_oct2026.csv', header = true)
)
SELECT
    COUNT(*) AS total_raw_requests,
    COUNT(DISTINCT sr_number) AS unique_sr_numbers,
    SUM(CASE WHEN status_desc LIKE 'Duplicate%' THEN 1 ELSE 0 END) AS duplicate_requests,
    ROUND(100.0 * SUM(CASE WHEN status_desc LIKE 'Duplicate%' THEN 1 ELSE 0 END) / COUNT(*), 2) AS duplicate_rate_pct,
    SUM(CASE WHEN closed_ts IS NULL THEN 1 ELSE 0 END) AS open_or_unclosed_rows,
    SUM(CASE WHEN closed_ts < created_ts THEN 1 ELSE 0 END) AS invalid_closed_before_created,
    SUM(CASE WHEN council_district IS NULL THEN 1 ELSE 0 END) AS missing_council_district,
    MIN(CAST(created_ts AS DATE)) AS min_created_date,
    MAX(CAST(created_ts AS DATE)) AS max_created_date,
    MAX(CAST(closed_ts AS DATE)) AS snapshot_date
FROM raw_sr;


-- Reusable cleaned view (excludes duplicate tickets and invalid timestamps)
CREATE OR REPLACE TEMP VIEW sr_clean AS
WITH raw_sr AS (
    SELECT
        sr_number,
        TRIM(sr_type_desc) AS sr_type,
        TRIM(sr_department_desc) AS department,
        TRIM(sr_method_received_desc) AS intake_channel,
        TRIM(sr_status_desc) AS status_desc,
        CAST(sr_created_date AS TIMESTAMP) AS created_ts,
        CAST(sr_closed_date AS TIMESTAMP) AS closed_ts,
        sr_location_council_district AS council_district
    FROM read_csv_auto('data/raw/austin_311_oct2026.csv', header = true)
),
snap AS (
    SELECT MAX(closed_ts) AS snapshot_ts FROM raw_sr
)
SELECT
    r.*,
    s.snapshot_ts,
    CASE WHEN r.closed_ts IS NULL THEN 1 ELSE 0 END AS is_open,
    CASE
        WHEN r.closed_ts IS NOT NULL
        THEN DATEDIFF('minute', r.created_ts, r.closed_ts) / 60.0
        ELSE NULL
    END AS resolution_hours,
    CASE
        WHEN r.closed_ts IS NULL
        THEN DATEDIFF('day', CAST(r.created_ts AS DATE), CAST(s.snapshot_ts AS DATE))
        ELSE NULL
    END AS open_age_days,
    CASE
        WHEN r.closed_ts IS NOT NULL AND (DATEDIFF('minute', r.created_ts, r.closed_ts) / 60.0) <= 72.0
        THEN 1
        ELSE 0
    END AS met_sla_72h,
    CASE
        WHEN r.closed_ts IS NULL OR (DATEDIFF('minute', r.created_ts, r.closed_ts) / 60.0) > 72.0
        THEN 1
        ELSE 0
    END AS breached_sla_72h,
    COALESCE('District ' || CAST(CAST(r.council_district AS INTEGER) AS VARCHAR), 'Unmapped') AS district_label
FROM raw_sr r
CROSS JOIN snap s
WHERE r.status_desc NOT LIKE 'Duplicate%'
  AND (r.closed_ts IS NULL OR r.closed_ts >= r.created_ts);


-- 2. Overall Baseline SLA & Backlog KPIs
SELECT
    COUNT(*) AS unique_operational_requests,
    SUM(1 - is_open) AS closed_requests,
    SUM(is_open) AS still_open_backlog,
    ROUND(100.0 * AVG(is_open), 2) AS open_backlog_pct,
    SUM(met_sla_72h) AS met_sla_72h_count,
    SUM(breached_sla_72h) AS breached_sla_72h_count,
    ROUND(100.0 * AVG(met_sla_72h), 2) AS sla_72h_compliance_pct,
    ROUND(MEDIAN(resolution_hours), 2) AS median_resolution_hours,
    ROUND(QUANTILE_CONT(resolution_hours, 0.90), 2) AS p90_resolution_hours,
    ROUND(AVG(resolution_hours), 2) AS avg_resolution_hours
FROM sr_clean;


-- 3. Department SLA & Backlog Performance (Departments with >= 50 requests)
SELECT
    department,
    COUNT(*) AS total_requests,
    SUM(is_open) AS open_backlog,
    ROUND(100.0 * SUM(is_open) / SUM(SUM(is_open)) OVER (), 2) AS share_of_open_backlog_pct,
    ROUND(100.0 * AVG(met_sla_72h), 2) AS sla_72h_compliance_pct,
    SUM(breached_sla_72h) AS sla_72h_breaches,
    ROUND(MEDIAN(resolution_hours), 1) AS median_hours,
    ROUND(QUANTILE_CONT(resolution_hours, 0.90), 1) AS p90_hours
FROM sr_clean
GROUP BY department
HAVING COUNT(*) >= 50
ORDER BY sla_72h_compliance_pct ASC, total_requests DESC;


-- 4. Top 15 Service Request Types Driving 72h SLA Breaches (Pareto)
WITH req_types AS (
    SELECT
        sr_type,
        department,
        COUNT(*) AS total_requests,
        SUM(is_open) AS open_backlog,
        SUM(breached_sla_72h) AS sla_72h_breaches,
        ROUND(100.0 * AVG(breached_sla_72h), 2) AS breach_rate_pct,
        ROUND(MEDIAN(resolution_hours), 1) AS median_hours
    FROM sr_clean
    GROUP BY sr_type, department
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (ORDER BY sla_72h_breaches DESC) AS rank_num,
        ROUND(
            100.0 * SUM(sla_72h_breaches) OVER (ORDER BY sla_72h_breaches DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            / SUM(sla_72h_breaches) OVER (),
            2
        ) AS cumulative_breach_pct
    FROM req_types
)
SELECT
    rank_num,
    sr_type,
    department,
    total_requests,
    open_backlog,
    sla_72h_breaches,
    breach_rate_pct,
    median_hours,
    cumulative_breach_pct
FROM ranked
WHERE rank_num <= 15
ORDER BY rank_num;


-- 5. Chronic Open Backlog Breakdown (Still Unresolved after 37+ Days)
SELECT
    department,
    sr_type,
    COUNT(*) AS open_tickets,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_backlog_pct,
    MIN(open_age_days) AS min_age_days,
    ROUND(MEDIAN(open_age_days), 1) AS median_age_days,
    MAX(open_age_days) AS max_age_days
FROM sr_clean
WHERE is_open = 1
GROUP BY department, sr_type
ORDER BY open_tickets DESC
LIMIT 15;


-- 6. Council District Equity Audit (Districts 1-10 + Unmapped)
SELECT
    district_label,
    COALESCE(CAST(council_district AS INTEGER), 99) AS district_sort,
    COUNT(*) AS total_requests,
    SUM(is_open) AS open_backlog,
    ROUND(100.0 * AVG(met_sla_72h), 2) AS sla_72h_compliance_pct,
    ROUND(MEDIAN(resolution_hours), 1) AS median_hours,
    ROUND(QUANTILE_CONT(resolution_hours, 0.90), 1) AS p90_hours
FROM sr_clean
GROUP BY district_label, COALESCE(CAST(council_district AS INTEGER), 99)
ORDER BY district_sort;


-- 7. Intake Channel Volume & Duplicate Rate Audit (Includes Raw Intake)
WITH raw_intake AS (
    SELECT
        TRIM(sr_method_received_desc) AS intake_channel,
        CASE WHEN TRIM(sr_status_desc) LIKE 'Duplicate%' THEN 1 ELSE 0 END AS is_duplicate,
        CASE WHEN sr_closed_date IS NULL THEN 1 ELSE 0 END AS is_open,
        CASE
            WHEN sr_closed_date IS NOT NULL
                 AND DATEDIFF('minute', CAST(sr_created_date AS TIMESTAMP), CAST(sr_closed_date AS TIMESTAMP)) / 60.0 <= 72.0
            THEN 1
            ELSE 0
        END AS met_sla_72h
    FROM read_csv_auto('data/raw/austin_311_oct2026.csv', header = true)
)
SELECT
    intake_channel,
    COUNT(*) AS raw_submissions,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_intake_pct,
    SUM(is_duplicate) AS duplicate_count,
    ROUND(100.0 * AVG(is_duplicate), 2) AS duplicate_rate_pct,
    ROUND(100.0 * AVG(CASE WHEN is_duplicate = 0 THEN met_sla_72h END), 2) AS non_dup_sla_72h_pct
FROM raw_intake
GROUP BY intake_channel
HAVING COUNT(*) >= 50
ORDER BY raw_submissions DESC;
