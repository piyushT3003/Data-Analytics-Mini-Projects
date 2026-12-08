"""City 311 Service Request SLA & Backlog Check (Austin, TX - Oct 2026).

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
    None,  # CREATE OR REPLACE TEMP VIEW sr_clean
    "02_baseline_kpis",
    "03_department_sla_performance",
    "04_top15_sla_breach_pareto",
    "05_open_chronic_backlog",
    "06_council_district_equity",
    "07_intake_channel_duplicates",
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

    results["clean_df"] = con.execute("SELECT * FROM sr_clean").df()
    results["raw_intake_df"] = con.execute(
        """
        SELECT
            TRIM(sr_method_received_desc) AS intake_channel,
            CASE WHEN TRIM(sr_status_desc) LIKE 'Duplicate%' THEN 1 ELSE 0 END AS is_duplicate
        FROM read_csv_auto('data/raw/austin_311_oct2026.csv', header = true)
        """
    ).df()
    con.close()
    return results


def run_chi2(df: pd.DataFrame, group_col: str, target_col: str) -> tuple[float, float]:
    """Run Pearson chi-square test of independence."""
    contingency = pd.crosstab(df[group_col], df[target_col])
    chi2, p_val, _, _ = chi2_contingency(contingency)
    return float(chi2), float(p_val)


def shorten_label(text: str, max_len: int = 34) -> str:
    """Shorten long municipal service labels cleanly."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3].rstrip() + "..."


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


def plot_department_sla(df_dept: pd.DataFrame, baseline_sla: float) -> None:
    """Chart 1: 72-hour SLA compliance rate across departments (>= 50 requests)."""
    df_sorted = df_dept.sort_values("sla_72h_compliance_pct", ascending=True).copy()
    labels = [
        shorten_label(d.replace("Austin ", ""), 28) for d in df_sorted["department"]
    ]
    rates = df_sorted["sla_72h_compliance_pct"].tolist()
    counts = df_sorted["total_requests"].tolist()

    fig, ax = plt.subplots(figsize=(10.6, 5.6))
    colors = ["#D95F02" if r < baseline_sla else "#2B7BBA" for r in rates]
    bars = ax.barh(labels, rates, color=colors, height=0.62, zorder=3)
    ax.axvline(
        baseline_sla,
        color="#374151",
        linestyle="--",
        linewidth=1.3,
        label=f"Citywide SLA Avg ({baseline_sla:.1f}%)",
        zorder=4,
    )

    for bar, rate, cnt in zip(bars, rates, counts):
        ax.text(
            bar.get_width() + 1.0,
            bar.get_y() + bar.get_height() / 2,
            f"{rate:.1f}% (n={int(cnt):,})",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
            bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.85),
            zorder=5,
        )

    ax.set_xlim(0, 118)
    ax.set_xlabel("72-Hour SLA Compliance Rate (%)")
    ax.set_title(
        "72-Hour SLA Compliance Varies Sharply Across City Departments", pad=12
    )
    ax.legend(loc="lower right", frameon=True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_department_sla_vs_volume.png", dpi=200)
    plt.close(fig)


def plot_breach_pareto(df_pareto: pd.DataFrame) -> None:
    """Chart 2: Top 15 request types driving 72h SLA breaches + cumulative %."""
    names = [shorten_label(s, 30) for s in df_pareto["sr_type"]]
    breaches = df_pareto["sla_72h_breaches"].tolist()
    cum_pct = df_pareto["cumulative_breach_pct"].tolist()

    fig, ax1 = plt.subplots(figsize=(11.6, 5.8))
    bars = ax1.bar(range(len(names)), breaches, color="#E15759", width=0.62, zorder=3)
    ax1.set_ylabel("Requests Breaching 72-Hour SLA (Count)")
    ax1.set_xticks(range(len(names)))
    ax1.set_xticklabels(names, rotation=38, ha="right", fontsize=8.3)
    ax1.set_ylim(0, max(breaches) * 1.18)

    for bar, val in zip(bars, breaches):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(breaches) * 0.015,
            f"{int(round(val)):,}",
            ha="center",
            va="bottom",
            fontsize=8.0,
            fontweight="bold",
        )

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
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylim(0, max(cum_pct) * 1.22)
    ax2.set_ylabel("Cumulative % of All SLA Breaches")
    ax2.grid(False)

    ax1.set_title(
        f"Top 15 Request Types Account for {cum_pct[-1]:.1f}% of All 72-Hour SLA Breaches",
        pad=14,
    )
    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_top15_sla_breach_pareto.png", dpi=200)
    plt.close(fig)


def plot_open_backlog(df_dept: pd.DataFrame) -> None:
    """Chart 3: Chronic open backlog (37+ days unresolved) by department."""
    backlog = (
        df_dept[df_dept["open_backlog"] > 0]
        .sort_values("open_backlog", ascending=True)
        .copy()
    )
    labels = [
        shorten_label(d.replace("Austin ", ""), 28) for d in backlog["department"]
    ]
    counts = backlog["open_backlog"].tolist()
    shares = backlog["share_of_open_backlog_pct"].tolist()

    fig, ax = plt.subplots(figsize=(10.2, 4.9))
    bars = ax.barh(labels, counts, color="#D95F02", height=0.58, zorder=3)
    for bar, cnt, pct in zip(bars, counts, shares):
        ax.text(
            bar.get_width() + max(counts) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{int(round(cnt)):,} ({pct:.1f}%)",
            va="center",
            ha="left",
            fontsize=8.8,
            fontweight="bold",
        )

    ax.set_xlim(0, max(counts) * 1.24)
    ax.set_xlabel("Still-Open October 2026 Tickets (37+ Days Unresolved)")
    ax.set_title(
        "Chronic Open Backlog Concentrated in Top Operating Departments", pad=12
    )
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_open_backlog_by_department.png", dpi=200)
    plt.close(fig)


def plot_district_equity(df_dist: pd.DataFrame, baseline_sla: float) -> None:
    """Chart 4: Council Districts 1-10 request volume vs. 72h SLA compliance."""
    sub = df_dist[df_dist["district_sort"] <= 10].copy()
    labels = [f"D{int(d)}" for d in sub["district_sort"]]
    volumes = sub["total_requests"].tolist()
    rates = sub["sla_72h_compliance_pct"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8))

    bars1 = ax1.bar(labels, volumes, color="#64748B", width=0.58, zorder=3)
    for bar, val in zip(bars1, volumes):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max(volumes) * 0.015,
            f"{int(val):,}",
            ha="center",
            va="bottom",
            fontsize=8.2,
            fontweight="bold",
        )
    ax1.set_ylim(0, max(volumes) * 1.18)
    ax1.set_ylabel("Unique Operational Requests (Oct 2026)")
    ax1.set_title("311 Request Volume by Council District", pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.bar(
        labels,
        rates,
        color=["#D95F02" if r < baseline_sla else "#2B7BBA" for r in rates],
        width=0.58,
        zorder=3,
    )
    ax2.axhline(
        baseline_sla,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"City Avg ({baseline_sla:.1f}%)",
        zorder=4,
    )
    for bar, val in zip(bars2, rates):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 1.1,
            f"{val:.1f}%",
            ha="center",
            va="bottom",
            fontsize=8.2,
            fontweight="bold",
            bbox=dict(facecolor="white", edgecolor="none", pad=0.8, alpha=0.85),
            zorder=5,
        )
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("72-Hour SLA Compliance (%)")
    ax2.set_title("72-Hour SLA Compliance Across Districts", pad=10)
    ax2.legend(loc="lower right", frameon=True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_council_district_equity.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    clean_df = results["clean_df"]
    raw_intake_df = results["raw_intake_df"]
    baseline_sla = float(results["02_baseline_kpis"]["sla_72h_compliance_pct"].iloc[0])

    plot_department_sla(results["03_department_sla_performance"], baseline_sla)
    plot_breach_pareto(results["04_top15_sla_breach_pareto"])
    plot_open_backlog(results["03_department_sla_performance"])
    plot_district_equity(results["06_council_district_equity"], baseline_sla)

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== BASELINE KPIs ===")
    print(results["02_baseline_kpis"].to_string(index=False))
    print("\n=== DEPARTMENT SLA PERFORMANCE ===")
    print(results["03_department_sla_performance"].to_string(index=False))
    print("\n=== TOP 15 SLA BREACH PARETO ===")
    print(results["04_top15_sla_breach_pareto"].to_string(index=False))
    print("\n=== CHRONIC OPEN BACKLOG ===")
    print(results["05_open_chronic_backlog"].to_string(index=False))
    print("\n=== COUNCIL DISTRICT EQUITY ===")
    print(results["06_council_district_equity"].to_string(index=False))
    print("\n=== INTAKE CHANNEL DUPLICATES ===")
    print(results["07_intake_channel_duplicates"].to_string(index=False))

    print("\n=== CHI-SQUARE HYPOTHESIS TESTS ===")
    top_depts = results["03_department_sla_performance"]["department"].tolist()
    dept_sub = clean_df[clean_df["department"].isin(top_depts)]
    chi2_d, p_d = run_chi2(dept_sub, "department", "met_sla_72h")
    print(f"department vs met_sla_72h: chi2={chi2_d:.2f}, p={p_d:.4e}")

    dist_sub = clean_df[clean_df["council_district"].notna()]
    chi2_c, p_c = run_chi2(dist_sub, "council_district", "met_sla_72h")
    print(f"council_district (1-10) vs met_sla_72h: chi2={chi2_c:.2f}, p={p_c:.4e}")

    top_channels = results["07_intake_channel_duplicates"]["intake_channel"].tolist()
    ch_sub = raw_intake_df[raw_intake_df["intake_channel"].isin(top_channels)]
    chi2_i, p_i = run_chi2(ch_sub, "intake_channel", "is_duplicate")
    print(f"intake_channel vs is_duplicate: chi2={chi2_i:.2f}, p={p_i:.4e}")


if __name__ == "__main__":
    main()
