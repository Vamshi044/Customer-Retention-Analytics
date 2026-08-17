"""
Stage 7 - Build the Power BI input layer.

DESIGN DECISION: one flat customer table, not a star schema.
-----------------------------------------------------------
At 7,043 rows with low-cardinality attributes, a snowflaked model would add relationship
management and DAX complexity while saving a trivial amount of memory. Power BI's engine
compresses this table to a few hundred kilobytes. A single flat fact table at customer grain
is the correct engineering choice here, and saying so is more defensible in an interview than
building a star schema to look sophisticated. The one genuine dimension - zip-code population
- is kept separate because it is a real many-to-one lookup.

Files written to dashboard/data/:
    customers.csv        one row per customer: attributes, churn score, risk, value, segment
    save_list.csv        the prioritised contact list
    kpi_summary.csv      one row of headline KPIs, so cards cannot drift from the analysis
    churn_drivers.csv    odds ratios for the driver visual
    assumptions.csv      the assumption register, for an on-report transparency panel
    zip_population.csv   geographic lookup

Run:  python src/dashboard_exports.py
"""

from __future__ import annotations

import pandas as pd

from config import (
    AGENT_HOURLY_COST,
    CONTACT_MINUTES,
    DASHBOARD_DATA_DIR,
    ID_COLUMN,
    IMPLEMENTATION_HOURS,
    INCENTIVE_COST_PER_CONTACT,
    RAW_ZIP_CSV,
    REVENUE_HORIZON_MONTHS,
    RISK_THRESHOLD,
    SAVE_LIST_CSV,
    SAVE_RATE,
    SCORED_CSV,
    TABLES_DIR,
    annual_contact_capacity,
    cost_per_contacted_customer,
    ensure_dirs,
    implementation_cost,
)
from utils import banner, get_logger, load_metrics, money, save_table, update_metrics

LOG = get_logger("dashboard_exports")

# Columns the dashboard needs, in a deliberate order. Anything not listed is intentionally
# withheld: the raw repair flags and the cumulative billing components would invite a report
# author to build a visual on a field whose meaning needs a paragraph of explanation.
CUSTOMER_COLUMNS = [
    ID_COLUMN,
    # Segmentation and risk
    "churn_probability", "risk_band", "is_high_risk", "risk_tier", "value_tier",
    "risk_value_segment", "score_basis",
    # Revenue measures
    "monthly_recurring_revenue", "annual_revenue", "expected_revenue_at_risk",
    "revenue_already_lost", "total_revenue",
    # Status
    "customer_status", "churn_flag", "is_active", "churn_category", "churn_reason",
    # Contract and billing attributes
    "contract", "payment_method", "paperless_billing", "offer",
    # Lifecycle
    "tenure_months", "tenure_group", "revenue_band",
    # Demographics
    "gender", "age", "age_group", "married", "num_dependents",
    "num_referrals", "referral_group",
    # Services
    "phone_service", "multiple_lines", "internet_service", "internet_type",
    "avg_monthly_gb", "online_security", "online_backup", "device_protection",
    "premium_tech_support", "streaming_tv", "streaming_movies", "streaming_music",
    "unlimited_data", "addon_services", "has_support_addons", "has_internet",
    # Geography
    "city", "zip_code", "latitude", "longitude",
]


def build_kpi_summary() -> pd.DataFrame:
    """One row of headline KPIs, sourced from the metrics register.

    The dashboard's cards read these values rather than recomputing them in DAX. That
    guarantees a card and the README cannot disagree, which is the most common way a
    portfolio dashboard loses credibility.
    """
    metrics = load_metrics()
    data = metrics.get("data", {})
    model = metrics.get("model", {})
    risk = metrics.get("revenue_risk", {})
    case = metrics.get("business_case", {})

    rows = [
        ("Total customers", data.get("total_customers"), "count"),
        ("Active customers", risk.get("active_customers"), "count"),
        ("Churned customers", data.get("churned_customers"), "count"),
        ("Churn rate", data.get("churn_rate"), "percent"),
        ("Active annual revenue", risk.get("active_annual_revenue"), "currency"),
        ("Expected revenue at risk", risk.get("expected_revenue_at_risk"), "currency"),
        ("Revenue at risk % of base", risk.get("revenue_at_risk_pct_of_active_base"), "percent"),
        ("Revenue already lost (annualised)", risk.get("revenue_already_lost_annualised"),
         "currency"),
        ("High-risk customers", risk.get("high_risk_customers"), "count"),
        ("High-risk share of risk", risk.get("high_risk_share_of_total_risk"), "percent"),
        ("High risk / high value customers", risk.get("hrhv_customers"), "count"),
        ("High risk / high value revenue at risk", risk.get("hrhv_revenue_at_risk"), "currency"),
        ("Save list size", risk.get("save_list_size"), "count"),
        ("Expected retained revenue", risk.get("save_list_expected_retained_revenue"),
         "currency"),
        ("Model ROC-AUC", model.get("roc_auc"), "decimal"),
        ("Model recall at 0.50", model.get("recall_at_050"), "percent"),
        ("Model precision at 0.50", model.get("precision_at_050"), "percent"),
        ("Programme net benefit", case.get("net_benefit"), "currency"),
        ("Programme payback (months)", case.get("payback_months"), "decimal"),
        ("Break-even save rate", case.get("break_even_save_rate"), "percent"),
    ]
    return pd.DataFrame(rows, columns=["kpi", "value", "format"])


def build_assumptions() -> pd.DataFrame:
    """The assumption register, so the dashboard can show what is modelled vs measured."""
    rows = [
        ("Save rate", f"{SAVE_RATE:.0%}", "ASSUMED",
         "Share of contacted at-risk customers retained. Not measurable from this dataset; "
         "break-even value is computed in the business case."),
        ("Cost per contact", money(cost_per_contacted_customer()), "ASSUMED",
         f"{CONTACT_MINUTES} min agent time at {money(AGENT_HOURLY_COST)}/hr plus a "
         f"{money(INCENTIVE_COST_PER_CONTACT)} incentive charged on every contact."),
        ("Implementation cost", money(implementation_cost()), "ASSUMED",
         f"{IMPLEMENTATION_HOURS} build hours plus tooling and training."),
        ("Outreach capacity", f"{annual_contact_capacity():,} contacts/year", "ASSUMED",
         "5 agents x 10 contacts/day x 20 days x 12 months."),
        ("Revenue horizon", f"{REVENUE_HORIZON_MONTHS} months", "ASSUMED",
         "Keeps benefit comparable to ARR and avoids multi-year survival assumptions."),
        ("Risk threshold", f"{RISK_THRESHOLD:.2f}", "CHOSEN",
         "Operating point for the high-risk flag; the F1-optimal alternative is reported "
         "in the model metrics."),
        ("Churn probability", "model output", "MEASURED",
         "Out-of-fold logistic regression prediction, calibration validated."),
        ("Annual revenue", "monthly recurring revenue x 12", "MEASURED",
         "Monthly charge plus average long-distance spend, from the source data."),
        ("Revenue at risk", "churn probability x annual revenue", "DERIVED",
         "Forward-looking expected value over the ACTIVE base only."),
    ]
    return pd.DataFrame(rows, columns=["assumption", "value", "status", "note"])


def main() -> None:
    ensure_dirs()
    DASHBOARD_DATA_DIR.mkdir(parents=True, exist_ok=True)
    banner(LOG, "Stage 7 - Dashboard exports")

    if not SCORED_CSV.exists():
        raise FileNotFoundError("Run `python src/revenue_risk.py` before exporting.")

    scored = pd.read_csv(SCORED_CSV, keep_default_na=False, na_values=[""])
    missing = [c for c in CUSTOMER_COLUMNS if c not in scored.columns]
    if missing:
        raise ValueError(f"Scored dataset is missing dashboard columns: {missing}")

    customers = scored[CUSTOMER_COLUMNS].copy()
    customers.to_csv(DASHBOARD_DATA_DIR / "customers.csv", index=False)
    LOG.info("customers.csv        %s rows x %s columns",
             f"{len(customers):,}", customers.shape[1])

    save_list = pd.read_csv(SAVE_LIST_CSV)
    save_list.to_csv(DASHBOARD_DATA_DIR / "save_list.csv", index=False)
    LOG.info("save_list.csv        %s rows x %s columns",
             f"{len(save_list):,}", save_list.shape[1])

    kpis = build_kpi_summary()
    kpis.to_csv(DASHBOARD_DATA_DIR / "kpi_summary.csv", index=False)
    missing_kpis = kpis[kpis["value"].isna()]
    if len(missing_kpis):
        LOG.warning("%d KPIs are unresolved - run the full pipeline: %s",
                    len(missing_kpis), list(missing_kpis["kpi"]))
    else:
        LOG.info("kpi_summary.csv      %d KPIs, all resolved", len(kpis))

    drivers_path = TABLES_DIR / "odds_ratios.csv"
    if drivers_path.exists():
        drivers = pd.read_csv(drivers_path)
        keep = ["feature", "comparison", "odds_ratio_scaled", "or_scaled_ci_low",
                "or_scaled_ci_high", "p_value", "significant_at_05", "direction",
                "pct_change_in_odds", "feature_type"]
        drivers = drivers[[c for c in keep if c in drivers.columns]]
        drivers.to_csv(DASHBOARD_DATA_DIR / "churn_drivers.csv", index=False)
        LOG.info("churn_drivers.csv    %s drivers", f"{len(drivers):,}")

    assumptions = build_assumptions()
    assumptions.to_csv(DASHBOARD_DATA_DIR / "assumptions.csv", index=False)
    LOG.info("assumptions.csv      %d entries", len(assumptions))

    if RAW_ZIP_CSV.exists():
        zips = pd.read_csv(RAW_ZIP_CSV).rename(
            columns={"Zip Code": "zip_code", "Population": "population"}
        )
        zips.to_csv(DASHBOARD_DATA_DIR / "zip_population.csv", index=False)
        LOG.info("zip_population.csv   %s rows", f"{len(zips):,}")

    save_table(kpis, "dashboard_kpi_summary")
    save_table(assumptions, "dashboard_assumptions")

    update_metrics("dashboard", {
        "customer_rows_exported": int(len(customers)),
        "customer_columns_exported": int(customers.shape[1]),
        "save_list_rows_exported": int(len(save_list)),
        "kpis_published": int(len(kpis)),
        "kpis_unresolved": int(len(missing_kpis)),
        "export_files": 6 if RAW_ZIP_CSV.exists() else 5,
    })

    LOG.info("Dashboard inputs written to %s", DASHBOARD_DATA_DIR.name)


if __name__ == "__main__":
    main()
