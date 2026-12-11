# E-Commerce Delivery SLA & Logistics Bottleneck Audit (Olist Brazil)

## 1. Real-World Business Problem
Late e-commerce deliveries destroy customer trust, trigger 1-star reviews, and increase refund/support overhead. Yet marketplace teams frequently blame shipping carriers when internal seller dispatch delays are contributing—or vice versa. Using **99,441 real Brazilian e-commerce orders** across 7 linked relational tables (`2016-09-15` to `2018-08-29`), this audit decomposes end-to-end fulfillment into **seller handling time vs. carrier transit time**, quantifies the customer review penalty of late deliveries, and isolates the exact shipping lanes and states driving SLA failures.

---

## 2. Dataset & Data Quality / Join Integrity Audit
- **Source:** Olist Brazilian E-Commerce Public Dataset (`data/raw/`, 7 CSV tables: `orders`, `order_items`, `order_reviews`, `customers`, `sellers`, `products`, `product_category_name_translation`)
- **Join Cardinality Fixes (`sql/analysis.sql`):**
  - **`547` multi-review orders** and **`1,278` multi-seller orders** exist in the raw tables. Joining `order_items` and `order_reviews` directly to `orders` creates many-to-many fan-out.
  - Resolved by pre-aggregating `order_items` (`SUM(price)`, `MIN(shipping_limit_date)`, primary seller/category) and `order_reviews` (`AVG(review_score)`) to **1 row per `order_id`** before joining.
- **Timestamp Cleaning (`orders_logistics`):**
  - Started with `99,441` raw orders → `96,478` `delivered` orders.
  - Excluded `23` delivered orders missing required timestamps, `165` rows with `carrier_date < purchase_timestamp`, and `23` rows with `customer_date < carrier_date`.
  - **Final Clean Order Dataset:** **`96,267` delivered orders**.

---

## 3. Baseline Delivery SLA & Customer Impact Scorecard
| Metric | Value |
|---|---:|
| Clean Delivered Orders | **`96,267`** (`88,445` on-time / `7,822` late) |
| **On-Time SLA Rate (OTIF Proxy)** | **`91.87%`** |
| **Late Delivery Rate** | **`8.13%`** |
| Median Total Delivery vs. Promised Buffer | **`10.23` days** (`P90: 23.11d`) vs. **`23.23` days** promised |
| Median Seller Handling vs. Carrier Transit | **`1.82` days** vs. **`7.10` days** |
| Seller Missed Contractual Cutoff (`shipping_limit_date`) | **`9.04%`** (`8,701` orders) |
| Avg Review Score (**On-Time vs. Late**) | **`4.29` stars** vs. **`2.57` stars** *(Mann–Whitney $p < 0.0001$)* |

---

## 4. Key Findings

### Finding 1: Review Scores Collapse Sharpest After Day 3 of Lateness ($\chi^2 = 12,699.77,\ p < 0.0001$)
| Lateness Severity | Orders | Share of Reviewed | Avg Review Score | % 1–2 Star Reviews | Median Carrier Transit |
|---|---:|---:|---:|---:|---:|
| **On Time / Early** | 87,965 | 91.99% | **4.29** | **9.18%** | 6.92 days |
| **1–2 Days Late** | 2,098 | 2.19% | 3.92 | 15.20% | 16.35 days |
| **3–5 Days Late** | 1,468 | 1.54% | **2.81** | **46.19%** | 20.79 days |
| **6–10 Days Late** | 1,859 | 1.94% | **1.89** | **73.80%** | 25.18 days |
| **11+ Days Late** | 2,232 | 2.33% | **1.70** | **79.12%** | 37.79 days |

- **Critical Threshold:** Complaints (`1–2` stars) jump **3x** between `1–2 Days Late` (`15.20%`) and `3–5 Days Late` (`46.19%`), reaching **`79.12%`** at `11+ Days Late`.

![Lateness vs Review Score](outputs/charts/01_lateness_vs_review_score.png)

---

### Finding 2: Carrier Transit Causes 72.8% of Late Orders, While Seller Cutoff Misses Raise Late Risk 3.8x
- **Root-Cause Split (`7,822` Late Orders):**
  - **`5,694` (`72.80%` of late orders):** Seller shipped **on time** (`1.97d` median handling), yet **carrier transit surged to `26.94` days median**.
  - **`2,128` (`27.20%` of late orders):** Seller missed their `shipping_limit_date` (`9.72d` median handling).
- **Seller Cutoff Multiplier ($\chi^2 = 3,415.30,\ p < 0.0001$):** Orders where the seller missed the ship cutoff arrive late **`24.46%`** of the time (`2,128 / 8,701`) vs. **`6.50%`** (`5,694 / 87,566`) when sellers ship on time (**3.8x** higher risk).

![Seller vs Carrier Bottleneck](outputs/charts/02_seller_vs_carrier_bottleneck.png)

---

### Finding 3: Northeast States & the High-Volume `SP -> RJ` Corridor Drive SLA Failures
State-level SLA variation is massive ($\chi^2 = 1,407.52,\ p = 3.91 \times 10^{-292}$):
- **Destination States:** **MA (`19.78%` late)**, **CE (`15.35%`)**, **BA (`14.02%`)**, and **RJ (`13.50%`, `1,664` late orders)** far exceed the `8.13%` national average, whereas **SP (`5.90%`, `40,422` orders)**, **MG (`5.63%`)**, and **PR (`5.01%`)** perform strongly.
- **Top Bottleneck Shipping Lanes (Min 250 Orders):**
  - **`SP -> AL`**: **`26.27%`** late (`67 / 255` orders; `3.72` avg stars)
  - **`SP -> MA`**: **`21.36%`** late (`104 / 487` orders; `3.72` avg stars)
  - **`SP -> RJ`**: **`15.53%`** late (**`1,264` late orders out of `8,141` — `16.16%` of all late deliveries nationwide in a single lane!**)

![Top 15 Destination States Delivery SLA](outputs/charts/03_top15_states_delivery_sla.png)
![Top 15 Worst Shipping Lanes](outputs/charts/04_top15_worst_shipping_lanes.png)

---

## 5. Actionable Supply Chain Recommendations
1. **Diversify Carriers or Add `+4–6` Buffer Days on `SP -> RJ` & Northeast (`AL/MA/PI/CE/BA`) Lanes:**
   - Sellers in `SP` hand off packages in **`1.9` days median** on these corridors, proving the bottleneck is carrier transit. Onboarding regional 3PL carriers or adjusting promised delivery dates on **`SP -> RJ`** (`1,264` late orders) and Northeast lanes immediately cuts unexpected 1–2 star surprises.
2. **Enforce Automated 48-Hour Seller Cutoff Alerts & Stockout Penalties:**
   - Cutting `seller_missed_cutoff` (`8,701` orders; `24.46%` late rate) in half—especially in high-miss categories like **`furniture_decor` (`11.78%` cutoff miss)** and **`computers_accessories` (`10.22%` cutoff miss)**—prevents **~780+ late deliveries** directly.
3. **Prioritize Proactive Delay Alerts Before Day 3 of Lateness:**
   - Since 1–2 star complaints triple after Day 2 (`15.2% → 46.2%`), trigger proactive customer updates or shipping-fee vouchers whenever tracking flags a shipment crossing `estimated_delivery_date`.

---

## 6. Project Structure & How to Reproduce

```text
mini-project-6-ecommerce-delivery-sla-audit/
├── data/raw/                     # 7 Olist e-commerce CSV tables (99,441 orders)
├── sql/analysis.sql              # DuckDB SQL multi-table joins & logistics SLA audit
├── src/run_analysis.py           # Runs SQL pipeline, statistical tests, & charts
├── outputs/
│   ├── charts/                   # 4 publication-ready PNG visualizations
│   └── tables/                   # 7 exported CSV summary tables
├── requirements.txt              # Exact tested Python package versions
└── README.md                     # Executive report & recommendations
```

Run the pipeline from inside `mini-project-6-ecommerce-delivery-sla-audit/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
