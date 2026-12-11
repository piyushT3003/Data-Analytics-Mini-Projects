"""E-Commerce Delivery SLA & Logistics Bottleneck Audit (Olist Brazil).

Executes the DuckDB SQL pipeline from sql/analysis.sql, runs chi-square and
Mann-Whitney U tests, exports CSV summary tables, and generates charts.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = PROJECT_ROOT / "sql" / "analysis.sql"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
CHARTS_DIR = PROJECT_ROOT / "outputs" / "charts"

TABLE_NAMES = [
    "01_data_quality_audit",
    None,  # CREATE OR REPLACE TEMP VIEW orders_logistics
    "02_baseline_scorecard",
    "03_lateness_vs_reviews",
    "04_seller_vs_carrier_matrix",
    "05_top15_destination_states",
    "06_top15_worst_shipping_lanes",
    "07_top12_categories_pareto",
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

    results["clean_df"] = con.execute("SELECT * FROM orders_logistics").df()
    con.close()
    return results


def run_chi2(df: pd.DataFrame, col_a: str, col_b: str) -> tuple[float, float]:
    """Run Pearson chi-square test of independence."""
    contingency = pd.crosstab(df[col_a], df[col_b])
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


def plot_lateness_vs_reviews(df_lat: pd.DataFrame) -> None:
    """Chart 1: Customer review score & 1-2 star complaint collapse by delay."""
    labels = [b.split(". ", 1)[1] for b in df_lat["lateness_bucket"]]
    avg_scores = df_lat["avg_review_score"].tolist()
    low_pcts = df_lat["pct_1_to_2_star_reviews"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0))

    bars1 = ax1.bar(
        range(len(labels)),
        avg_scores,
        color=["#2B7BBA" if i == 0 else "#D95F02" for i in range(len(labels))],
        width=0.56,
        zorder=3,
    )
    for bar, val in zip(bars1, avg_scores):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.10,
            f"{val:.2f}",
            ha="center",
            va="bottom",
            fontsize=9.2,
            fontweight="bold",
        )
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, rotation=18, ha="right", fontsize=8.8)
    ax1.set_ylim(0, 5.3)
    ax1.set_ylabel("Average Review Score (1-5 Stars)")
    ax1.set_title(
        f"Review Score Drops From {avg_scores[0]:.2f} to {avg_scores[-1]:.2f} Stars",
        pad=10,
    )
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.bar(
        range(len(labels)),
        low_pcts,
        color=["#64748B" if i == 0 else "#E15759" for i in range(len(labels))],
        width=0.56,
        zorder=3,
    )
    for bar, val in zip(bars2, low_pcts):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.5,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9.2,
            fontweight="bold",
        )
    ax2.set_xticks(range(len(labels)))
    ax2.set_xticklabels(labels, rotation=18, ha="right", fontsize=8.8)
    ax2.set_ylim(0, max(low_pcts) * 1.18)
    ax2.set_ylabel("1-2 Star Reviews (%)")
    ax2.set_title(
        f"1-2 Star Complaints Jump From {low_pcts[0]:.1f}% to {low_pcts[-1]:.1f}%",
        pad=10,
    )
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_lateness_vs_review_score.png", dpi=200)
    plt.close(fig)


def plot_seller_vs_carrier(df_mat: pd.DataFrame, clean_df: pd.DataFrame) -> None:
    """Chart 2: Seller handling vs. carrier transit time and cutoff miss effect."""
    ontime = clean_df[clean_df["is_late"] == 0]
    late = clean_df[clean_df["is_late"] == 1]

    seller_med = [
        float(ontime["seller_handling_days"].median()),
        float(late["seller_handling_days"].median()),
    ]
    carrier_med = [
        float(ontime["carrier_transit_days"].median()),
        float(late["carrier_transit_days"].median()),
    ]

    # Compute late rate by seller cutoff status from matrix
    seller_agg = df_mat.groupby("seller_status").apply(
        lambda g: pd.Series(
            {
                "total": g["orders"].sum(),
                "late_pct": 100.0
                * g.loc[g["final_sla_status"] == "Delivered Late", "orders"].sum()
                / g["orders"].sum(),
            }
        ),
        include_groups=False,
    )
    cutoff_order = ["Seller On-Time", "Seller Missed Cutoff"]
    cutoff_rates = [float(seller_agg.loc[k, "late_pct"]) for k in cutoff_order]
    cutoff_counts = [int(seller_agg.loc[k, "total"]) for k in cutoff_order]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.0))

    x = np.arange(2)
    b1 = ax1.bar(x, seller_med, width=0.48, color="#2B7BBA", label="Seller Handling", zorder=3)
    b2 = ax1.bar(
        x,
        carrier_med,
        bottom=seller_med,
        width=0.48,
        color="#D95F02",
        label="Carrier Transit",
        zorder=3,
    )
    for i in range(2):
        tot = seller_med[i] + carrier_med[i]
        ax1.text(
            i,
            seller_med[i] / 2,
            f"{seller_med[i]:.1f}d",
            ha="center",
            va="center",
            color="white",
            fontweight="bold",
            fontsize=9.2,
        )
        ax1.text(
            i,
            seller_med[i] + carrier_med[i] / 2,
            f"{carrier_med[i]:.1f}d",
            ha="center",
            va="center",
            color="white",
            fontweight="bold",
            fontsize=9.2,
        )
        ax1.text(
            i,
            tot + 0.6,
            f"Total: {tot:.1f}d",
            ha="center",
            va="bottom",
            fontweight="bold",
            fontsize=9.2,
        )
    ax1.set_xticks(x)
    ax1.set_xticklabels(["On-Time Orders", "Late Orders"])
    ax1.set_ylim(0, max(seller_med[1] + carrier_med[1], 10) * 1.22)
    ax1.set_ylabel("Median Duration (Days)")
    ax1.set_title("Carrier Transit Drives Most Late-Order Delay", pad=10)
    ax1.legend(loc="upper left", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars_c = ax2.bar(
        range(2),
        cutoff_rates,
        color=["#2B7BBA", "#E15759"],
        width=0.48,
        zorder=3,
    )
    for bar, rate, cnt in zip(bars_c, cutoff_rates, cutoff_counts):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            rate + 0.7,
            f"{rate:.1f}%\n(n={cnt:,})",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )
    ax2.set_xticks(range(2))
    ax2.set_xticklabels(["Seller Met Ship Cutoff", "Seller Missed Ship Cutoff"])
    ax2.set_ylim(0, max(cutoff_rates) * 1.28)
    ax2.set_ylabel("Final Late Delivery Rate (%)")
    ax2.set_title(
        f"Missing Seller Cutoff Raises Late Risk {cutoff_rates[1] / cutoff_rates[0]:.1f}x",
        pad=10,
    )
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_seller_vs_carrier_bottleneck.png", dpi=200)
    plt.close(fig)


def plot_top15_states(df_st: pd.DataFrame, baseline_late: float) -> None:
    """Chart 3: Top 15 destination states ranked by Late Delivery Rate (%)."""
    df_s = df_st.sort_values("late_rate_pct", ascending=True).copy()
    states = df_s["customer_state"].tolist()
    rates = df_s["late_rate_pct"].tolist()
    orders = df_s["orders"].tolist()

    fig, ax = plt.subplots(figsize=(10.4, 5.6))
    bars = ax.barh(
        states,
        rates,
        color=["#D95F02" if r > baseline_late else "#2B7BBA" for r in rates],
        height=0.62,
        zorder=3,
    )
    ax.axvline(
        baseline_late,
        color="#374151",
        linestyle="--",
        linewidth=1.3,
        label=f"National Avg ({baseline_late:.2f}%)",
        zorder=4,
    )
    for bar, rate, cnt in zip(bars, rates, orders):
        ax.text(
            bar.get_width() + 0.4,
            bar.get_y() + bar.get_height() / 2,
            f"{rate:.1f}% (n={int(cnt):,})",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
            bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.85),
            zorder=5,
        )

    ax.set_xlim(0, max(rates) * 1.32)
    ax.set_xlabel("Late Delivery Rate (%)")
    ax.set_title(
        "Late Delivery Rate Across Top 15 Destination States by Volume",
        pad=12,
    )
    ax.legend(loc="lower right", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_top15_states_delivery_sla.png", dpi=200)
    plt.close(fig)


def plot_worst_lanes(df_lanes: pd.DataFrame, baseline_late: float) -> None:
    """Chart 4: Top 15 worst inter-state shipping lanes (min 250 orders)."""
    df_s = df_lanes.sort_values("late_rate_pct", ascending=True).copy()
    lanes = df_s["shipping_lane"].tolist()
    rates = df_s["late_rate_pct"].tolist()
    carrier_d = df_s["median_carrier_days"].tolist()
    prom_d = df_s["median_promised_days"].tolist()

    fig, ax = plt.subplots(figsize=(10.8, 5.8))
    bars = ax.barh(lanes, rates, color="#E15759", height=0.62, zorder=3)
    ax.axvline(
        baseline_late,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"National Avg ({baseline_late:.2f}%)",
        zorder=4,
    )
    for bar, rate, cd, pd_ in zip(bars, rates, carrier_d, prom_d):
        ax.text(
            bar.get_width() + 0.4,
            bar.get_y() + bar.get_height() / 2,
            f"{rate:.1f}%  (transit {cd:.0f}d vs promised {pd_:.0f}d)",
            va="center",
            ha="left",
            fontsize=8.3,
            fontweight="bold",
        )

    ax.set_xlim(0, max(rates) * 1.52)
    ax.set_xlabel("Late Delivery Rate (%)")
    ax.set_title(
        "Top 15 Worst Shipping Lanes (Min 250 Orders): Northeast & RJ Corridors Lag",
        pad=12,
    )
    ax.legend(loc="lower right", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_top15_worst_shipping_lanes.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    clean_df = results["clean_df"]
    baseline_late = float(results["02_baseline_scorecard"]["late_rate_pct"].iloc[0])

    plot_lateness_vs_reviews(results["03_lateness_vs_reviews"])
    plot_seller_vs_carrier(results["04_seller_vs_carrier_matrix"], clean_df)
    plot_top15_states(results["05_top15_destination_states"], baseline_late)
    plot_worst_lanes(results["06_top15_worst_shipping_lanes"], baseline_late)

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE SCORECARD ===")
    print(results["02_baseline_scorecard"].to_string(index=False))
    print("\n=== LATENESS VS REVIEWS ===")
    print(results["03_lateness_vs_reviews"].to_string(index=False))
    print("\n=== SELLER VS CARRIER MATRIX ===")
    print(results["04_seller_vs_carrier_matrix"].to_string(index=False))
    print("\n=== TOP 15 DESTINATION STATES ===")
    print(results["05_top15_destination_states"].to_string(index=False))
    print("\n=== TOP 15 WORST SHIPPING LANES ===")
    print(results["06_top15_worst_shipping_lanes"].to_string(index=False))
    print("\n=== TOP 12 CATEGORIES PARETO ===")
    print(results["07_top12_categories_pareto"].to_string(index=False))

    print("\n=== STATISTICAL HYPOTHESIS TESTS ===")
    rev_df = clean_df[clean_df["avg_review_score"].notna()]
    chi2_r, p_r = run_chi2(rev_df, "is_late", "is_low_review")
    print(f"is_late vs is_low_review (chi2): chi2={chi2_r:.2f}, p={p_r:.4e}")

    chi2_s, p_s = run_chi2(clean_df, "seller_missed_cutoff", "is_late")
    print(f"seller_missed_cutoff vs is_late (chi2): chi2={chi2_s:.2f}, p={p_s:.4e}")

    top_states = results["05_top15_destination_states"]["customer_state"].tolist()
    st_sub = clean_df[clean_df["customer_state"].isin(top_states)]
    chi2_st, p_st = run_chi2(st_sub, "customer_state", "is_late")
    print(f"top15 customer_state vs is_late (chi2): chi2={chi2_st:.2f}, p={p_st:.4e}")

    for col in ("avg_review_score", "carrier_transit_days", "seller_handling_days"):
        sub = clean_df[clean_df[col].notna()]
        late_vals = sub.loc[sub["is_late"] == 1, col]
        ontime_vals = sub.loc[sub["is_late"] == 0, col]
        u_stat, p_val = mannwhitneyu(late_vals, ontime_vals, alternative="two-sided")
        print(f"{col} (late vs on-time, Mann-Whitney U): U={u_stat:.0f}, p={p_val:.4e}")


if __name__ == "__main__":
    main()
