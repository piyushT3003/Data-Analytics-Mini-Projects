"""Telecom Subscription Churn & Revenue-at-Risk Scorecard.

Executes the DuckDB SQL pipeline from sql/analysis.sql, runs chi-square and
Mann-Whitney U tests, exports CSV summary tables, and generates charts.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, mannwhitneyu


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = PROJECT_ROOT / "sql" / "analysis.sql"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
CHARTS_DIR = PROJECT_ROOT / "outputs" / "charts"

TABLE_NAMES = [
    "01_data_quality_audit",
    None,  # CREATE OR REPLACE TEMP VIEW telco_clean
    "02_baseline_scorecard",
    "03_contract_tenure_matrix",
    "04_payment_method_friction",
    "05_internet_protection_impact",
    "06_household_segments",
    "07_risk_tier_scorecard",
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

    results["clean_df"] = con.execute("SELECT * FROM telco_clean").df()
    con.close()
    return results


def run_chi2(df: pd.DataFrame, group_col: str) -> tuple[float, float]:
    """Run Pearson chi-square test of independence against is_churned."""
    contingency = pd.crosstab(df[group_col], df["is_churned"])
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


def plot_contract_tenure_heatmap(df_mat: pd.DataFrame) -> None:
    """Chart 1: Contract x Tenure cohort churn rate & Churned MRR heatmap."""
    contract_order = ["Month-to-month", "One year", "Two year"]
    tenure_order = sorted(df_mat["tenure_bucket"].unique())

    rate_piv = (
        df_mat.pivot(index="contract", columns="tenure_bucket", values="churn_rate_pct")
        .reindex(index=contract_order, columns=tenure_order)
    )
    mrr_piv = (
        df_mat.pivot(index="contract", columns="tenure_bucket", values="churned_mrr")
        .reindex(index=contract_order, columns=tenure_order)
    )
    cnt_piv = (
        df_mat.pivot(index="contract", columns="tenure_bucket", values="customers")
        .reindex(index=contract_order, columns=tenure_order)
    )

    data = rate_piv.to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(10.6, 4.6))
    ax.grid(False)
    im = ax.imshow(data, cmap="YlOrRd", aspect="auto", vmin=0, vmax=60)

    col_labels = [c.split(". ", 1)[1] for c in tenure_order]
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels)
    ax.set_yticks(range(len(contract_order)))
    ax.set_yticklabels(contract_order)

    for i in range(len(contract_order)):
        for j in range(len(tenure_order)):
            val = data[i, j]
            mrr = mrr_piv.iloc[i, j]
            cnt = int(cnt_piv.iloc[i, j])
            txt_color = "white" if val >= 34 else "#1F2937"
            ax.text(
                j,
                i,
                f"{val:.1f}%\n(${mrr:,.0f}/mo)\nn={cnt:,}",
                ha="center",
                va="center",
                fontsize=8.6,
                fontweight="bold",
                color=txt_color,
            )

    cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.03)
    cbar.set_label("Churn Rate (%)")
    ax.set_title(
        f"Month-to-Month Subscribers in Months 0-6 Have a {data[0, 0]:.1f}% Churn Rate",
        pad=12,
    )
    ax.set_xlabel("Customer Tenure Cohort")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_contract_tenure_churn_heatmap.png", dpi=200)
    plt.close(fig)


def plot_payment_method(df_pay: pd.DataFrame, baseline_churn: float) -> None:
    """Chart 2: Churn rate & Churned MRR by Payment Method."""
    df_s = df_pay.sort_values("churn_rate_pct", ascending=True).copy()
    labels = [p.replace(" (automatic)", "\n(automatic)") for p in df_s["payment_method"]]
    rates = df_s["churn_rate_pct"].tolist()
    mrrs = df_s["churned_mrr"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8))

    bars1 = ax1.barh(
        labels,
        rates,
        color=["#D95F02" if r > baseline_churn else "#2B7BBA" for r in rates],
        height=0.55,
        zorder=3,
    )
    ax1.axvline(
        baseline_churn,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"Baseline ({baseline_churn:.1f}%)",
        zorder=4,
    )
    for bar, val in zip(bars1, rates):
        ax1.text(
            bar.get_width() + 0.8,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}%",
            va="center",
            ha="left",
            fontsize=9.2,
            fontweight="bold",
        )
    ax1.set_xlim(0, max(rates) * 1.22)
    ax1.set_xlabel("Churn Rate (%)")
    ax1.set_title("Electronic Check Churns at ~2.7x Auto-Pay Rate", pad=10)
    ax1.legend(loc="lower right", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.barh(labels, mrrs, color="#E15759", height=0.55, zorder=3)
    ax2.xaxis.set_major_formatter(mtick.StrMethodFormatter("${x:,.0f}"))
    for bar, val in zip(bars2, mrrs):
        ax2.text(
            bar.get_width() + 1800,
            bar.get_y() + bar.get_height() / 2,
            f"${val:,.0f}/mo",
            va="center",
            ha="left",
            fontsize=9.0,
            fontweight="bold",
        )
    ax2.set_xlim(0, max(mrrs) * 1.28)
    ax2.set_xlabel("Monthly Revenue Lost to Churn ($ MRR)")
    ax2.set_title("Churned MRR Concentrated in Electronic Check", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_payment_method_churn_and_mrr.png", dpi=200)
    plt.close(fig)


def plot_internet_and_addons(df_int: pd.DataFrame) -> None:
    """Chart 3: Fiber Optic vs DSL churn by Security/Support protection add-ons."""
    sub = df_int[df_int["internet_service"].isin(["DSL", "Fiber optic"])].copy()
    tiers = [
        "0 Protection Add-ons",
        "1 Protection Add-on",
        "2 Protection Add-ons (Security + Support)",
    ]
    short_tiers = ["0 Add-ons\n(Unprotected)", "1 Add-on\n(Security OR Support)", "2 Add-ons\n(Security + Support)"]
    piv = sub.pivot(
        index="protection_tier", columns="internet_service", values="churn_rate_pct"
    ).reindex(tiers)

    x = np.arange(len(tiers))
    w = 0.35
    fig, ax = plt.subplots(figsize=(9.8, 5.2))

    b_dsl = ax.bar(x - w / 2, piv["DSL"], width=w, color="#2B7BBA", label="DSL", zorder=3)
    b_fib = ax.bar(
        x + w / 2, piv["Fiber optic"], width=w, color="#D95F02", label="Fiber optic", zorder=3
    )

    for bars in (b_dsl, b_fib):
        for bar in bars:
            val = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + 0.9,
                f"{val:.1f}%",
                ha="center",
                va="bottom",
                fontsize=9.0,
                fontweight="bold",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(short_tiers)
    ax.set_ylim(0, 62)
    ax.set_ylabel("Churn Rate (%)")
    ax.set_title(
        "Security & Tech Support Add-Ons Cut Fiber Optic Churn by 74%",
        pad=12,
    )
    ax.legend(title="Internet Tier", loc="upper right", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_internet_and_protection_addons.png", dpi=200)
    plt.close(fig)


def plot_risk_tier_capture(df_risk: pd.DataFrame) -> None:
    """Chart 4: Risk-tier share of customer base vs. share of Churned MRR."""
    labels = [r.split(". ", 1)[1] for r in df_risk["risk_tier"]]
    cust_share = df_risk["share_of_customers_pct"].tolist()
    mrr_share = df_risk["share_of_churned_mrr_pct"].tolist()
    churn_rates = df_risk["churn_rate_pct"].tolist()

    x = np.arange(len(labels))
    w = 0.35
    fig, ax = plt.subplots(figsize=(9.4, 5.0))

    b1 = ax.bar(
        x - w / 2,
        cust_share,
        width=w,
        color="#94A3B8",
        label="% of Total Customer Base",
        zorder=3,
    )
    b2 = ax.bar(
        x + w / 2,
        mrr_share,
        width=w,
        color="#E15759",
        label="% of Churned MRR Captured",
        zorder=3,
    )

    for bar, val in zip(b1, cust_share):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.2,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )
    for bar, val in zip(b2, mrr_share):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            val + 1.2,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )

    tick_labels = [f"{lbl}\n(Churn: {cr:.1f}%)" for lbl, cr in zip(labels, churn_rates)]
    ax.set_xticks(x)
    ax.set_xticklabels(tick_labels)
    ax.set_ylim(0, 102)
    ax.set_ylabel("Share of Total (%)")
    ax.set_title(
        f"High-Risk Tier ({cust_share[0]:.1f}% of Customers) Captures {mrr_share[0]:.1f}% of Churned MRR",
        pad=12,
    )
    ax.legend(loc="upper right", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_risk_tier_mrr_capture.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    clean_df = results["clean_df"]
    baseline_churn = float(results["02_baseline_scorecard"]["churn_rate_pct"].iloc[0])

    plot_contract_tenure_heatmap(results["03_contract_tenure_matrix"])
    plot_payment_method(results["04_payment_method_friction"], baseline_churn)
    plot_internet_and_addons(results["05_internet_protection_impact"])
    plot_risk_tier_capture(results["07_risk_tier_scorecard"])

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE SCORECARD ===")
    print(results["02_baseline_scorecard"].to_string(index=False))
    print("\n=== CONTRACT x TENURE MATRIX ===")
    print(results["03_contract_tenure_matrix"].to_string(index=False))
    print("\n=== PAYMENT METHOD FRICTION ===")
    print(results["04_payment_method_friction"].to_string(index=False))
    print("\n=== INTERNET & PROTECTION ADD-ONS ===")
    print(results["05_internet_protection_impact"].to_string(index=False))
    print("\n=== HOUSEHOLD SEGMENTS ===")
    print(results["06_household_segments"].to_string(index=False))
    print("\n=== RISK TIER SCORECARD ===")
    print(results["07_risk_tier_scorecard"].to_string(index=False))

    print("\n=== STATISTICAL HYPOTHESIS TESTS ===")
    for col in ("contract", "payment_method", "internet_service", "tenure_bucket", "risk_tier"):
        chi2, p_val = run_chi2(clean_df, col)
        print(f"{col} vs is_churned (chi2): chi2={chi2:.2f}, p={p_val:.4e}")

    churned_mrr = clean_df.loc[clean_df["is_churned"] == 1, "monthly_charges"]
    retained_mrr = clean_df.loc[clean_df["is_churned"] == 0, "monthly_charges"]
    u_mrr, p_mrr = mannwhitneyu(churned_mrr, retained_mrr, alternative="two-sided")
    print(f"MonthlyCharges (churned vs retained, Mann-Whitney U): U={u_mrr:.0f}, p={p_mrr:.4e}")

    churned_ten = clean_df.loc[clean_df["is_churned"] == 1, "tenure"]
    retained_ten = clean_df.loc[clean_df["is_churned"] == 0, "tenure"]
    u_ten, p_ten = mannwhitneyu(churned_ten, retained_ten, alternative="two-sided")
    print(f"Tenure (churned vs retained, Mann-Whitney U): U={u_ten:.0f}, p={p_ten:.4e}")


if __name__ == "__main__":
    main()
