"""Compare the revised Open-Meteo download with what is left of the frozen weather series.

Descriptive only; see the 2026-12-29 addition in the change log of docs/analysis_plan.md.
Both sets of files are read from provenance/, because Open-Meteo no longer serves the old values.
"""

import json
from pathlib import Path
from typing import Any

import pandas as pd

from cigd.config import StudyConfig, load_config
from cigd.ingest.manifest import read_manifest, sha256_of_file
from cigd.ingest.open_meteo import SOURCE, weather_path
from cigd.profiling.weather import WEATHER_VARIABLES, profile_weather
from cigd.reference import read_regions

REVISED_FOLDER = "open_meteo_2026_rebuild"
FROZEN_FOLDER = "open_meteo_2026_october_smoke"
# Columns of profile_weather.csv that summarise values, with the variable each describes.
SUMMARY_COLUMNS = {
    "mean_temperature_c": ("temperature_2m_mean", "mean"),
    "min_temperature_c": ("temperature_2m_min", "minimum"),
    "max_temperature_c": ("temperature_2m_max", "maximum"),
    "max_daily_precipitation_mm": ("precipitation_sum", "maximum"),
    "max_daily_snowfall_cm": ("snowfall_sum", "maximum"),
}


def archive_dir(config: StudyConfig, folder: str) -> Path:
    """Return a committed weather folder, next to the manifest."""
    return config.manifest_path.parent / folder


def read_daily_weather(path: Path) -> pd.DataFrame:
    """Read one saved Open-Meteo response as one row per day."""
    daily = json.loads(path.read_text(encoding="utf-8"))["daily"]
    frame = pd.DataFrame(daily).rename(columns={"time": "weather_date"})
    frame["weather_date"] = pd.to_datetime(frame["weather_date"])
    return frame


def frozen_daily_weather(region_code: str, config: StudyConfig) -> pd.DataFrame:
    """Return a region's frozen smoke-window days, refusing a file that is not the frozen one."""
    file_name = weather_path(load_config("smoke"), region_code).name
    path = archive_dir(config, FROZEN_FOLDER) / file_name
    committed = read_manifest(config.manifest_path)[(SOURCE, path.name)]
    if sha256_of_file(path) != committed.sha256:
        raise ValueError(f"{path.name} does not match the frozen manifest")
    return read_daily_weather(path)


def daily_differences(config: StudyConfig) -> pd.DataFrame:
    """Return old and new values per region, variable and day of the overlap."""
    frames = []
    for region_code in read_regions().region_code:
        old = frozen_daily_weather(region_code, config).melt("weather_date", value_name="old")
        revised_path = archive_dir(config, REVISED_FOLDER) / weather_path(config, region_code).name
        new = read_daily_weather(revised_path).melt("weather_date", value_name="new")
        paired = old.merge(new, on=["weather_date", "variable"], validate="one_to_one")
        paired.insert(0, "region_code", region_code)
        frames.append(paired)
    differences = pd.concat(frames, ignore_index=True)
    differences["change"] = (differences["new"] - differences["old"]).abs()
    return differences


def daily_drift_rows(differences: pd.DataFrame) -> list[dict[str, Any]]:
    """Summarise the changed days per region and variable."""
    rows = []
    for region_code, region in differences.groupby("region_code"):
        for variable in WEATHER_VARIABLES:
            days = region[region["variable"] == variable]
            changed = days[days["change"] > 0]
            rows.append(
                {
                    "comparison": "daily",
                    "region_code": region_code,
                    "variable": variable,
                    "statistic": "daily value",
                    "first_day": days["weather_date"].min().date(),
                    "last_day": days["weather_date"].max().date(),
                    "days_compared": len(days),
                    "days_changed": len(changed),
                    "mean_absolute_change": round(days["change"].mean(), 4),
                    "mean_absolute_change_on_changed_days": round(changed["change"].mean(), 4),
                    "max_absolute_change": round(days["change"].max(), 4),
                    "first_changed_date": changed["weather_date"].min().date(),
                    "last_changed_date": changed["weather_date"].max().date(),
                }
            )
    return rows


def summary_drift_rows(config: StudyConfig) -> list[dict[str, Any]]:
    """Compare the committed full-period summaries with those of the revised download."""
    committed = pd.read_csv(config.tables_dir / "profile_weather.csv").set_index("region_code")
    revised_frames = []
    for region_code in committed.index:
        path = archive_dir(config, REVISED_FOLDER) / weather_path(config, region_code).name
        revised_frames.append(read_daily_weather(path).assign(region_code=region_code))
    revised = profile_weather(pd.concat(revised_frames)).set_index("region_code")
    rows = []
    for region_code in committed.index:
        for column, (variable, statistic) in SUMMARY_COLUMNS.items():
            old, new = committed.loc[region_code, column], revised.loc[region_code, column]
            rows.append(
                {
                    "comparison": "period_summary",
                    "region_code": region_code,
                    "variable": variable,
                    "statistic": statistic,
                    "first_day": revised.loc[region_code, "first_day"],
                    "last_day": revised.loc[region_code, "last_day"],
                    "old_value": round(float(old), 4),
                    "new_value": round(float(new), 4),
                    "summary_change": round(float(new - old), 4),
                }
            )
    return rows


def run_weather_drift(config: StudyConfig) -> dict[str, pd.DataFrame]:
    """Return the drift table: daily rows first, then full-period summaries."""
    if config.profile != "full":
        raise ValueError("the weather drift compares the full-period download; use --profile full")
    table = pd.DataFrame(
        [*daily_drift_rows(daily_differences(config)), *summary_drift_rows(config)]
    )
    # Whole numbers stay whole although the summary rows leave them blank.
    for column in ("days_compared", "days_changed"):
        table[column] = table[column].astype("Int64")
    return {"ablation_weather_drift": table}


def drift_summary(tables: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Return a short stage summary of the weather drift."""
    table = tables["ablation_weather_drift"]
    return {
        "drift_rows": len(table),
        "drift_values_compared": int(table["days_compared"].sum()),
        "drift_values_changed": int(table["days_changed"].sum()),
    }
