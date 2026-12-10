# Employee Overtime & Attrition Cost Diagnostic

## 1. Real-World Business Problem
Unexpected employee turnover stalls team delivery and forces costly hiring and onboarding cycles. HR and Finance teams need data-backed answers on **which drivers—overtime burnout, compensation compression, frequent business travel, lack of equity, or early-tenure onboarding gaps—actually cause exits**, and **how much replacement cost each role generates**. Using **1,470 employee records**, this diagnostic quantifies turnover cost and pinpoints high-ROI retention levers.

---

## 2. Dataset & Data Quality Audit
- **Source:** IBM HR Analytics Employee Attrition (`data/raw/hr_attrition.csv`)
- **Records:** **`1,470` unique employees** (`0` nulls, `0` duplicate `EmployeeNumber`s, `35` raw columns)
- **Hygiene & Cost Modeling (`sql/analysis.sql`):**
  - Identified and excluded **`3` zero-variance constant columns** (`EmployeeCount = 1`, `Over18 = 'Y'`, `StandardHours = 80`) from the analytical view `hr_clean`.
  - Reported **Exiting Annual Payroll** (`12 * MonthlyIncome`) directly from compensation data, plus a transparent conservative **Estimated Replacement Cost** baseline of **`0.5x` Annual Salary (`6 * MonthlyIncome`)** per attrited employee.

---

## 3. Baseline Workforce & Turnover Cost Scorecard
| Metric | Value |
|---|---:|
| Total Headcount | **`1,470`** (`1,233` retained / `237` attrited) |
| **Overall Attrition Rate** | **`16.12%`** |
| Employees Working Overtime | **`28.30%`** (`416 / 1,470`) |
| Median Monthly Income (Leavers vs. Stayers) | **`$3,202`** vs. **`$5,204`** *(Mann–Whitney $p = 2.95 \times 10^{-14}$)* |
| Median Company Tenure (Leavers vs. Stayers) | **`3.0` yrs** vs. **`6.0` yrs** *(Mann–Whitney $p = 2.92 \times 10^{-13}$)* |
| **Exiting Annual Payroll** | **`$13,614,492`** |
| **Est. Replacement Cost (`0.5x` Annual Pay)** | **`$6,807,246`** |

---

## 4. Key Findings

### Finding 1: Overtime Employees Leave at 2.9x the Rate ($\chi^2 = 87.56,\ p = 8.16 \times 10^{-21}$)
- Although overtime staff make up only **`28.30%`** (`416`) of the workforce, they account for **`53.59%` (`127 / 237`) of all exits** and **`52.50%` (`$3,573,696`) of estimated replacement cost**.
- **By Department:**
  - **Sales:** **`37.50%`** attrition with overtime vs. `13.84%` without (`$1,751,310` replacement cost).
  - **Human Resources:** **`29.41%`** with overtime vs. `15.22%` without.
  - **Research & Development:** **`27.31%`** with overtime vs. `8.55%` without (**3.2x** jump!).

![Overtime Attrition by Department](outputs/charts/01_overtime_by_department.png)

---

### Finding 2: Highest Attrition Rate vs. Highest Dollar Cost Are Different Roles
Job role differences are highly significant ($\chi^2 = 86.19,\ p = 2.75 \times 10^{-15}$):

| Job Role | Employees | Attrited | Attrition Rate | Median Monthly Income | Est. Replacement Cost | Share of Cost |
|---|---:|---:|---:|---:|---:|---:|
| **Sales Representative** | 83 | 33 | **39.76%** | $2,579 | $468,216 | 6.88% |
| **Laboratory Technician** | 259 | 62 | **23.94%** | $2,886 | **$1,085,964** | 15.95% |
| **Human Resources** | 52 | 12 | **23.08%** | $3,093 | $267,534 | 3.93% |
| **Sales Executive** | 326 | 57 | 17.48% | $6,231 | **$2,561,238** | **37.63%** |
| **Research Scientist** | 292 | 47 | 16.10% | $2,888 | $784,092 | 11.52% |
| **Manager** | 102 | 5 | 4.90% | $17,455 | $503,922 | 7.40% |
| **Research Director** | 80 | 2 | 2.50% | $16,510 | $232,746 | 3.42% |

- **Takeaway:** **Sales Representatives** have the highest exit *rate* (`39.76%`), while **Sales Executives (`$2.56M`)** and **Laboratory Technicians (`$1.09M`)** together generate **`53.58%` (`$3.65M`)** of all replacement costs!

![Job Role Attrition and Replacement Cost](outputs/charts/02_job_role_attrition_and_cost.png)

---

### Finding 3: Overtime + Low Pay (`<$3.5k/mo`) Triggers 55.3% Attrition
- Employees earning **`<$3,500/mo` AND working overtime** (`132` staff) leave at **`55.30%` (`73` exits)**—generating **`$1,069,506`** in replacement cost from under `9%` of total headcount.
- Even at `$3.5k–$6.5k/mo`, overtime triples attrition (`21.53%` vs. `7.26%`).

![Overtime x Income Compound Risk Heatmap](outputs/charts/03_overtime_x_income_heatmap.png)

---

### Finding 4: Structural Retention Drivers (Travel, Equity & Early Tenure)
- **Business Travel ($\chi^2 = 24.18,\ p = 5.61 \times 10^{-6}$):** `Travel_Frequently` exits at **`24.91%`** vs. **`8.00%`** for `Non-Travel`.
- **Stock Options ($\chi^2 = 60.60,\ p = 4.38 \times 10^{-13}$):** `Level 0` (no equity) exits at **`24.41%`** vs. **`9.40%`** (`Level 1`) and **`7.59%`** (`Level 2`).
- **Early Tenure ($\chi^2 = 65.70,\ p = 3.56 \times 10^{-14}$):** Employees in years **`0–2`** leave at **`29.82%`** vs. **`13.82%`** (`3–5 yrs`) and **`8.13%`** (`11+ yrs`).
- **Work-Life Balance & Commute:** Poor `WorkLifeBalance = 1` exits at **`31.25%`**, and `16+ mile` commutes exit at **`20.67%`** vs. `13.77%` (`1–5 mi`).

![Structural Retention Drivers](outputs/charts/04_structural_drivers_travel_stock_tenure.png)

---

## 5. Actionable HR & Leadership Recommendations
1. **Cap Uncompensated Overtime & Rebalance Shift Loads in `<$3.5k/mo` Roles:**
   - Auditing schedules for the **`132` `<$3.5k/mo` overtime employees** (`55.30%` attrition, `$1.07M` replacement cost)—especially **Laboratory Technicians** and **Sales Representatives**—targets the highest-velocity burnout leak.
2. **Extend Entry Equity Grants (`StockOptionLevel >= 1`) & 90/180-Day Check-Ins for `0–2 Yr` Hires:**
   - Moving `Level 0` early-tenure staff in **Sales Executive** (`$2.56M` cost) and **R&D** onto retention equity vesting or milestone bonuses targets the `24.4%–29.8%` exit cliff.
3. **Add Travel Rotation / Flex Days for `Travel_Frequently` Sales Teams:**
   - Frequent travelers (`24.91%` attrition) need quarterly travel caps or post-trip recovery days to prevent Sales Executive burnout.

---

## 6. Project Structure & How to Reproduce

```text
mini-project-5-hr-overtime-attrition-cost/
├── data/raw/hr_attrition.csv     # 1,470 IBM HR employee records
├── sql/analysis.sql              # DuckDB SQL overtime, role-cost & matrix queries
├── src/run_analysis.py           # Runs SQL pipeline, statistical tests, & charts
├── outputs/
│   ├── charts/                   # 4 publication-ready PNG visualizations
│   └── tables/                   # 7 exported CSV summary tables
├── requirements.txt              # Exact tested Python package versions
└── README.md                     # Executive report & recommendations
```

Run the pipeline from inside `mini-project-5-hr-overtime-attrition-cost/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
