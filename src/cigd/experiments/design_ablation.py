"""Exploratory design ablation: what integration gets wrong without the conformed dimensions.

Definitions are in the change log of docs/analysis_plan.md (2026-12-28). Part 1 compares
week-label alignments, part 2 geography roll-ups and part 3 availability rules. Nothing here
is pre-registered and nothing carries a win criterion.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from cigd.config import REPOSITORY_ROOT, StudyConfig, merge_settings
from cigd.evaluation.statistics import mean_absolute_error
from cigd.experiments.coarse_task import (
    origins_with_targets,
    predict_change,
    ridge_selection_errors,
    training_rows,
)
from cigd.features.coarse import (
    DEMAND_FEATURES,
    DEMAND_REGION_CODE,
    WEATHER_FEATURES,
    CoarseExtracts,
    build_coarse_panel,
    origin_date,
    read_coarse_extracts,
)
from cigd.features.information_sets import (
    PRIMARY,
    SECONDARY,
    last_usable_trip_day,
    last_usable_weather_day,
    latest_complete_week,
)
from cigd.ingest.eia import read_eia_prices
from cigd.ingest.nyserda import read_price_panel
from cigd.logging import get_logger
from cigd.profiling.prices import check_weekly_change_agreement
from cigd.sql_files import load_sql

logger = get_logger(__name__)

EVIDENCE_DIR = REPOSITORY_ROOT / "docs" / "evidence"
CONFORMED = "conformed"
NAIVE = "naive"
# EIA week paired with NYSERDA label w: the week before it (conformed) or the same Monday.
EIA_OFFSETS = {CONFORMED: -1, NAIVE: 0}
NEWARK_ZONE = 1
UNKNOWN_ZONES = (264, 265)
# The delay seen in the only observation of the ERA5 archive (2026-10-09, plan section 3.1).
OBSERVED_WEATHER_DELAY_DAYS = 7
# Exports captured from this day on give the minimum delay used for the inferred count.
RECENT_EXPORTS_FROM = "2024-01-01"
LOCAL_TIMEZONE = "America/New_York"

# Where an accuracy figure comes from: a committed table, or a refit on this warehouse.
PUBLISHED = "published"
REFITTED = "refitted_on_this_warehouse"

RELEASED = "released"
UNRELEASED = "unreleased"
UNDETERMINED = "undetermined"
UNVERIFIED = "unverified"
# A week can span two months; the first status here that applies to either decides.
STATUS_PRIORITY = (UNRELEASED, UNVERIFIED, UNDETERMINED, RELEASED)


@dataclass(frozen=True)
class AvailabilityRule:
    """When each source is assumed usable. The lags are unused by the reference-date rule."""

    name: str
    information_set: str
    tlc_months_until_usable: int
    weather_days: int


REFERENCE_DATE = "reference_date"
STATED_M2 = "stated_lag_m_plus_2"
STATED_M3 = "stated_lag_m_plus_3"
MEASURED = "measured_lag"


def availability_rules(config: StudyConfig) -> list[AvailabilityRule]:
    """List the rules compared; the stated lags are the publishers' own (plan section 3.1)."""
    lags = config.experiments["publication_lags"]
    months, days = lags["tlc_months_until_usable"], lags["weather_days"]
    return [
        AvailabilityRule(REFERENCE_DATE, SECONDARY, months, days),
        AvailabilityRule(STATED_M2, PRIMARY, 2, 5),
        AvailabilityRule(STATED_M3, PRIMARY, 3, 5),
        AvailabilityRule(MEASURED, PRIMARY, months, days),
    ]


def config_under_rule(rule: AvailabilityRule, config: StudyConfig) -> StudyConfig:
    """Return the study settings with the rule's publication lags."""
    lags = {
        "tlc_months_until_usable": rule.tlc_months_until_usable,
        "weather_days": rule.weather_days,
    }
    experiments = merge_settings(config.experiments, {"publication_lags": lags})
    return replace(config, experiments=experiments)


# Part 1: week-label alignment


def read_week_alignment(connection: duckdb.DuckDBPyConnection, config: StudyConfig) -> pd.DataFrame:
    """Return the label and price each design attaches to every region-week."""
    alignment = connection.execute(
        load_sql("ablation/week_alignment.sql"),
        {"first_week": config.price_first_week.isoformat()},
    ).df()
    for column in ("week_start", "conformed_label_date", "naive_label_date"):
        alignment[column] = pd.to_datetime(alignment[column])
    return alignment


def alignment_measures(rows: pd.DataFrame) -> dict[str, float]:
    """Count mispaired region-weeks and measure the price error of the naive join."""
    priced = rows[rows["naive_price_usd"].notna()]
    mispaired = priced["naive_label_date"] != priced["week_start"] + pd.Timedelta(days=7)
    both = priced[priced["conformed_price_usd"].notna()]
    difference = (both["naive_price_usd"] - both["conformed_price_usd"]).abs()
    return {
        "region_weeks": len(rows),
        "region_weeks_with_naive_price": len(priced),
        "region_weeks_mispaired": int(mispaired.sum()),
        "share_mispaired": float(mispaired.mean()),
        "region_weeks_with_both_prices": len(both),
        "region_weeks_with_different_price": int((difference > 0).sum()),
        "mean_absolute_difference_usd": float(difference.mean()),
        "max_absolute_difference_usd": float(difference.max()),
    }


def eia_change_correlation(design: str, config: StudyConfig) -> dict[str, float]:
    """Correlate NYSERDA and EIA weekly changes under one alignment, as the profile does."""
    quality = merge_settings(
        config.quality, {"eia_change_check": {"alignment_offset_weeks": EIA_OFFSETS[design]}}
    )
    check = check_weekly_change_agreement(
        read_price_panel(config), read_eia_prices(config), replace(config, quality=quality)
    ).iloc[0]
    return {
        f"eia_weekly_changes_compared_{design}": int(check["weekly_changes_compared"]),
        f"eia_change_correlation_{design}": float(check["change_correlation"]),
    }


def week_alignment_table(alignment: pd.DataFrame, config: StudyConfig) -> pd.DataFrame:
    """Summarise part 1 with one row per window, scope and measure."""
    windows = {
        "price_panel": alignment,
        "trip_window": alignment[
            alignment["week_start"] >= pd.Timestamp(f"{config.trip_first_month}-01")
        ],
    }
    rows = []
    for window, window_rows in windows.items():
        scopes = {
            DEMAND_REGION_CODE: window_rows[window_rows["region_code"] == DEMAND_REGION_CODE],
            "all_regions": window_rows,
        }
        for scope, scope_rows in scopes.items():
            for measure, value in alignment_measures(scope_rows).items():
                rows.append({"window": window, "scope": scope, "measure": measure, "value": value})
    for design in EIA_OFFSETS:
        for measure, value in eia_change_correlation(design, config).items():
            rows.append(
                {
                    "window": "price_panel",
                    "scope": "new_york_state",
                    "measure": measure,
                    "value": value,
                }
            )
    return pd.DataFrame(rows)


# Part 2: geography roll-up


def geography_rollup_table(
    connection: duckdb.DuckDBPyConnection, config: StudyConfig
) -> pd.DataFrame:
    """Compare trips assigned, dropped and reconciled under each geography design."""
    years = {
        "first_year": int(config.trip_first_month[:4]),
        "last_year": int(config.trip_last_month[:4]),
    }
    regions, states, naive = (
        connection.execute(load_sql(f"ablation/{name}.sql"), years).df()
        for name in ("geography_conformed_region", "geography_conformed_state", "geography_naive")
    )
    rows = []
    for period in [*sorted(naive["pickup_year"].unique()), "all"]:
        region_rows, state_rows, zone_rows = (
            frame if period == "all" else frame[frame["pickup_year"] == period]
            for frame in (regions, states, naive)
        )
        published = int(zone_rows["trips"].sum())
        in_new_york_city = region_rows["region_code"] == DEMAND_REGION_CODE
        assigned = zone_rows[zone_rows["naive_region_code"].notna()]
        dropped = zone_rows[zone_rows["naive_region_code"].isna()]
        misassigned = assigned["naive_region_code"] != assigned["conformed_region_code"]
        designs = {
            CONFORMED: {
                "new_york_city_trips": int(region_rows.loc[in_new_york_city, "trips"].sum()),
                "dropped_newark_zone_1": 0,
                "dropped_unknown_zones_264_265": 0,
                "misassigned_trips": 0,
                "state_level_total": int(state_rows["trips"].sum()),
                "sum_of_regions": int(region_rows["trips"].sum()),
            },
            NAIVE: {
                "new_york_city_trips": int(assigned["trips"].sum()),
                "dropped_newark_zone_1": int(
                    dropped.loc[dropped["zone_id"] == NEWARK_ZONE, "trips"].sum()
                ),
                "dropped_unknown_zones_264_265": int(
                    dropped.loc[dropped["zone_id"].isin(UNKNOWN_ZONES), "trips"].sum()
                ),
                "misassigned_trips": int(assigned.loc[misassigned, "trips"].sum()),
                # Without a state member the only state-level figure is the fact's own total.
                "state_level_total": published,
                "sum_of_regions": int(assigned["trips"].sum()),
            },
        }
        for design, measures in designs.items():
            gap = measures["state_level_total"] - measures["sum_of_regions"]
            rows.append(
                {
                    "pickup_year": str(period),
                    "design": design,
                    "published_trips": published,
                    "trips_assigned_to_a_region": measures["sum_of_regions"],
                    "trips_dropped": published - measures["sum_of_regions"],
                    **measures,
                    "gap_trips": gap,
                    "gap_percent_of_published": 100 * gap / published,
                    "reconciles": gap == 0,
                }
            )
    return pd.DataFrame(rows)


# Part 3: availability rules


def read_tlc_evidence() -> pd.DataFrame:
    """Return, per trip month, the last day known absent and the day known released."""
    evidence = pd.read_csv(
        EVIDENCE_DIR / "tlc_release_dates.csv", parse_dates=["released_after", "released_by"]
    )
    # A file can exist before the page links to it (2024-02), so absence ends at released_by.
    evidence["known_absent_until"] = evidence[["released_after", "released_by"]].min(axis=1)
    return evidence.set_index("month")[["known_absent_until", "released_by"]]


def trip_month_status(month: str, origin: pd.Timestamp, evidence: pd.DataFrame) -> str:
    """Classify one trip month at an origin against the archived release dates."""
    if month not in evidence.index:
        return UNVERIFIED
    dates = evidence.loc[month]
    if dates["released_by"] <= origin:
        return RELEASED
    return UNRELEASED if origin <= dates["known_absent_until"] else UNDETERMINED


def trip_week_status(week_start: pd.Timestamp, origin: pd.Timestamp, evidence: pd.DataFrame) -> str:
    """Classify a week of trips by the month or two months it spans."""
    days = (week_start, week_start + timedelta(days=6))
    statuses = {trip_month_status(day.strftime("%Y-%m"), origin, evidence) for day in days}
    return next(status for status in STATUS_PRIORITY if status in statuses)


def feature_value_statuses(
    origins: Iterable[pd.Timestamp], rule: AvailabilityRule, region_count: int, config: StudyConfig
) -> pd.DataFrame:
    """Return, per origin and source, the status of the feature values the rule admits.

    A value is judged on the newest week it reads. Weather is judged by the single
    observed delay, trip records by the archived release dates.
    """
    rule_config = config_under_rule(rule, config)
    evidence = read_tlc_evidence()
    rows = []
    for origin_week in origins:
        origin = origin_date(origin_week)
        trip_week = latest_complete_week(
            last_usable_trip_day(origin, rule.information_set, rule_config)
        )
        weather_week = latest_complete_week(
            last_usable_weather_day(origin, rule.information_set, rule_config)
        )
        weather_out = weather_week + timedelta(days=6 + OBSERVED_WEATHER_DELAY_DAYS)
        statuses = {
            "trip_records": (
                trip_week_status(pd.Timestamp(trip_week), pd.Timestamp(origin), evidence),
                len(DEMAND_FEATURES),
            ),
            "weather": (
                RELEASED if weather_out <= origin else UNRELEASED,
                len(WEATHER_FEATURES) * region_count,
            ),
        }
        for source, (status, feature_values) in statuses.items():
            rows.append(
                {
                    "rule": rule.name,
                    "source": source,
                    "origin": origin,
                    "status": status,
                    "feature_values": feature_values,
                }
            )
    return pd.DataFrame(rows)


def availability_leakage_table(panel: pd.DataFrame, config: StudyConfig) -> pd.DataFrame:
    """Count released, unreleased and unverifiable feature values per source and rule."""
    first, last = config.experiments["coarse"]["evaluation_targets"]
    origins = origins_with_targets(panel, first, last)
    region_count = panel["region_code"].nunique()
    statuses = pd.concat(
        [
            feature_value_statuses(origins, rule, region_count, config)
            for rule in availability_rules(config)
        ]
    )
    basis = {
        "trip_records": "archived release dates per month",
        "weather": "one observed delay (7 days); no zero claimed",
    }
    rows = []
    for (source, rule), group in statuses.groupby(["source", "rule"], sort=False):
        values = group.groupby("status")["feature_values"].sum()
        verifiable = int((group["status"] != UNVERIFIED).sum())
        affected = int((group["status"] == UNRELEASED).sum())
        rows.append(
            {
                "source": source,
                "rule": rule,
                "evidence_basis": basis[source],
                "origins": len(group),
                "verifiable_origins": verifiable,
                "feature_values": int(group["feature_values"].sum()),
                **{f"{status}_values": int(values.get(status, 0)) for status in STATUS_PRIORITY},
                "origins_with_unreleased": affected,
                "share_of_origins": affected / len(group),
                "share_of_verifiable_origins": affected / verifiable if verifiable else 0.0,
            }
        )
    return pd.DataFrame(rows).sort_values("source", kind="stable", ignore_index=True)


def read_label_captures() -> pd.DataFrame:
    """Return each archived NYSERDA export: its capture day in New York and newest label."""
    evidence = pd.read_csv(EVIDENCE_DIR / "nyserda_release_dates.csv")
    exports = evidence[evidence["kind"] == "export"].copy()
    captured = pd.to_datetime(exports["captured_utc"], utc=True).dt.tz_convert(LOCAL_TIMEZONE)
    exports["capture_day"] = captured.dt.tz_localize(None).dt.normalize()
    exports["newest_label"] = pd.to_datetime(exports["newest_label"])
    return exports


def label_status(pickup_day: pd.Timestamp, label: pd.Timestamp, captures: pd.DataFrame) -> str:
    """Say whether an archived export shows a label released, or not, by a pickup day."""
    later = captures[captures["capture_day"] > pickup_day]
    if (later["newest_label"] < label).any():
        return UNRELEASED
    earlier = captures[captures["capture_day"] < pickup_day]
    return RELEASED if (earlier["newest_label"] >= label).any() else UNDETERMINED


def fuel_label_table(connection: duckdb.DuckDBPyConnection, config: StudyConfig) -> pd.DataFrame:
    """Count the trips whose fuel price label had not been released by the pickup day."""
    fine = config.experiments["fine"]
    test_first, test_end = fine["test_buckets"]
    days = connection.execute(
        load_sql("ablation/fuel_label_trips.sql"),
        {
            "bucket_count": fine["sample_bucket_count"],
            "test_bucket_first": test_first,
            "test_bucket_last": test_end - 1,
        },
    ).df()
    days["pickup_date"] = pd.to_datetime(days["pickup_date"])
    days["label_date"] = pd.to_datetime(days["label_date"])
    captures = read_label_captures()
    days["status"] = [
        label_status(day, label, captures)
        for day, label in zip(days["pickup_date"], days["label_date"], strict=True)
    ]
    recent = captures[captures["captured_utc"] >= RECENT_EXPORTS_FROM]
    minimum_delay = float(recent["next_label_missing_after_days"].min())
    label_age = (days["pickup_date"] - days["label_date"]).dt.days
    days["inferred_unreleased"] = label_age < minimum_delay

    month = days["pickup_date"].dt.strftime("%Y-%m")
    scopes = {
        "main_test_trips": (month.between(*fine["main_test_months"]), "test_trips"),
        "robustness_test_trips": (month.between(*fine["robustness_test_months"]), "test_trips"),
        "all_valid_trips": (month.notna(), "trips"),
    }
    rows = []
    for scope, (in_scope, count) in scopes.items():
        scoped = days[in_scope]
        total = int(scoped[count].sum())
        by_status = scoped.groupby("status")[count].sum()
        inferred = int(scoped.loc[scoped["inferred_unreleased"], count].sum())
        shown_unreleased = int(by_status.get(UNRELEASED, 0))
        rows.append(
            {
                "scope": scope,
                "trips_with_fuel_price": total,
                "label_shown_unreleased": shown_unreleased,
                "label_shown_released": int(by_status.get(RELEASED, 0)),
                "not_covered_by_an_export": int(by_status.get(UNDETERMINED, 0)),
                "share_shown_unreleased": shown_unreleased / total,
                "minimum_delay_seen_days": minimum_delay,
                "unreleased_if_minimum_delay_held": inferred,
                "share_unreleased_if_minimum_delay_held": inferred / total,
            }
        )
    return pd.DataFrame(rows)


def ridge_forecast_errors(
    extracts: CoarseExtracts, rung: str, rule: AvailabilityRule, config: StudyConfig
) -> tuple[float, np.ndarray]:
    """Refit one ridge rung under a rule; return its penalty and its New York City errors.

    The steps are those of the coarse task: the penalty is chosen on the selection year
    (the larger one on a tie), then a weekly rolling origin refits on every region.
    """
    rule_config = config_under_rule(rule, config)
    panel = build_coarse_panel(extracts, rule.information_set, rule_config)
    candidates = rule_config.experiments["coarse"]["ridge_alphas"]
    maes = {
        alpha: mean_absolute_error(ridge_selection_errors(panel, rung, alpha, rule_config))
        for alpha in candidates
    }
    alpha = min(candidates, key=lambda candidate: (maes[candidate], -candidate))
    first, last = rule_config.experiments["coarse"]["evaluation_targets"]
    errors = []
    for origin in origins_with_targets(panel, first, last):
        test = panel[
            (panel["origin_week"] == origin)
            & panel["has_target"]
            & (panel["region_code"] == DEMAND_REGION_CODE)
        ]
        training = training_rows(panel, origin, "main", rule_config)
        change = predict_change(training, test, rung, "ridge", alpha, rule_config)
        errors.append((test["target_price"] - (test["price"] + change)).to_numpy())
    return alpha, np.concatenate(errors)


def published_ridge_result(
    rung: str, information_set: str, config: StudyConfig
) -> tuple[float, float, int]:
    """Return the committed penalty, New York City MAE and forecast count of a ridge rung."""
    accuracy = pd.read_csv(config.tables_dir / "coarse_accuracy.csv")
    alphas = pd.read_csv(config.tables_dir / "coarse_ridge_alphas.csv")
    result = accuracy[
        (accuracy["information_set"] == information_set)
        & (accuracy["run"] == "main")
        & (accuracy["model"] == rung)
        & (accuracy["learner"] == "ridge")
        & (accuracy["scope"] == DEMAND_REGION_CODE)
    ].iloc[0]
    chosen = alphas[
        (alphas["information_set"] == information_set) & (alphas["rung"] == rung) & alphas["chosen"]
    ].iloc[0]
    return float(chosen["alpha"]), float(result["mae"]), int(result["forecasts"])


def availability_accuracy_table(extracts: CoarseExtracts, config: StudyConfig) -> pd.DataFrame:
    """Return the apparent MAE of C3 ridge on New York City under each availability rule.

    Published results are compared with each other, and refits with a refit of the
    measured-lag rule on the same warehouse, because the publisher has revised the weather
    since the published results were made (docs/decisions.md, 2026-12-28).
    """
    first, last = config.experiments["coarse"]["evaluation_targets"]
    target_weeks = len(pd.date_range(first, last, freq="W-MON"))
    rules = {rule.name: rule for rule in availability_rules(config)}
    results = []
    for rule, information_set in ((MEASURED, PRIMARY), (REFERENCE_DATE, SECONDARY)):
        alpha, mae, forecasts = published_ridge_result("C3", information_set, config)
        results.append((PUBLISHED, rule, alpha, mae, forecasts))
    for rule in (MEASURED, STATED_M2):
        alpha, errors = ridge_forecast_errors(extracts, "C3", rules[rule], config)
        results.append((REFITTED, rule, alpha, mean_absolute_error(errors), len(errors)))
    baselines = {source: mae for source, rule, _, mae, _ in results if rule == MEASURED}
    return pd.DataFrame(
        [
            {
                "result_source": source,
                "rule": rule,
                "rung": "C3",
                "learner": "ridge",
                "scope": DEMAND_REGION_CODE,
                "ridge_alpha": alpha,
                "target_weeks": target_weeks,
                "skipped_missing_price_week": target_weeks - forecasts,
                "forecasts": forecasts,
                "apparent_mae_usd": mae,
                "change_against_measured_usd": mae - baselines[source],
                "change_against_measured_percent": 100 * (mae / baselines[source] - 1),
            }
            for source, rule, alpha, mae, forecasts in results
        ]
    )


def run_design_ablation(config: StudyConfig) -> dict[str, pd.DataFrame]:
    """Run the three parts against the read-only warehouse and return their tables."""
    if not config.warehouse_path.exists():
        raise FileNotFoundError(f"{config.warehouse_path} is missing; run the warehouse stage")
    with duckdb.connect(str(config.warehouse_path), read_only=True) as connection:
        week_alignment = week_alignment_table(read_week_alignment(connection, config), config)
        logger.info("design ablation: week labels done")
        geography = geography_rollup_table(connection, config)
        logger.info("design ablation: geography done")
        fuel_labels = fuel_label_table(connection, config)
        logger.info("design ablation: fuel labels done")
    extracts = read_coarse_extracts(config)
    panel = build_coarse_panel(extracts, PRIMARY, config)
    return {
        "ablation_week_alignment": week_alignment,
        "ablation_geography_rollup": geography,
        "ablation_availability_leakage": availability_leakage_table(panel, config),
        "ablation_availability_accuracy": availability_accuracy_table(extracts, config),
        "ablation_fuel_label_release": fuel_labels,
    }


def ablation_summary(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Return a short stage summary of the design ablation."""
    geography = tables["ablation_geography_rollup"]
    naive = geography[(geography["design"] == NAIVE) & (geography["pickup_year"] == "all")]
    leakage = tables["ablation_availability_leakage"]
    return {
        "ablation_tables": len(tables),
        "ablation_naive_trips_dropped": int(naive["trips_dropped"].iloc[0]),
        "ablation_unreleased_values": int(leakage["unreleased_values"].sum()),
    }
