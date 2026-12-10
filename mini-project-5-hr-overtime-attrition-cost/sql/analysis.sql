-- ============================================================================
-- Employee Overtime & Attrition Cost Diagnostic
-- Engine: DuckDB SQL (queries data/raw/hr_attrition.csv directly)
-- ============================================================================

-- 1. Raw Data Quality & Constant-Column Audit
WITH raw_hr AS (
    SELECT * FROM read_csv_auto('data/raw/hr_attrition.csv', header = true)
)
SELECT
    COUNT(*) AS total_employees,
    COUNT(DISTINCT EmployeeNumber) AS unique_employee_ids,
    COUNT(DISTINCT EmployeeCount) AS distinct_employee_count_col,
    COUNT(DISTINCT Over18) AS distinct_over18_col,
    COUNT(DISTINCT StandardHours) AS distinct_standard_hours_col,
    MIN(Age) AS min_age,
    MAX(Age) AS max_age,
    MIN(MonthlyIncome) AS min_monthly_income,
    MAX(MonthlyIncome) AS max_monthly_income,
    MIN(YearsAtCompany) AS min_years_at_company,
    MAX(YearsAtCompany) AS max_years_at_company
FROM raw_hr;


-- Reusable cleaned view (drops constant columns & adds cost/risk bands)
CREATE OR REPLACE TEMP VIEW hr_clean AS
SELECT
    EmployeeNumber AS employee_id,
    Age AS age,
    CASE WHEN UPPER(CAST(Attrition AS VARCHAR)) IN ('YES', 'TRUE', '1') THEN 'Yes' ELSE 'No' END AS attrition,
    CASE WHEN UPPER(CAST(Attrition AS VARCHAR)) IN ('YES', 'TRUE', '1') THEN 1 ELSE 0 END AS is_attrited,
    Department AS department,
    JobRole AS job_role,
    JobLevel AS job_level,
    BusinessTravel AS business_travel,
    DistanceFromHome AS distance_from_home,
    CASE WHEN UPPER(CAST(OverTime AS VARCHAR)) IN ('YES', 'TRUE', '1') THEN 'Yes' ELSE 'No' END AS over_time,
    CASE WHEN UPPER(CAST(OverTime AS VARCHAR)) IN ('YES', 'TRUE', '1') THEN 1 ELSE 0 END AS is_overtime,
    MonthlyIncome AS monthly_income,
    MonthlyIncome * 12.0 AS annual_salary,
    -- Conservative replacement cost assumption: 0.5x annual salary (6 months pay)
    MonthlyIncome * 6.0 AS est_replacement_cost,
    PercentSalaryHike AS pct_salary_hike,
    StockOptionLevel AS stock_option_level,
    WorkLifeBalance AS work_life_balance,
    JobSatisfaction AS job_satisfaction,
    EnvironmentSatisfaction AS environment_satisfaction,
    YearsAtCompany AS years_at_company,
    YearsInCurrentRole AS years_in_role,
    YearsSinceLastPromotion AS years_since_promotion,
    YearsWithCurrManager AS years_with_manager,
    CASE
        WHEN MonthlyIncome < 3500 THEN '0. <$3.5k'
        WHEN MonthlyIncome < 6500 THEN '1. $3.5k-$6.5k'
        WHEN MonthlyIncome < 10000 THEN '2. $6.5k-$10k'
        ELSE '3. $10k+'
    END AS income_band,
    CASE
        WHEN YearsAtCompany <= 2 THEN '0. 0-2 Yrs'
        WHEN YearsAtCompany <= 5 THEN '1. 3-5 Yrs'
        WHEN YearsAtCompany <= 10 THEN '2. 6-10 Yrs'
        ELSE '3. 11+ Yrs'
    END AS tenure_band,
    CASE
        WHEN DistanceFromHome <= 5 THEN '0. 1-5 mi'
        WHEN DistanceFromHome <= 15 THEN '1. 6-15 mi'
        ELSE '2. 16+ mi'
    END AS commute_band,
    CASE
        WHEN YearsSinceLastPromotion = 0 THEN '0. 0 Yrs'
        WHEN YearsSinceLastPromotion <= 3 THEN '1. 1-3 Yrs'
        ELSE '2. 4+ Yrs'
    END AS promotion_gap_band
FROM read_csv_auto('data/raw/hr_attrition.csv', header = true);


-- 2. Baseline Workforce & Turnover Cost Scorecard
SELECT
    COUNT(*) AS total_employees,
    SUM(1 - is_attrited) AS retained_employees,
    SUM(is_attrited) AS attrited_employees,
    ROUND(100.0 * AVG(is_attrited), 2) AS attrition_rate_pct,
    ROUND(100.0 * AVG(is_overtime), 2) AS pct_working_overtime,
    ROUND(MEDIAN(CASE WHEN is_attrited = 1 THEN monthly_income END), 0) AS median_income_leavers,
    ROUND(MEDIAN(CASE WHEN is_attrited = 0 THEN monthly_income END), 0) AS median_income_stayers,
    ROUND(MEDIAN(CASE WHEN is_attrited = 1 THEN years_at_company END), 1) AS median_tenure_leavers,
    ROUND(MEDIAN(CASE WHEN is_attrited = 0 THEN years_at_company END), 1) AS median_tenure_stayers,
    ROUND(SUM(CASE WHEN is_attrited = 1 THEN annual_salary ELSE 0 END), 0) AS exiting_annual_payroll,
    ROUND(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END), 0) AS est_total_replacement_cost
FROM hr_clean;


-- 3. Overtime x Department Attrition Breakdown
SELECT
    department,
    over_time,
    COUNT(*) AS employees,
    SUM(is_attrited) AS attrited,
    ROUND(100.0 * AVG(is_attrited), 2) AS attrition_rate_pct,
    ROUND(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END), 0) AS est_replacement_cost
FROM hr_clean
GROUP BY department, over_time
ORDER BY department, over_time;


-- 4. Job Role Attrition Rate & Estimated Replacement Cost Ranking
SELECT
    job_role,
    STRING_AGG(DISTINCT department, ' / ' ORDER BY department) AS departments,
    COUNT(*) AS employees,
    SUM(is_attrited) AS attrited,
    ROUND(100.0 * AVG(is_attrited), 2) AS attrition_rate_pct,
    ROUND(100.0 * AVG(is_overtime), 2) AS overtime_pct,
    ROUND(MEDIAN(monthly_income), 0) AS median_monthly_income,
    ROUND(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END), 0) AS est_replacement_cost,
    ROUND(100.0 * SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END) / SUM(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END)) OVER (), 2) AS share_of_replacement_cost_pct
FROM hr_clean
GROUP BY job_role
ORDER BY attrition_rate_pct DESC;


-- 5. Overtime x Income Band Compound Risk Matrix
SELECT
    income_band,
    over_time,
    COUNT(*) AS employees,
    SUM(is_attrited) AS attrited,
    ROUND(100.0 * AVG(is_attrited), 2) AS attrition_rate_pct,
    ROUND(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END), 0) AS est_replacement_cost
FROM hr_clean
GROUP BY income_band, over_time
ORDER BY income_band, over_time;


-- 6. Structural Retention Drivers (Travel, Stock Options, Tenure, Work-Life Balance)
SELECT 'Business Travel' AS factor, business_travel AS segment_val, COUNT(*) AS employees, SUM(is_attrited) AS attrited, ROUND(100.0 * AVG(is_attrited), 2) AS attrition_rate_pct
FROM hr_clean GROUP BY business_travel
UNION ALL
SELECT 'Stock Option Level', 'Level ' || CAST(stock_option_level AS VARCHAR), COUNT(*), SUM(is_attrited), ROUND(100.0 * AVG(is_attrited), 2)
FROM hr_clean GROUP BY stock_option_level
UNION ALL
SELECT 'Tenure Band', tenure_band, COUNT(*), SUM(is_attrited), ROUND(100.0 * AVG(is_attrited), 2)
FROM hr_clean GROUP BY tenure_band
UNION ALL
SELECT 'Commute Distance', commute_band, COUNT(*), SUM(is_attrited), ROUND(100.0 * AVG(is_attrited), 2)
FROM hr_clean GROUP BY commute_band
UNION ALL
SELECT 'Work-Life Balance', 'Rating ' || CAST(work_life_balance AS VARCHAR), COUNT(*), SUM(is_attrited), ROUND(100.0 * AVG(is_attrited), 2)
FROM hr_clean GROUP BY work_life_balance
ORDER BY factor, segment_val;


-- 7. Overall OverTime Summary (Burnout Cost Attribution)
SELECT
    over_time,
    COUNT(*) AS employees,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_workforce_pct,
    SUM(is_attrited) AS attrited,
    ROUND(100.0 * SUM(is_attrited) / SUM(SUM(is_attrited)) OVER (), 2) AS share_of_attrition_pct,
    ROUND(100.0 * AVG(is_attrited), 2) AS attrition_rate_pct,
    ROUND(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END), 0) AS est_replacement_cost,
    ROUND(100.0 * SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END) / SUM(SUM(CASE WHEN is_attrited = 1 THEN est_replacement_cost ELSE 0 END)) OVER (), 2) AS share_of_replacement_cost_pct
FROM hr_clean
GROUP BY over_time
ORDER BY over_time DESC;
