"""Journal-format figure of the exploratory design ablation, one panel per part."""

import matplotlib.pyplot as plt

from cigd.config import StudyConfig
from cigd.figures.draw import read_table
from cigd.figures.paper_figures import BLUE, GRID, INK, MUTED, ORANGE, journal_style, panel_title
from cigd.figures.style import save_figure

ABLATION_TABLES = (
    "ablation_week_alignment",
    "ablation_geography_rollup",
    "ablation_availability_leakage",
    "ablation_availability_accuracy",
    "ablation_fuel_label_release",
)
UNKNOWN_COLOR = "#f3b393"
UNVERIFIED_COLOR = "#d9d8d3"
RULE_LABELS = {
    "reference_date": "Reference date",
    "stated_lag_m_plus_2": "Stated, m + 2",
    "stated_lag_m_plus_3": "Stated, m + 3",
    "measured_lag": "Measured, m + 4",
}
STATUS_STYLES = {
    "unreleased_values": ("Not yet released", ORANGE),
    "undetermined_values": ("Undetermined", MUTED),
    "unverified_values": ("No evidence", UNVERIFIED_COLOR),
    "released_values": ("Released", BLUE),
}


def ablation_tables_exist(config: StudyConfig) -> bool:
    """Return whether the ablation has been run for this profile."""
    return all((config.tables_dir / f"{name}.csv").exists() for name in ABLATION_TABLES)


def draw_week_panel(axis: plt.Axes, config: StudyConfig) -> None:
    """Draw the agreement with EIA weekly changes under each week-label design."""
    values = read_table(config, "ablation_week_alignment").set_index("measure")["value"]
    correlations = [values[f"eia_change_correlation_{name}"] for name in ("conformed", "naive")]
    bars = axis.bar(["Conformed", "Naive"], correlations, color=[BLUE, ORANGE], width=0.6)
    axis.bar_label(bars, fmt="%.2f", fontsize=7, color=INK, padding=2)
    axis.set_ylim(0, 1)
    axis.set_ylabel("Correlation with EIA changes")
    panel_title(axis, "(a) Week label")


def draw_geography_panel(axis: plt.Axes, config: StudyConfig) -> None:
    """Draw the trips each geography design leaves without a region, per year."""
    rollup = read_table(config, "ablation_geography_rollup")
    naive = rollup[(rollup["design"] == "naive") & (rollup["pickup_year"] != "all")]
    years = list(naive["pickup_year"])
    newark = naive["dropped_newark_zone_1"] / 1000
    unknown = naive["dropped_unknown_zones_264_265"] / 1000
    axis.bar(years, unknown, color=UNKNOWN_COLOR, width=0.6, label="Unknown zones")
    axis.bar(years, newark, bottom=unknown, color=ORANGE, width=0.6, label="Newark Airport")
    for position, (total, share) in enumerate(
        zip(newark + unknown, naive["gap_percent_of_published"], strict=True)
    ):
        axis.annotate(
            f"{total:.0f}k\n({share:.2f}%)",
            (position, total),
            xytext=(0, 2),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=7,
        )
    axis.set_ylim(0, (newark + unknown).max() * 1.75)
    axis.set_ylabel("Trips dropped, naive (thousands)")
    axis.legend(frameon=False, loc="upper center", fontsize=6.5, handlelength=1.2)
    panel_title(axis, "(b) Geography")


def draw_availability_panel(axis: plt.Axes, config: StudyConfig) -> None:
    """Draw the release status of the trip-demand values admitted by each rule."""
    leakage = read_table(config, "ablation_availability_leakage")
    trips = leakage[leakage["source"] == "trip_records"].set_index("rule").loc[list(RULE_LABELS)]
    positions = list(range(len(trips)))[::-1]
    left = trips["feature_values"] * 0.0
    for column, (label, color) in STATUS_STYLES.items():
        share = 100 * trips[column] / trips["feature_values"]
        axis.barh(positions, share, left=left, color=color, height=0.6, label=label)
        left = left + share
    axis.set_yticks(positions, list(RULE_LABELS.values()))
    axis.set_xlim(0, 100)
    axis.set_xlabel("Trip-demand values (%)")
    axis.legend(
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.35, -0.24),
        ncol=2,
        fontsize=6.5,
        handlelength=1.2,
        columnspacing=1.0,
    )
    panel_title(axis, "(c) Availability rule")


def draw_design_ablation(config: StudyConfig) -> None:
    """Draw the three parts of the design ablation side by side."""
    with journal_style():
        figure = plt.figure(figsize=(6.6, 2.3))
        # Empty columns separate the panels; the last gap holds the rule names.
        grid = figure.add_gridspec(1, 5, width_ratios=[0.8, 0.5, 0.8, 0.85, 1.3], wspace=0)
        axes = [figure.add_subplot(grid[0, column]) for column in (0, 2, 4)]
        draw_week_panel(axes[0], config)
        draw_geography_panel(axes[1], config)
        draw_availability_panel(axes[2], config)
        for axis, direction in zip(axes, ("y", "y", "x"), strict=True):
            axis.grid(axis=direction, color=GRID, lw=0.6)
            axis.set_axisbelow(True)
        save_figure(figure, "fig_design_ablation", config, pad_inches=0.03)
