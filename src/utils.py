"""Shared helpers: logging, table/figure writing, and the metrics register.

The metrics register is the mechanism that keeps the documentation honest. Every stage
of the pipeline writes its headline numbers into outputs/metrics.json, and the README
and business analysis documents quote only numbers that exist in that file. The final
audit script re-reads it and fails if a documented number has drifted.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")  # headless: the pipeline must run without a display
import matplotlib.pyplot as plt
import pandas as pd

from config import FIGURE_DPI, FIGURES_DIR, METRICS_JSON, TABLES_DIR


# --------------------------------------------------------------------------------------
# Logging
# --------------------------------------------------------------------------------------

def get_logger(name: str) -> logging.Logger:
    """Return a configured logger that prints once, even if a module is re-imported."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s",
                                               datefmt="%H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def banner(logger: logging.Logger, title: str) -> None:
    """Print a visually distinct stage header so long pipeline runs stay readable."""
    logger.info("=" * 78)
    logger.info(title.upper())
    logger.info("=" * 78)


# --------------------------------------------------------------------------------------
# Artifact writers
# --------------------------------------------------------------------------------------

def save_table(df: pd.DataFrame, name: str, index: bool = False) -> Path:
    """Write a result table to outputs/tables as CSV and return the path."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    path = TABLES_DIR / f"{name}.csv"
    df.to_csv(path, index=index)
    return path


def save_figure(fig: plt.Figure, name: str) -> Path:
    """Write a figure to outputs/figures as PNG, then close it to free memory."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    path = FIGURES_DIR / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=FIGURE_DPI, bbox_inches="tight")
    plt.close(fig)
    return path


# --------------------------------------------------------------------------------------
# Metrics register
# --------------------------------------------------------------------------------------

def load_metrics() -> dict[str, Any]:
    """Read the metrics register, returning an empty dict if it does not exist yet."""
    if METRICS_JSON.exists():
        with open(METRICS_JSON, "r", encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def update_metrics(section: str, values: dict[str, Any]) -> dict[str, Any]:
    """Merge a stage's headline numbers into outputs/metrics.json under `section`."""
    metrics = load_metrics()
    metrics.setdefault(section, {}).update(_jsonable(values))
    METRICS_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(METRICS_JSON, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, indent=2, sort_keys=True)
    return metrics


def _jsonable(obj: Any) -> Any:
    """Convert numpy/pandas scalars into plain Python types so json.dump succeeds."""
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            return obj.item()
        except (ValueError, AttributeError):
            pass
    if isinstance(obj, Path):
        return str(obj)
    return obj


# --------------------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------------------

def money(value: float) -> str:
    """Format a monetary amount for logs and markdown tables."""
    return f"${value:,.0f}"


def money_m(value: float) -> str:
    """Format a monetary amount in millions, e.g. $1.42M."""
    return f"${value / 1_000_000:.2f}M"


def pct(value: float, decimals: int = 1) -> str:
    """Format a proportion (0-1) as a percentage string."""
    return f"{value * 100:.{decimals}f}%"
