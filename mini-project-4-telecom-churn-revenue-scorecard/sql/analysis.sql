-- ============================================================================
-- Telecom Subscription Churn & Revenue-at-Risk Scorecard
-- Engine: DuckDB SQL (queries data/raw/telco_churn.csv directly)
-- ============================================================================

-- 1. Raw Data Quality Audit
WITH raw_telco AS (
    SELECT * FROM read_csv_auto('data/raw/telco_churn.csv', header = true)
)
SELECT
    COUNT(*) AS total_customers,
    COUNT(DISTINCT customerID) AS unique_customers,
    SUM(CASE WHEN tenure = 0 THEN 1 ELSE 0 END) AS zero_tenure_customers,
    SUM(CASE WHEN TRIM(CAST(TotalCharges AS VARCHAR)) = '' OR TotalCharges IS NULL THEN 1 ELSE 0 END) AS blank_total_charges_rows,
    MIN(tenure) AS min_tenure_months,
    MAX(tenure) AS max_tenure_months,
    ROUND(MIN(MonthlyCharges), 2) AS min_monthly_charge,
    ROUND(MAX(MonthlyCharges), 2) AS max_monthly_charge
FROM raw_telco;


-- Reusable cleaned view (imputes blank TotalCharges = 0.0 for tenure = 0 new signups)
CREATE OR REPLACE TEMP VIEW telco_clean AS
WITH base AS (
    SELECT
        customerID AS customer_id,
        gender,
        SeniorCitizen AS is_senior,
        Partner AS has_partner,
        Dependents AS has_dependents,
        tenure,
        PhoneService AS phone_service,
        MultipleLines AS multiple_lines,
        InternetService AS internet_service,
        OnlineSecurity AS online_security,
        OnlineBackup AS online_backup,
        DeviceProtection AS device_protection,
        TechSupport AS tech_support,
        StreamingTV AS streaming_tv,
        StreamingMovies AS streaming_movies,
        Contract AS contract,
        PaperlessBilling AS paperless_billing,
        PaymentMethod AS payment_method,
        CAST(MonthlyCharges AS DOUBLE) AS monthly_charges,
        COALESCE(TRY_CAST(NULLIF(TRIM(CAST(TotalCharges AS VARCHAR)), '') AS DOUBLE), 0.0) AS total_charges,
        CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END AS is_churned
    FROM read_csv_auto('data/raw/telco_churn.csv', header = true)
)
SELECT
    *,
    CASE
        WHEN tenure <= 6 THEN '0. 0-6 Months'
        WHEN tenure <= 12 THEN '1. 7-12 Months'
        WHEN tenure <= 24 THEN '2. 13-24 Months'
        WHEN tenure <= 48 THEN '3. 25-48 Months'
        ELSE '4. 49+ Months'
    END AS tenure_bucket,
    (
        CASE WHEN online_security = 'Yes' THEN 1 ELSE 0 END
        + CASE WHEN tech_support = 'Yes' THEN 1 ELSE 0 END
    ) AS protection_addons,
    CASE
        WHEN contract = 'Month-to-month'
             AND (payment_method = 'Electronic check' OR internet_service = 'Fiber optic' OR tenure <= 12)
        THEN '1. High Risk'
        WHEN contract = 'Month-to-month'
        THEN '2. Medium Risk'
        ELSE '3. Low Risk'
    END AS risk_tier
FROM base;


-- 2. Overall Subscription Churn & MRR Scorecard
SELECT
    COUNT(*) AS total_customers,
    SUM(1 - is_churned) AS retained_customers,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * AVG(is_churned), 2) AS churn_rate_pct,
    ROUND(SUM(monthly_charges), 2) AS total_mrr,
    ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS churned_mrr,
    ROUND(100.0 * SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END) / SUM(monthly_charges), 2) AS pct_mrr_lost,
    ROUND(12.0 * SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS annualized_arr_lost,
    ROUND(AVG(CASE WHEN is_churned = 1 THEN monthly_charges END), 2) AS avg_mrr_churned,
    ROUND(AVG(CASE WHEN is_churned = 0 THEN monthly_charges END), 2) AS avg_mrr_retained,
    ROUND(MEDIAN(CASE WHEN is_churned = 1 THEN tenure END), 1) AS median_tenure_churned,
    ROUND(MEDIAN(CASE WHEN is_churned = 0 THEN tenure END), 1) AS median_tenure_retained
FROM telco_clean;


-- 3. Contract x Tenure Cohort Churn & Churned MRR Matrix
SELECT
    contract,
    tenure_bucket,
    COUNT(*) AS customers,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * AVG(is_churned), 2) AS churn_rate_pct,
    ROUND(SUM(monthly_charges), 2) AS segment_mrr,
    ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS churned_mrr
FROM telco_clean
GROUP BY contract, tenure_bucket
ORDER BY contract, tenure_bucket;


-- 4. Payment Method & Paperless Billing Friction
SELECT
    payment_method,
    COUNT(*) AS customers,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * AVG(is_churned), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS churned_mrr,
    ROUND(100.0 * SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END) / SUM(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END)) OVER (), 2) AS share_of_churned_mrr_pct,
    ROUND(AVG(monthly_charges), 2) AS avg_monthly_charge
FROM telco_clean
GROUP BY payment_method
ORDER BY churn_rate_pct DESC;


-- 5. Internet Service & Security/Support Protection Impact
SELECT
    internet_service,
    CASE
        WHEN internet_service = 'No' THEN 'No Internet'
        WHEN protection_addons = 0 THEN '0 Protection Add-ons'
        WHEN protection_addons = 1 THEN '1 Protection Add-on'
        ELSE '2 Protection Add-ons (Security + Support)'
    END AS protection_tier,
    COUNT(*) AS customers,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * AVG(is_churned), 2) AS churn_rate_pct,
    ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS churned_mrr
FROM telco_clean
GROUP BY internet_service, protection_tier
ORDER BY internet_service, protection_tier;


-- 6. Demographic & Household Segments (Senior, Partner, Dependents)
SELECT 'Senior Citizen' AS factor, CASE WHEN is_senior = 1 THEN 'Yes' ELSE 'No' END AS group_val, COUNT(*) AS customers, ROUND(100.0 * AVG(is_churned), 2) AS churn_rate_pct, ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS churned_mrr
FROM telco_clean GROUP BY is_senior
UNION ALL
SELECT 'Has Partner', CASE WHEN has_partner THEN 'Yes' ELSE 'No' END, COUNT(*), ROUND(100.0 * AVG(is_churned), 2), ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2)
FROM telco_clean GROUP BY has_partner
UNION ALL
SELECT 'Has Dependents', CASE WHEN has_dependents THEN 'Yes' ELSE 'No' END, COUNT(*), ROUND(100.0 * AVG(is_churned), 2), ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2)
FROM telco_clean GROUP BY has_dependents
UNION ALL
SELECT 'Paperless Billing', CASE WHEN paperless_billing THEN 'Yes' ELSE 'No' END, COUNT(*), ROUND(100.0 * AVG(is_churned), 2), ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2)
FROM telco_clean GROUP BY paperless_billing
ORDER BY factor, group_val;


-- 7. Rule-Based Retention Risk Scorecard (Customer & MRR Capture)
SELECT
    risk_tier,
    COUNT(*) AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_customers_pct,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * AVG(is_churned), 2) AS churn_rate_pct,
    ROUND(SUM(monthly_charges), 2) AS total_tier_mrr,
    ROUND(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END), 2) AS churned_mrr,
    ROUND(100.0 * SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END) / SUM(SUM(CASE WHEN is_churned = 1 THEN monthly_charges ELSE 0 END)) OVER (), 2) AS share_of_churned_mrr_pct
FROM telco_clean
GROUP BY risk_tier
ORDER BY risk_tier;
