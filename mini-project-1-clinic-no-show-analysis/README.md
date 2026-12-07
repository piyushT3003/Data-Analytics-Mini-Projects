# Clinic Appointment No-Show Reduction Analysis

## 1. Real-World Business Problem
Missed outpatient appointments ("no-shows") leave doctors and examination rooms idle, delay care for waitlisted patients, and increase clinic operating costs. Using **110,527 real outpatient appointment records** (Vitória, Brazil; April 29 – June 8, 2016), this project identifies the operational drivers behind missed visits and provides concrete scheduling and reminder rules to recover lost clinic capacity.

---

## 2. Dataset & Data Quality Audit
- **Source:** Medical Appointment No-Shows (`data/raw/appointments.csv`)
- **Date Range:** `2016-04-29` to `2016-06-08`
- **Raw Records:** `110,527` unique appointments across `62,299` unique patients (`0` null values, `0` duplicate `AppointmentID`s)
- **Cleaning Applied (`sql/analysis.sql`):**
  - Parsed `ScheduledDay` and `AppointmentDay` explicitly in **UTC** (`TIMEZONE('UTC', ...)`) so local-machine timezone shifts do not create false negative lead times.
  - Excluded **1 row** with invalid negative age (`Age = -1`).
  - Excluded **5 rows** with chronologically impossible negative lead time (`AppointmentDay < ScheduledDay`).
  - Retained **7 rows** with `Age > 100` (`102` and `115`) after flagging them in the data audit (`< 0.01%` of data).
  - **Final Clean Dataset:** **`110,521` appointments** (`88,207` attended, `22,314` no-shows → **`20.19%` baseline no-show rate**).

---

## 3. Key Findings

### Finding 1: Booking Lead Time Is the #1 Predictor of No-Shows
Longer wait times between booking and the visit date dramatically increase missed appointments ($\chi^2 = 9,624.01,\ p < 0.0001$):

| Booking Lead-Time Bucket | Appointments | Share of Bookings | No-Shows | Share of All No-Shows | No-Show Rate |
|---|---:|---:|---:|---:|---:|
| **Same Day (0 days)** | 38,562 | 34.89% | 1,792 | 8.03% | **4.65%** |
| **1–3 Days** | 14,675 | 13.28% | 3,359 | 15.05% | **22.89%** |
| **4–7 Days** | 17,510 | 15.84% | 4,413 | 19.78% | **25.20%** |
| **8–14 Days** | 12,025 | 10.88% | 3,664 | 16.42% | **30.47%** |
| **15–30 Days** | 17,371 | 15.72% | 5,661 | 25.37% | **32.59%** |
| **31+ Days** | 10,378 | 9.39% | 3,425 | 15.35% | **33.00%** |

- **Takeaway:** Bookings made **15+ days in advance** represent **25.11%** of appointments (`27,749`), yet generate **40.72%** of all no-shows (`9,086`).

![No-Show Rate by Lead Time](outputs/charts/01_noshow_by_lead_time.png)

---

### Finding 2: Resolving the "SMS Paradox" (Simpson's Paradox)
- **Misleading Naive View:** Overall, patients who received an SMS had a **`27.57%`** no-show rate vs. **`16.70%`** for patients who did not receive an SMS.
- **Why That's Wrong:** Clinics **never** send SMS reminders for same-day bookings (`38,562` appointments, `0` SMS sent, `4.65%` no-show rate), which artificially pulls down the overall "No SMS" average.
- **Stratified Reality:** Comparing apples-to-apples within each wait-time bucket shows SMS reminders consistently **reduce** no-shows for every booking window ≥ 4 days:

| Lead-Time Bucket | No-Show Rate (No SMS) | No-Show Rate (With SMS) | Difference | Chi-Square $p$-value | Un-notified Appointments (`sms_received = 0`) |
|---|---:|---:|---:|---:|---:|
| **1–3 Days** | 22.99% | 21.30% | -1.69 pp | `0.257` (not sig.) | 13,769 |
| **4–7 Days** | 27.11% | 23.97% | **-3.14 pp** | `3.24e-06` | 6,868 |
| **8–14 Days** | 33.76% | 28.11% | **-5.65 pp** | `3.76e-11` | 5,021 |
| **15–30 Days** | 36.87% | 29.80% | **-7.07 pp** | `3.02e-22` | 6,851 |
| **31+ Days** | 37.53% | 30.20% | **-7.33 pp** | `1.50e-14` | 3,968 |

- **Operational Gap:** **`22,708` appointments booked 4+ days out did not receive an SMS reminder.**

![SMS Paradox Resolved](outputs/charts/02_sms_paradox_stratified.png)

---

### Finding 3: Demographics, Socio-Economic Factors & Weekday Patterns
- **Age ($\chi^2 = 729.93,\ p = 1.66 \times 10^{-155}$):** Teens (`13–19`: **`25.95%`**) and Young Adults (`20–34`: **`23.90%`**) miss appointments at much higher rates than Older Adults (`55–69`: **`15.83%`**) and Seniors (`70+`: **`15.61%`**).
- **Welfare Aid (`Scholarship`):** Recipients have a **`23.74%`** no-show rate vs. **`19.80%`** for non-recipients—pointing to potential transit or workday flexibility barriers.
- **Chronic Care:** Patients with hypertension (**`17.30%`**) or diabetes (**`18.00%`**) show *lower* no-show rates than the clinic average (`20.19%`), reflecting stronger visit adherence for ongoing treatment.
- **Weekday (Mon–Fri, $\chi^2 = 27.39,\ p = 1.66 \times 10^{-5}$):** Friday (**`21.23%`**) and Monday (**`20.64%`**) have the highest weekday miss rates; Thursday is lowest (**`19.35%`**). *(Saturday has `n = 39` appointments and is excluded from weekday rankings.)*

![Weekday and Age Breakdown](outputs/charts/03_weekday_and_age_breakdown.png)

---

### Finding 4: Neighbourhood Concentration (Pareto)
- Across 81 neighbourhoods, the **top 15 neighbourhoods account for `48.52%` (`10,827`) of all clinic no-shows**.
- High-volume clinics in **Jardim Camburi** (`1,465` missed; `18.98%` rate) and **Maria Ortiz** (`1,219` missed; `21.00%` rate) drive the largest absolute volume, while **Itararé** (`26.27%` rate) and **Jesus de Nazareth** (`24.40%` rate) combine high volume with severe no-show rates.

![Top 15 Neighbourhoods Pareto](outputs/charts/04_neighbourhood_pareto.png)

---

## 4. Actionable Recommendations & Quantified Impact
1. **Close the SMS Coverage Gap on All 4+ Day Bookings (Zero New Infra):**
   - Trigger automated SMS reminders (plus a second reminder 24–48 hours prior) for the **`22,708` un-notified appointments booked ≥ 4 days ahead**.
   - Applying the observed stratified reductions (`-3.14 pp` to `-7.33 pp`) yields an estimated **`~1,275` recovered appointments** over a 6-week window (**`~5.7%`** reduction in total clinic no-shows).
2. **Adopt Two-Way Confirmation + Waitlist Backfill for 15+ Day Bookings:**
   - Require a simple *"Reply YES to confirm / NO to reschedule"* 72 hours before any `15+ day` appointment (where baseline no-show rate exceeds `32.5%`), releasing unconfirmed slots to same-day walk-in/waitlist patients (who attend **`95.35%`** of the time).
3. **Target Pilot Outreach at High-Risk Clinics & Demographics:**
   - Prioritize SMS/phone confirmation pilots for **Teens & Young Adults (13–34)** and **Scholarship** patients on **Fridays/Mondays** in top-miss neighbourhoods such as **Itararé**, **Jesus de Nazareth**, **Jardim Camburi**, and **Maria Ortiz**.

---

## 5. Project Structure & How to Reproduce

```text
clinic-no-show-analysis/
├── data/raw/appointments.csv       # 110,527 raw outpatient records
├── sql/analysis.sql                # DuckDB SQL audit & analytical queries
├── src/run_analysis.py             # Runs SQL pipeline, chi-square tests, & generates charts
├── outputs/
│   ├── charts/                     # 4 publication-ready PNG visualizations
│   └── tables/                     # 8 exported CSV summary tables
├── requirements.txt                # Exact tested Python package versions
└── README.md                       # Executive report & recommendations
```

Run the full pipeline from inside `clinic-no-show-analysis/`:

```bash
pip install -r requirements.txt
python src/run_analysis.py
```
