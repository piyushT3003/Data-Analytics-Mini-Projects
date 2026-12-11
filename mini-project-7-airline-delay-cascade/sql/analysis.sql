-- ============================================================================
-- Airline Delay Cascade & Hub Congestion Analysis (U.S. DOT/BTS - Dec 2025)
-- Engine: DuckDB SQL (queries data/raw/bts_flights_dec2025.csv.gz directly)
-- ============================================================================

-- 1. Raw Data Quality & Operational Funnel Audit
WITH raw_bts AS (
    SELECT * FROM read_csv_auto('data/raw/bts_flights_dec2025.csv.gz', header = true)
)
SELECT
    COUNT(*) AS total_scheduled_flights,
    SUM(CASE WHEN Cancelled = 1 THEN 1 ELSE 0 END) AS cancelled_flights,
    SUM(CASE WHEN Diverted = 1 THEN 1 ELSE 0 END) AS diverted_flights,
    SUM(CASE WHEN Cancelled = 0 AND Diverted = 0 THEN 1 ELSE 0 END) AS completed_flights,
    SUM(CASE WHEN Cancelled = 0 AND Diverted = 0 AND ArrDelay IS NULL THEN 1 ELSE 0 END) AS completed_null_arr_delay,
    SUM(CASE WHEN ArrDel15 = 1 AND CarrierDelay IS NULL THEN 1 ELSE 0 END) AS delayed15_null_causes,
    COUNT(DISTINCT Reporting_Airline) AS unique_airlines,
    COUNT(DISTINCT Origin) AS unique_origin_airports,
    MIN(FlightDate) AS min_flight_date,
    MAX(FlightDate) AS max_flight_date
FROM raw_bts;


-- Reusable enriched flight view with airline names & departure hour blocks
CREATE OR REPLACE TEMP VIEW flights_clean AS
SELECT
    CAST(FlightDate AS DATE) AS flight_date,
    DayOfWeek AS day_of_week,
    Reporting_Airline AS carrier_code,
    CASE Reporting_Airline
        WHEN 'WN' THEN 'Southwest (WN)'
        WHEN 'DL' THEN 'Delta (DL)'
        WHEN 'AA' THEN 'American (AA)'
        WHEN 'OO' THEN 'SkyWest (OO)'
        WHEN 'UA' THEN 'United (UA)'
        WHEN 'YX' THEN 'Republic (YX)'
        WHEN 'MQ' THEN 'Envoy (MQ)'
        WHEN 'AS' THEN 'Alaska (AS)'
        WHEN 'B6' THEN 'JetBlue (B6)'
        WHEN 'OH' THEN 'PSA (OH)'
        WHEN 'F9' THEN 'Frontier (F9)'
        WHEN 'NK' THEN 'Spirit (NK)'
        WHEN 'G4' THEN 'Allegiant (G4)'
        WHEN 'HA' THEN 'Hawaiian (HA)'
        ELSE Reporting_Airline
    END AS airline_name,
    Tail_Number AS tail_number,
    Origin AS origin,
    OriginCityName AS origin_city,
    Dest AS dest,
    CRSDepTime AS crs_dep_time,
    CAST(FLOOR(CRSDepTime / 100) AS INTEGER) % 24 AS dep_hour,
    CASE
        WHEN CAST(FLOOR(CRSDepTime / 100) AS INTEGER) % 24 BETWEEN 5 AND 8 THEN '1. Early Morning (05-08)'
        WHEN CAST(FLOOR(CRSDepTime / 100) AS INTEGER) % 24 BETWEEN 9 AND 11 THEN '2. Morning (09-11)'
        WHEN CAST(FLOOR(CRSDepTime / 100) AS INTEGER) % 24 BETWEEN 12 AND 14 THEN '3. Midday (12-14)'
        WHEN CAST(FLOOR(CRSDepTime / 100) AS INTEGER) % 24 BETWEEN 15 AND 17 THEN '4. Afternoon (15-17)'
        WHEN CAST(FLOOR(CRSDepTime / 100) AS INTEGER) % 24 BETWEEN 18 AND 20 THEN '5. Evening (18-20)'
        ELSE '6. Late Night (21-04)'
    END AS time_block,
    CAST(Cancelled AS INTEGER) AS is_cancelled,
    CancellationCode AS cancellation_code,
    CAST(Diverted AS INTEGER) AS is_diverted,
    CASE WHEN Cancelled = 0 AND Diverted = 0 THEN 1 ELSE 0 END AS is_completed,
    DepDelay AS dep_delay_min,
    CAST(COALESCE(DepDel15, 0) AS INTEGER) AS is_dep_delayed15,
    ArrDelay AS arr_delay_min,
    CAST(COALESCE(ArrDel15, 0) AS INTEGER) AS is_arr_delayed15,
    TaxiOut AS taxi_out_min,
    TaxiIn AS taxi_in_min,
    Distance AS distance_miles,
    COALESCE(CarrierDelay, 0.0) AS carrier_delay_min,
    COALESCE(WeatherDelay, 0.0) AS weather_delay_min,
    COALESCE(NASDelay, 0.0) AS nas_delay_min,
    COALESCE(SecurityDelay, 0.0) AS security_delay_min,
    COALESCE(LateAircraftDelay, 0.0) AS late_aircraft_delay_min
FROM read_csv_auto('data/raw/bts_flights_dec2025.csv.gz', header = true);


-- 2. Overall Operational & On-Time Performance Scorecard
SELECT
    COUNT(*) AS scheduled_flights,
    SUM(is_completed) AS completed_flights,
    SUM(is_cancelled) AS cancelled_flights,
    ROUND(100.0 * AVG(is_cancelled), 2) AS cancellation_rate_pct,
    SUM(is_diverted) AS diverted_flights,
    SUM(CASE WHEN is_completed = 1 THEN is_arr_delayed15 ELSE 0 END) AS arr_delayed15_flights,
    ROUND(100.0 * AVG(CASE WHEN is_completed = 1 THEN is_arr_delayed15 END), 2) AS arr_delay15_rate_pct,
    ROUND(MEDIAN(CASE WHEN is_completed = 1 THEN arr_delay_min END), 1) AS median_arr_delay_min,
    ROUND(QUANTILE_CONT(CASE WHEN is_completed = 1 THEN arr_delay_min END, 0.90), 1) AS p90_arr_delay_min,
    ROUND(MEDIAN(CASE WHEN is_completed = 1 THEN taxi_out_min END), 1) AS median_taxi_out_min,
    ROUND(QUANTILE_CONT(CASE WHEN is_completed = 1 THEN taxi_out_min END, 0.90), 1) AS p90_taxi_out_min,
    ROUND(SUM(carrier_delay_min + weather_delay_min + nas_delay_min + security_delay_min + late_aircraft_delay_min), 0) AS total_attributed_delay_min
FROM flights_clean;


-- 3. Root-Cause Delay Attribution (Among 15+ Min Delayed Arrivals)
WITH totals AS (
    SELECT
        SUM(late_aircraft_delay_min) AS late_aircraft,
        SUM(carrier_delay_min) AS carrier,
        SUM(nas_delay_min) AS nas,
        SUM(weather_delay_min) AS weather,
        SUM(security_delay_min) AS security,
        SUM(late_aircraft_delay_min + carrier_delay_min + nas_delay_min + weather_delay_min + security_delay_min) AS grand_total
    FROM flights_clean
    WHERE is_completed = 1 AND is_arr_delayed15 = 1
),
unpivoted AS (
    SELECT 'Late Aircraft (Cascading)' AS delay_cause, late_aircraft AS total_minutes, grand_total FROM totals
    UNION ALL
    SELECT 'Carrier (Crew / Maint.)', carrier, grand_total FROM totals
    UNION ALL
    SELECT 'NAS (Air Traffic / Volume)', nas, grand_total FROM totals
    UNION ALL
    SELECT 'Extreme Weather', weather, grand_total FROM totals
    UNION ALL
    SELECT 'Security', security, grand_total FROM totals
)
SELECT
    delay_cause,
    ROUND(total_minutes, 0) AS total_delay_minutes,
    ROUND(total_minutes / 60.0, 0) AS total_delay_hours,
    ROUND(100.0 * total_minutes / grand_total, 2) AS share_of_delay_minutes_pct
FROM unpivoted
ORDER BY total_delay_minutes DESC;


-- 4. Hourly Delay Cascade Curve (Scheduled Departure Hour 05:00 - 23:00)
SELECT
    dep_hour,
    COUNT(*) AS completed_flights,
    SUM(is_arr_delayed15) AS delayed15_flights,
    ROUND(100.0 * AVG(is_arr_delayed15), 2) AS arr_delay15_rate_pct,
    ROUND(100.0 * AVG(is_dep_delayed15), 2) AS dep_delay15_rate_pct,
    ROUND(QUANTILE_CONT(arr_delay_min, 0.90), 1) AS p90_arr_delay_min,
    ROUND(AVG(taxi_out_min), 1) AS avg_taxi_out_min,
    ROUND(
        100.0 * SUM(late_aircraft_delay_min)
        / NULLIF(SUM(late_aircraft_delay_min + carrier_delay_min + nas_delay_min + weather_delay_min + security_delay_min), 0),
        2
    ) AS late_aircraft_share_of_delay_pct
FROM flights_clean
WHERE is_completed = 1
  AND dep_hour BETWEEN 5 AND 23
GROUP BY dep_hour
ORDER BY dep_hour;


-- 5. Airline Performance, Cancellations & Delay-Cause Scorecard
SELECT
    airline_name,
    COUNT(*) AS scheduled_flights,
    SUM(is_cancelled) AS cancelled_flights,
    ROUND(100.0 * AVG(is_cancelled), 2) AS cancellation_rate_pct,
    ROUND(100.0 * AVG(CASE WHEN is_completed = 1 THEN is_arr_delayed15 END), 2) AS arr_delay15_rate_pct,
    ROUND(QUANTILE_CONT(CASE WHEN is_completed = 1 THEN arr_delay_min END, 0.90), 1) AS p90_arr_delay_min,
    ROUND(
        100.0 * SUM(late_aircraft_delay_min)
        / NULLIF(SUM(late_aircraft_delay_min + carrier_delay_min + nas_delay_min + weather_delay_min + security_delay_min), 0),
        2
    ) AS late_aircraft_share_pct,
    ROUND(
        100.0 * SUM(carrier_delay_min)
        / NULLIF(SUM(late_aircraft_delay_min + carrier_delay_min + nas_delay_min + weather_delay_min + security_delay_min), 0),
        2
    ) AS carrier_share_pct
FROM flights_clean
GROUP BY airline_name
ORDER BY arr_delay15_rate_pct DESC;


-- 6. Top 15 Busiest Origin Hubs Congestion & Taxi-Out Audit
SELECT
    origin,
    ANY_VALUE(origin_city) AS origin_city,
    COUNT(*) AS scheduled_departures,
    ROUND(100.0 * AVG(is_cancelled), 2) AS cancellation_rate_pct,
    ROUND(100.0 * AVG(CASE WHEN is_completed = 1 THEN is_dep_delayed15 END), 2) AS dep_delay15_rate_pct,
    ROUND(100.0 * AVG(CASE WHEN is_completed = 1 THEN is_arr_delayed15 END), 2) AS arr_delay15_rate_pct,
    ROUND(MEDIAN(CASE WHEN is_completed = 1 THEN taxi_out_min END), 1) AS median_taxi_out_min,
    ROUND(QUANTILE_CONT(CASE WHEN is_completed = 1 THEN taxi_out_min END, 0.90), 1) AS p90_taxi_out_min,
    ROUND(AVG(CASE WHEN is_completed = 1 THEN nas_delay_min END), 2) AS avg_nas_delay_min
FROM flights_clean
GROUP BY origin
ORDER BY scheduled_departures DESC
LIMIT 15;


-- 7. Top 10 Worst Disruption Days in December 2025
SELECT
    flight_date,
    STRFTIME(flight_date, '%a') AS weekday,
    COUNT(*) AS scheduled_flights,
    SUM(is_cancelled) AS cancelled_flights,
    ROUND(100.0 * AVG(is_cancelled), 2) AS cancellation_rate_pct,
    ROUND(100.0 * AVG(CASE WHEN is_completed = 1 THEN is_arr_delayed15 END), 2) AS arr_delay15_rate_pct,
    ROUND(QUANTILE_CONT(CASE WHEN is_completed = 1 THEN arr_delay_min END, 0.90), 1) AS p90_arr_delay_min
FROM flights_clean
GROUP BY flight_date
ORDER BY arr_delay15_rate_pct DESC
LIMIT 10;
