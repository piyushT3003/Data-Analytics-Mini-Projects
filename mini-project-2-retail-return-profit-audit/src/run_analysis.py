"""Retail Return Rate & Profit-Bleed Audit.

Executes the DuckDB SQL pipeline from sql/analysis.sql, runs chi-square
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
    None,  # CREATE OR REPLACE TEMP VIEW orders_enriched
    "02_baseline_kpis",
    "03_discount_band_impact",
    "04_subcategory_bleed_pareto",
    "05_regional_return_audit",
    "06_top10_states_returned_sales",
    "07_ship_mode_and_segment",
    "08_top10_bleed_products",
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

    results["enriched_lines"] = con.execute("SELECT * FROM orders_enriched").df()
    results["enriched_orders"] = con.execute(
        """
        SELECT
            order_id,
            ANY_VALUE(region) AS region,
            ANY_VALUE(ship_mode) AS ship_mode,
            ANY_VALUE(segment) AS segment,
            MAX(is_returned) AS is_returned
        FROM orders_enriched
        GROUP BY order_id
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
        }
    )


def plot_discount_impact(df_disc: pd.DataFrame) -> None:
    """Chart 1: Profit margin collapse and unprofitable-line % by discount band."""
    labels = [b.split(". ", 1)[1] for b in df_disc["discount_band"]]
    margins = df_disc["profit_margin_pct"]
    unprof = df_disc["pct_lines_unprofitable"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0))

    colors = ["#2B7BBA" if m >= 0 else "#D95F02" for m in margins]
    bars1 = ax1.bar(labels, margins, color=colors, width=0.55, zorder=3)
    ax1.axhline(0, color="#1F2937", linewidth=1.0, zorder=4)
    for bar, val in zip(bars1, margins):
        offset = 2.0 if val >= 0 else -4.5
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            val + offset,
            f"{val:.1f}%",
            ha="center",
            va="bottom" if val >= 0 else "top",
            fontsize=9,
            fontweight="bold",
        )
    ax1.set_ylim(min(margins) * 1.25 - 8, max(margins) * 1.22)
    ax1.set_ylabel("Profit Margin (%)")
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, rotation=18, ha="right", fontsize=8.8)
    ax1.set_title("Profit Margin Turns Negative Above 20% Discount", pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.bar(
        labels,
        unprof,
        color=["#94A3B8" if u < 50 else "#E15759" for u in unprof],
        width=0.55,
        zorder=3,
    )
    for bar, val in zip(bars2, unprof):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.8,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9,
            fontweight="bold",
        )
    ax2.set_ylim(0, 115)
    ax2.set_ylabel("Share of Order Lines Losing Money (%)")
    ax2.set_xticks(range(len(labels)))
    ax2.set_xticklabels(labels, rotation=18, ha="right", fontsize=8.8)
    ax2.set_title("% of Unprofitable Order Lines by Discount Band", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_discount_band_margin_bleed.png", dpi=200)
    plt.close(fig)


def plot_subcategory_pareto(df_sub: pd.DataFrame) -> None:
    """Chart 2: Sub-category gross profit bleed Pareto."""
    df_top = df_sub[df_sub["gross_profit_bleed"] > 0].head(12).copy()
    names = df_top["sub_category"].tolist()
    bleed = df_top["gross_profit_bleed"].tolist()
    cum_pct = df_top["cumulative_bleed_pct"].tolist()

    fig, ax1 = plt.subplots(figsize=(11.2, 5.4))
    bars = ax1.bar(names, bleed, color="#E15759", width=0.60, zorder=3)
    ax1.set_ylabel("Gross Profit Bleed ($ Loss on Negative-Profit Lines)")
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("${x:,.0f}"))
    ax1.set_xticks(range(len(names)))
    ax1.set_xticklabels(names, rotation=32, ha="right", fontsize=9)

    for bar, val in zip(bars, bleed):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 600,
            f"${val:,.0f}",
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold",
        )
    ax1.set_ylim(0, max(bleed) * 1.18)

    ax2 = ax1.twinx()
    ax2.plot(
        range(len(names)),
        cum_pct,
        color="#1F2937",
        marker="o",
        linewidth=2.0,
        markersize=5,
        zorder=5,
    )
    ax2.axhline(80, color="#64748B", linestyle=":", linewidth=1.2)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylim(0, 110)
    ax2.set_ylabel("Cumulative % of Total Profit Bleed")
    ax2.grid(False)

    top4_pct = df_top.iloc[3]["cumulative_bleed_pct"] if len(df_top) >= 4 else cum_pct[-1]
    ax1.set_title(
        f"Top 4 Sub-Categories Account for {top4_pct:.1f}% of All Gross Profit Bleed",
        pad=14,
    )
    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_subcategory_profit_bleed_pareto.png", dpi=200)
    plt.close(fig)


def plot_regional_returns(df_reg: pd.DataFrame, baseline_order_ret: float) -> None:
    """Chart 3: Order-level return rate and returned sales ($) by region."""
    regions = df_reg["region"].tolist()
    rates = df_reg["order_return_rate_pct"].tolist()
    ret_sales = df_reg["returned_sales"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.8, 4.8))

    bars1 = ax1.bar(
        regions,
        rates,
        color=["#D95F02" if r > baseline_order_ret else "#2B7BBA" for r in rates],
        width=0.52,
        zorder=3,
    )
    ax1.axhline(
        baseline_order_ret,
        color="#4A5568",
        linestyle="--",
        linewidth=1.2,
        label=f"National Avg ({baseline_order_ret:.2f}%)",
        zorder=4,
    )
    for bar, rate in zip(bars1, rates):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.3,
            f"{rate:.2f}%",
            ha="center",
            va="bottom",
            fontsize=9.2,
            fontweight="bold",
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.85),
            zorder=5,
        )
    ax1.set_ylim(0, max(rates) * 1.25)
    ax1.set_ylabel("Order-Level Return Rate (%)")
    ax1.set_title("West Region Leads Order Return Rate", pad=10)
    ax1.legend(loc="upper right", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.bar(regions, ret_sales, color="#E15759", width=0.52, zorder=3)
    ax2.yaxis.set_major_formatter(mtick.StrMethodFormatter("${x:,.0f}"))
    for bar, val in zip(bars2, ret_sales):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1800,
            f"${val:,.0f}",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )
    ax2.set_ylim(0, max(ret_sales) * 1.22)
    ax2.set_ylabel("Returned Sales Volume ($)")
    ax2.set_title("Total Returned Sales ($) by Region", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_regional_return_rate_audit.png", dpi=200)
    plt.close(fig)


def plot_subcategory_quadrant(df_sub: pd.DataFrame, avg_ret: float, avg_margin: float) -> None:
    """Chart 4: Sub-category return rate vs. profit margin quadrant."""
    from matplotlib.lines import Line2D

    fig, ax = plt.subplots(figsize=(10.8, 6.2))
    cat_colors = {
        "Furniture": "#D95F02",
        "Office Supplies": "#2B7BBA",
        "Technology": "#1B9E77",
    }

    for cat, grp in df_sub.groupby("category"):
        ax.scatter(
            grp["line_return_rate_pct"],
            grp["profit_margin_pct"],
            s=grp["total_sales"] / 450.0,
            color=cat_colors.get(cat, "#64748B"),
            alpha=0.78,
            edgecolors="#1F2937",
            linewidth=0.8,
            zorder=4,
        )

    ax.axvline(avg_ret, color="#64748B", linestyle="--", linewidth=1.1, zorder=2)
    ax.axhline(avg_margin, color="#64748B", linestyle="--", linewidth=1.1, zorder=2)
    ax.axhline(0, color="#DC2626", linestyle=":", linewidth=1.0, zorder=2)

    custom_offsets = {
        "Phones": (-42, -16),
        "Binders": (10, 6),
        "Appliances": (-22, 12),
        "Machines": (-56, 12),
        "Chairs": (12, -4),
        "Tables": (10, 4),
    }
    for _, row in df_sub.iterrows():
        sub = row["sub_category"]
        dx, dy = custom_offsets.get(sub, (7, 4))
        ax.annotate(
            sub,
            (row["line_return_rate_pct"], row["profit_margin_pct"]),
            textcoords="offset points",
            xytext=(dx, dy),
            fontsize=8.4,
            color="#1F2937",
        )

    legend_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="w",
            label=cat,
            markerfacecolor=color,
            markeredgecolor="#1F2937",
            markersize=9,
        )
        for cat, color in cat_colors.items()
    ]
    ax.set_xlim(4.8, 11.7)
    ax.set_xlabel("Order-Line Return Rate (%)")
    ax.set_ylabel("Net Profit Margin (%)")
    ax.set_title(
        "Sub-Category Margin vs. Return Risk (Bubble Size = Total Sales)",
        pad=12,
    )
    ax.legend(handles=legend_handles, title="Category", loc="lower left", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_subcategory_return_vs_margin_quadrant.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    lines_df = results["enriched_lines"]
    orders_df = results["enriched_orders"]
    kpi = results["02_baseline_kpis"].iloc[0]

    plot_discount_impact(results["03_discount_band_impact"])
    plot_subcategory_pareto(results["04_subcategory_bleed_pareto"])
    plot_regional_returns(
        results["05_regional_return_audit"], float(kpi["order_return_rate_pct"])
    )
    plot_subcategory_quadrant(
        results["04_subcategory_bleed_pareto"],
        float(kpi["line_return_rate_pct"]),
        float(kpi["profit_margin_pct"]),
    )

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE KPIs ===")
    print(results["02_baseline_kpis"].to_string(index=False))
    print("\n=== DISCOUNT BAND IMPACT ===")
    print(results["03_discount_band_impact"].to_string(index=False))
    print("\n=== SUB-CATEGORY BLEED PARETO ===")
    print(results["04_subcategory_bleed_pareto"].to_string(index=False))
    print("\n=== REGIONAL RETURN AUDIT ===")
    print(results["05_regional_return_audit"].to_string(index=False))
    print("\n=== TOP 10 STATES BY RETURNED SALES ===")
    print(results["06_top10_states_returned_sales"].to_string(index=False))
    print("\n=== SHIP MODE & SEGMENT ===")
    print(results["07_ship_mode_and_segment"].to_string(index=False))
    print("\n=== TOP 10 BLEED PRODUCTS ===")
    print(results["08_top10_bleed_products"].to_string(index=False))

    print("\n=== CHI-SQUARE HYPOTHESIS TESTS ===")
    for label, df_t, col, tgt in (
        ("region vs returned (order-level)", orders_df, "region", "is_returned"),
        ("ship_mode vs returned (order-level)", orders_df, "ship_mode", "is_returned"),
        ("segment vs returned (order-level)", orders_df, "segment", "is_returned"),
        ("discount_band vs unprofitable (line-level)", lines_df, "discount_band", "is_loss_line"),
        ("discount_band vs returned (line-level)", lines_df, "discount_band", "is_returned"),
    ):
        chi2, p_val = run_chi2(df_t, col, tgt)
        print(f"{label}: chi2={chi2:.2f}, p={p_val:.4e}")


if __name__ == "__main__":
    main()
