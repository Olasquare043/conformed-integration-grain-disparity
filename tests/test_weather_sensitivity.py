"""The weather sensitivity run: the control check, and the published tables left alone."""

import pandas as pd
import pytest

from cigd.config import StudyConfig
from cigd.experiments.run import EXPERIMENT_NAMES, EXPERIMENTS
from cigd.experiments.weather_sensitivity import (
    CONTROL_MODELS,
    PREFIX,
    changed_conclusions,
    comparison_changes,
    control_table,
    published_file_hashes,
    published_table,
    region_win_changes,
)


def sensitivity_table(name: str, config: StudyConfig) -> pd.DataFrame:
    """Read one sensitivity table, or skip when the run has not been made."""
    path = config.tables_dir / f"{PREFIX}{name}.csv"
    if not path.exists():
        pytest.skip("weather sensitivity not run for this profile")
    return pd.read_csv(path)


def test_models_without_weather_match_the_published_results(config: StudyConfig) -> None:
    rerun = sensitivity_table("coarse_accuracy", config)
    control = control_table(published_table("coarse_accuracy", config), rerun)
    # B1, B2, C1 LightGBM and C1 ridge; two information sets, two runs; 16 regions and the pool.
    assert len(control) == 4 * 2 * 2 * 17
    assert set(control["model"]) == set(CONTROL_MODELS)
    assert control["matches"].all()


def test_the_control_check_notices_a_small_difference(config: StudyConfig) -> None:
    published = sensitivity_table("coarse_accuracy", config)
    altered = published.copy()
    row = altered.index[(altered["model"] == "C1") & (altered["scope"] == "albany")][0]
    altered.loc[row, "mae"] *= 1 + 1e-6
    assert (~control_table(published, altered)["matches"]).sum() == 1


def test_published_coarse_tables_are_unchanged(config: StudyConfig) -> None:
    recorded = sensitivity_table("published_files", config)
    if (config.derived_dir / "experiments" / "coarse_forecasts.parquet").exists():
        pytest.skip("the coarse task was rerun here, so its tables are no longer the published")
    assert len(recorded) == 8
    pd.testing.assert_frame_equal(recorded, published_file_hashes(config))


def test_the_rule_counts_flips_in_wins_signs_and_regions() -> None:
    keys = ["run", "model"]
    published = pd.DataFrame(
        {
            "run": ["main", "main", "covid_excluded"],
            "model": ["C1", "C2", "C2"],
            "percent_change": [-5.0, -1.0, 2.0],
            "win": [True, False, False],
        }
    )
    rerun = published.assign(percent_change=[-4.0, 1.0, 2.0], win=[True, False, True])
    summary = comparison_changes(published, rerun, keys, ["percent_change", "win"])
    wins = pd.DataFrame(
        {
            "information_set": "primary",
            "run": ["main", "covid_excluded"],
            "model": "C2",
            "learner": "ridge",
            "regions_beating_random_walk": [16, 16],
        }
    )
    regions = region_win_changes(wins, wins.assign(regions_beating_random_walk=[16, 15]))
    assert changed_conclusions(summary, regions) == {
        "win_flips_all_runs": 1,
        "sign_flips_all_runs": 1,
        "region_count_changes_all_runs": 1,
        "win_flips_main_run": 0,
        "sign_flips_main_run": 1,
        "region_count_changes_main_run": 0,
    }


def test_the_sensitivity_run_only_runs_when_named() -> None:
    assert "weather_sensitivity" in EXPERIMENTS
    assert "weather_sensitivity" not in EXPERIMENT_NAMES
