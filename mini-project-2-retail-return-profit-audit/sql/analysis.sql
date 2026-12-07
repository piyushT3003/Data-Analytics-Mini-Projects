-- ============================================================================
-- Retail Return Rate & Profit-Bleed Audit
-- Engine: DuckDB SQL (queries data/raw/Sample-Superstore.xlsx directly)
-- ============================================================================

-- 1. Raw Data Quality & Join Integrity Audit
WITH orders_raw AS (
    SELECT * FROM read_xlsx('data/raw/Sample-Superstore.xlsx', sheet = 'Orders')
),
returns_raw AS (
    SELECT * FROM read_xlsx('data/raw/Sample-Superstore.xlsx', sheet = 'Returns')
)
SELECT
    (SELECT COUNT(*) FROM orders_raw) AS total_order_lines,
    (SELECT COUNT(DISTINCT "Row ID") FROM orders_raw) AS unique_row_ids,
    (SELECT COUNT(DISTINCT "Order ID") FROM orders_raw) AS unique_orders,
    (SELECT COUNT(*) FROM returns_raw) AS raw_return_rows,
    (SELECT COUNT(DISTINCT "Order ID") FROM returns_raw) AS deduplicated_returned_orders,
    (SELECT SUM(CASE WHEN "Postal Code" IS NULL THEN 1 ELSE 0 END) FROM orders_raw) AS null_postal_codes,
    (SELECT SUM(CASE WHEN CAST("Ship Date" AS DATE) < CAST("Order Date" AS DATE) THEN 1 ELSE 0 END) FROM orders_raw) AS invalid_ship_dates,
    (SELECT SUM(CASE WHEN Profit < 0 THEN 1 ELSE 0 END) FROM orders_raw) AS loss_making_lines,
    (SELECT MIN(CAST("Order Date" AS DATE)) FROM orders_raw) AS min_order_date,
    (SELECT MAX(CAST("Order Date" AS DATE)) FROM orders_raw) AS max_order_date;


-- Reusable enriched view (deduplicates Returns on Order ID to avoid fan-out)
CREATE OR REPLACE TEMP VIEW orders_enriched AS
WITH returns_dedup AS (
    SELECT DISTINCT
        "Order ID" AS order_id,
        1 AS is_returned
    FROM read_xlsx('data/raw/Sample-Superstore.xlsx', sheet = 'Returns')
    WHERE Returned = 'Yes'
)
SELECT
    CAST(o."Row ID" AS INTEGER) AS row_id,
    o."Order ID" AS order_id,
    CAST(o."Order Date" AS DATE) AS order_date,
    EXTRACT(YEAR FROM CAST(o."Order Date" AS DATE)) AS order_year,
    CAST(o."Ship Date" AS DATE) AS ship_date,
    DATEDIFF('day', CAST(o."Order Date" AS DATE), CAST(o."Ship Date" AS DATE)) AS ship_days,
    o."Ship Mode" AS ship_mode,
    o."Customer ID" AS customer_id,
    o."Segment" AS segment,
    o."City" AS city,
    o."State" AS state,
    o."Region" AS region,
    o."Product ID" AS product_id,
    o."Category" AS category,
    o."Sub-Category" AS sub_category,
    o."Product Name" AS product_name,
    CAST(o."Sales" AS DOUBLE) AS sales,
    CAST(o."Quantity" AS INTEGER) AS quantity,
    CAST(o."Discount" AS DOUBLE) AS discount,
    CAST(o."Profit" AS DOUBLE) AS profit,
    CASE WHEN o."Profit" < 0 THEN 1 ELSE 0 END AS is_loss_line,
    CASE WHEN o."Profit" < 0 THEN ABS(o."Profit") ELSE 0.0 END AS loss_amount,
    COALESCE(r.is_returned, 0) AS is_returned,
    CASE
        WHEN o."Discount" = 0 THEN '0. 0% (Full Price)'
        WHEN o."Discount" <= 0.10 THEN '1. 1-10% (Low)'
        WHEN o."Discount" <= 0.20 THEN '2. 11-20% (Standard)'
        WHEN o."Discount" <= 0.40 THEN '3. 21-40% (High)'
        ELSE '4. 41%+ (Deep)'
    END AS discount_band
FROM read_xlsx('data/raw/Sample-Superstore.xlsx', sheet = 'Orders') o
LEFT JOIN returns_dedup r
    ON o."Order ID" = r.order_id;


-- 2. Overall Baseline KPIs
SELECT
    COUNT(*) AS order_lines,
    COUNT(DISTINCT order_id) AS unique_orders,
    ROUND(SUM(sales), 2) AS total_sales,
    ROUND(SUM(profit), 2) AS net_profit,
    ROUND(100.0 * SUM(profit) / SUM(sales), 2) AS profit_margin_pct,
    SUM(is_returned) AS returned_lines,
    COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) AS returned_orders,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) / COUNT(DISTINCT order_id), 2) AS order_return_rate_pct,
    ROUND(100.0 * AVG(is_returned), 2) AS line_return_rate_pct,
    ROUND(SUM(CASE WHEN is_returned = 1 THEN sales ELSE 0 END), 2) AS returned_sales,
    ROUND(100.0 * SUM(CASE WHEN is_returned = 1 THEN sales ELSE 0 END) / SUM(sales), 2) AS returned_sales_pct,
    SUM(is_loss_line) AS loss_making_lines,
    ROUND(SUM(loss_amount), 2) AS gross_profit_bleed
FROM orders_enriched;


-- 3. Discount Band Margin & Return Impact
SELECT
    discount_band,
    COUNT(*) AS order_lines,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_lines_pct,
    ROUND(SUM(sales), 2) AS total_sales,
    ROUND(SUM(profit), 2) AS net_profit,
    ROUND(100.0 * SUM(profit) / SUM(sales), 2) AS profit_margin_pct,
    ROUND(100.0 * AVG(is_loss_line), 2) AS pct_lines_unprofitable,
    ROUND(SUM(loss_amount), 2) AS gross_profit_bleed,
    ROUND(100.0 * AVG(is_returned), 2) AS line_return_rate_pct
FROM orders_enriched
GROUP BY discount_band
ORDER BY discount_band;


-- 4. Sub-Category Return Rate & Profit-Bleed Pareto
WITH sub AS (
    SELECT
        category,
        sub_category,
        COUNT(*) AS order_lines,
        ROUND(SUM(sales), 2) AS total_sales,
        ROUND(SUM(profit), 2) AS net_profit,
        ROUND(100.0 * SUM(profit) / SUM(sales), 2) AS profit_margin_pct,
        ROUND(SUM(loss_amount), 2) AS gross_profit_bleed,
        ROUND(100.0 * AVG(discount), 2) AS avg_discount_pct,
        SUM(is_returned) AS returned_lines,
        ROUND(100.0 * AVG(is_returned), 2) AS line_return_rate_pct,
        ROUND(SUM(CASE WHEN is_returned = 1 THEN sales ELSE 0 END), 2) AS returned_sales
    FROM orders_enriched
    GROUP BY category, sub_category
)
SELECT
    *,
    ROUND(100.0 * gross_profit_bleed / SUM(gross_profit_bleed) OVER (), 2) AS share_of_total_bleed_pct,
    ROUND(
        100.0 * SUM(gross_profit_bleed) OVER (ORDER BY gross_profit_bleed DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
        / SUM(gross_profit_bleed) OVER (),
        2
    ) AS cumulative_bleed_pct
FROM sub
ORDER BY gross_profit_bleed DESC;


-- 5. Regional Return Rate & Profit Audit
SELECT
    region,
    COUNT(DISTINCT order_id) AS unique_orders,
    COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) AS returned_orders,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) / COUNT(DISTINCT order_id), 2) AS order_return_rate_pct,
    ROUND(SUM(sales), 2) AS total_sales,
    ROUND(SUM(CASE WHEN is_returned = 1 THEN sales ELSE 0 END), 2) AS returned_sales,
    ROUND(SUM(profit), 2) AS net_profit,
    ROUND(100.0 * SUM(profit) / SUM(sales), 2) AS profit_margin_pct,
    ROUND(SUM(loss_amount), 2) AS gross_profit_bleed
FROM orders_enriched
GROUP BY region
ORDER BY order_return_rate_pct DESC;


-- 6. Top 10 States by Returned Sales Volume (min 20 orders)
SELECT
    state,
    region,
    COUNT(DISTINCT order_id) AS unique_orders,
    COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) AS returned_orders,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) / COUNT(DISTINCT order_id), 2) AS order_return_rate_pct,
    ROUND(SUM(CASE WHEN is_returned = 1 THEN sales ELSE 0 END), 2) AS returned_sales,
    ROUND(SUM(profit), 2) AS net_profit
FROM orders_enriched
GROUP BY state, region
HAVING COUNT(DISTINCT order_id) >= 20
ORDER BY returned_sales DESC
LIMIT 10;


-- 7. Ship Mode & Customer Segment Return Breakdown
SELECT
    'Ship Mode' AS dimension,
    ship_mode AS segment_value,
    COUNT(DISTINCT order_id) AS unique_orders,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) / COUNT(DISTINCT order_id), 2) AS order_return_rate_pct,
    ROUND(100.0 * SUM(profit) / SUM(sales), 2) AS profit_margin_pct
FROM orders_enriched
GROUP BY ship_mode
UNION ALL
SELECT
    'Customer Segment',
    segment,
    COUNT(DISTINCT order_id),
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN is_returned = 1 THEN order_id END) / COUNT(DISTINCT order_id), 2),
    ROUND(100.0 * SUM(profit) / SUM(sales), 2)
FROM orders_enriched
GROUP BY segment
ORDER BY dimension, order_return_rate_pct DESC;


-- 8. Top 10 Products by Gross Profit Bleed
SELECT
    product_name,
    category,
    sub_category,
    COUNT(*) AS order_lines,
    ROUND(100.0 * AVG(discount), 2) AS avg_discount_pct,
    ROUND(SUM(sales), 2) AS total_sales,
    ROUND(SUM(profit), 2) AS net_profit,
    ROUND(SUM(loss_amount), 2) AS gross_profit_bleed,
    SUM(is_returned) AS returned_lines
FROM orders_enriched
GROUP BY product_name, category, sub_category
ORDER BY gross_profit_bleed DESC
LIMIT 10;
