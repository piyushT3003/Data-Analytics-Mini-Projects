"""Clinic Appointment No-Show Reduction Analysis.

Executes the DuckDB SQL pipeline from sql/analysis.sql, performs chi-square
hypothesis tests, exports summary CSV tables, and generates portfolio charts.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd
from scipy.stats import chi2_contingency


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = PROJECT_ROOT / "sql" / "analysis.sql"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
CHARTS_DIR = PROJECT_ROOT / "outputs" / "charts"

TABLE_NAMES = [
    "01_data_quality_audit",
    None,  # CREATE OR REPLACE TEMP VIEW clean_appointments
    "02_baseline_kpis",
    "03_noshow_by_lead_time",
    "04_sms_stratified_by_lead_time",
    "05_noshow_by_weekday",
    "06_noshow_by_age_group",
    "07_patient_risk_factors",
    "08_top15_neighbourhoods_pareto",
]


def execute_sql_pipeline(sql_path: Path) -> dict[str, pd.DataFrame]:
    """Run every statement in sql/analysis.sql and return named DataFrames."""
    raw_sql = sql_path.read_text(encoding="utf-8")
    statements = [stmt.strip() for stmt in raw_sql.split(";") if stmt.strip()]

    if len(statements) != len(TABLE_NAMES):
        raise ValueError(
            f"Expected {len(TABLE_NAMES)} SQL statements, found {len(statements)}."
        )

    con = duckdb.connect(database=":memory:")
    results: dict[str, pd.DataFrame] = {}

    for stmt, name in zip(statements, TABLE_NAMES):
        rel = con.execute(stmt)
        if name is not None:
            df = rel.df()
            results[name] = df
            df.to_csv(TABLES_DIR / f"{name}.csv", index=False)

    # Also compute overall naive SMS vs No-SMS rate & return clean DataFrame for stats
    results["sms_naive"] = con.execute(
        """
        SELECT
            sms_received,
            COUNT(*) AS appointments,
            SUM(is_no_show) AS no_shows,
            ROUND(100.0 * AVG(is_no_show), 2) AS no_show_rate_pct
        FROM clean_appointments
        GROUP BY sms_received
        ORDER BY sms_received
        """
    ).df()
    results["clean_df"] = con.execute("SELECT * FROM clean_appointments").df()
    con.close()
    return results


def run_chi2_test(df: pd.DataFrame, group_col: str) -> tuple[float, float]:
    """Run Pearson chi-square test of independence against is_no_show."""
    contingency = pd.crosstab(df[group_col], df["is_no_show"])
    chi2, p_val, _, _ = chi2_contingency(contingency)
    return float(chi2), float(p_val)


def configure_plot_style() -> None:
    """Set clean, readable matplotlib styling."""
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#D0D7DE",
            "axes.linewidth": 0.8,
            "axes.grid": True,
            "grid.color": "#EAECEF",
            "grid.linestyle": "--",
            "grid.linewidth": 0.7,
            "font.size": 10,
            "axes.titlesize": 13,
            "axes.titleweight": "bold",
            "axes.labelsize": 10.5,
        }
    )


def plot_lead_time(df_lead: pd.DataFrame, baseline_rate: float) -> None:
    """Chart 1: No-show rate & appointment volume by booking lead-time bucket."""
    labels = [lbl.split(". ", 1)[1] for lbl in df_lead["lead_time_bucket"]]
    rates = df_lead["no_show_rate_pct"]
    counts = df_lead["appointments"]

    fig, ax1 = plt.subplots(figsize=(9.5, 5.2))
    bars = ax1.bar(
        labels,
        rates,
        color=["#2B7BBA" if r < baseline_rate else "#D95F02" for r in rates],
        width=0.58,
        zorder=3,
    )
    ax1.axhline(
        baseline_rate,
        color="#4A5568",
        linestyle="--",
        linewidth=1.3,
        label=f"Clinic Baseline ({baseline_rate:.2f}%)",
        zorder=4,
    )

    for bar, rate, count in zip(bars, rates, counts):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.8,
            f"{rate:.1f}%\n(n={count:,})",
            ha="center",
            va="bottom",
            fontsize=8.8,
            fontweight="bold",
            color="#1F2937",
        )

    ax1.set_ylim(0, max(rates) * 1.24)
    ax1.set_ylabel("No-Show Rate (%)")
    ax1.set_xlabel("Booking Lead Time (Appointment Date - Scheduled Date)")
    ax1.set_title(
        "No-Show Rate Increases Nearly 7x From Same-Day to 31+ Day Bookings",
        pad=14,
    )
    ax1.legend(loc="upper left", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_noshow_by_lead_time.png", dpi=200)
    plt.close(fig)


def plot_sms_paradox(df_sms_strat: pd.DataFrame, df_sms_naive: pd.DataFrame) -> None:
    """Chart 2: Naive SMS view vs. Stratified SMS effect by lead-time bucket."""
    fig, (ax_left, ax_right) = plt.subplots(
        1, 2, figsize=(12.2, 5.0), gridspec_kw={"width_ratios": [1, 2.2]}
    )

    # Left panel: Naive overall comparison (misleading Simpson's Paradox)
    naive_labels = ["No SMS\n(Includes Same-Day)", "SMS Received\n(Wait >= 1 Day)"]
    naive_rates = df_sms_naive["no_show_rate_pct"].tolist()
    bars_l = ax_left.bar(
        naive_labels, naive_rates, color=["#64748B", "#E15759"], width=0.5, zorder=3
    )
    for bar, rate in zip(bars_l, naive_rates):
        ax_left.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.7,
            f"{rate:.1f}%",
            ha="center",
            va="bottom",
            fontweight="bold",
        )
    ax_left.set_ylim(0, 43)
    ax_left.set_ylabel("No-Show Rate (%)")
    ax_left.set_title("Naive View (Misleading)\nSMS Looks Worse Overall", pad=10)
    ax_left.spines["top"].set_visible(False)
    ax_left.spines["right"].set_visible(False)

    # Right panel: Stratified by lead-time buckets (excluding Same Day where SMS = 0)
    sub = df_sms_strat[df_sms_strat["lead_time_bucket"] != "0. Same Day"].copy()
    pivot = sub.pivot(
        index="lead_time_bucket", columns="sms_received", values="no_show_rate_pct"
    ).sort_index()
    buckets = [b.split(". ", 1)[1] for b in pivot.index]
    x = range(len(buckets))
    w = 0.36

    bars_no = ax_right.bar(
        [i - w / 2 for i in x],
        pivot[0],
        width=w,
        color="#94A3B8",
        label="No SMS",
        zorder=3,
    )
    bars_yes = ax_right.bar(
        [i + w / 2 for i in x],
        pivot[1],
        width=w,
        color="#2B7BBA",
        label="SMS Received",
        zorder=3,
    )

    for bars in (bars_no, bars_yes):
        for bar in bars:
            val = bar.get_height()
            if pd.notna(val):
                ax_right.text(
                    bar.get_x() + bar.get_width() / 2,
                    val + 0.6,
                    f"{val:.1f}%",
                    ha="center",
                    va="bottom",
                    fontsize=8.5,
                    fontweight="bold",
                )

    ax_right.set_xticks(list(x))
    ax_right.set_xticklabels(buckets)
    ax_right.set_ylim(0, 43)
    ax_right.set_title(
        "Stratified by Lead Time (Simpson's Paradox Resolved)\n"
        "SMS Cuts No-Shows by 3-7 pp on 4+ Day Bookings",
        pad=10,
    )
    ax_right.legend(loc="upper left", frameon=True)
    ax_right.spines["top"].set_visible(False)
    ax_right.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_sms_paradox_stratified.png", dpi=200)
    plt.close(fig)


def plot_weekday_and_age(
    df_dow: pd.DataFrame, df_age: pd.DataFrame, baseline_rate: float
) -> None:
    """Chart 3: Weekday (Mon-Fri) and Age Group no-show comparisons."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.9))

    # Left: Mon-Fri (note Saturday has n=39, annotated separately)
    mon_fri = df_dow[df_dow["weekday_num"] <= 5].copy()
    bars1 = ax1.bar(
        mon_fri["appointment_weekday"].str[:3],
        mon_fri["no_show_rate_pct"],
        color="#3B82F6",
        width=0.55,
        zorder=3,
    )
    ax1.axhline(
        baseline_rate, color="#4A5568", linestyle="--", linewidth=1.2, zorder=4
    )
    for bar, rate in zip(bars1, mon_fri["no_show_rate_pct"]):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f"{rate:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.85),
            zorder=5,
        )
    ax1.set_ylim(0, 28)
    ax1.set_ylabel("No-Show Rate (%)")
    ax1.set_title("No-Show Rate by Weekday (Mon-Fri)\n(Saturday excluded: n=39)", pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Right: Age Group
    age_labels = [lbl.split(". ", 1)[1] for lbl in df_age["age_group"]]
    age_rates = df_age["no_show_rate_pct"]
    bars2 = ax2.barh(
        age_labels[::-1],
        age_rates.iloc[::-1],
        color=["#D95F02" if r > baseline_rate else "#2B7BBA" for r in age_rates.iloc[::-1]],
        height=0.58,
        zorder=3,
    )
    ax2.axvline(
        baseline_rate,
        color="#4A5568",
        linestyle="--",
        linewidth=1.2,
        label=f"Baseline ({baseline_rate:.2f}%)",
        zorder=4,
    )
    for bar, rate in zip(bars2, age_rates.iloc[::-1]):
        ax2.text(
            bar.get_width() + 0.5,
            bar.get_y() + bar.get_height() / 2,
            f"{rate:.1f}%",
            va="center",
            ha="left",
            fontsize=9,
            fontweight="bold",
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.85),
            zorder=5,
        )
    ax2.set_xlim(0, max(age_rates) * 1.22)
    ax2.set_xlabel("No-Show Rate (%)")
    ax2.set_title("Teens & Young Adults Miss Most Appointments", pad=10)
    ax2.legend(loc="lower right", frameon=True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_weekday_and_age_breakdown.png", dpi=200)
    plt.close(fig)


def plot_neighbourhood_pareto(df_nb: pd.DataFrame) -> None:
    """Chart 4: Top 15 neighbourhoods by no-show volume + cumulative %."""
    fig, ax1 = plt.subplots(figsize=(11.0, 5.4))
    names = df_nb["neighbourhood"].tolist()
    no_shows = df_nb["no_shows"].tolist()
    cum_pct = df_nb["cumulative_no_show_pct"].tolist()

    bars = ax1.bar(names, no_shows, color="#2B7BBA", width=0.62, zorder=3)
    ax1.set_ylabel("Total Missed Appointments (Count)")
    ax1.set_xticks(range(len(names)))
    ax1.set_xticklabels(names, rotation=38, ha="right", fontsize=8.8)

    for bar, val in zip(bars, no_shows):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 18,
            f"{int(round(val)):,}",
            ha="center",
            va="bottom",
            fontsize=7.8,
        )

    ax2 = ax1.twinx()
    ax2.plot(
        range(len(names)),
        cum_pct,
        color="#D95F02",
        marker="o",
        linewidth=2.0,
        markersize=5,
        label="Cumulative % of All No-Shows",
        zorder=5,
    )
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylim(0, max(cum_pct) * 1.25)
    ax2.set_ylabel("Cumulative % of Clinic No-Shows")
    ax2.grid(False)

    ax1.set_title(
        f"Top 15 Neighbourhoods Account for {cum_pct[-1]:.1f}% of All Missed Appointments",
        pad=14,
    )
    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_neighbourhood_pareto.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    clean_df = results["clean_df"]
    baseline_rate = float(results["02_baseline_kpis"]["no_show_rate_pct"].iloc[0])

    # Generate all 4 charts
    plot_lead_time(results["03_noshow_by_lead_time"], baseline_rate)
    plot_sms_paradox(results["04_sms_stratified_by_lead_time"], results["sms_naive"])
    plot_weekday_and_age(
        results["05_noshow_by_weekday"], results["06_noshow_by_age_group"], baseline_rate
    )
    plot_neighbourhood_pareto(results["08_top15_neighbourhoods_pareto"])

    # Statistical significance checks
    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE KPIs ===")
    print(results["02_baseline_kpis"].to_string(index=False))
    print("\n=== LEAD TIME ===")
    print(results["03_noshow_by_lead_time"].to_string(index=False))
    print("\n=== SMS NAIVE VS STRATIFIED ===")
    print(results["sms_naive"].to_string(index=False))
    print(results["04_sms_stratified_by_lead_time"].to_string(index=False))
    print("\n=== WEEKDAY ===")
    print(results["05_noshow_by_weekday"].to_string(index=False))
    print("\n=== AGE GROUP ===")
    print(results["06_noshow_by_age_group"].to_string(index=False))
    print("\n=== RISK FACTORS ===")
    print(results["07_patient_risk_factors"].to_string(index=False))
    print("\n=== TOP 15 NEIGHBOURHOODS PARETO ===")
    print(results["08_top15_neighbourhoods_pareto"].to_string(index=False))

    print("\n=== CHI-SQUARE HYPOTHESIS TESTS ===")
    for col in ("lead_time_bucket", "age_group"):
        chi2, p_val = run_chi2_test(clean_df, col)
        print(f"{col}: chi2={chi2:.2f}, p={p_val:.4e}")

    mon_fri = clean_df[clean_df["weekday_num"] <= 5]
    chi2_w, p_w = run_chi2_test(mon_fri, "appointment_weekday")
    print(f"weekday (Mon-Fri): chi2={chi2_w:.2f}, p={p_w:.4e}")

    for bucket in ("1. 1-3 Days", "2. 4-7 Days", "3. 8-14 Days", "4. 15-30 Days", "5. 31+ Days"):
        sub = clean_df[clean_df["lead_time_bucket"] == bucket]
        if sub["sms_received"].nunique() == 2:
            chi2_s, p_s = run_chi2_test(sub, "sms_received")
            print(f"SMS effect in {bucket}: chi2={chi2_s:.2f}, p={p_s:.4e}")


if __name__ == "__main__":
    main()
