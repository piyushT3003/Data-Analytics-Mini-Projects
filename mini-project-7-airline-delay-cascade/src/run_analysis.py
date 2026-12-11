"""Airline Delay Cascade & Hub Congestion Analysis (U.S. DOT/BTS - Dec 2025).

Executes the DuckDB SQL pipeline from sql/analysis.sql, runs chi-square and
Mann-Whitney U tests, exports CSV summary tables, and generates charts.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = PROJECT_ROOT / "sql" / "analysis.sql"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
CHARTS_DIR = PROJECT_ROOT / "outputs" / "charts"

TABLE_NAMES = [
    "01_data_quality_audit",
    None,  # CREATE OR REPLACE TEMP VIEW flights_clean
    "02_baseline_scorecard",
    "03_delay_cause_attribution",
    "04_hourly_delay_cascade",
    "05_airline_scorecard",
    "06_top15_hubs_congestion",
    "07_top10_worst_days",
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

    results["completed_df"] = con.execute(
        """
        SELECT
            airline_name,
            origin,
            time_block,
            is_arr_delayed15,
            arr_delay_min,
            taxi_out_min
        FROM flights_clean
        WHERE is_completed = 1
        """
    ).df()
    con.close()
    return results


def run_chi2(df: pd.DataFrame, group_col: str, target_col: str) -> tuple[float, float]:
    """Run Pearson chi-square test of independence."""
    contingency = pd.crosstab(df[group_col], df[target_col])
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
            "text.parse_math": False,
        }
    )


def plot_delay_causes(df_causes: pd.DataFrame) -> None:
    """Chart 1: Root-cause attribution of total delay minutes."""
    df_s = df_causes.sort_values("share_of_delay_minutes_pct", ascending=True).copy()
    labels = df_s["delay_cause"].tolist()
    shares = df_s["share_of_delay_minutes_pct"].tolist()
    hours = df_s["total_delay_hours"].tolist()

    top_label = labels[-1]
    top_share = shares[-1]
    top2_share = shares[-1] + shares[-2]

    fig, ax = plt.subplots(figsize=(10.2, 4.8))
    colors = [
        "#D95F02" if "Late Aircraft" in lbl or "Carrier" in lbl else "#2B7BBA"
        for lbl in labels
    ]
    bars = ax.barh(labels, shares, color=colors, height=0.58, zorder=3)

    for bar, pct, hrs in zip(bars, shares, hours):
        ax.text(
            bar.get_width() + 0.8,
            bar.get_y() + bar.get_height() / 2,
            f"{pct:.1f}% ({hrs:,.0f} hrs)",
            va="center",
            ha="left",
            fontsize=9.0,
            fontweight="bold",
        )

    ax.set_xlim(0, max(shares) * 1.32)
    ax.set_xlabel("Share of All Attributed Delay Minutes (%)")
    ax.set_title(
        f"{top_label} ({top_share:.1f}%) + Carrier ({shares[-2]:.1f}%) Drive {top2_share:.1f}% of Delays",
        pad=12,
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_delay_cause_decomposition.png", dpi=200)
    plt.close(fig)


def plot_hourly_cascade(df_hr: pd.DataFrame) -> None:
    """Chart 2: Hour-of-day delay rate (%) & Late Aircraft propagation share (%)."""
    hours = df_hr["dep_hour"].tolist()
    arr_del = df_hr["arr_delay15_rate_pct"].tolist()
    la_share = df_hr["late_aircraft_share_of_delay_pct"].tolist()

    min_rate = min(arr_del)
    max_rate = max(arr_del)

    fig, ax1 = plt.subplots(figsize=(10.8, 5.2))
    l1 = ax1.plot(
        hours,
        arr_del,
        color="#D95F02",
        marker="o",
        linewidth=2.3,
        markersize=5.5,
        label="Arrival Delay >=15 min Rate (%)",
        zorder=4,
    )
    ax1.fill_between(hours, arr_del, color="#D95F02", alpha=0.10, zorder=2)
    ax1.set_xticks(hours)
    ax1.set_xticklabels([f"{int(h):02d}:00" for h in hours], rotation=35, ha="right", fontsize=8.5)
    ax1.set_ylim(0, max(arr_del) * 1.28)
    ax1.set_ylabel("15+ Min Arrival Delay Rate (%)", color="#D95F02")
    ax1.set_xlabel("Scheduled Departure Hour (Local Time)")

    ax2 = ax1.twinx()
    l2 = ax2.plot(
        hours,
        la_share,
        color="#2B7BBA",
        marker="s",
        linestyle="--",
        linewidth=2.0,
        markersize=4.8,
        label="Late Aircraft Share of Delay Minutes (%)",
        zorder=5,
    )
    ax2.set_ylim(0, max(la_share) * 1.28)
    ax2.set_ylabel("Late Aircraft Share of Delay Minutes (%)", color="#2B7BBA")
    ax2.grid(False)

    lines = l1 + l2
    labels = [ln.get_label() for ln in lines]
    ax1.legend(lines, labels, loc="upper left", frameon=True)
    ax1.set_title(
        f"Hourly Delay Cascade: Arrival Delays Climb From {min_rate:.1f}% to {max_rate:.1f}% by Evening",
        pad=12,
    )
    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_hourly_delay_cascade_curve.png", dpi=200)
    plt.close(fig)


def plot_airline_scorecard(df_air: pd.DataFrame, baseline_del: float, baseline_canc: float) -> None:
    """Chart 3: All 14 U.S. airlines compared on Arrival Delay % and Cancellation %."""
    df_s = df_air.sort_values("arr_delay15_rate_pct", ascending=True).copy()
    names = df_s["airline_name"].tolist()
    del_rates = df_s["arr_delay15_rate_pct"].tolist()
    canc_rates = df_s["cancellation_rate_pct"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.8))

    bars1 = ax1.barh(
        names,
        del_rates,
        color=["#D95F02" if r > baseline_del else "#2B7BBA" for r in del_rates],
        height=0.62,
        zorder=3,
    )
    ax1.axvline(
        baseline_del,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"Industry Avg ({baseline_del:.1f}%)",
        zorder=4,
    )
    for bar, val in zip(bars1, del_rates):
        ax1.text(
            bar.get_width() + 0.4,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}%",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
        )
    ax1.set_xlim(0, max(del_rates) * 1.22)
    ax1.set_xlabel("Arrival Delay >=15 Min Rate (%)")
    ax1.set_title("Arrival Delay Rate (%) by Airline", pad=10)
    ax1.legend(loc="lower right", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.barh(names, canc_rates, color="#E15759", height=0.62, zorder=3)
    ax2.axvline(
        baseline_canc,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"Industry Avg ({baseline_canc:.2f}%)",
        zorder=4,
    )
    for bar, val in zip(bars2, canc_rates):
        ax2.text(
            bar.get_width() + 0.06,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.2f}%",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
        )
    ax2.set_xlim(0, max(canc_rates) * 1.25)
    ax2.set_yticks(range(len(names)))
    ax2.set_yticklabels([""] * len(names))
    ax2.set_xlabel("Cancellation Rate (%)")
    ax2.set_title("Cancellation Rate (%) by Airline", pad=10)
    ax2.legend(loc="lower right", frameon=True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_airline_performance_scorecard.png", dpi=200)
    plt.close(fig)


def plot_hub_congestion(df_hubs: pd.DataFrame, baseline_p90_taxi: float) -> None:
    """Chart 4: Top 15 busiest U.S. hubs ranked by Departure Delay % and P90 Taxi-Out."""
    df_s = df_hubs.sort_values("dep_delay15_rate_pct", ascending=True).copy()
    labels = [
        f"{row['origin']} ({int(row['scheduled_departures']):,})"
        for _, row in df_s.iterrows()
    ]
    dep_del = df_s["dep_delay15_rate_pct"].tolist()
    p90_taxi = df_s["p90_taxi_out_min"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.8))

    bars1 = ax1.barh(labels, dep_del, color="#D95F02", height=0.62, zorder=3)
    for bar, val in zip(bars1, dep_del):
        ax1.text(
            bar.get_width() + 0.4,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}%",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
        )
    ax1.set_xlim(0, max(dep_del) * 1.22)
    ax1.set_xlabel("Departure Delay >=15 Min Rate (%)")
    ax1.set_title("Departure Delay Rate at Top 15 Hubs", pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.barh(
        labels,
        p90_taxi,
        color=["#E15759" if t > baseline_p90_taxi else "#2B7BBA" for t in p90_taxi],
        height=0.62,
        zorder=3,
    )
    ax2.axvline(
        baseline_p90_taxi,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"National P90 ({baseline_p90_taxi:.1f}m)",
        zorder=4,
    )
    for bar, val in zip(bars2, p90_taxi):
        ax2.text(
            bar.get_width() + 0.5,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.0f}m",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
        )
    ax2.set_xlim(0, max(p90_taxi) * 1.20)
    ax2.set_yticks(range(len(labels)))
    ax2.set_yticklabels([""] * len(labels))
    ax2.set_xlabel("90th Percentile Taxi-Out Time (Minutes)")
    ax2.set_title("Runway Surface Congestion (P90 Taxi-Out)", pad=10)
    ax2.legend(loc="lower right", frameon=True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_top15_hubs_congestion_taxiout.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    comp_df = results["completed_df"]
    kpi = results["02_baseline_scorecard"].iloc[0]

    plot_delay_causes(results["03_delay_cause_attribution"])
    plot_hourly_cascade(results["04_hourly_delay_cascade"])
    plot_airline_scorecard(
        results["05_airline_scorecard"],
        float(kpi["arr_delay15_rate_pct"]),
        float(kpi["cancellation_rate_pct"]),
    )
    plot_hub_congestion(
        results["06_top15_hubs_congestion"], float(kpi["p90_taxi_out_min"])
    )

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE SCORECARD ===")
    print(results["02_baseline_scorecard"].to_string(index=False))
    print("\n=== DELAY CAUSE ATTRIBUTION ===")
    print(results["03_delay_cause_attribution"].to_string(index=False))
    print("\n=== HOURLY DELAY CASCADE ===")
    print(results["04_hourly_delay_cascade"].to_string(index=False))
    print("\n=== AIRLINE SCORECARD ===")
    print(results["05_airline_scorecard"].to_string(index=False))
    print("\n=== TOP 15 HUBS CONGESTION ===")
    print(results["06_top15_hubs_congestion"].to_string(index=False))
    print("\n=== TOP 10 WORST DISRUPTION DAYS ===")
    print(results["07_top10_worst_days"].to_string(index=False))

    print("\n=== STATISTICAL HYPOTHESIS TESTS ===")
    for col in ("time_block", "airline_name"):
        chi2, p_val = run_chi2(comp_df, col, "is_arr_delayed15")
        print(f"{col} vs is_arr_delayed15 (chi2): chi2={chi2:.2f}, p={p_val:.4e}")

    top_hubs = results["06_top15_hubs_congestion"]["origin"].tolist()
    hub_sub = comp_df[comp_df["origin"].isin(top_hubs)]
    chi2_h, p_h = run_chi2(hub_sub, "origin", "is_arr_delayed15")
    print(f"top15_hubs vs is_arr_delayed15 (chi2): chi2={chi2_h:.2f}, p={p_h:.4e}")

    early = comp_df[comp_df["time_block"] == "1. Early Morning (05-08)"]
    evening = comp_df[comp_df["time_block"] == "5. Evening (18-20)"]
    for metric in ("arr_delay_min", "taxi_out_min"):
        u_stat, p_val = mannwhitneyu(
            evening[metric].dropna(), early[metric].dropna(), alternative="two-sided"
        )
        print(f"{metric} (Evening 18-20 vs Early 05-08, Mann-Whitney U): U={u_stat:.0f}, p={p_val:.4e}")


if __name__ == "__main__":
    main()
