"""Employee Overtime & Attrition Cost Diagnostic.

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
    None,  # CREATE OR REPLACE TEMP VIEW hr_clean
    "02_baseline_scorecard",
    "03_overtime_by_department",
    "04_job_role_attrition_cost",
    "05_overtime_income_matrix",
    "06_structural_drivers",
    "07_overtime_cost_attribution",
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

    results["clean_df"] = con.execute("SELECT * FROM hr_clean").df()
    con.close()
    return results


def run_chi2(df: pd.DataFrame, group_col: str) -> tuple[float, float]:
    """Run Pearson chi-square test of independence against is_attrited."""
    contingency = pd.crosstab(df[group_col], df["is_attrited"])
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


def plot_overtime_department(df_ot_dept: pd.DataFrame, df_ot_overall: pd.DataFrame) -> None:
    """Chart 1: Attrition rate by OverTime status across departments."""
    depts = ["Sales", "Human Resources", "Research & Development"]
    short_depts = ["Sales", "Human Resources", "R&D"]
    piv = df_ot_dept.pivot(
        index="department", columns="over_time", values="attrition_rate_pct"
    ).reindex(depts)

    ot_yes_rate = float(
        df_ot_overall.loc[df_ot_overall["over_time"] == "Yes", "attrition_rate_pct"].iloc[0]
    )
    ot_no_rate = float(
        df_ot_overall.loc[df_ot_overall["over_time"] == "No", "attrition_rate_pct"].iloc[0]
    )
    ratio = ot_yes_rate / ot_no_rate

    x = np.arange(len(depts))
    w = 0.35
    fig, ax = plt.subplots(figsize=(9.6, 5.0))

    b_no = ax.bar(
        x - w / 2, piv["No"], width=w, color="#2B7BBA", label="No Overtime", zorder=3
    )
    b_yes = ax.bar(
        x + w / 2, piv["Yes"], width=w, color="#D95F02", label="Works Overtime", zorder=3
    )

    for bars in (b_no, b_yes):
        for bar in bars:
            val = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + 0.8,
                f"{val:.1f}%",
                ha="center",
                va="bottom",
                fontsize=9.2,
                fontweight="bold",
            )

    ax.set_xticks(x)
    ax.set_xticklabels(short_depts)
    ax.set_ylim(0, max(piv["Yes"].max(), piv["No"].max()) * 1.24)
    ax.set_ylabel("Attrition Rate (%)")
    ax.set_title(
        f"Overtime Employees Leave at {ratio:.1f}x the Rate ({ot_yes_rate:.1f}% vs. {ot_no_rate:.1f}%)",
        pad=12,
    )
    ax.legend(loc="upper right", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_overtime_by_department.png", dpi=200)
    plt.close(fig)


def plot_job_role_rate_and_cost(df_role: pd.DataFrame, baseline_attr: float) -> None:
    """Chart 2: Job role attrition rate (%) vs. estimated replacement cost ($)."""
    df_s = df_role.sort_values("attrition_rate_pct", ascending=True).copy()
    roles = df_s["job_role"].tolist()
    rates = df_s["attrition_rate_pct"].tolist()
    costs = df_s["est_replacement_cost"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4))

    bars1 = ax1.barh(
        roles,
        rates,
        color=["#D95F02" if r > baseline_attr else "#2B7BBA" for r in rates],
        height=0.60,
        zorder=3,
    )
    ax1.axvline(
        baseline_attr,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"Company Avg ({baseline_attr:.1f}%)",
        zorder=4,
    )
    for bar, val in zip(bars1, rates):
        ax1.text(
            bar.get_width() + 0.7,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}%",
            va="center",
            ha="left",
            fontsize=8.8,
            fontweight="bold",
        )
    ax1.set_xlim(0, max(rates) * 1.22)
    ax1.set_xlabel("Attrition Rate (%)")
    ax1.set_title("Attrition Rate (%) by Job Role", pad=10)
    ax1.legend(loc="lower right", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.barh(roles, costs, color="#E15759", height=0.60, zorder=3)
    ax2.xaxis.set_major_formatter(mtick.FuncFormatter(lambda val, _: f"${val / 1e6:.1f}M" if val >= 1e6 else (f"${val / 1e3:.0f}K" if val > 0 else "$0")))
    for bar, val in zip(bars2, costs):
        ax2.text(
            bar.get_width() + max(costs) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"${val:,.0f}",
            va="center",
            ha="left",
            fontsize=8.8,
            fontweight="bold",
        )
    ax2.set_xlim(0, max(costs) * 1.26)
    ax2.set_yticks(range(len(roles)))
    ax2.set_yticklabels([""] * len(roles))
    ax2.set_xlabel("Est. Replacement Cost ($ at 0.5x Annual Pay)")
    ax2.set_title("Estimated Replacement Cost ($) by Role", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_job_role_attrition_and_cost.png", dpi=200)
    plt.close(fig)


def plot_overtime_income_heatmap(df_mat: pd.DataFrame) -> None:
    """Chart 3: Compound burnout risk across OverTime x MonthlyIncome Band."""
    ot_order = ["Yes", "No"]
    inc_order = sorted(df_mat["income_band"].unique())

    rate_piv = df_mat.pivot(
        index="over_time", columns="income_band", values="attrition_rate_pct"
    ).reindex(index=ot_order, columns=inc_order)
    cost_piv = df_mat.pivot(
        index="over_time", columns="income_band", values="est_replacement_cost"
    ).reindex(index=ot_order, columns=inc_order)
    cnt_piv = df_mat.pivot(
        index="over_time", columns="income_band", values="employees"
    ).reindex(index=ot_order, columns=inc_order)

    data = rate_piv.to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(10.2, 4.3))
    ax.grid(False)
    im = ax.imshow(data, cmap="YlOrRd", aspect="auto", vmin=0, vmax=55)

    col_labels = [c.split(". ", 1)[1] for c in inc_order]
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["Overtime: Yes", "Overtime: No"])

    for i in range(len(ot_order)):
        for j in range(len(inc_order)):
            val = data[i, j]
            cost = cost_piv.iloc[i, j]
            cnt = int(cnt_piv.iloc[i, j])
            txt_color = "white" if val >= 30 else "#1F2937"
            ax.text(
                j,
                i,
                f"{val:.1f}%\n(${cost:,.0f} cost)\nn={cnt:,}",
                ha="center",
                va="center",
                fontsize=8.8,
                fontweight="bold",
                color=txt_color,
            )

    cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.03)
    cbar.set_label("Attrition Rate (%)")
    ax.set_title(
        f"Overtime + Low Pay (<$3.5k/mo) Triggers {data[0, 0]:.1f}% Attrition",
        pad=12,
    )
    ax.set_xlabel("Monthly Income Band")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_overtime_x_income_heatmap.png", dpi=200)
    plt.close(fig)


def plot_structural_drivers(df_drv: pd.DataFrame, baseline_attr: float) -> None:
    """Chart 4: Attrition rates across Business Travel, Stock Options, and Tenure."""
    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.6))

    panels = [
        (
            "Business Travel",
            ["Non-Travel", "Travel_Rarely", "Travel_Frequently"],
            ["Non-Travel", "Rarely", "Frequently"],
            "Frequent Travel Raises Attrition",
        ),
        (
            "Stock Option Level",
            ["Level 0", "Level 1", "Level 2", "Level 3"],
            ["Level 0", "Level 1", "Level 2", "Level 3"],
            "Zero Equity = Highest Exit Risk",
        ),
        (
            "Tenure Band",
            ["0. 0-2 Yrs", "1. 3-5 Yrs", "2. 6-10 Yrs", "3. 11+ Yrs"],
            ["0-2 Yrs", "3-5 Yrs", "6-10 Yrs", "11+ Yrs"],
            "Early-Tenure Churn Spike",
        ),
    ]

    for ax, (factor, order, labels, title) in zip(axes, panels):
        sub = (
            df_drv[df_drv["factor"] == factor]
            .set_index("segment_val")
            .reindex(order)
        )
        rates = sub["attrition_rate_pct"].tolist()
        bars = ax.bar(
            range(len(labels)),
            rates,
            color=["#D95F02" if r > baseline_attr else "#2B7BBA" for r in rates],
            width=0.56,
            zorder=3,
        )
        ax.axhline(baseline_attr, color="#374151", linestyle="--", linewidth=1.1, zorder=4)
        for bar, val in zip(bars, rates):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + 0.7,
                f"{val:.1f}%",
                ha="center",
                va="bottom",
                fontsize=8.8,
                fontweight="bold",
                bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.85),
                zorder=5,
            )
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, fontsize=8.8)
        ax.set_ylim(0, 36)
        ax.set_title(title, pad=10, fontsize=11.5)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    axes[0].set_ylabel("Attrition Rate (%)")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_structural_drivers_travel_stock_tenure.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    clean_df = results["clean_df"]
    baseline_attr = float(results["02_baseline_scorecard"]["attrition_rate_pct"].iloc[0])

    plot_overtime_department(
        results["03_overtime_by_department"], results["07_overtime_cost_attribution"]
    )
    plot_job_role_rate_and_cost(results["04_job_role_attrition_cost"], baseline_attr)
    plot_overtime_income_heatmap(results["05_overtime_income_matrix"])
    plot_structural_drivers(results["06_structural_drivers"], baseline_attr)

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE SCORECARD ===")
    print(results["02_baseline_scorecard"].to_string(index=False))
    print("\n=== OVERTIME COST ATTRIBUTION ===")
    print(results["07_overtime_cost_attribution"].to_string(index=False))
    print("\n=== OVERTIME x DEPARTMENT ===")
    print(results["03_overtime_by_department"].to_string(index=False))
    print("\n=== JOB ROLE ATTRITION & COST ===")
    print(results["04_job_role_attrition_cost"].to_string(index=False))
    print("\n=== OVERTIME x INCOME MATRIX ===")
    print(results["05_overtime_income_matrix"].to_string(index=False))
    print("\n=== STRUCTURAL DRIVERS ===")
    print(results["06_structural_drivers"].to_string(index=False))

    print("\n=== STATISTICAL HYPOTHESIS TESTS ===")
    for col in (
        "over_time",
        "job_role",
        "department",
        "business_travel",
        "stock_option_level",
        "income_band",
        "tenure_band",
        "work_life_balance",
    ):
        chi2, p_val = run_chi2(clean_df, col)
        print(f"{col} vs is_attrited (chi2): chi2={chi2:.2f}, p={p_val:.4e}")

    for num_col in ("monthly_income", "age", "years_at_company", "distance_from_home"):
        leavers = clean_df.loc[clean_df["is_attrited"] == 1, num_col]
        stayers = clean_df.loc[clean_df["is_attrited"] == 0, num_col]
        u_stat, p_val = mannwhitneyu(leavers, stayers, alternative="two-sided")
        print(f"{num_col} (leavers vs stayers, Mann-Whitney U): U={u_stat:.0f}, p={p_val:.4e}")


if __name__ == "__main__":
    main()
