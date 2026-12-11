-- ============================================================================
-- Municipal Building Energy Waste & Carbon Audit (NYC Local Law 84 - 2025)
-- Engine: DuckDB SQL (queries data/raw/nyc_ll84_2025.csv directly)
-- ============================================================================

-- 1. Raw Data Quality & Disclosure Completeness Audit
WITH raw_parsed AS (
    SELECT
        property_id,
        TRY_CAST(property_gfa_calculated AS DOUBLE) AS gfa,
        TRY_CAST(site_eui_kbtu_ft AS DOUBLE) AS site_eui,
        TRY_CAST(total_location_based_ghg AS DOUBLE) AS total_ghg,
        TRY_CAST(energy_star_score AS DOUBLE) AS estar_score
    FROM read_csv_auto('data/raw/nyc_ll84_2025.csv', all_varchar = true, header = true)
)
SELECT
    COUNT(*) AS total_raw_properties,
    COUNT(DISTINCT property_id) AS unique_properties,
    SUM(CASE WHEN gfa IS NULL OR site_eui IS NULL OR total_ghg IS NULL THEN 1 ELSE 0 END) AS missing_core_metrics,
    SUM(CASE WHEN gfa <= 0 OR site_eui <= 0 OR total_ghg < 0 THEN 1 ELSE 0 END) AS non_positive_outliers,
    SUM(CASE WHEN site_eui > 1000 THEN 1 ELSE 0 END) AS extreme_eui_gt_1000,
    SUM(CASE WHEN gfa > 0 AND site_eui > 0 AND site_eui <= 1000 AND total_ghg >= 0 THEN 1 ELSE 0 END) AS clean_benchmarked_properties,
    SUM(CASE WHEN gfa > 0 AND site_eui > 0 AND site_eui <= 1000 AND total_ghg >= 0 AND estar_score IS NOT NULL THEN 1 ELSE 0 END) AS clean_with_energy_star
FROM raw_parsed;


-- Reusable cleaned view with peer-type normalization & excess carbon above peer median
CREATE OR REPLACE TEMP VIEW buildings_clean AS
WITH parsed AS (
    SELECT
        property_id,
        TRIM(property_name) AS property_name,
        CASE UPPER(TRIM(COALESCE(borough, '')))
            WHEN 'MANHATTAN' THEN 'Manhattan'
            WHEN 'BROOKLYN' THEN 'Brooklyn'
            WHEN 'QUEENS' THEN 'Queens'
            WHEN 'BRONX' THEN 'Bronx'
            WHEN 'STATEN IS' THEN 'Staten Island'
            ELSE 'Unmapped'
        END AS borough,
        TRIM(primary_property_type) AS property_type,
        TRY_CAST(year_built AS INTEGER) AS year_built,
        TRY_CAST(occupancy AS DOUBLE) AS occupancy,
        TRY_CAST(property_gfa_calculated AS DOUBLE) AS gfa,
        TRY_CAST(energy_star_score AS DOUBLE) AS energy_star_score,
        TRY_CAST(site_eui_kbtu_ft AS DOUBLE) AS site_eui,
        TRY_CAST(weather_normalized_site_eui AS DOUBLE) AS weather_norm_eui,
        TRY_CAST(site_energy_use_kbtu AS DOUBLE) AS site_energy_kbtu,
        TRY_CAST(total_location_based_ghg AS DOUBLE) AS total_ghg_tons,
        COALESCE(TRY_CAST(electricity_use_grid_purchase AS DOUBLE), 0.0) AS electricity_kbtu,
        COALESCE(TRY_CAST(natural_gas_use_kbtu AS DOUBLE), 0.0) AS natural_gas_kbtu,
        COALESCE(TRY_CAST(district_steam_use_kbtu AS DOUBLE), 0.0) AS steam_kbtu
    FROM read_csv_auto('data/raw/nyc_ll84_2025.csv', all_varchar = true, header = true)
),
filtered AS (
    SELECT
        *,
        1000.0 * total_ghg_tons / gfa AS ghg_intensity_kg_sqft,
        LEAST(100.0, GREATEST(0.0, 100.0 * electricity_kbtu / NULLIF(site_energy_kbtu, 0.0))) AS electricity_share_pct,
        CASE
            WHEN year_built IS NULL OR year_built < 1800 OR year_built > 2026 THEN 'Unknown'
            WHEN year_built < 1940 THEN '1. Pre-1940'
            WHEN year_built < 1980 THEN '2. 1940-1979'
            WHEN year_built < 2000 THEN '3. 1980-1999'
            ELSE '4. 2000+'
        END AS building_era
    FROM parsed
    WHERE gfa > 0
      AND site_eui > 0
      AND site_eui <= 1000
      AND total_ghg_tons >= 0
),
peer_benchmarks AS (
    SELECT
        property_type,
        COUNT(*) AS peer_count,
        MEDIAN(site_eui) AS peer_median_eui,
        MEDIAN(ghg_intensity_kg_sqft) AS peer_median_ghg_intensity
    FROM filtered
    GROUP BY property_type
)
SELECT
    f.*,
    CASE
        WHEN f.electricity_share_pct IS NULL THEN 'Unknown'
        WHEN f.electricity_share_pct < 25.0 THEN '1. <25% Electric (Fossil-Heavy)'
        WHEN f.electricity_share_pct < 50.0 THEN '2. 25-50% Electric'
        WHEN f.electricity_share_pct < 75.0 THEN '3. 50-75% Electric'
        ELSE '4. 75%+ Electric'
    END AS electric_share_band,
    pb.peer_count,
    pb.peer_median_eui,
    pb.peer_median_ghg_intensity,
    f.site_eui / NULLIF(pb.peer_median_eui, 0.0) AS eui_peer_ratio,
    GREATEST(0.0, (f.site_eui - pb.peer_median_eui) * f.gfa / 1000.0) AS excess_energy_mmbtu,
    GREATEST(0.0, (f.ghg_intensity_kg_sqft - pb.peer_median_ghg_intensity) * f.gfa / 1000.0) AS excess_ghg_tons
FROM filtered f
JOIN peer_benchmarks pb
    ON f.property_type = pb.property_type;


-- 2. Citywide Energy & Carbon Baseline Scorecard
SELECT
    COUNT(*) AS clean_buildings,
    ROUND(SUM(gfa) / 1e9, 3) AS total_floor_area_billion_sqft,
    ROUND(SUM(site_energy_kbtu) / 1e12, 2) AS total_site_energy_tbtu,
    ROUND(SUM(total_ghg_tons), 0) AS total_ghg_metric_tons,
    ROUND(MEDIAN(site_eui), 1) AS median_site_eui,
    ROUND(MEDIAN(ghg_intensity_kg_sqft), 2) AS median_ghg_intensity_kg_sqft,
    ROUND(MEDIAN(energy_star_score), 0) AS median_energy_star_score,
    ROUND(100.0 * AVG(CASE WHEN energy_star_score < 50 THEN 1.0 WHEN energy_star_score IS NOT NULL THEN 0.0 END), 2) AS pct_rated_underperforming_lt50,
    ROUND(SUM(excess_ghg_tons), 0) AS total_excess_ghg_above_peer_median,
    ROUND(100.0 * SUM(excess_ghg_tons) / SUM(total_ghg_tons), 2) AS excess_ghg_share_of_total_pct
FROM buildings_clean;


-- 3. Top 12 Property Types by Count: Energy & Carbon Benchmarks
SELECT
    property_type,
    COUNT(*) AS buildings,
    ROUND(SUM(gfa) / 1e6, 1) AS total_gfa_million_sqft,
    ROUND(MEDIAN(site_eui), 1) AS median_site_eui,
    ROUND(QUANTILE_CONT(site_eui, 0.90), 1) AS p90_site_eui,
    ROUND(MEDIAN(ghg_intensity_kg_sqft), 2) AS median_ghg_kg_sqft,
    ROUND(MEDIAN(energy_star_score), 0) AS median_energy_star,
    ROUND(SUM(total_ghg_tons), 0) AS total_ghg_tons,
    ROUND(SUM(excess_ghg_tons), 0) AS excess_ghg_tons,
    ROUND(100.0 * SUM(excess_ghg_tons) / SUM(SUM(excess_ghg_tons)) OVER (), 2) AS share_of_city_excess_ghg_pct
FROM buildings_clean
GROUP BY property_type
ORDER BY buildings DESC
LIMIT 12;


-- 4. Borough Energy Intensity & Underperforming Share
SELECT
    borough,
    COUNT(*) AS buildings,
    ROUND(SUM(gfa) / 1e6, 1) AS total_gfa_million_sqft,
    ROUND(MEDIAN(site_eui), 1) AS median_site_eui,
    ROUND(MEDIAN(ghg_intensity_kg_sqft), 2) AS median_ghg_kg_sqft,
    ROUND(MEDIAN(energy_star_score), 0) AS median_energy_star,
    ROUND(100.0 * AVG(CASE WHEN energy_star_score < 50 THEN 1.0 WHEN energy_star_score IS NOT NULL THEN 0.0 END), 2) AS pct_underperforming_lt50,
    ROUND(SUM(total_ghg_tons), 0) AS total_ghg_tons,
    ROUND(SUM(excess_ghg_tons), 0) AS excess_ghg_tons
FROM buildings_clean
WHERE borough <> 'Unmapped'
GROUP BY borough
ORDER BY total_ghg_tons DESC;


-- 5. Building Era & Heating Fuel Mix Impact on Carbon Intensity
SELECT
    'Building Era' AS dimension,
    building_era AS segment_val,
    COUNT(*) AS buildings,
    ROUND(MEDIAN(site_eui), 1) AS median_site_eui,
    ROUND(MEDIAN(ghg_intensity_kg_sqft), 2) AS median_ghg_kg_sqft,
    ROUND(MEDIAN(electricity_share_pct), 1) AS median_elec_share_pct,
    ROUND(SUM(excess_ghg_tons), 0) AS excess_ghg_tons
FROM buildings_clean
WHERE building_era <> 'Unknown'
GROUP BY building_era
UNION ALL
SELECT
    'Electricity Share Band',
    electric_share_band,
    COUNT(*),
    ROUND(MEDIAN(site_eui), 1),
    ROUND(MEDIAN(ghg_intensity_kg_sqft), 2),
    ROUND(MEDIAN(electricity_share_pct), 1),
    ROUND(SUM(excess_ghg_tons), 0)
FROM buildings_clean
WHERE electric_share_band <> 'Unknown'
GROUP BY electric_share_band
ORDER BY dimension, segment_val;


-- 6. Excess Carbon Pareto Concentration (Worst 1%, 5%, 10%, 20% of Buildings)
WITH ranked AS (
    SELECT
        excess_ghg_tons,
        ROW_NUMBER() OVER (ORDER BY excess_ghg_tons DESC) AS rn,
        COUNT(*) OVER () AS total_n,
        SUM(excess_ghg_tons) OVER () AS total_excess_ghg
    FROM buildings_clean
)
SELECT
    'Top 1% Worst Buildings' AS tier,
    COUNT(*) FILTER (WHERE rn <= CEIL(0.01 * total_n)) AS building_count,
    ROUND(SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.01 * total_n)), 0) AS excess_ghg_tons,
    ROUND(100.0 * SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.01 * total_n)) / MAX(total_excess_ghg), 2) AS share_of_excess_ghg_pct
FROM ranked
UNION ALL
SELECT
    'Top 5% Worst Buildings',
    COUNT(*) FILTER (WHERE rn <= CEIL(0.05 * total_n)),
    ROUND(SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.05 * total_n)), 0),
    ROUND(100.0 * SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.05 * total_n)) / MAX(total_excess_ghg), 2)
FROM ranked
UNION ALL
SELECT
    'Top 10% Worst Buildings',
    COUNT(*) FILTER (WHERE rn <= CEIL(0.10 * total_n)),
    ROUND(SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.10 * total_n)), 0),
    ROUND(100.0 * SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.10 * total_n)) / MAX(total_excess_ghg), 2)
FROM ranked
UNION ALL
SELECT
    'Top 20% Worst Buildings',
    COUNT(*) FILTER (WHERE rn <= CEIL(0.20 * total_n)),
    ROUND(SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.20 * total_n)), 0),
    ROUND(100.0 * SUM(excess_ghg_tons) FILTER (WHERE rn <= CEIL(0.20 * total_n)) / MAX(total_excess_ghg), 2)
FROM ranked;


-- 7. Top 20 Retrofit Audit Shortlist (GFA >= 50,000 sq ft, Peer Group >= 20)
SELECT
    property_id,
    property_name,
    borough,
    property_type,
    ROUND(gfa, 0) AS gfa_sqft,
    ROUND(site_eui, 1) AS site_eui,
    ROUND(peer_median_eui, 1) AS peer_median_eui,
    ROUND(eui_peer_ratio, 2) AS eui_vs_peer_x,
    energy_star_score,
    ROUND(total_ghg_tons, 0) AS total_ghg_tons,
    ROUND(excess_ghg_tons, 0) AS excess_ghg_tons
FROM buildings_clean
WHERE gfa >= 50000
  AND peer_count >= 20
ORDER BY excess_ghg_tons DESC
LIMIT 20;
