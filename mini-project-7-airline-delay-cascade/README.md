# Airline Delay Cascade & Hub Congestion Analysis (U.S. DOT/BTS - Dec 2025)

## 1. Real-World Business Problem
A single morning departure delay rarely stays isolated—when the same physical aircraft flies 4–6 legs per day, early delays snowball into evening **`LateAircraftDelay` cascades**, costing airlines crew overtime, fuel burn, and missed passenger connections. Using **582,304 real U.S. domestic flight records from December 2025** (official U.S. DOT / Bureau of Transportation Statistics On-Time Performance data), this analysis decomposes **controllable vs. systemic delay causes**, maps the **hour-of-day cascade curve**, and benchmarks **14 airlines and the 15 busiest U.S. hub airports** on runway congestion (`TaxiOut`) and reliability.

---

## 2. Dataset & Data Quality Audit
- **Source:** U.S. DOT / BTS On-Time Reporting Carrier Performance (`2025_12`, `data/raw/bts_flights_dec2025.csv.gz`)
- **Date Range:** `2025-12-01` to `2025-12-31` (`14` reporting carriers, `343` origin airports)
- **Operational Funnel (`sql/analysis.sql`):**
  - Total Scheduled Flights: **`582,304`**
  - Cancelled Flights: **`9,001`** (`1.55%` — `5,021` Weather [`B`], `3,124` Carrier [`A`], `854` NAS [`C`], `2` Security [`D`])
  - Diverted Flights: **`1,379`** (`0.24%`)
  - **Completed Flights Evaluated for Arrival Delay:** **`571,924`** (`0` missing `ArrDelay` values; `0` missing delay-cause minutes on `15+ min` delayed flights).

---

## 3. Baseline Operational Scorecard
| Metric | Value |
|---|---:|
| Total Scheduled / Completed Flights | `582,304` / **`571,924`** |
| Cancellation Rate / Diverted Flights | **`1.55%`** (`9,001`) / `1,379` (`0.24%`) |
| **Arrival Delay (`>= 15 min`) Rate** | **`26.77%`** (`153,113` delayed arrivals) |
| Median vs. P90 Arrival Delay | **`-3.0` min** (3m early) vs. **`59.0` min** |
| Median vs. P90 `TaxiOut` Time | **`16.0` min** vs. **`32.0` min** |
| Total Attributed Delay Volume | **`11,487,455` minutes** (**`191,458` hours**) |

---

## 4. Key Findings

### Finding 1: Cascading `LateAircraft` + `Carrier` Delays Drive 74.4% of All Delay Minutes
| BTS Delay Cause | Total Delay Minutes | Total Delay Hours | Share of Delay Minutes |
|---|---:|---:|---:|
| **Late Aircraft (Cascading)** | 4,716,435 | 78,607 hrs | **41.06%** |
| **Carrier (Crew / Maintenance)** | 3,827,986 | 63,800 hrs | **33.32%** |
| **NAS (Air Traffic / Volume)** | 2,194,699 | 36,578 hrs | 19.11% |
| **Extreme Weather** | 730,591 | 12,177 hrs | 6.36% |
| **Security** | 17,744 | 296 hrs | 0.15% |

- **Takeaway:** While weather causes most cancellations (`5,021 / 9,001`), **`74.38%` of total delay minutes** among completed flights stem from operational propagation (`LateAircraft`) and internal carrier readiness (`Carrier`).

![Delay Cause Decomposition](outputs/charts/01_delay_cause_decomposition.png)

---

### Finding 2: Evening Flights Suffer Nearly 3x the Delay Rate of Early Morning Flights
Time-of-day effects are massive ($\chi^2 = 12,193.83,\ p < 0.0001$; Evening `18–20` vs. Early `05–08` Mann–Whitney $p < 0.0001$):
- **`05:00` Departures:** **`12.25%`** arrival delay rate (`P90: 20.0 min`), with `LateAircraft` responsible for only **`12.62%`** of delay minutes.
- **`13:00` Departures:** **`27.44%`** arrival delay rate (`P90: 63.0 min`), with `LateAircraft` rising to **`48.45%`**.
- **`19:00` Departures (Peak Cascade):** **`35.39%`** arrival delay rate (`P90: 80.0 min`), with `LateAircraft` accounting for **`50.52%`** of all delay minutes!

![Hourly Delay Cascade Curve](outputs/charts/02_hourly_delay_cascade_curve.png)

---

### Finding 3: Airline Reliability & Hub Runway Congestion Vary Sharply
- **Airlines ($\chi^2 = 3,519.86,\ p < 0.0001$):** **United (`22.75%` delayed, `0.39%` cancelled)**, **Envoy (`23.46%`)**, and **Southwest (`24.61%`, `0.55%` cancelled)** lead reliability, whereas **JetBlue (`36.15%`)**, **PSA (`35.61%`, `3.46%` cancelled)**, and **Spirit (`33.68%`, `3.73%` cancelled)** rank worst. Notice **Southwest (`53.55%`)** and **PSA (`56.76%`)** carry the highest `LateAircraft` propagation shares due to tight point-to-point/regional aircraft turns.
- **Top 15 Busiest Hubs ($\chi^2 = 3,634.57,\ p < 0.0001$):**
  - **Chicago O'Hare (`ORD`, `27,790` departures):** Worst departure delay rate (**`35.26%`**), worst arrival delay (**`38.99%`**), and severe runway congestion (**`54.0 min` P90 taxi-out** vs. `32.0 min` national P90).
  - **New York LaGuardia (`LGA`, `11,361` departures):** Highest cancellation rate among top hubs (**`4.81%`**) and **`44.0 min` P90 taxi-out**.
  - **Newark (`EWR`: `39.0 min`)**, **Boston (`BOS`: `36.0 min`)**, **Seattle (`SEA`: `35.0 min`)**, and **DCA (`35.0 min`)** also exceed the `32.0 min` national P90 taxi-out benchmark.

![Airline Performance Scorecard](outputs/charts/03_airline_performance_scorecard.png)
![Top 15 Hubs Congestion and Taxi-Out](outputs/charts/04_top15_hubs_congestion_taxiout.png)

---

## 5. Actionable Aviation Scheduling Recommendations
1. **Protect First-Wave (`05:00–08:00`) On-Time Departures to Break Afternoon Cascades:**
   - Because `LateAircraft` jumps from `12.6%` at 5 AM to `50.5%` by 7 PM, allocating spare standby crews and pre-staged maintenance checks at **`ORD`**, **`LGA`**, and **`DFW`** specifically for `05:00–08:00` departures prevents multi-leg afternoon ripple delays.
2. **Add `+10–15` Min Turnaround Padding on Afternoon Bank Turns (`14:00–20:00`):**
   - For high-propagation fleets (**Southwest**, **PSA**, **American**), inserting targeted afternoon buffer blocks between legs reduces `LateAircraft` spillover without bloating early-morning schedules.
3. **Recalibrate Block Times at `ORD`, `LGA`, and `EWR` Using P90 `TaxiOut`:**
   - Schedule blocks that assume `16 min` median taxi-out fail systematically at **`ORD` (`25m` median / `54m` P90)** and **`LGA` (`21m` median / `44m` P90)**. Adjusting published block times at congested hubs aligns passenger connection windows with real surface wait times.

---

## 6. Project Structure & How to Reproduce

```text
mini-project-7-airline-delay-cascade/
├── data/raw/bts_flights_dec2025.csv.gz   # 582,304 BTS flights (Dec 2025)
├── sql/analysis.sql                      # DuckDB SQL cascade & hub congestion queries
├── src/run_analysis.py                   # Runs SQL pipeline, statistical tests, & charts
├── outputs/
│   ├── charts/                           # 4 publication-ready PNG visualizations
│   └── tables/                           # 7 exported CSV summary tables
├── requirements.txt                      # Exact tested Python package versions
└── README.md                             # Executive report & recommendations
```

Run the pipeline from inside `mini-project-7-airline-delay-cascade/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
