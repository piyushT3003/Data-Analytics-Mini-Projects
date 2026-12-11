# Municipal Building Energy Waste & Carbon Audit (NYC Local Law 84 - 2025)

## 1. Real-World Business Problem
Buildings generate roughly two-thirds of New York City's greenhouse gas (GHG) emissions, yet city sustainability teams and property portfolio managers cannot target retrofits using raw energy bills alone—a 1,000,000 sq ft hospital naturally uses more energy than a 30,000 sq ft warehouse. Using **43,016 official 2025 NYC Local Law 84 building disclosures**, this audit normalizes energy and carbon by square footage and **peer property type** to quantify **excess carbon waste above peer medians**, isolate fuel-mix and borough gaps, and produce a **Top-20 Retrofit Priority Shortlist**.

---

## 2. Dataset & Data Quality Audit
- **Source:** NYC Open Data — Building Energy and Water Data Disclosure for Local Law 84 (`5zyy-y8am`, `report_year = 2025`, `data/raw/nyc_ll84_2025.csv`)
- **Cleaning & Outlier Filtering (`sql/analysis.sql`):**
  - Raw properties: **`43,016`** unique `property_id`s.
  - Excluded **`11,788` rows** missing core numeric metrics (`"Not Available"` for GFA, Site EUI, or GHG).
  - Excluded **`68` rows** with non-positive GFA or Site EUI (`<= 0`).
  - Excluded **`188` extreme meter-unit typos** (`Site EUI > 1,000 kBtu/sq ft`, e.g., up to `35.1M kBtu/sq ft` caused by Wh/Btu entry errors).
  - Standardized borough labels (`STATEN IS → Staten Island`, null → `Unmapped`).
  - **Final Clean Benchmarked Dataset:** **`30,981` properties** (`24,617` with ENERGY STAR scores).

---

## 3. Citywide Baseline Scorecard
| Metric | Value |
|---|---:|
| Clean Benchmarked Buildings | **`30,981`** |
| Total Benchmarked Floor Area | **`3.942` billion sq ft** |
| Total Site Energy / Total GHG | `0.33` TBtu / **`24,824,049` metric tons CO₂e** |
| Median Site EUI / Median GHG Intensity | **`72.4` kBtu/sq ft** / **`5.15` kg CO₂e/sq ft** |
| Median ENERGY STAR Score (`n=24,617`) | **`70`** (**`30.45%`** scoring `< 50`) |
| **Total Excess GHG Above Peer Median** | **`5,449,544` metric tons CO₂e** (**`21.95%`** of total building emissions) |

---

## 4. Key Findings

### Finding 1: Extreme Pareto Concentration — Worst 10% Drive 82.1% of Excess Carbon
| Concentration Tier | Building Count | Excess GHG Above Peer Median | Share of Citywide Excess GHG |
|---|---:|---:|---:|
| **Top 1% Worst Buildings** | 310 | 2,412,342 tons | **44.27%** |
| **Top 5% Worst Buildings** | 1,550 | 3,879,967 tons | **71.20%** |
| **Top 10% Worst Buildings** | 3,099 | 4,471,244 tons | **82.05%** |
| **Top 20% Worst Buildings** | 6,197 | 5,016,309 tons | **92.05%** |

- **Takeaway:** Just **`310` buildings (`1%`)** account for **`44.27%` (`2.41M` tons)** of all excess emissions above peer-type medians.

![Excess Carbon Pareto Concentration](outputs/charts/02_excess_carbon_pareto_concentration.png)

---

### Finding 2: Multifamily Housing & Offices Account for 62.4% of Excess Carbon
| Property Type | Buildings | Median Site EUI | Median ENERGY STAR | Total GHG (Tons) | Excess GHG (Tons) | Share of Excess GHG |
|---|---:|---:|---:|---:|---:|---:|
| **Multifamily Housing** | 20,668 | 74.4 | 70 | 12,993,857 | **2,602,863** | **47.76%** |
| **Office** | 2,262 | 59.6 | 79 | 3,379,751 | **796,234** | **14.61%** |
| **Mixed Use Property** | 387 | 78.9 | 68 | 948,669 | 334,801 | 6.14% |
| **K-12 School** | 1,948 | 64.6 | 66 | 1,111,890 | 165,195 | 3.03% |
| **College/University** | 209 | 73.2 | — | 401,901 | 142,403 | 2.61% |
| **Hotel** | 707 | **90.8** | 51 | 749,436 | 129,410 | 2.37% |

![Property Type EUI and GHG](outputs/charts/01_property_type_eui_and_ghg.png)

---

### Finding 3: Borough & Fuel-Mix Gaps (Bronx Underperformance & Fossil Heating)
- **Boroughs (Kruskal–Wallis $H = 1,011.85,\ p = 9.64 \times 10^{-218}$):**
  - **Bronx** has the highest median Site EUI (**`81.0`**), highest median GHG intensity (**`5.55` kg CO₂e/sq ft**), lowest median ENERGY STAR score (**`62`**), and **`37.85%`** of rated buildings scoring `< 50`.
  - **Manhattan** emits the largest total carbon footprint (**`11,868,496` tons**; `2,718,440` excess tons).
- **Building Era & Fuel Electrification:**
  - Post-2000 buildings achieve **`59.0`** median Site EUI and **`4.71` kg CO₂e/sq ft** (vs. `5.32–5.46` for older eras; Kruskal–Wallis $p = 1.34 \times 10^{-69}$).
  - **Fossil-heavy properties (`<25%` electric, `14,725` buildings)** have a **`5.34` kg CO₂e/sq ft** median carbon intensity (`82.5` Site EUI) vs. **`3.47` kg CO₂e/sq ft** (`32.4` Site EUI) for **`75%+` electric** properties (Mann–Whitney $p = 3.75 \times 10^{-296}$).

![Borough Carbon and Underperformers](outputs/charts/03_borough_carbon_and_underperformers.png)
![Era and Fuel Mix GHG](outputs/charts/04_era_and_fuel_mix_ghg.png)

---

### Finding 4: Actionable Top-5 From the Top-20 Retrofit Shortlist (`outputs/tables/07_top20_retrofit_shortlist.csv`)
| Property Name | Borough | Property Type | GFA (sq ft) | Site EUI vs. Peer | ENERGY STAR | Excess GHG (Tons) |
|---|---|---|---:|---:|---:|---:|
| **Franklin Plaza 1656** | Manhattan | Multifamily Housing | 1,838,700 | `649.7` vs `74.4` (**8.73x**) | `1` | **68,344** |
| **Mount Sinai Hospital Main Campus** | Unmapped | Mixed Use Property | 5,239,559 | `252.1` vs `78.9` (**3.20x**) | — | **62,434** |
| **Spring Creek Towers** | Brooklyn | Multifamily Housing | 9,267,653 | `218.8` vs `74.4` (**2.94x**) | `1` | **43,383** |
| **Columbia University Main Campus** | Unmapped | College/University | 7,048,191 | `165.8` vs `73.2` (**2.27x**) | — | **40,300** |
| **Annenberg** | Manhattan | Laboratory | 1,119,997 | `819.7` vs `226.7` (**3.62x**) | — | **38,508** |

---

## 5. Actionable Municipal & Portfolio Recommendations
1. **Target the Worst `310` Buildings (`Top 1%`) First for Mandatory Energy Audits:**
   - Bringing just the **Top `1%` (`310` properties)** down to their property-type median eliminates **`2,412,342` metric tons CO₂e/yr** (**`44.27%`** of all excess building carbon).
2. **Prioritize Multifamily Boiler Electrification & Weatherization in the Bronx & Manhattan:**
   - Because **`14,725` fossil-heavy (`<25%` electric) buildings** emit `54%` more carbon per sq ft than `75%+` electric peers (`5.34` vs `3.47` kg CO₂e/sq ft), heat-pump conversions and steam-trap retrofits in the **Bronx** (`37.9%` underperforming) and **Manhattan** (`2.72M` excess tons) offer the highest carbon ROI.
3. **Add Automated Meter-Unit Validation to LL84 Filing Portals:**
   - Flagging `Site EUI > 1,000 kBtu/sq ft` (`188` filings) and `Site EUI <= 0` (`68` filings) at submission prevents unit-conversion errors (Wh vs. kWh) from distorting citywide compliance tracking.

---

## 6. Project Structure & How to Reproduce

```text
mini-project-8-nyc-building-energy-audit/
├── data/raw/nyc_ll84_2025.csv    # 43,016 NYC LL84 building filings (2025)
├── sql/analysis.sql              # DuckDB SQL peer-median benchmarking & Pareto queries
├── src/run_analysis.py           # Runs SQL pipeline, statistical tests, & charts
├── outputs/
│   ├── charts/                   # 4 publication-ready PNG visualizations
│   └── tables/                   # 7 exported CSV summary tables
├── requirements.txt              # Exact tested Python package versions
└── README.md                     # Executive report & recommendations
```

Run the pipeline from inside `mini-project-8-nyc-building-energy-audit/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
