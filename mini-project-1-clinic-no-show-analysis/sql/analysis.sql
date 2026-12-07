-- ============================================================================
-- Clinic Appointment No-Show Reduction Analysis
-- Engine: DuckDB SQL (queries data/raw/appointments.csv directly)
-- ============================================================================

-- 1. Raw Data Quality Audit
WITH raw_data AS (
    SELECT
        CAST(PatientId AS BIGINT) AS patient_id,
        AppointmentID AS appointment_id,
        Gender AS gender,
        CAST(TIMEZONE('UTC', ScheduledDay) AS TIMESTAMP) AS scheduled_ts,
        CAST(TIMEZONE('UTC', AppointmentDay) AS DATE) AS appointment_date,
        CAST(TIMEZONE('UTC', ScheduledDay) AS DATE) AS scheduled_date,
        Age AS age,
        TRIM(Neighbourhood) AS neighbourhood,
        Scholarship AS scholarship,
        Hipertension AS hypertension,
        Diabetes AS diabetes,
        Alcoholism AS alcoholism,
        Handcap AS handicap,
        SMS_received AS sms_received,
        CASE WHEN "No-show" = 'Yes' THEN 1 ELSE 0 END AS is_no_show
    FROM read_csv_auto('data/raw/appointments.csv', header = true)
)
SELECT
    COUNT(*) AS total_raw_rows,
    COUNT(DISTINCT appointment_id) AS unique_appointments,
    COUNT(DISTINCT patient_id) AS unique_patients,
    SUM(CASE WHEN age < 0 THEN 1 ELSE 0 END) AS invalid_negative_age_rows,
    SUM(CASE WHEN age > 100 THEN 1 ELSE 0 END) AS age_over_100_rows,
    SUM(CASE WHEN appointment_date < scheduled_date THEN 1 ELSE 0 END) AS negative_lead_time_rows,
    MIN(appointment_date) AS min_appointment_date,
    MAX(appointment_date) AS max_appointment_date
FROM raw_data;


-- Reusable cleaned view (excludes impossible negative ages & negative lead times)
CREATE OR REPLACE TEMP VIEW clean_appointments AS
WITH base AS (
    SELECT
        CAST(PatientId AS BIGINT) AS patient_id,
        AppointmentID AS appointment_id,
        Gender AS gender,
        CAST(TIMEZONE('UTC', ScheduledDay) AS TIMESTAMP) AS scheduled_ts,
        CAST(TIMEZONE('UTC', ScheduledDay) AS DATE) AS scheduled_date,
        CAST(TIMEZONE('UTC', AppointmentDay) AS DATE) AS appointment_date,
        DATEDIFF('day', CAST(TIMEZONE('UTC', ScheduledDay) AS DATE), CAST(TIMEZONE('UTC', AppointmentDay) AS DATE)) AS lead_days,
        STRFTIME(CAST(TIMEZONE('UTC', AppointmentDay) AS DATE), '%A') AS appointment_weekday,
        ISODOW(CAST(TIMEZONE('UTC', AppointmentDay) AS DATE)) AS weekday_num,
        Age AS age,
        TRIM(Neighbourhood) AS neighbourhood,
        Scholarship AS scholarship,
        Hipertension AS hypertension,
        Diabetes AS diabetes,
        Alcoholism AS alcoholism,
        Handcap AS handicap,
        SMS_received AS sms_received,
        CASE WHEN "No-show" = 'Yes' THEN 1 ELSE 0 END AS is_no_show
    FROM read_csv_auto('data/raw/appointments.csv', header = true)
)
SELECT
    *,
    CASE
        WHEN lead_days = 0 THEN '0. Same Day'
        WHEN lead_days BETWEEN 1 AND 3 THEN '1. 1-3 Days'
        WHEN lead_days BETWEEN 4 AND 7 THEN '2. 4-7 Days'
        WHEN lead_days BETWEEN 8 AND 14 THEN '3. 8-14 Days'
        WHEN lead_days BETWEEN 15 AND 30 THEN '4. 15-30 Days'
        ELSE '5. 31+ Days'
    END AS lead_time_bucket,
    CASE
        WHEN age BETWEEN 0 AND 12 THEN '01. Child (0-12)'
        WHEN age BETWEEN 13 AND 19 THEN '02. Teen (13-19)'
        WHEN age BETWEEN 20 AND 34 THEN '03. Young Adult (20-34)'
        WHEN age BETWEEN 35 AND 54 THEN '04. Adult (35-54)'
        WHEN age BETWEEN 55 AND 69 THEN '05. Older Adult (55-69)'
        ELSE '06. Senior (70+)'
    END AS age_group
FROM base
WHERE age >= 0
  AND lead_days >= 0;


-- 2. Overall Baseline KPIs
SELECT
    COUNT(*) AS total_clean_appointments,
    SUM(is_no_show) AS total_no_shows,
    COUNT(*) - SUM(is_no_show) AS total_attended,
    ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct,
    ROUND(AVG(lead_days), 2) AS avg_lead_days,
    MEDIAN(lead_days) AS median_lead_days
FROM clean_appointments;


-- 3. No-Show Rate by Booking Lead-Time Bucket
SELECT
    lead_time_bucket,
    COUNT(*) AS appointments,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_bookings_pct,
    SUM(is_no_show) AS no_shows,
    ROUND(100.0 * SUM(is_no_show) / SUM(SUM(is_no_show)) OVER (), 2) AS share_of_no_shows_pct,
    ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
FROM clean_appointments
GROUP BY lead_time_bucket
ORDER BY lead_time_bucket;


-- 4. SMS Reminder Effectiveness (Stratified by Lead-Time Bucket to avoid Simpson's Paradox)
SELECT
    lead_time_bucket,
    sms_received,
    COUNT(*) AS appointments,
    SUM(is_no_show) AS no_shows,
    ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
FROM clean_appointments
GROUP BY lead_time_bucket, sms_received
ORDER BY lead_time_bucket, sms_received;


-- 5. No-Show Rate by Appointment Day of Week
SELECT
    weekday_num,
    appointment_weekday,
    COUNT(*) AS appointments,
    SUM(is_no_show) AS no_shows,
    ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
FROM clean_appointments
GROUP BY weekday_num, appointment_weekday
ORDER BY weekday_num;


-- 6. No-Show Rate by Age Group
SELECT
    age_group,
    COUNT(*) AS appointments,
    SUM(is_no_show) AS no_shows,
    ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
FROM clean_appointments
GROUP BY age_group
ORDER BY age_group;


-- 7. Patient Socio-Economic & Clinical Risk Factors
SELECT 'Scholarship (Welfare Aid)' AS factor, scholarship AS flag_value, COUNT(*) AS appointments, ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
FROM clean_appointments GROUP BY scholarship
UNION ALL
SELECT 'Hypertension', hypertension, COUNT(*), ROUND(100.0 * AVG(is_no_show), 2)
FROM clean_appointments GROUP BY hypertension
UNION ALL
SELECT 'Diabetes', diabetes, COUNT(*), ROUND(100.0 * AVG(is_no_show), 2)
FROM clean_appointments GROUP BY diabetes
UNION ALL
SELECT 'Alcoholism', alcoholism, COUNT(*), ROUND(100.0 * AVG(is_no_show), 2)
FROM clean_appointments GROUP BY alcoholism
UNION ALL
SELECT 'Any Disability (Handicap > 0)', CASE WHEN handicap > 0 THEN 1 ELSE 0 END, COUNT(*), ROUND(100.0 * AVG(is_no_show), 2)
FROM clean_appointments GROUP BY CASE WHEN handicap > 0 THEN 1 ELSE 0 END
ORDER BY factor, flag_value;


-- 8. Neighbourhood Pareto Analysis (Top 15 Neighbourhoods by No-Show Volume)
WITH nb AS (
    SELECT
        neighbourhood,
        COUNT(*) AS appointments,
        SUM(is_no_show) AS no_shows,
        ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
    FROM clean_appointments
    GROUP BY neighbourhood
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (ORDER BY no_shows DESC) AS rank_num,
        SUM(no_shows) OVER (ORDER BY no_shows DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_no_shows,
        SUM(no_shows) OVER () AS total_no_shows
    FROM nb
)
SELECT
    rank_num,
    neighbourhood,
    appointments,
    no_shows,
    no_show_rate_pct,
    ROUND(100.0 * cumulative_no_shows / total_no_shows, 2) AS cumulative_no_show_pct
FROM ranked
WHERE rank_num <= 15
ORDER BY rank_num;
