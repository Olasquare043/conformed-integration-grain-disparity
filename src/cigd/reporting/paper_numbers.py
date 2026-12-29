"""Write results/paper_numbers.json: every number the paper quotes, read from the outputs.

Nothing here computes a result; it only collects values that the experiments,
the profile, the manifest and the evidence files already hold, so the paper never
contains a hand-typed number. Timings depend on the machine and are kept apart
under "machine_dependent".
"""

import json
from typing import Any

import duckdb
import pandas as pd

from cigd.config import REPOSITORY_ROOT, StudyConfig
from cigd.experiments.weather_sensitivity import changed_conclusions
from cigd.figures.ablation_figure import ablation_tables_exist
from cigd.ingest.manifest import read_manifest
from cigd.run_log import latest_stage_entry
from cigd.sql_files import load_sql

DECIMALS = 6
EVIDENCE_DIR = REPOSITORY_ROOT / "docs" / "evidence"


def rounded(value: Any) -> Any:
    """Round floats so reruns compare equal; leave other values as they are."""
    if isinstance(value, float):
        return round(value, DECIMALS)
    if hasattr(value, "item"):
        return rounded(value.item())
    return value


def records(table: pd.DataFrame) -> list[dict[str, Any]]:
    """Turn a table into a list of rounded records."""
    return [{key: rounded(value) for key, value in row.items()} for row in table.to_dict("records")]


def read_table(config: StudyConfig, name: str) -> pd.DataFrame:
    """Read one result table."""
    return pd.read_csv(config.tables_dir / f"{name}.csv")


def data_numbers(config: StudyConfig) -> dict[str, Any]:
    """Sizes of every source and the data quality checks."""
    manifest = pd.DataFrame(
        [vars(record) for record in read_manifest(config.manifest_path).values()]
    )
    history = manifest[manifest["stored_locally"] == "aggregate_only"]
    trip_months = read_table(config, "profile_trip_months")
    price_series = read_table(config, "profile_price_series")
    level_check = read_table(config, "profile_eia_crosscheck")
    change_check = read_table(config, "profile_eia_change_check").iloc[0]
    tested_level = level_check[level_check["held_to_tolerance"]].iloc[0]
    return {
        "published_trips_fact_window": int(trip_months["trip_rows"].sum()),
        "fact_window_months": len(trip_months),
        "published_trips_history_months": int(history["row_count"].sum()),
        "history_months": len(history),
        "history_bytes_streamed": int(history["size_bytes"].sum()),
        "price_series": len(price_series),
        "price_weeks_expected": int(price_series["weeks_expected"].max()),
        "price_series_weeks_missing": len(read_table(config, "profile_price_missing_weeks")),
        "prices_flagged": len(read_table(config, "profile_price_outliers")),
        "eia_level_median_absolute_difference_usd": rounded(
            tested_level["median_absolute_difference_usd"]
        ),
        "eia_level_correlation": rounded(tested_level["correlation"]),
        "eia_level_within_tolerance": bool(tested_level["within_tolerance"]),
        "eia_change_correlation": rounded(change_check["change_correlation"]),
        "eia_mean_level_bias_usd": rounded(change_check["mean_level_bias_usd"]),
        "eia_change_within_tolerance": bool(change_check["within_tolerance"]),
    }


def validity_numbers(config: StudyConfig) -> list[dict[str, Any]]:
    """Trips failing and removed by each validity rule, per year."""
    return records(read_table(config, "warehouse_trip_validity"))


def warehouse_numbers(config: StudyConfig) -> dict[str, Any]:
    """Row counts of every warehouse table and the grain ratios."""
    tables = read_table(config, "warehouse_tables")
    ratios = read_table(config, "integration_grain_ratios")
    return {
        "rows_by_table": {row["table"]: int(row["rows"]) for row in tables.to_dict("records")},
        "grain": dict(zip(ratios["measure"], map(rounded, ratios["value"]), strict=True)),
    }


def evidence_numbers() -> dict[str, Any]:
    """Summaries of the publication-lag evidence in docs/evidence/."""
    tlc = pd.read_csv(EVIDENCE_DIR / "tlc_release_dates.csv", parse_dates=["released_by"])
    month_end = pd.to_datetime(tlc["month"]) + pd.offsets.MonthEnd(0)
    release_days = (tlc["released_by"] - month_end).dt.days
    nyserda = pd.read_csv(EVIDENCE_DIR / "nyserda_release_dates.csv")
    exports = nyserda[nyserda["kind"] == "export"]
    recent_exports = exports[exports["captured_utc"] >= "2023-01-01"]
    return {
        "nyserda_newest_label_out_within_days_min_2023_on": int(
            recent_exports["newest_label_out_within_days"].min()
        ),
        "nyserda_newest_label_out_within_days_max_2023_on": int(
            recent_exports["newest_label_out_within_days"].max()
        ),
        "nyserda_next_label_missing_after_days_min_2022_on": int(
            exports[exports["captured_utc"] >= "2022-01-01"]["next_label_missing_after_days"].min()
        ),
        "nyserda_next_label_missing_after_days_max_2022_on": int(
            exports[exports["captured_utc"] >= "2022-01-01"]["next_label_missing_after_days"].max()
        ),
        "tlc_months_checked": len(tlc),
        "tlc_median_days_to_release": rounded(float(release_days.median())),
        "tlc_max_days_to_release": int(release_days.max()),
        "tlc_months_late_under_m_plus_3": int((tlc["rule_m_plus_3"] != "released in time").sum()),
        "tlc_months_late_under_m_plus_4": int((tlc["rule_m_plus_4"] != "released in time").sum()),
        "nyserda_archived_exports": len(exports),
    }


def demand_numbers(config: StudyConfig) -> list[dict[str, Any]]:
    """NYC weekly trip demand by year (the COVID numbers quoted in the plan)."""
    with duckdb.connect(str(config.warehouse_path), read_only=True) as connection:
        by_year = connection.execute(load_sql("experiments/nyc_demand_by_year.sql")).df()
    return records(by_year)


def test_numbers(config: StudyConfig) -> dict[str, Any]:
    """Outcome counts of the test stage, in total and per test file (conformance, leakage...)."""
    entry = latest_stage_entry(config, "test")
    if entry is None:
        raise RuntimeError("No test stage has been run; run make test first.")
    summary = entry["summary"]
    return {
        "passed": summary["passed"],
        "failed": summary["failed"],
        "skipped": summary["skipped"],
        "by_file": summary["by_file"],
    }


def coarse_numbers(config: StudyConfig) -> dict[str, Any]:
    """Coarse-grain accuracy, comparisons, penalties and skipped forecasts."""
    accuracy = read_table(config, "coarse_accuracy")
    pooled = accuracy[accuracy["scope"] == "all_regions"]
    alphas = read_table(config, "coarse_ridge_alphas")
    return {
        "pooled_accuracy": records(pooled),
        "comparisons": records(read_table(config, "coarse_comparisons")),
        "regions_beating_random_walk": records(read_table(config, "coarse_region_wins")),
        "region_comparisons": records(read_table(config, "coarse_region_comparisons")),
        "exploratory_comparisons": records(read_table(config, "coarse_exploratory_comparisons")),
        "ridge_alphas_chosen": records(
            alphas[alphas["chosen"]][["information_set", "rung", "alpha"]]
        ),
        "skipped_forecasts": records(read_table(config, "coarse_skipped_forecasts")),
    }


def fine_numbers(config: StudyConfig) -> dict[str, Any]:
    """Fine-grain accuracy and comparisons."""
    return {
        "accuracy": records(read_table(config, "fine_accuracy")),
        "comparisons": records(read_table(config, "fine_comparisons")),
        "origins": records(read_table(config, "fine_origins")),
    }


def ablation_numbers(config: StudyConfig) -> dict[str, Any]:
    """Headline values of the exploratory design ablation."""
    alignment = read_table(config, "ablation_week_alignment")
    week_labels: dict[str, Any] = {}
    for row in alignment.to_dict("records"):
        scopes = week_labels.setdefault(row["window"], {})
        scopes.setdefault(row["scope"], {})[row["measure"]] = rounded(row["value"])
    return {
        "status": "exploratory",
        "week_alignment": week_labels,
        "geography_rollup": records(read_table(config, "ablation_geography_rollup")),
        "availability_leakage": records(read_table(config, "ablation_availability_leakage")),
        "nyserda_availability": "no violation by construction: the origin is the label's release",
        "fuel_label_release": records(read_table(config, "ablation_fuel_label_release")),
        "apparent_accuracy": records(read_table(config, "ablation_availability_accuracy")),
    }


def sensitivity_numbers(config: StudyConfig) -> dict[str, Any]:
    """Headline values of the coarse task rerun on the revised weather."""
    summary = read_table(config, "sensitivity_weather_summary")
    region_wins = read_table(config, "sensitivity_weather_region_win_changes")
    control = read_table(config, "sensitivity_weather_control")
    return {
        "status": "exploratory sensitivity analysis",
        "changed_conclusions": changed_conclusions(summary, region_wins),
        "control_rows_matching": int(control["matches"].sum()),
        "control_rows": len(control),
        "comparisons": records(summary),
        "ridge_alphas": records(read_table(config, "sensitivity_weather_ridge_alpha_changes")),
        "regions_beating_random_walk": records(region_wins),
        "exploratory_c2_against_c1": records(
            read_table(config, "sensitivity_weather_exploratory_c2_against_c1")
        ),
    }


def machine_dependent_numbers(config: StudyConfig) -> dict[str, Any]:
    """Timings and storage, which change with the machine and the run."""
    build = read_table(config, "integration_build_time_summary")
    latency = read_table(config, "integration_query_latency")
    storage = read_table(config, "integration_table_storage")
    return {
        "build_seconds_by_step": records(build),
        "query_latency": records(latency),
        "latency_aggregate_builds": records(
            read_table(config, "integration_latency_aggregate_builds")
        ),
        "table_storage_bytes": records(storage),
    }


def write_paper_numbers(config: StudyConfig) -> dict[str, Any]:
    """Collect every paper number and write results/paper_numbers.json."""
    numbers = {
        "profile": config.profile,
        "data": data_numbers(config),
        "trip_validity": validity_numbers(config),
        "warehouse": warehouse_numbers(config),
        "nyc_demand_by_year": demand_numbers(config),
        "tests": test_numbers(config),
        "publication_lag_evidence": evidence_numbers(),
        "coarse_task": coarse_numbers(config),
        "fine_task": fine_numbers(config),
        "machine_dependent": machine_dependent_numbers(config),
    }
    # Exploratory and not part of a default run, so it is added only when its tables exist.
    if ablation_tables_exist(config):
        numbers["design_ablation"] = ablation_numbers(config)
    if (config.tables_dir / "sensitivity_weather_summary.csv").exists():
        numbers["weather_sensitivity"] = sensitivity_numbers(config)
    path = config.results_dir / "paper_numbers.json"
    path.write_text(json.dumps(numbers, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"sections": len(numbers) - 1, "path": path.relative_to(REPOSITORY_ROOT).as_posix()}
