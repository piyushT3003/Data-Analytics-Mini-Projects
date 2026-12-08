# City 311 Service Request SLA & Backlog Check (Austin, TX)

## 1. Real-World Business Problem
Municipal 311 systems handle tens of thousands of resident complaints every month—code violations, abandoned vehicles, missed bulk/brush pickups, traffic hazards, and park maintenance. When departments fall behind Service Level Agreements (SLAs) or leave tickets sitting unresolved for months, neighborhood safety and resident trust suffer. Using **22,013 real October 2026 Austin 311 service requests** (evaluated at snapshot date `2026-12-07`), this audit identifies **which departments, request types, and council districts drive SLA breaches and chronic 37+ day backlogs**.

---

## 2. Dataset & Data Quality Audit
- **Source:** City of Austin Open Data — 311 Public Data (`xwdj-i9he`, `data/raw/austin_311_oct2026.csv`)
- **Request Window:** `2026-10-01` to `2026-10-31` | **Evaluation Snapshot:** `2026-12-07`
- **Cleaning & Deduplication Applied (`sql/analysis.sql`):**
  - Raw submissions: **`22,013`** unique `sr_number` records.
  - Excluded **`603` duplicate tickets** (`581` `Duplicate (closed)` + `22` `Duplicate (open)`, a **`2.74%`** duplicate intake rate) from SLA resolution timing so auto-closed duplicates do not artificially deflate resolution hours.
  - Verified **`0` invalid timestamps** (`sr_closed_date < sr_created_date`).
  - Retained **`600` non-duplicate requests** missing `sr_location_council_district` (labeled `Unmapped` in district equity comparisons).
  - **Final Operational Dataset:** **`21,410` unique requests** (`20,855` closed, **`555` still open `37–67` days later**).

---

## 3. Baseline KPIs (72-Hour SLA Target)
| Metric | Value |
|---|---:|
| Raw Submissions / Duplicate Rate | `22,013` / **`2.74%`** (`603` duplicates) |
| Unique Operational Requests | **`21,410`** |
| Closed Requests / Still-Open Backlog (`37+ days`) | `20,855` (`97.41%`) / **`555` (`2.59%`)** |
| **72-Hour SLA Compliance Rate** | **`72.23%`** (`15,465` met / `5,945` breached) |
| Median Resolution Time (Closed) | **`22.62` hours** |
| 90th Percentile (P90) Resolution Time (Closed) | **`218.04` hours** (`9.1` days) |
| Mean Resolution Time (Closed) | `81.08` hours *(heavily right-skewed)* |

---

## 4. Key Findings

### Finding 1: Sharp SLA Gaps Across Departments ($\chi^2 = 2,526.99,\ p < 0.0001$)
- **Austin Transportation & Public Works** handles the highest volume (`6,930` requests) with **`81.65%`** 72h SLA compliance (`3.8h` median), whereas **Austin Police** (`717` requests) meets 72h SLA on only **`20.22%`** of tickets (`208.2h` median, `665.7h` P90).
- **Austin Development Services** (`2,556` requests) meets 72h SLA on **`52.15%`** of tickets and holds **`50.63%` (`281 / 555`)** of the entire city's chronic open backlog.
- **Austin Parks & Recreation** (`40.15%` SLA compliance) and **Austin Public Health** (`48.13%`) also fall far below the `72.23%` citywide average.

![Department 72-Hour SLA Compliance](outputs/charts/01_department_sla_vs_volume.png)

---

### Finding 2: 15 Request Types Drive 71.5% of All SLA Breaches (Pareto)
Across all request categories, the **top 15 request types account for `4,253` of `5,945` (`71.54%`)** 72-hour SLA breaches:

| Rank | Request Type | Department | Requests | 72h Breaches | Breach Rate | Median Hours | Cumulative Breach % |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | **DSD - Request Code Officer** | Development Services | 1,881 | **1,080** | 57.42% | 73.9h | 18.17% |
| 2 | **ARR - Bulk** | Resource Recovery | 790 | **610** | 77.22% | 156.2h | 28.43% |
| 3 | **APD - Vehicle Abatement Report** | Police | 641 | **551** | 85.96% | 238.0h | 37.70% |
| 4 | **ARR - Compost** | Resource Recovery | 1,005 | **359** | 35.72% | 54.2h | 43.73% |
| 5 | **ARR - Garbage** | Resource Recovery | 2,057 | **284** | 13.81% | 24.3h | 48.51% |
| 6 | **ARR - Brush** | Resource Recovery | 318 | **261** | 82.08% | 162.5h | 52.90% |

- **Two Different Root Causes:**
  - *Operational Delays / Inspections:* `DSD - Request Code Officer` (`1,080` breaches) and `APD - Vehicle Abatement Report` (`551` breaches) represent true field-capacity bottlenecks.
  - *Schedule-Driven Work:* `ARR - Bulk` (`156.2h` median) and `ARR - Brush` (`162.5h` median) run on weekly/bi-weekly route cycles, meaning a blanket 72-hour SLA does not match scheduled pickup operations.

![Top 15 SLA Breach Pareto](outputs/charts/02_top15_sla_breach_pareto.png)

---

### Finding 3: 3 Request Types Hold 65.4% of the Chronic Open Backlog
Of the **`555` October requests still unresolved on December 7 (`37–67` days old)**:
1. **`DSD - Request Code Officer`** (`Development Services`): **`246` open tickets (`44.32%` of backlog)**, median age `49.0` days.
2. **`APD - Vehicle Abatement Report`** (`Police`): **`64` open tickets (`11.53%`)**, median age `50.0` days.
3. **`TPW - Road Markings/Striping - Maintenance`** (`Transportation & Public Works`): **`53` open tickets (`9.55%`)**, `98.98%` SLA breach rate, `1,030.7h` median resolution.

![Chronic Open Backlog by Department](outputs/charts/03_open_backlog_by_department.png)

---

### Finding 4: Council District Equity & Intake Channels
- **Council Districts ($\chi^2 = 85.14,\ p = 1.53 \times 10^{-14}$):** **District 9** has both the highest request volume (`3,742` requests) and the highest 72h SLA compliance (**`77.42%`**, `15.4h` median), whereas **District 4 (`68.98%`)**, **District 5 (`69.21%`)**, and **District 2 (`69.23%`)** experience ~8 percentage points lower SLA compliance (`~25.5h` median).
- **Intake Channels:** **Phone (`58.97%` of intake)** and **Spot311 Interface (`31.04%`)** carry similar duplicate rates (`2.78%` vs. `2.84%`), though Spot311 tickets resolve within 72h more often (**`78.30%`** vs. **`70.47%`**).

![Council District Equity](outputs/charts/04_council_district_equity.png)

---

## 5. Actionable Recommendations for City Supervisors
1. **Launch a Backlog Triage Sprint on Code Enforcement & Vehicle Abatement:**
   - Focusing field-inspector overtime or automated closure-verification checks on just **two queues** (`DSD - Request Code Officer` and `APD - Vehicle Abatement Report`) directly addresses **`310` of `555` (`55.86%`)** chronic open tickets and **`1,631` (`27.43%`)** of all 72h SLA breaches.
2. **Split Scheduled-Route SLAs from Urgent On-Demand SLAs:**
   - Move `ARR - Bulk` (`790` requests) and `ARR - Brush` (`318` requests) onto route-cycle SLAs (e.g., *Next Scheduled Pickup Window*) rather than a generic 72h clock, while keeping `72h` enforcement on missed `ARR - Garbage` (`284` breaches) and safety hazards.
3. **Rebalance Field Inspection Bandwidth Toward Districts 2, 4, and 5:**
   - Audit why `D2`, `D4`, and `D5` sit near `69%` SLA compliance vs. `77.4%` in `D9`, and set automated 30-day escalation alerts on long-tail `TPW` striping/signage work orders.

---

## 6. Project Structure & How to Reproduce

```text
mini-project-3-city-311-sla-backlog/
├── data/raw/austin_311_oct2026.csv   # 22,013 Austin 311 requests (Oct 2026)
├── sql/analysis.sql                  # DuckDB SQL SLA, Pareto & backlog queries
├── src/run_analysis.py               # Runs SQL pipeline, chi-square tests, & charts
├── outputs/
│   ├── charts/                       # 4 publication-ready PNG visualizations
│   └── tables/                       # 7 exported CSV summary tables
├── requirements.txt                  # Exact tested Python package versions
└── README.md                         # Executive report & recommendations
```

Run the pipeline from inside `mini-project-3-city-311-sla-backlog/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
