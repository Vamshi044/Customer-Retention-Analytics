"""
Run the entire analysis end to end, in dependency order.

    python src/run_all.py

Every stage is idempotent: running this twice produces identical outputs, because the only
sources of randomness (the train/test split and the cross-validation folds) are seeded from
config.RANDOM_STATE.

Stage order and why it is this order:

    1. data_quality      profiles and cleans the raw extract
    2. build_database     loads the cleaned data into SQLite
    3. eda                figures and tables from the cleaned data
    4. churn_model        fits the model and scores every customer
    5. revenue_risk       revenue at risk, segmentation, save list  (needs 4)
    6. business_case      cost, benefit, payback, break-even       (needs 5)
    7. dashboard_exports  Power BI input layer                     (needs 6)
    8. sql_analysis       runs LAST, not first

Stage 8 is deliberately last. The customer-profile, churn and revenue SQL only need the
`customers` table and could run at step 3, but 04_retention_priority.sql joins the
`customer_scores` and `retention_save_list` tables that the scoring stages write. Running the
whole SQL suite at the end means every query executes against a complete database and the
report contains no skipped sections.
"""

from __future__ import annotations

import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sql"))

import business_case
import build_database
import churn_model
import dashboard_exports
import data_quality
import eda
import revenue_risk
import run_sql_analysis

from config import METRICS_JSON, PROJECT_ROOT
from utils import get_logger, load_metrics, money

LOG = get_logger("run_all")

STAGES = [
    ("1/8  Data quality and cleaning", data_quality.main),
    ("2/8  Build SQLite database", build_database.main),
    ("3/8  Exploratory data analysis", eda.main),
    ("4/8  Logistic regression churn model", churn_model.main),
    ("5/8  Revenue at risk, segmentation, save list", revenue_risk.main),
    ("6/8  Business case", business_case.main),
    ("7/8  Dashboard exports", dashboard_exports.main),
    ("8/8  SQL analysis suite", run_sql_analysis.main),
]


def summarise() -> None:
    """Print the headline numbers so a full run ends with the figures the docs quote."""
    metrics = load_metrics()
    data = metrics.get("data", {})
    model = metrics.get("model", {})
    risk = metrics.get("revenue_risk", {})
    case = metrics.get("business_case", {})

    LOG.info("")
    LOG.info("=" * 78)
    LOG.info("HEADLINE RESULTS")
    LOG.info("=" * 78)
    LOG.info("Customers analysed ................ %s", f"{data.get('total_customers', 0):,}")
    LOG.info("Churn rate ........................ %.2f%%", data.get("churn_rate", 0) * 100)
    LOG.info("Active customers .................. %s", f"{risk.get('active_customers', 0):,}")
    LOG.info("Active annual revenue ............. %s", money(risk.get("active_annual_revenue", 0)))
    LOG.info("")
    LOG.info("Model ROC-AUC (hold-out) .......... %.4f", model.get("roc_auc", 0))
    LOG.info("Recall / precision at 0.50 ........ %.1f%% / %.1f%%",
             model.get("recall_at_050", 0) * 100, model.get("precision_at_050", 0) * 100)
    LOG.info("Brier score (calibration) ......... %.4f", model.get("brier_score", 0))
    LOG.info("")
    LOG.info("Expected revenue AT RISK .......... %s  (%.1f%% of active base)",
             money(risk.get("expected_revenue_at_risk", 0)),
             risk.get("revenue_at_risk_pct_of_active_base", 0) * 100)
    LOG.info("Revenue ALREADY LOST .............. %s  (historical, separate)",
             money(risk.get("revenue_already_lost_annualised", 0)))
    LOG.info("High-risk customers ............... %s (%.1f%% of base, %.1f%% of risk)",
             f"{risk.get('high_risk_customers', 0):,}",
             risk.get("high_risk_pct_of_active", 0) * 100,
             risk.get("high_risk_share_of_total_risk", 0) * 100)
    LOG.info("High risk / high value ............ %s customers, %s at risk",
             f"{risk.get('hrhv_customers', 0):,}", money(risk.get("hrhv_revenue_at_risk", 0)))
    LOG.info("")
    LOG.info("Save list ......................... %s customers",
             f"{risk.get('save_list_size', 0):,}")
    LOG.info("Expected retained revenue ......... %s",
             money(risk.get("save_list_expected_retained_revenue", 0)))
    LOG.info("Programme cost / net benefit ...... %s / %s",
             money(case.get("total_cost", 0)), money(case.get("net_benefit", 0)))
    LOG.info("Payback ........................... %.1f months", case.get("payback_months", 0))
    LOG.info("Break-even save rate .............. %.1f%% (assumed %.0f%%)",
             case.get("break_even_save_rate", 0) * 100, case.get("save_rate_assumed", 0) * 100)
    LOG.info("=" * 78)
    LOG.info("Metrics register: %s", METRICS_JSON.relative_to(PROJECT_ROOT))


def main() -> int:
    started = time.perf_counter()
    LOG.info("Customer Retention Analytics & Revenue Intelligence - full pipeline")
    LOG.info("Project root: %s", PROJECT_ROOT)

    for label, stage in STAGES:
        stage_start = time.perf_counter()
        LOG.info("")
        LOG.info(">>> %s", label)
        try:
            stage()
        except Exception:  # noqa: BLE001 - report which stage failed, then stop
            LOG.error("STAGE FAILED: %s", label)
            traceback.print_exc()
            return 1
        LOG.info("<<< %s complete in %.1fs", label, time.perf_counter() - stage_start)

    summarise()
    LOG.info("Pipeline finished in %.1fs", time.perf_counter() - started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
