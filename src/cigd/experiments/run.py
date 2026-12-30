"""Run the experiments and write their result tables and forecasts."""

from collections.abc import Callable
from typing import Any

import pandas as pd

from cigd.config import StudyConfig
from cigd.experiments.coarse_task import coarse_summary, run_coarse_task
from cigd.experiments.design_ablation import ablation_summary, run_design_ablation
from cigd.experiments.fine_task import fine_summary, run_fine_task
from cigd.experiments.integration_cost import integration_summary, run_integration_cost
from cigd.experiments.weather_drift import drift_summary, run_weather_drift
from cigd.experiments.weather_sensitivity import run_weather_sensitivity, sensitivity_summary
from cigd.logging import get_logger

logger = get_logger(__name__)

# The order a full run uses. design_ablation, weather_drift and weather_sensitivity are
# exploratory and run only when named.
EXPERIMENT_NAMES = ("integration_cost", "coarse", "fine")


def write_tables(tables: dict[str, pd.DataFrame], config: StudyConfig) -> None:
    """Write each result table to results/tables/ as CSV with LF line endings."""
    config.tables_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(config.tables_dir / f"{name}.csv", index=False, lineterminator="\n")


def write_forecasts(forecasts: pd.DataFrame, name: str, config: StudyConfig) -> None:
    """Keep every forecast as Parquet next to the warehouse (too large for results/)."""
    folder = config.derived_dir / "experiments"
    folder.mkdir(parents=True, exist_ok=True)
    forecasts.to_parquet(folder / f"{name}.parquet", index=False)


def run_integration(config: StudyConfig) -> dict[str, Any]:
    """Run experiment A and write its tables."""
    tables = run_integration_cost(config)
    write_tables(tables, config)
    return integration_summary(tables)


def run_coarse(config: StudyConfig) -> dict[str, Any]:
    """Run the coarse-grain experiment and write its tables and forecasts."""
    tables, forecasts = run_coarse_task(config)
    write_tables(tables, config)
    write_forecasts(forecasts, "coarse_forecasts", config)
    return coarse_summary(tables)


def run_fine(config: StudyConfig) -> dict[str, Any]:
    """Run the fine-grain experiment and write its tables and predictions."""
    tables = run_fine_task(config)
    write_tables(tables, config)
    return fine_summary(tables)


def run_ablation(config: StudyConfig) -> dict[str, Any]:
    """Run the exploratory design ablation and write its tables."""
    tables = run_design_ablation(config)
    write_tables(tables, config)
    return ablation_summary(tables)


def run_drift(config: StudyConfig) -> dict[str, Any]:
    """Compare the revised weather download with the frozen series and write the table."""
    tables = run_weather_drift(config)
    write_tables(tables, config)
    return drift_summary(tables)


def run_sensitivity(config: StudyConfig) -> dict[str, Any]:
    """Rerun the coarse task on the revised weather and write the comparison tables."""
    tables = run_weather_sensitivity(config)
    write_tables(tables, config)
    return sensitivity_summary(tables)


EXPERIMENTS: dict[str, Callable[[StudyConfig], dict[str, Any]]] = {
    "integration_cost": run_integration,
    "coarse": run_coarse,
    "fine": run_fine,
    "design_ablation": run_ablation,
    "weather_drift": run_drift,
    "weather_sensitivity": run_sensitivity,
}


def run_experiments(config: StudyConfig, selected: str | None) -> dict[str, Any]:
    """Run the selected experiment, or the default ones in order, and return a stage summary."""
    summary: dict[str, Any] = {}
    for name in [selected] if selected else EXPERIMENT_NAMES:
        logger.info("experiment %s", name)
        summary.update(EXPERIMENTS[name](config))
    return summary
