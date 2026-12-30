"""Exploratory sensitivity: rerun the coarse task on the revised weather and compare.

The rules, including what counts as a changed conclusion, are in the change log of
docs/analysis_plan.md (2026-12-29). Nothing here replaces a published result.
"""

import hashlib
from typing import Any

import numpy as np
import pandas as pd

from cigd.config import StudyConfig
from cigd.experiments.coarse_task import RANDOM_WALK, SEASONAL_NAIVE, run_coarse_task
from cigd.logging import get_logger

logger = get_logger(__name__)

PREFIX = "sensitivity_weather_"
CONTROL_MODELS = (RANDOM_WALK, SEASONAL_NAIVE, "C1")
CONTROL_RELATIVE_TOLERANCE = 1e-9
MODEL_KEYS = ["information_set", "run", "model", "learner"]
COMPARISON_KEYS = [
    "information_set",
    "run",
    "family",
    "model",
    "learner",
    "comparator",
    "comparator_learner",
    "scope",
]
EXPLORATORY_KEYS = ["information_set", "run", "model", "learner", "comparator", "scope"]
COMPARED_VALUES = [
    "mae_model",
    "mae_comparator",
    "percent_change",
    "percent_change_ci_low",
    "percent_change_ci_high",
]


class ControlCheckError(RuntimeError):
    """A model that uses no weather gave a different result from the published one."""


def published_table(name: str, config: StudyConfig) -> pd.DataFrame:
    """Read one committed coarse-task table."""
    return pd.read_csv(config.tables_dir / f"{name}.csv")


def published_file_hashes(config: StudyConfig) -> pd.DataFrame:
    """Return the SHA-256 of every published coarse table, with line endings as LF."""
    rows = []
    for path in sorted(config.tables_dir.glob("coarse_*.csv")):
        content = path.read_bytes().replace(b"\r\n", b"\n")
        rows.append({"file_name": path.name, "sha256": hashlib.sha256(content).hexdigest()})
    return pd.DataFrame(rows)


def side_by_side(
    published: pd.DataFrame, rerun: pd.DataFrame, keys: list[str], values: list[str]
) -> pd.DataFrame:
    """Line up published and rerun values on their keys; both must have the same rows."""
    paired = published[[*keys, *values]].merge(
        rerun[[*keys, *values]],
        on=keys,
        how="outer",
        suffixes=("_published", "_rerun"),
        validate="1:1",
        indicator=True,
    )
    if not (paired["_merge"] == "both").all():
        raise ValueError(f"published and rerun tables do not have the same rows on {keys}")
    return paired.drop(columns="_merge")


def control_table(published: pd.DataFrame, rerun: pd.DataFrame) -> pd.DataFrame:
    """Compare the accuracy of the models that use no weather, pooled and per region."""
    metrics = ["mae", "rmse", "mape"]
    paired = side_by_side(
        published[published["model"].isin(CONTROL_MODELS)],
        rerun[rerun["model"].isin(CONTROL_MODELS)],
        [*MODEL_KEYS, "scope"],
        ["forecasts", *metrics],
    )
    relative = pd.DataFrame(
        {
            metric: (paired[f"{metric}_rerun"] / paired[f"{metric}_published"] - 1).abs()
            for metric in metrics
        }
    )
    paired["max_relative_difference"] = relative.max(axis=1)
    paired["same_forecast_count"] = paired["forecasts_published"] == paired["forecasts_rerun"]
    paired["matches"] = paired["same_forecast_count"] & (
        paired["max_relative_difference"] <= CONTROL_RELATIVE_TOLERANCE
    )
    return paired


def check_origins(published: pd.DataFrame, rerun: pd.DataFrame) -> None:
    """Require the same origins and training rows as the published run."""
    columns = list(published.columns)
    first = published.astype(str).sort_values(columns, ignore_index=True)
    second = rerun[columns].copy()
    for column in ("origin_week", "latest_training_target_week"):
        second[column] = pd.to_datetime(second[column]).dt.strftime("%Y-%m-%d")
    second = second.astype(str).sort_values(columns, ignore_index=True)
    if not first.equals(second):
        raise ControlCheckError("the origins or training rows differ from the published run")


def alpha_changes(published: pd.DataFrame, rerun: pd.DataFrame) -> pd.DataFrame:
    """Return the chosen ridge penalty per rung in both runs."""
    keys = ["information_set", "rung"]
    paired = side_by_side(
        published[published["chosen"]], rerun[rerun["chosen"]], keys, ["alpha", "selection_mae"]
    )
    paired["alpha_changed"] = paired["alpha_published"] != paired["alpha_rerun"]
    return paired


def region_win_changes(published: pd.DataFrame, rerun: pd.DataFrame) -> pd.DataFrame:
    """Return the number of regions beating the random walk in both runs."""
    paired = side_by_side(published, rerun, MODEL_KEYS, ["regions_beating_random_walk"])
    paired["count_changed"] = (
        paired["regions_beating_random_walk_published"]
        != paired["regions_beating_random_walk_rerun"]
    )
    return paired


def comparison_changes(
    published: pd.DataFrame, rerun: pd.DataFrame, keys: list[str], values: list[str]
) -> pd.DataFrame:
    """Put each comparison's published and rerun values side by side, with the change."""
    paired = side_by_side(published, rerun, keys, values)
    for value in [name for name in values if name != "win"]:
        paired[f"{value}_change"] = paired[f"{value}_rerun"] - paired[f"{value}_published"]
    paired["sign_flipped"] = np.sign(paired["percent_change_published"]) != np.sign(
        paired["percent_change_rerun"]
    )
    if "win" in values:
        paired["win_flipped"] = paired["win_published"] != paired["win_rerun"]
    return paired


def changed_conclusions(summary: pd.DataFrame, region_wins: pd.DataFrame) -> dict[str, int]:
    """Count the changes the plan's rule looks for, over both runs and in the main run."""
    counts = {}
    for label, comparisons, regions in (
        ("all_runs", summary, region_wins),
        ("main_run", summary[summary["run"] == "main"], region_wins[region_wins["run"] == "main"]),
    ):
        counts[f"win_flips_{label}"] = int(comparisons["win_flipped"].sum())
        counts[f"sign_flips_{label}"] = int(comparisons["sign_flipped"].sum())
        counts[f"region_count_changes_{label}"] = int(regions["count_changed"].sum())
    return counts


def compare_with_published(
    rerun: dict[str, pd.DataFrame], config: StudyConfig
) -> dict[str, pd.DataFrame]:
    """Run the control check, then compare every planned result with the published one."""
    control = control_table(published_table("coarse_accuracy", config), rerun["coarse_accuracy"])
    if not control["matches"].all():
        worst = control.loc[~control["matches"]].nlargest(10, "max_relative_difference")
        raise ControlCheckError(f"control models differ from the published run:\n{worst}")
    check_origins(published_table("coarse_origins", config), rerun["coarse_origins"])
    alphas = alpha_changes(
        published_table("coarse_ridge_alphas", config), rerun["coarse_ridge_alphas"]
    )
    if alphas.loc[alphas["rung"] == "C1", "alpha_changed"].any():
        raise ControlCheckError("the C1 ridge penalty differs from the published run")
    return {
        "control": control,
        "ridge_alpha_changes": alphas,
        "region_win_changes": region_win_changes(
            published_table("coarse_region_wins", config), rerun["coarse_region_wins"]
        ),
        "summary": comparison_changes(
            published_table("coarse_comparisons", config),
            rerun["coarse_comparisons"],
            COMPARISON_KEYS,
            [*COMPARED_VALUES, "p_value_absolute_holm", "win"],
        ),
        "exploratory_c2_against_c1": comparison_changes(
            published_table("coarse_exploratory_comparisons", config),
            rerun["coarse_exploratory_comparisons"],
            EXPLORATORY_KEYS,
            [*COMPARED_VALUES, "p_value_absolute"],
        ),
    }


def run_weather_sensitivity(config: StudyConfig) -> dict[str, pd.DataFrame]:
    """Rerun the coarse task on this warehouse and return its tables and the comparison.

    The forecasts are written before the control check, so a failure can be examined.
    """
    before = published_file_hashes(config)
    rerun, forecasts = run_coarse_task(config)
    folder = config.derived_dir / "derived"
    folder.mkdir(parents=True, exist_ok=True)
    forecasts.to_parquet(folder / f"{PREFIX}coarse_forecasts.parquet", index=False)
    comparison = compare_with_published(rerun, config)
    logger.info("control check passed: B1, B2 and C1 match the published results")
    if not before.equals(published_file_hashes(config)):
        raise RuntimeError("a published coarse table changed during the sensitivity run")
    return {
        **{f"{PREFIX}{name}": table for name, table in rerun.items()},
        **{f"{PREFIX}{name}": table for name, table in comparison.items()},
        f"{PREFIX}published_files": before,
    }


def sensitivity_summary(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Return a short stage summary of the sensitivity run."""
    return changed_conclusions(tables[f"{PREFIX}summary"], tables[f"{PREFIX}region_win_changes"])
