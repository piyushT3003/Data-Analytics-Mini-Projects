# Telecom Subscription Churn & Revenue-at-Risk Scorecard

## 1. Real-World Business Problem
Losing recurring subscribers stalls growth, while blanket retention discounts waste margin on loyal customers. Using **7,043 real telecom subscriber records**, this scorecard quantifies **Monthly Recurring Revenue (MRR) at risk**, identifies the exact **contract, tenure, billing, and add-on protection combinations** driving cancellations, and defines a simple rule-based risk tier so retention teams can focus outreach where revenue impact is highest.

---

## 2. Dataset & Data Quality Audit
- **Source:** IBM Sample Data Sets — Telco Customer Churn (`data/raw/telco_churn.csv`)
- **Records:** **`7,043` unique subscribers** (`0` duplicate `customerID`s, `21` columns)
- **Cleaning Applied (`sql/analysis.sql`):**
  - Identified **`11` rows** where `TotalCharges` was a blank space (`" "`)—every single one belonged to a brand-new `tenure = 0` customer on a 1- or 2-year contract (`Churn = 'No'`).
  - Rather than dropping valid new signups, imputed `TotalCharges = 0.0` via `COALESCE(TRY_CAST(NULLIF(TRIM(CAST(TotalCharges AS VARCHAR)), '') AS DOUBLE), 0.0)`.
  - Standardized boolean household/billing flags (`Yes` / `No`) and added `tenure_bucket`, `protection_addons`, and `risk_tier`.

---

## 3. Baseline Churn & Revenue Scorecard
| Metric | Value |
|---|---:|
| Total Subscribers | **`7,043`** (`5,174` retained / `1,869` churned) |
| **Overall Churn Rate** | **`26.54%`** |
| Total Monthly Recurring Revenue (MRR) | **`$456,116.60 / mo`** |
| **Churned MRR Lost** | **`$139,130.85 / mo`** (**`30.50%`** of total MRR) |
| **Annualized Revenue Lost (ARR)** | **`$1,669,570.20 / yr`** |
| Avg Monthly Charge (Churned vs. Retained) | **`$74.44`** vs. **`$61.27`** *(Mann–Whitney $p = 3.31 \times 10^{-54}$)* |
| Median Tenure (Churned vs. Retained) | **`10.0` months** vs. **`38.0` months** *(Mann–Whitney $p = 2.42 \times 10^{-208}$)* |

- **Key Takeaway:** Churned customers pay **`$13.17/mo` more** on average than retained customers, meaning **revenue churn (`30.50%`) outpaces customer count churn (`26.54%`)**.

---

## 4. Key Findings

### Finding 1: Month-to-Month + Early Tenure (`0–6 Months`) Is the #1 Churn Leak
Contract type ($\chi^2 = 1,184.60,\ p = 5.86 \times 10^{-258}$) and tenure ($\chi^2 = 927.33,\ p = 2.00 \times 10^{-199}$) interact sharply:
- **`Month-to-month` (`0–6 Months`)** subscribers (`1,413` customers) churn at **`55.20%`**, losing **`$49,681.30/mo`** (**`35.71%`** of all churned MRR in a single cohort cell).
- **`Two year`** contracts experience **`0.00%`** churn in the first 24 months and only **`3.33%`** at `49+` months.

![Contract x Tenure Churn Heatmap](outputs/charts/01_contract_tenure_churn_heatmap.png)

---

### Finding 2: `Electronic Check` Drives 60.6% of All Churned MRR ($\chi^2 = 648.14,\ p = 3.68 \times 10^{-140}$)
| Payment Method | Customers | Churned | Churn Rate | Churned MRR | Share of Churned MRR |
|---|---:|---:|---:|---:|---:|
| **Electronic check** | 2,365 | 1,071 | **45.29%** | **$84,288.75/mo** | **60.58%** |
| **Mailed check** | 1,612 | 308 | 19.11% | $16,803.60/mo | 12.08% |
| **Bank transfer (automatic)** | 1,544 | 258 | 16.71% | $20,091.90/mo | 14.44% |
| **Credit card (automatic)** | 1,522 | 232 | 15.24% | $17,946.60/mo | 12.90% |

- Customers paying manually by **Electronic check** churn at **~2.7–3.0x** the rate of automatic credit-card (`15.24%`) and bank-transfer (`16.71%`) payers.

![Payment Method Churn and MRR](outputs/charts/02_payment_method_churn_and_mrr.png)

---

### Finding 3: Security & Tech Support Add-Ons Cut Fiber Optic Churn by 74%
While **Fiber optic** customers overall carry high churn ($\chi^2 = 732.31,\ p = 9.57 \times 10^{-160}$), adoption of **Online Security** and **Tech Support** dramatically stabilizes retention:

| Internet Tier | Protection Add-Ons (`OnlineSecurity` / `TechSupport`) | Customers | Churn Rate | Churned MRR |
|---|---|---:|---:|---:|
| **Fiber optic** | `0` Protection Add-ons | 1,765 | **55.01%** | **$82,817.75/mo** |
| **Fiber optic** | `1` Protection Add-on | 957 | **28.53%** | $25,915.85/mo |
| **Fiber optic** | `2` Protection Add-ons (Security + Support) | 374 | **14.17%** | $5,566.45/mo |
| **DSL** | `0` Protection Add-ons | 788 | **35.41%** | $12,334.80/mo |
| **DSL** | `1` Protection Add-on | 908 | **14.76%** | $7,251.60/mo |
| **DSL** | `2` Protection Add-ons (Security + Support) | 725 | **6.34%** | $2,942.80/mo |

![Internet and Protection Add-Ons](outputs/charts/03_internet_and_protection_addons.png)

---

### Finding 4: Rule-Based Risk Scorecard Captures 84.9% of Churned MRR
Segmenting subscribers with a simple transparent SQL rule (`High Risk` = Month-to-month AND (`Electronic check` OR `Fiber optic` OR `tenure <= 12`)) separates churn cleanly ($\chi^2 = 1,380.17,\ p = 2.00 \times 10^{-300}$):

| Risk Tier | Customers | Share of Base | Churn Rate | Churned MRR | Share of Churned MRR |
|---|---:|---:|---:|---:|---:|
| **1. High Risk** | 3,426 | 48.64% | **46.56%** | **$118,102.10/mo** | **84.89%** |
| **2. Medium Risk** | 449 | 6.38% | 13.36% | $2,745.00/mo | 1.97% |
| **3. Low Risk** | 3,168 | 44.98% | 6.76% | $18,283.75/mo | 13.14% |

![Risk Tier MRR Capture](outputs/charts/04_risk_tier_mrr_capture.png)

---

## 5. Actionable Retention Recommendations
1. **Launch a 90-Day Onboarding & Auto-Pay Migration Offer for New Month-to-Month Subscribers:**
   - Target the **`1,413` Month-to-month (`0–6 Months`)** cohort (`$49,681/mo` churned MRR) and **Electronic check** users (`$84,289/mo` churned MRR) with a `$5/mo` auto-pay bill credit or 1-year contract step-up incentive.
2. **Bundle `OnlineSecurity` + `TechSupport` Into Unprotected Fiber Optic Plans:**
   - **`1,765` Fiber optic** subscribers have zero protection add-ons and churn at **`55.01%`** (`$82,818/mo` lost). Bundling a free 6-month trial of Security + Tech Support aims directly at moving them toward the `14.17%–28.53%` churn range.
3. **Restrict Proactive Retention Discounts to the `High Risk` Tier Only:**
   - Avoid discounting the **`44.98%`** `Low Risk` base (`6.76%` churn) so retention budget stays focused on the **`High Risk`** tier capturing **`84.89%`** of lost MRR.

---

## 6. Project Structure & How to Reproduce

```text
mini-project-4-telecom-churn-revenue-scorecard/
├── data/raw/telco_churn.csv      # 7,043 IBM Telco subscriber records
├── sql/analysis.sql              # DuckDB SQL cohort, MRR & risk scorecard queries
├── src/run_analysis.py           # Runs SQL pipeline, statistical tests, & charts
├── outputs/
│   ├── charts/                   # 4 publication-ready PNG visualizations
│   └── tables/                   # 7 exported CSV summary tables
├── requirements.txt              # Exact tested Python package versions
└── README.md                     # Executive report & recommendations
```

Run the pipeline from inside `mini-project-4-telecom-churn-revenue-scorecard/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
