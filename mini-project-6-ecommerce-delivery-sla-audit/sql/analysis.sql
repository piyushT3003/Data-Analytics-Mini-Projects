-- ============================================================================
-- E-Commerce Delivery SLA & Logistics Bottleneck Audit (Olist Brazil)
-- Engine: DuckDB SQL (queries 7 Olist CSVs in data/raw/ directly)
-- ============================================================================

-- 1. Raw Data Quality & Join Cardinality Audit
WITH orders_raw AS (
    SELECT * FROM read_csv_auto('data/raw/olist_orders_dataset.csv', header = true)
),
items_raw AS (
    SELECT * FROM read_csv_auto('data/raw/olist_order_items_dataset.csv', header = true)
),
reviews_raw AS (
    SELECT * FROM read_csv_auto('data/raw/olist_order_reviews_dataset.csv', header = true)
)
SELECT
    (SELECT COUNT(*) FROM orders_raw) AS total_raw_orders,
    (SELECT COUNT(*) FROM orders_raw WHERE order_status = 'delivered') AS delivered_orders,
    (SELECT COUNT(*) FROM orders_raw WHERE order_status = 'delivered' AND (
        order_approved_at IS NULL
        OR order_delivered_carrier_date IS NULL
        OR order_delivered_customer_date IS NULL
        OR order_estimated_delivery_date IS NULL
    )) AS delivered_missing_timestamps,
    (SELECT COUNT(*) FROM orders_raw WHERE order_status = 'delivered' AND order_delivered_carrier_date < order_purchase_timestamp) AS carrier_before_purchase_rows,
    (SELECT COUNT(*) FROM orders_raw WHERE order_status = 'delivered' AND order_delivered_customer_date < order_delivered_carrier_date) AS customer_before_carrier_rows,
    (SELECT COUNT(*) FROM (SELECT order_id FROM reviews_raw GROUP BY order_id HAVING COUNT(*) > 1)) AS multi_review_orders,
    (SELECT COUNT(*) FROM (SELECT order_id FROM items_raw GROUP BY order_id HAVING COUNT(DISTINCT seller_id) > 1)) AS multi_seller_orders,
    (SELECT MIN(CAST(order_purchase_timestamp AS DATE)) FROM orders_raw WHERE order_status = 'delivered') AS min_order_date,
    (SELECT MAX(CAST(order_purchase_timestamp AS DATE)) FROM orders_raw WHERE order_status = 'delivered') AS max_order_date;


-- Reusable cleaned order-level logistics view (deduplicates items & reviews)
CREATE OR REPLACE TEMP VIEW orders_logistics AS
WITH item_agg AS (
    SELECT
        oi.order_id,
        COUNT(*) AS item_count,
        SUM(oi.price) AS order_gmv,
        SUM(oi.freight_value) AS total_freight,
        MIN(CAST(oi.shipping_limit_date AS TIMESTAMP)) AS min_shipping_limit_ts,
        ARG_MIN(oi.seller_id, oi.order_item_id) AS primary_seller_id,
        ARG_MIN(COALESCE(tr.product_category_name_english, pr.product_category_name, 'unknown'), oi.order_item_id) AS primary_category
    FROM read_csv_auto('data/raw/olist_order_items_dataset.csv', header = true) oi
    LEFT JOIN read_csv_auto('data/raw/olist_products_dataset.csv', header = true) pr
        ON oi.product_id = pr.product_id
    LEFT JOIN read_csv_auto('data/raw/product_category_name_translation.csv', header = true) tr
        ON pr.product_category_name = tr.product_category_name
    GROUP BY oi.order_id
),
review_agg AS (
    SELECT
        order_id,
        AVG(review_score) AS avg_review_score,
        MIN(review_score) AS min_review_score
    FROM read_csv_auto('data/raw/olist_order_reviews_dataset.csv', header = true)
    GROUP BY order_id
),
orders_base AS (
    SELECT
        o.order_id,
        o.customer_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        CAST(o.order_approved_at AS TIMESTAMP) AS approved_ts,
        CAST(o.order_delivered_carrier_date AS TIMESTAMP) AS carrier_ts,
        CAST(o.order_delivered_customer_date AS TIMESTAMP) AS customer_ts,
        CAST(o.order_estimated_delivery_date AS TIMESTAMP) AS estimated_ts
    FROM read_csv_auto('data/raw/olist_orders_dataset.csv', header = true) o
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at IS NOT NULL
      AND o.order_delivered_carrier_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND CAST(o.order_delivered_carrier_date AS TIMESTAMP) >= CAST(o.order_purchase_timestamp AS TIMESTAMP)
      AND CAST(o.order_delivered_customer_date AS TIMESTAMP) >= CAST(o.order_delivered_carrier_date AS TIMESTAMP)
)
SELECT
    ob.order_id,
    ob.purchase_ts,
    c.customer_state,
    s.seller_state,
    s.seller_state || ' -> ' || c.customer_state AS shipping_lane,
    ia.primary_category,
    ia.item_count,
    ia.order_gmv,
    ia.total_freight,
    ra.avg_review_score,
    CASE WHEN ra.avg_review_score <= 2.0 THEN 1 ELSE 0 END AS is_low_review,
    GREATEST(0.0, DATEDIFF('minute', ob.approved_ts, ob.carrier_ts) / 1440.0) AS seller_handling_days,
    DATEDIFF('minute', ob.carrier_ts, ob.customer_ts) / 1440.0 AS carrier_transit_days,
    DATEDIFF('minute', ob.purchase_ts, ob.customer_ts) / 1440.0 AS total_delivery_days,
    DATEDIFF('minute', ob.purchase_ts, ob.estimated_ts) / 1440.0 AS promised_days,
    DATEDIFF('minute', ob.estimated_ts, ob.customer_ts) / 1440.0 AS delay_vs_estimate_days,
    CASE WHEN ob.customer_ts > ob.estimated_ts THEN 1 ELSE 0 END AS is_late,
    CASE WHEN ob.carrier_ts > ia.min_shipping_limit_ts THEN 1 ELSE 0 END AS seller_missed_cutoff,
    CASE
        WHEN ob.customer_ts <= ob.estimated_ts THEN '0. On Time / Early'
        WHEN DATEDIFF('minute', ob.estimated_ts, ob.customer_ts) / 1440.0 <= 2.0 THEN '1. 1-2 Days Late'
        WHEN DATEDIFF('minute', ob.estimated_ts, ob.customer_ts) / 1440.0 <= 5.0 THEN '2. 3-5 Days Late'
        WHEN DATEDIFF('minute', ob.estimated_ts, ob.customer_ts) / 1440.0 <= 10.0 THEN '3. 6-10 Days Late'
        ELSE '4. 11+ Days Late'
    END AS lateness_bucket
FROM orders_base ob
JOIN item_agg ia ON ob.order_id = ia.order_id
JOIN read_csv_auto('data/raw/olist_customers_dataset.csv', header = true) c
    ON ob.customer_id = c.customer_id
JOIN read_csv_auto('data/raw/olist_sellers_dataset.csv', header = true) s
    ON ia.primary_seller_id = s.seller_id
LEFT JOIN review_agg ra ON ob.order_id = ra.order_id;


-- 2. Baseline Delivery SLA & Customer Impact Scorecard
SELECT
    COUNT(*) AS clean_delivered_orders,
    SUM(1 - is_late) AS on_time_orders,
    SUM(is_late) AS late_orders,
    ROUND(100.0 * AVG(1 - is_late), 2) AS on_time_sla_pct,
    ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
    ROUND(MEDIAN(total_delivery_days), 2) AS median_delivery_days,
    ROUND(QUANTILE_CONT(total_delivery_days, 0.90), 2) AS p90_delivery_days,
    ROUND(MEDIAN(promised_days), 2) AS median_promised_days,
    ROUND(MEDIAN(seller_handling_days), 2) AS median_seller_handling_days,
    ROUND(MEDIAN(carrier_transit_days), 2) AS median_carrier_transit_days,
    ROUND(100.0 * AVG(seller_missed_cutoff), 2) AS seller_cutoff_miss_pct,
    ROUND(AVG(CASE WHEN is_late = 0 THEN avg_review_score END), 2) AS avg_review_ontime,
    ROUND(AVG(CASE WHEN is_late = 1 THEN avg_review_score END), 2) AS avg_review_late
FROM orders_logistics;


-- 3. Lateness Severity vs. Customer Review Score Collapse
SELECT
    lateness_bucket,
    COUNT(*) AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_orders_pct,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score,
    ROUND(100.0 * AVG(is_low_review), 2) AS pct_1_to_2_star_reviews,
    ROUND(MEDIAN(seller_handling_days), 2) AS median_seller_days,
    ROUND(MEDIAN(carrier_transit_days), 2) AS median_carrier_days
FROM orders_logistics
WHERE avg_review_score IS NOT NULL
GROUP BY lateness_bucket
ORDER BY lateness_bucket;


-- 4. Seller Cutoff Miss vs. Carrier Delay Root-Cause Matrix
SELECT
    CASE WHEN seller_missed_cutoff = 1 THEN 'Seller Missed Cutoff' ELSE 'Seller On-Time' END AS seller_status,
    CASE WHEN is_late = 1 THEN 'Delivered Late' ELSE 'Delivered On-Time' END AS final_sla_status,
    COUNT(*) AS orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS share_of_all_orders_pct,
    ROUND(MEDIAN(seller_handling_days), 2) AS median_seller_days,
    ROUND(MEDIAN(carrier_transit_days), 2) AS median_carrier_days,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score
FROM orders_logistics
GROUP BY seller_missed_cutoff, is_late
ORDER BY seller_missed_cutoff, is_late;


-- 5. Top 15 Destination States by Order Volume (SLA & Transit Audit)
SELECT
    customer_state,
    COUNT(*) AS orders,
    SUM(is_late) AS late_orders,
    ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
    ROUND(MEDIAN(total_delivery_days), 1) AS median_delivery_days,
    ROUND(QUANTILE_CONT(total_delivery_days, 0.90), 1) AS p90_delivery_days,
    ROUND(MEDIAN(carrier_transit_days), 1) AS median_carrier_days,
    ROUND(MEDIAN(promised_days), 1) AS median_promised_days,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score
FROM orders_logistics
GROUP BY customer_state
ORDER BY orders DESC
LIMIT 15;


-- 6. Top 15 Worst Inter-State Shipping Lanes (Min 250 Orders)
SELECT
    shipping_lane,
    seller_state,
    customer_state,
    COUNT(*) AS orders,
    SUM(is_late) AS late_orders,
    ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
    ROUND(MEDIAN(seller_handling_days), 1) AS median_seller_days,
    ROUND(MEDIAN(carrier_transit_days), 1) AS median_carrier_days,
    ROUND(MEDIAN(promised_days), 1) AS median_promised_days,
    ROUND(AVG(avg_review_score), 2) AS avg_review_score
FROM orders_logistics
GROUP BY shipping_lane, seller_state, customer_state
HAVING COUNT(*) >= 250
ORDER BY late_rate_pct DESC, late_orders DESC
LIMIT 15;


-- 7. Top 12 Product Categories by Late Order Volume (Pareto)
WITH cat AS (
    SELECT
        primary_category,
        COUNT(*) AS orders,
        SUM(is_late) AS late_orders,
        ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
        ROUND(100.0 * AVG(seller_missed_cutoff), 2) AS seller_cutoff_miss_pct,
        ROUND(MEDIAN(seller_handling_days), 2) AS median_seller_days,
        ROUND(SUM(order_gmv), 0) AS total_gmv
    FROM orders_logistics
    GROUP BY primary_category
),
ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (ORDER BY late_orders DESC) AS rank_num,
        ROUND(
            100.0 * SUM(late_orders) OVER (ORDER BY late_orders DESC ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            / SUM(late_orders) OVER (),
            2
        ) AS cumulative_late_pct
    FROM cat
)
SELECT
    rank_num,
    primary_category,
    orders,
    late_orders,
    late_rate_pct,
    seller_cutoff_miss_pct,
    median_seller_days,
    cumulative_late_pct
FROM ranked
WHERE rank_num <= 12
ORDER BY rank_num;
