"""The exploratory design ablation: alignment, reconciliation and availability counts."""

import duckdb
import pandas as pd
import pytest

from cigd.config import StudyConfig
from cigd.experiments.coarse_task import origins_with_targets
from cigd.experiments.design_ablation import (
    CONFORMED,
    MEASURED,
    NAIVE,
    RELEASED,
    UNDETERMINED,
    UNRELEASED,
    UNVERIFIED,
    availability_leakage_table,
    availability_rules,
    config_under_rule,
    eia_change_correlation,
    geography_rollup_table,
    label_status,
    read_tlc_evidence,
    read_week_alignment,
    trip_month_status,
    trip_week_status,
)
from cigd.experiments.run import EXPERIMENT_NAMES, EXPERIMENTS
from cigd.experiments.weather_drift import (
    FROZEN_FOLDER,
    REVISED_FOLDER,
    archive_dir,
    daily_drift_rows,
    frozen_daily_weather,
)
from cigd.features.coarse import build_coarse_panel, read_coarse_extracts
from cigd.features.information_sets import PRIMARY
from cigd.ingest.manifest import sha256_of_file
from cigd.profiling.weather import WEATHER_VARIABLES
from cigd.reference import read_regions


@pytest.fixture(scope="module")
def alignment(warehouse: duckdb.DuckDBPyConnection, config: StudyConfig) -> pd.DataFrame:
    """Return the label each design attaches to every region-week."""
    return read_week_alignment(warehouse, config)


@pytest.fixture(scope="module")
def geography(warehouse: duckdb.DuckDBPyConnection, config: StudyConfig) -> pd.DataFrame:
    """Return the geography roll-up under both designs."""
    return geography_rollup_table(warehouse, config)


@pytest.fixture(scope="module")
def leakage(warehouse: duckdb.DuckDBPyConnection, config: StudyConfig) -> pd.DataFrame:
    """Return the availability counts under every rule."""
    panel = build_coarse_panel(read_coarse_extracts(config), PRIMARY, config)
    return availability_leakage_table(panel, config)


def test_conformed_alignment_pairs_each_label_with_the_week_before(
    alignment: pd.DataFrame,
) -> None:
    priced = alignment[alignment["conformed_price_usd"].notna()]
    assert len(priced) > 0
    described_week = priced["conformed_label_date"] - pd.Timedelta(days=7)
    assert (described_week == priced["week_start"]).all()


def test_every_fact_row_describes_the_week_before_its_label(
    warehouse: duckdb.DuckDBPyConnection,
) -> None:
    rows, mispaired = warehouse.execute(
        "SELECT COUNT(*), COUNT(*) FILTER (WHERE label.full_date - week.full_date <> 7) "
        "FROM fact_fuel_price_weekly AS prices "
        "INNER JOIN dim_date AS label ON label.date_key = prices.nyserda_week_label_date_key "
        "INNER JOIN dim_date AS week ON week.date_key = prices.week_start_date_key"
    ).fetchone()
    assert rows > 0
    assert mispaired == 0


def test_naive_alignment_uses_the_label_as_the_week(alignment: pd.DataFrame) -> None:
    priced = alignment[alignment["naive_price_usd"].notna()]
    assert (priced["naive_label_date"] == priced["week_start"]).all()


def test_alignment_has_one_row_per_region_week(alignment: pd.DataFrame) -> None:
    assert not alignment.duplicated(["region_code", "week_start"]).any()
    assert alignment["region_code"].nunique() == 16


def test_eia_correlation_reproduces_the_profile(
    price_sources_ready: None, config: StudyConfig
) -> None:
    profile_path = config.tables_dir / "profile_eia_change_check.csv"
    if not profile_path.exists():
        pytest.skip("profile tables not built yet; run make profile")
    published = pd.read_csv(profile_path)["change_correlation"].iloc[0]
    conformed = eia_change_correlation(CONFORMED, config)["eia_change_correlation_conformed"]
    assert conformed == pytest.approx(published, abs=5e-4)
    if config.profile == "full":
        # Only the two-decimal value of the same-Monday alignment was ever published.
        naive = eia_change_correlation(NAIVE, config)["eia_change_correlation_naive"]
        assert round(naive, 2) == 0.78


def test_conformed_geography_reconciles_exactly(geography: pd.DataFrame) -> None:
    conformed = geography[geography["design"] == CONFORMED]
    assert (conformed["state_level_total"] == conformed["sum_of_regions"]).all()
    assert (conformed["sum_of_regions"] == conformed["published_trips"]).all()


def test_naive_geography_gap_is_explained_by_the_missing_members(
    geography: pd.DataFrame,
) -> None:
    naive = geography[geography["design"] == NAIVE]
    explained = naive["dropped_newark_zone_1"] + naive["dropped_unknown_zones_264_265"]
    assert (naive["gap_trips"] == explained).all()


def test_measured_lag_admits_no_unreleased_value(leakage: pd.DataFrame) -> None:
    measured = leakage[leakage["rule"] == MEASURED]
    assert set(measured["source"]) == {"trip_records", "weather"}
    assert (measured["unreleased_values"] == 0).all()
    assert (measured["undetermined_values"] == 0).all()


def test_every_feature_value_has_exactly_one_status(leakage: pd.DataFrame) -> None:
    statuses = [f"{name}_values" for name in (UNRELEASED, UNVERIFIED, UNDETERMINED, RELEASED)]
    assert (leakage[statuses].sum(axis=1) == leakage["feature_values"]).all()


def test_trip_month_status_follows_the_archived_dates() -> None:
    evidence = read_tlc_evidence()
    # January 2024 was absent on 2024-03-15 and released by 2024-03-21.
    assert trip_month_status("2024-01", pd.Timestamp("2024-03-11"), evidence) == UNRELEASED
    assert trip_month_status("2024-01", pd.Timestamp("2024-03-18"), evidence) == UNDETERMINED
    assert trip_month_status("2024-01", pd.Timestamp("2024-03-25"), evidence) == RELEASED
    assert trip_month_status("2023-09", pd.Timestamp("2025-01-06"), evidence) == UNVERIFIED


def test_a_week_across_two_months_takes_the_later_release() -> None:
    evidence = read_tlc_evidence()
    week = pd.Timestamp("2024-01-29")  # Ends in February 2024, released by 2024-04-19.
    assert trip_week_status(week, pd.Timestamp("2024-03-25"), evidence) == UNRELEASED


def test_label_status_needs_a_capture_on_the_right_side_of_the_day() -> None:
    captures = pd.DataFrame(
        {
            "capture_day": pd.to_datetime(["2024-09-26"]),
            "newest_label": pd.to_datetime(["2024-09-09"]),
        }
    )
    label = pd.Timestamp("2024-09-23")
    assert label_status(pd.Timestamp("2024-09-25"), label, captures) == UNRELEASED
    assert label_status(pd.Timestamp("2024-09-26"), label, captures) == UNDETERMINED
    old_label = pd.Timestamp("2024-09-09")
    assert label_status(pd.Timestamp("2024-09-27"), old_label, captures) == RELEASED


def test_measured_rule_leaves_the_study_settings_unchanged(config: StudyConfig) -> None:
    measured = next(rule for rule in availability_rules(config) if rule.name == MEASURED)
    assert config_under_rule(measured, config).experiments == config.experiments


def test_evaluation_origins_match_the_published_forecast_count(
    warehouse: duckdb.DuckDBPyConnection, config: StudyConfig
) -> None:
    if config.profile != "full":
        pytest.skip("the forecast count is published for the full profile")
    panel = build_coarse_panel(read_coarse_extracts(config), PRIMARY, config)
    first, last = config.experiments["coarse"]["evaluation_targets"]
    assert len(origins_with_targets(panel, first, last)) == 154


def test_the_ablation_runs_only_when_named() -> None:
    assert "design_ablation" in EXPERIMENTS
    assert "design_ablation" not in EXPERIMENT_NAMES


def test_weather_drift_counts_changed_days_only() -> None:
    days = pd.date_range("2023-01-01", periods=4)
    differences = pd.DataFrame(
        {
            "region_code": "albany",
            "weather_date": list(days) * len(WEATHER_VARIABLES),
            "variable": [name for name in WEATHER_VARIABLES for _ in days],
            "change": [0.0, 0.2, 0.4, 0.0] * len(WEATHER_VARIABLES),
        }
    )
    row = daily_drift_rows(differences)[0]
    assert (row["days_compared"], row["days_changed"]) == (4, 2)
    assert row["mean_absolute_change"] == pytest.approx(0.15)
    assert row["mean_absolute_change_on_changed_days"] == pytest.approx(0.3)
    assert row["first_changed_date"] == days[1].date()
    assert row["last_changed_date"] == days[2].date()


def test_archived_weather_matches_its_recorded_checksums(config: StudyConfig) -> None:
    for folder in (FROZEN_FOLDER, REVISED_FOLDER):
        archive = archive_dir(config, folder)
        readme = (archive / "README.md").read_text(encoding="utf-8")
        files = sorted(archive.glob("*.json"))
        assert len(files) == len(read_regions())
        for path in files:
            assert f"| `{path.name}` | `{sha256_of_file(path)}` |" in readme


def test_archived_october_weather_matches_the_manifest(config: StudyConfig) -> None:
    for region_code in read_regions().region_code:
        assert len(frozen_daily_weather(region_code, config)) == 560
