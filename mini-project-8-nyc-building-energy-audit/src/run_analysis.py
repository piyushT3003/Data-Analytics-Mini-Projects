"""Municipal Building Energy Waste & Carbon Audit (NYC Local Law 84 - 2025).

Executes the DuckDB SQL pipeline from sql/analysis.sql, runs Kruskal-Wallis,
Mann-Whitney U, and Spearman correlation tests, exports CSVs, and renders charts.
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
from scipy.stats import kruskal, mannwhitneyu, spearmanr


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_PATH = PROJECT_ROOT / "sql" / "analysis.sql"
TABLES_DIR = PROJECT_ROOT / "outputs" / "tables"
CHARTS_DIR = PROJECT_ROOT / "outputs" / "charts"

TABLE_NAMES = [
    "01_data_quality_audit",
    None,  # CREATE OR REPLACE TEMP VIEW buildings_clean
    "02_citywide_baseline_scorecard",
    "03_top12_property_types",
    "04_borough_energy_audit",
    "05_era_and_fuel_mix",
    "06_excess_carbon_pareto_tiers",
    "07_top20_retrofit_shortlist",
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

    results["clean_df"] = con.execute(
        """
        SELECT
            borough,
            property_type,
            building_era,
            electric_share_band,
            year_built,
            site_eui,
            ghg_intensity_kg_sqft,
            electricity_share_pct,
            excess_ghg_tons
        FROM buildings_clean
        """
    ).df()
    con.close()
    return results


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


def shorten_label(text: str, max_len: int = 26) -> str:
    """Shorten long property type labels cleanly."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3].rstrip() + "..."


def plot_property_types(df_pt: pd.DataFrame, city_med_eui: float) -> None:
    """Chart 1: Median Site EUI & Excess GHG across Top 12 property types."""
    df_s = df_pt.sort_values("median_site_eui", ascending=True).copy()
    names = [shorten_label(n, 26) for n in df_s["property_type"]]
    euis = df_s["median_site_eui"].tolist()
    excess_m = (df_s["excess_ghg_tons"] / 1e6).tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.6))

    bars1 = ax1.barh(
        names,
        euis,
        color=["#D95F02" if e > city_med_eui else "#2B7BBA" for e in euis],
        height=0.62,
        zorder=3,
    )
    ax1.axvline(
        city_med_eui,
        color="#374151",
        linestyle="--",
        linewidth=1.2,
        label=f"City Median ({city_med_eui:.1f})",
        zorder=4,
    )
    for bar, val in zip(bars1, euis):
        ax1.text(
            bar.get_width() + 2.0,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
        )
    ax1.set_xlim(0, max(euis) * 1.18)
    ax1.set_xlabel("Median Site EUI (kBtu / sq ft)")
    ax1.set_title("Energy Intensity (Site EUI) by Property Type", pad=10)
    ax1.legend(loc="lower right", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.barh(names, excess_m, color="#E15759", height=0.62, zorder=3)
    for bar, val in zip(bars2, excess_m):
        ax2.text(
            bar.get_width() + max(excess_m) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.2f}M t" if val >= 0.1 else f"{val * 1000:,.0f}K t",
            va="center",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
        )
    ax2.set_xlim(0, max(excess_m) * 1.24)
    ax2.set_yticks(range(len(names)))
    ax2.set_yticklabels([""] * len(names))
    ax2.set_xlabel("Excess GHG Above Peer Median (Million Metric Tons CO2e)")
    ax2.set_title("Total Excess Carbon Waste by Property Type", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_property_type_eui_and_ghg.png", dpi=200)
    plt.close(fig)


def plot_excess_carbon_pareto(df_tiers: pd.DataFrame, clean_df: pd.DataFrame) -> None:
    """Chart 2: Lorenz-style concentration curve of Excess GHG across buildings."""
    vals = np.sort(clean_df["excess_ghg_tons"].to_numpy())[::-1]
    cum_share = 100.0 * np.cumsum(vals) / vals.sum()
    x_pct = 100.0 * np.arange(1, len(vals) + 1) / len(vals)

    # Sample evenly for clean plotting
    idx = np.unique(np.linspace(0, len(vals) - 1, 500, dtype=int))
    top10_share = float(
        df_tiers.loc[df_tiers["tier"] == "Top 10% Worst Buildings", "share_of_excess_ghg_pct"].iloc[0]
    )
    top20_share = float(
        df_tiers.loc[df_tiers["tier"] == "Top 20% Worst Buildings", "share_of_excess_ghg_pct"].iloc[0]
    )

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0))

    ax1.plot(x_pct[idx], cum_share[idx], color="#D95F02", linewidth=2.4, label="Actual NYC Distribution", zorder=4)
    ax1.plot([0, 100], [0, 100], color="#64748B", linestyle="--", linewidth=1.2, label="Uniform Equality Line", zorder=3)
    ax1.axvline(10, color="#1F2937", linestyle=":", linewidth=1.1)
    ax1.scatter([10, 20], [top10_share, top20_share], color="#E15759", s=55, zorder=5)
    ax1.annotate(
        f"Worst 10% = {top10_share:.1f}%",
        (10, top10_share),
        textcoords="offset points",
        xytext=(10, -6),
        fontsize=9.0,
        fontweight="bold",
        color="#1F2937",
    )
    ax1.annotate(
        f"Worst 20% = {top20_share:.1f}%",
        (20, top20_share),
        textcoords="offset points",
        xytext=(10, -10),
        fontsize=9.0,
        fontweight="bold",
        color="#1F2937",
    )
    ax1.set_xlim(0, 100)
    ax1.set_ylim(0, 105)
    ax1.set_xlabel("Cumulative % of Benchmarked NYC Buildings (Worst to Best)")
    ax1.set_ylabel("Cumulative % of Excess GHG Above Peer Median")
    ax1.set_title("Extreme Pareto Concentration of Excess Building Carbon", pad=10)
    ax1.legend(loc="lower right", frameon=True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    tier_labels = [t.replace(" Worst Buildings", "") for t in df_tiers["tier"]]
    tier_shares = df_tiers["share_of_excess_ghg_pct"].tolist()
    tier_cnts = df_tiers["building_count"].tolist()
    bars = ax2.bar(range(len(tier_labels)), tier_shares, color="#E15759", width=0.52, zorder=3)
    for bar, s, cnt in zip(bars, tier_shares, tier_cnts):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            s + 1.5,
            f"{s:.1f}%\n(n={int(cnt):,})",
            ha="center",
            va="bottom",
            fontsize=8.8,
            fontweight="bold",
        )
    ax2.set_xticks(range(len(tier_labels)))
    ax2.set_xticklabels(tier_labels)
    ax2.set_ylim(0, 108)
    ax2.set_ylabel("Share of Citywide Excess GHG (%)")
    ax2.set_title("Worst 10% of Buildings Generate Most Excess Carbon", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_excess_carbon_pareto_concentration.png", dpi=200)
    plt.close(fig)


def plot_borough_audit(df_boro: pd.DataFrame) -> None:
    """Chart 3: Borough median GHG intensity & % underperforming (<50 ENERGY STAR)."""
    df_s = df_boro.sort_values("median_ghg_kg_sqft", ascending=True).copy()
    boros = df_s["borough"].tolist()
    ghg_int = df_s["median_ghg_kg_sqft"].tolist()
    under_pct = df_s["pct_underperforming_lt50"].tolist()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8))

    bars1 = ax1.barh(boros, ghg_int, color="#2B7BBA", height=0.55, zorder=3)
    for bar, val in zip(bars1, ghg_int):
        ax1.text(
            bar.get_width() + 0.10,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.2f}",
            va="center",
            ha="left",
            fontsize=9.2,
            fontweight="bold",
        )
    ax1.set_xlim(0, max(ghg_int) * 1.22)
    ax1.set_xlabel("Median GHG Intensity (kg CO2e / sq ft)")
    ax1.set_title("Median Carbon Intensity by NYC Borough", pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    bars2 = ax2.barh(boros, under_pct, color="#D95F02", height=0.55, zorder=3)
    for bar, val in zip(bars2, under_pct):
        ax2.text(
            bar.get_width() + 0.8,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.1f}%",
            va="center",
            ha="left",
            fontsize=9.2,
            fontweight="bold",
        )
    ax2.set_xlim(0, max(under_pct) * 1.24)
    ax2.set_yticks(range(len(boros)))
    ax2.set_yticklabels([""] * len(boros))
    ax2.set_xlabel("% of Rated Buildings Scoring < 50 ENERGY STAR")
    ax2.set_title("Share of Underperforming Buildings by Borough", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_borough_carbon_and_underperformers.png", dpi=200)
    plt.close(fig)


def plot_era_and_fuel_mix(df_mix: pd.DataFrame) -> None:
    """Chart 4: Building Era and Electricity Share Band vs. Median GHG Intensity."""
    era_df = df_mix[df_mix["dimension"] == "Building Era"].sort_values("segment_val")
    fuel_df = df_mix[df_mix["dimension"] == "Electricity Share Band"].sort_values("segment_val")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 4.9))

    era_labels = [s.split(". ", 1)[1] for s in era_df["segment_val"]]
    era_vals = era_df["median_ghg_kg_sqft"].tolist()
    b1 = ax1.bar(
        range(len(era_labels)),
        era_vals,
        color=["#D95F02" if lbl != "2000+" else "#2B7BBA" for lbl in era_labels],
        width=0.54,
        zorder=3,
    )
    for bar, val in zip(b1, era_vals):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.14,
            f"{val:.2f}",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )
    ax1.set_xticks(range(len(era_labels)))
    ax1.set_xticklabels(era_labels)
    ax1.set_ylim(0, max(era_vals) * 1.24)
    ax1.set_ylabel("Median GHG Intensity (kg CO2e / sq ft)")
    ax1.set_title(f"Post-2000 Buildings Cut Carbon Intensity to {era_vals[-1]:.2f} kg/sqft", pad=10)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    fuel_labels = [
        s.split(". ", 1)[1].replace(" (Fossil-Heavy)", "\n(Fossil-Heavy)")
        for s in fuel_df["segment_val"]
    ]
    fuel_vals = fuel_df["median_ghg_kg_sqft"].tolist()
    b2 = ax2.bar(
        range(len(fuel_labels)),
        fuel_vals,
        color=["#E15759", "#D95F02", "#64748B", "#2B7BBA"][: len(fuel_labels)],
        width=0.54,
        zorder=3,
    )
    for bar, val in zip(b2, fuel_vals):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.14,
            f"{val:.2f}",
            ha="center",
            va="bottom",
            fontsize=9.0,
            fontweight="bold",
        )
    ax2.set_xticks(range(len(fuel_labels)))
    ax2.set_xticklabels(fuel_labels, fontsize=8.8)
    ax2.set_ylim(0, max(fuel_vals) * 1.24)
    ax2.set_ylabel("Median GHG Intensity (kg CO2e / sq ft)")
    ax2.set_title("Fossil-Heavy Heating Drives Higher Carbon Intensity", pad=10)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_era_and_fuel_mix_ghg.png", dpi=200)
    plt.close(fig)


def main() -> None:
    os.chdir(PROJECT_ROOT)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_plot_style()

    results = execute_sql_pipeline(SQL_PATH)
    clean_df = results["clean_df"]
    city_med_eui = float(results["02_citywide_baseline_scorecard"]["median_site_eui"].iloc[0])

    plot_property_types(results["03_top12_property_types"], city_med_eui)
    plot_excess_carbon_pareto(results["06_excess_carbon_pareto_tiers"], clean_df)
    plot_borough_audit(results["04_borough_energy_audit"])
    plot_era_and_fuel_mix(results["05_era_and_fuel_mix"])

    print("=== DATA QUALITY AUDIT ===")
    print(results["01_data_quality_audit"].to_string(index=False))
    print("\n=== CITYWIDE BASELINE SCORECARD ===")
    print(results["02_citywide_baseline_scorecard"].to_string(index=False))
    print("\n=== TOP 12 PROPERTY TYPES ===")
    print(results["03_top12_property_types"].to_string(index=False))
    print("\n=== BOROUGH ENERGY AUDIT ===")
    print(results["04_borough_energy_audit"].to_string(index=False))
    print("\n=== BUILDING ERA & FUEL MIX ===")
    print(results["05_era_and_fuel_mix"].to_string(index=False))
    print("\n=== EXCESS CARBON PARETO TIERS ===")
    print(results["06_excess_carbon_pareto_tiers"].to_string(index=False))
    print("\n=== TOP 20 RETROFIT SHORTLIST (TOP 10 PREVIEW) ===")
    print(results["07_top20_retrofit_shortlist"].head(10).to_string(index=False))

    print("\n=== STATISTICAL HYPOTHESIS TESTS ===")
    boro_sub = clean_df[clean_df["borough"] != "Unmapped"]
    groups_b = [g["ghg_intensity_kg_sqft"].dropna().to_numpy() for _, g in boro_sub.groupby("borough")]
    h_b, p_b = kruskal(*groups_b)
    print(f"borough vs ghg_intensity (Kruskal-Wallis): H={h_b:.2f}, p={p_b:.4e}")

    era_sub = clean_df[clean_df["building_era"] != "Unknown"]
    groups_e = [g["ghg_intensity_kg_sqft"].dropna().to_numpy() for _, g in era_sub.groupby("building_era")]
    h_e, p_e = kruskal(*groups_e)
    print(f"building_era vs ghg_intensity (Kruskal-Wallis): H={h_e:.2f}, p={p_e:.4e}")

    fossil = clean_df.loc[
        clean_df["electric_share_band"] == "1. <25% Electric (Fossil-Heavy)", "ghg_intensity_kg_sqft"
    ].dropna()
    elec = clean_df.loc[
        clean_df["electric_share_band"] == "4. 75%+ Electric", "ghg_intensity_kg_sqft"
    ].dropna()
    u_fe, p_fe = mannwhitneyu(fossil, elec, alternative="two-sided")
    print(f"fossil-heavy vs electric-heavy ghg_intensity (Mann-Whitney U): U={u_fe:.0f}, p={p_fe:.4e}")

    valid_es = clean_df[["electricity_share_pct", "ghg_intensity_kg_sqft"]].dropna()
    rho_es, p_es = spearmanr(valid_es["electricity_share_pct"], valid_es["ghg_intensity_kg_sqft"])
    print(f"electricity_share_pct vs ghg_intensity (Spearman): rho={rho_es:.4f}, p={p_es:.4e}")


if __name__ == "__main__":
    main()
