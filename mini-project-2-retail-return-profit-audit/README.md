# Retail Return Rate & Profit-Bleed Audit

## 1. Real-World Business Problem
High product return rates and aggressive, unguarded discounting silently erode retail margins through reverse logistics, damaged inventory, and below-cost sales. Using **9,994 retail order line items** across **5,009 unique orders** (`2015-01-03` to `2018-12-30`), this audit pinpoints **where gross profit is bleeding** across discount tiers, product sub-categories, and geographic regions—and proposes practical guardrails to protect net profit.

---

## 2. Dataset & Data Quality / Join Integrity Audit
- **Source:** Sample Superstore Workbook (`data/raw/Sample-Superstore.xlsx` — `Orders` & `Returns` sheets)
- **Raw Counts:**
  - `Orders`: **`9,994` line items** (`9,994` unique `Row ID`s, **`5,009` unique `Order ID`s**)
  - `Returns`: **`800` rows**, representing only **`296` unique returned `Order ID`s**
- **Critical Join Fix (`sql/analysis.sql`):**
  - The raw `Returns` sheet repeats each returned `Order ID` once per line item in that order. A naive `LEFT JOIN` without deduplicating `Returns` causes a many-to-many fan-out that multiplies order revenue and profit!
  - Resolved by deduplicating `Returns` via `SELECT DISTINCT "Order ID"` before joining.
- **Data Anomalies Audited:**
  - `11` rows with null `Postal Code` (all in Burlington, VT; retained since analysis operates at Region/State/Product granularity).
  - `0` invalid ship dates (`Ship Date < Order Date`).
  - **`1,871` unprofitable order lines** (`Profit < 0`), totaling **`$156,131.29` in gross profit bleed**.

---

## 3. Baseline KPIs
| Metric | Value |
|---|---:|
| Total Order Lines / Unique Orders | `9,994` / `5,009` |
| Total Sales | `$2,297,200.86` |
| Net Profit | `$286,397.02` |
| Overall Profit Margin | **`12.47%`** |
| Order-Level Return Rate (`296 / 5,009`) | **`5.91%`** |
| Line-Level Return Rate (`800 / 9,994`) | **`8.00%`** |
| Returned Sales Volume | **`$180,504.28`** (`7.86%` of sales) |
| Gross Profit Bleed (Sum of Negative-Profit Lines) | **`$156,131.29`** |

---

## 4. Key Findings

### Finding 1: Discounts Above 20% Destroy Margin (Not Return Rates)
Discounting above `20%` flips order lines from profitable to deeply negative ($\chi^2 = 6,768.50,\ p < 0.0001$), while returns show no statistically significant increase with heavier discounts ($\chi^2 = 6.63,\ p = 0.157$):

| Discount Band | Order Lines | Total Sales | Net Profit | Profit Margin | % Unprofitable Lines | Gross Profit Bleed |
|---|---:|---:|---:|---:|---:|---:|
| **0% (Full Price)** | 4,798 | $1,087,908.47 | +$320,987.60 | **+29.51%** | 0.00% | $0.00 |
| **1–10% (Low)** | 94 | $54,369.35 | +$9,029.18 | **+16.61%** | 4.26% | $29.27 |
| **11–20% (Standard)** | 3,709 | $792,152.89 | +$91,756.30 | **+11.58%** | 13.99% | $17,586.77 |
| **21–40% (High)** | 460 | $234,137.90 | **-$35,817.47** | **-15.30%** | **90.22%** | $38,956.65 |
| **41%+ (Deep)** | 933 | $128,632.25 | **-$99,558.59** | **-77.40%** | **100.00%** | $99,558.59 |

- **Takeaway:** Orders with **`21%+` discounts** represent only **`13.94%`** of order lines (`1,393 / 9,994`), yet generate **`$138,515.24` (`88.72%`)** of all gross profit bleed—and **every single order line (`100%`) discounted `41%+` lost money**.

![Discount Band Margin Bleed](outputs/charts/01_discount_band_margin_bleed.png)

---

### Finding 2: 4 Sub-Categories Drive 72.5% of All Profit Bleed
| Sub-Category | Category | Net Profit | Margin % | Gross Profit Bleed | Avg Discount | Return Rate % | Cumulative Bleed % |
|---|---|---:|---:|---:|---:|---:|---:|
| **Binders** | Office Supplies | +$30,221.76 | +14.86% | **$38,510.50** | 37.23% | 9.00% | 24.67% |
| **Tables** | Furniture | **-$17,725.48** | **-8.56%** | **$32,412.15** | 26.13% | 9.40% | 45.43% |
| **Machines** | Technology | +$3,384.76 | +1.79% | **$30,118.67** | 30.61% | **11.30%** | 64.72% |
| **Bookcases** | Furniture | **-$3,472.56** | **-3.02%** | **$12,152.21** | 21.11% | 7.02% | **72.50%** |

- **Dual Danger Zone:** **Machines** (`11.30%` return rate, `1.79%` margin) and **Tables** (`9.40%` return rate, `-8.56%` net margin) suffer from both high returns and severe discounting.

![Sub-Category Profit Bleed Pareto](outputs/charts/02_subcategory_profit_bleed_pareto.png)
![Sub-Category Margin vs Return Risk Quadrant](outputs/charts/04_subcategory_return_vs_margin_quadrant.png)

---

### Finding 3: The West Region Drives Nearly 4x the Return Rate of Other Regions
Regional differences in order return rate are highly significant ($\chi^2 = 144.93,\ p = 3.26 \times 10^{-31}$):

| Region | Unique Orders | Returned Orders | Order Return Rate | Returned Sales ($) | Net Profit | Gross Profit Bleed |
|---|---:|---:|---:|---:|---:|---:|
| **West** | 1,611 | 189 | **11.73%** | **$107,483.06** | +$108,418.45 | $22,720.96 |
| **Central** | 1,175 | 39 | 3.32% | $14,006.98 | +$39,706.36 | **$56,314.89** |
| **East** | 1,401 | 44 | 3.14% | $41,705.14 | +$91,522.78 | $49,590.61 |
| **South** | 822 | 24 | 2.92% | $17,309.10 | +$46,749.43 | $27,504.83 |

- **Two Distinct Regional Problems:**
  - **West** accounts for **`59.55%` (`$107,483` / `$180,504`)** of all returned sales—led by **California (`12.44%` return rate, `$64,918` returned)** and **Washington (`11.33%`, `$25,068` returned)**.
  - **Central** has low returns (`3.32%`) but the **worst gross profit bleed (`$56,315`)** and lowest margin (`7.92%`), driven by heavy discounting in states like **Texas (`-$25,729` net profit)**.

![Regional Return Rate Audit](outputs/charts/03_regional_return_rate_audit.png)

---

## 5. Actionable Recommendations & Quantified Impact
1. **Enforce a Hard `20%` Discount Cap (Manager Approval Above `20%`):**
   - Cutting `21%+` discounts directly targets **`$138,515` (`88.72%`)** of gross profit bleed. Even reducing losses on `21%+` discounted orders by half recovers **`~$69,250`** in net profit (`+24.2%` lift over baseline `$286,397` net profit).
2. **Audit Fulfillment & Packaging in West Region (CA & WA):**
   - Investigate carrier damage, sizing/description mismatches, and post-purchase remorse in **California** and **Washington** (`11–12.4%` return rate vs. `~3%` elsewhere). Cutting West's return rate halfway toward the national average (`11.73% → 6.0%`) prevents **`~$52,500`** in returned sales friction.
3. **Reprice or Bundling-Protect *Tables*, *Bookcases*, and High-Ticket *Machines*:**
   - Remove blanket promo codes on **Tables** (`-$17,725` net loss) and high-ticket 3D printers/binders (e.g., *Cubify CubeX 3D Printer Double Head Print* at `53.3%` avg discount and `-$8,880` net loss).

---

## 6. Project Structure & How to Reproduce

```text
mini-project-2-retail-return-profit-audit/
├── data/raw/Sample-Superstore.xlsx   # 9,994 order lines + 800 return rows
├── sql/analysis.sql                  # DuckDB SQL audit & Pareto queries
├── src/run_analysis.py               # Runs SQL pipeline, chi-square tests, & charts
├── outputs/
│   ├── charts/                       # 4 publication-ready PNG visualizations
│   └── tables/                       # 8 exported CSV summary tables
├── requirements.txt                  # Exact tested Python package versions
└── README.md                         # Executive report & recommendations
```

Run the pipeline from inside `mini-project-2-retail-return-profit-audit/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
