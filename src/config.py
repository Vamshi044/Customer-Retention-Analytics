"""
Central configuration for Customer Retention Analytics & Revenue Intelligence.

Every path, schema decision, modelling choice and business assumption lives here exactly
once. Nothing downstream hard-codes a number, so a reviewer who wants to challenge an
assumption edits this file and the whole project - tables, figures, business case,
dashboard extracts, README metrics - moves with it.

Dataset: IBM Telco customer churn, Q2 2022 California extract (38 columns, 7,043
customers) as distributed by Maven Analytics. See data/README.md and ATTRIBUTION.md.

Currency: the source data does not state a currency. All monetary values are treated as
USD and should be read as "currency units".
"""

from __future__ import annotations

from pathlib import Path

# --------------------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"

SQL_DIR = PROJECT_ROOT / "sql"

OUTPUTS_DIR = PROJECT_ROOT / "outputs"
FIGURES_DIR = OUTPUTS_DIR / "figures"
TABLES_DIR = OUTPUTS_DIR / "tables"
MODELS_DIR = OUTPUTS_DIR / "models"

DASHBOARD_DIR = PROJECT_ROOT / "dashboard"
DASHBOARD_DATA_DIR = DASHBOARD_DIR / "data"

DOCS_DIR = PROJECT_ROOT / "docs"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Key files
RAW_CSV = RAW_DIR / "telecom_customer_churn.csv"
RAW_ZIP_CSV = RAW_DIR / "telecom_zipcode_population.csv"
RAW_DICT_CSV = RAW_DIR / "telecom_data_dictionary.csv"

CLEAN_CSV = PROCESSED_DIR / "customers_clean.csv"
SCORED_CSV = PROCESSED_DIR / "customer_scores.csv"
SAVE_LIST_CSV = PROCESSED_DIR / "retention_save_list.csv"
DATABASE = PROCESSED_DIR / "novatel.db"

# Single machine-readable register holding every headline number the docs quote.
METRICS_JSON = OUTPUTS_DIR / "metrics.json"

ALL_DIRS = [
    PROCESSED_DIR, FIGURES_DIR, TABLES_DIR, MODELS_DIR, DASHBOARD_DATA_DIR, REPORTS_DIR,
]


def ensure_dirs() -> None:
    """Create every output directory the pipeline writes into."""
    for directory in ALL_DIRS:
        directory.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------------------
# Dataset contract
# --------------------------------------------------------------------------------------
# Verified against the file committed to data/raw. The pipeline and tests assert these,
# so a swapped or truncated extract fails loudly instead of silently changing every
# number in the README.

EXPECTED_RAW_ROWS = 7043
EXPECTED_RAW_COLUMNS = 38
RAW_SHA256 = "9309f4308b9111da3604c1b13c337de40fd2de16c9dd75904f3b0d2bf5b5beed"

# The source file uses spaced, title-cased headers ("Tenure in Months") which are painful
# to quote in SQL and inconsistent in Python. They are mapped once, here, to snake_case.
# docs/data_dictionary.md publishes this mapping so the lineage stays traceable.
COLUMN_RENAME = {
    "Customer ID": "customer_id",
    "Gender": "gender",
    "Age": "age",
    "Married": "married",
    "Number of Dependents": "num_dependents",
    "City": "city",
    "Zip Code": "zip_code",
    "Latitude": "latitude",
    "Longitude": "longitude",
    "Number of Referrals": "num_referrals",
    "Tenure in Months": "tenure_months",
    "Offer": "offer",
    "Phone Service": "phone_service",
    "Avg Monthly Long Distance Charges": "avg_monthly_long_distance",
    "Multiple Lines": "multiple_lines",
    "Internet Service": "internet_service",
    "Internet Type": "internet_type",
    "Avg Monthly GB Download": "avg_monthly_gb",
    "Online Security": "online_security",
    "Online Backup": "online_backup",
    "Device Protection Plan": "device_protection",
    "Premium Tech Support": "premium_tech_support",
    "Streaming TV": "streaming_tv",
    "Streaming Movies": "streaming_movies",
    "Streaming Music": "streaming_music",
    "Unlimited Data": "unlimited_data",
    "Contract": "contract",
    "Paperless Billing": "paperless_billing",
    "Payment Method": "payment_method",
    "Monthly Charge": "monthly_charge",
    "Total Charges": "total_charges",
    "Total Refunds": "total_refunds",
    "Total Extra Data Charges": "total_extra_data_charges",
    "Total Long Distance Charges": "total_long_distance_charges",
    "Total Revenue": "total_revenue",
    "Customer Status": "customer_status",
    "Churn Category": "churn_category",
    "Churn Reason": "churn_reason",
}

ID_COLUMN = "customer_id"
STATUS_COLUMN = "customer_status"
TARGET_COLUMN = "churn_flag"

NUMERIC_SOURCE_COLUMNS = [
    "age", "num_dependents", "zip_code", "latitude", "longitude", "num_referrals",
    "tenure_months", "avg_monthly_long_distance", "avg_monthly_gb", "monthly_charge",
    "total_charges", "total_refunds", "total_extra_data_charges",
    "total_long_distance_charges", "total_revenue",
]

# Add-ons that only exist for customers who buy internet. In the raw file these are
# genuinely empty for the 1,526 customers with no internet service, which is structural
# absence rather than unknown data, so they are filled with "No".
INTERNET_DEPENDENT_COLUMNS = [
    "internet_type", "avg_monthly_gb", "online_security", "online_backup",
    "device_protection", "premium_tech_support", "streaming_tv", "streaming_movies",
    "streaming_music", "unlimited_data",
]
# Same pattern for the 682 customers with no phone service.
PHONE_DEPENDENT_COLUMNS = ["multiple_lines", "avg_monthly_long_distance"]

# Populated only for customers who left, so they describe the outcome rather than predict
# it. Using them as model features would leak the target. They are kept for descriptive
# "why did they leave" reporting and are excluded from the model matrix.
LEAKAGE_COLUMNS = ["churn_category", "churn_reason", "customer_status"]

# The six paid internet add-ons, counted into `addon_services`.
ADDON_COLUMNS = [
    "online_security", "online_backup", "device_protection", "premium_tech_support",
    "streaming_tv", "streaming_movies",
]

# --------------------------------------------------------------------------------------
# Target definition
# --------------------------------------------------------------------------------------
# customer_status has three levels: Churned (1,869), Stayed (4,720), Joined (454).
#
# "Joined" customers signed up during the observation quarter. They had only a fraction of
# the quarter in which they could possibly have churned, so labelling them as retained
# treats a censored observation as a confirmed negative. Because tenure is the single
# strongest churn signal in this data, 454 very-low-tenure guaranteed-negatives would bias
# the tenure coefficient towards zero and weaken the most important driver in the model.
#
# Decision: train and evaluate on Churned vs Stayed only. Joined customers are excluded
# from training but are still scored, because they are part of the revenue base the
# retention programme has to protect. revenue_risk.py reports the at-risk figure both
# including and excluding them so the effect of this choice is visible, not hidden.
TRAINING_STATUSES = ["Churned", "Stayed"]
CHURNED_STATUS = "Churned"
JOINED_STATUS = "Joined"

# --------------------------------------------------------------------------------------
# Model features
# --------------------------------------------------------------------------------------
# Cumulative totals (total_charges, total_revenue, total_long_distance_charges, ...) are
# excluded from the model. They are near-deterministic products of tenure and the monthly
# rate, so they add almost no independent signal while making the odds ratios unstable -
# and interpretable odds ratios are the reason logistic regression was chosen.
# They remain available for descriptive value reporting.
EXCLUDED_FROM_MODEL = [
    "customer_id", "city", "zip_code", "latitude", "longitude",  # identifiers / geography
    "total_charges", "total_revenue", "total_refunds",           # cumulative outcomes
    "total_extra_data_charges", "total_long_distance_charges",
    "internet_service",   # perfectly implied by internet_type == "No internet service"
]

# `num_referrals` is deliberately NOT here. It enters the model as the banded categorical
# `referral_group` instead, for two measured reasons:
#
#   1. Non-monotonicity. Churn by referral band is 36.1% (none), 41.0% (1-2), 8.3% (3-6),
#      1.3% (7+). A single linear slope cannot represent a relationship that rises then
#      collapses, so it misspecifies the model.
#   2. Structural nesting. All 3,641 unmarried customers have exactly zero referrals -
#      referrals exist only among married customers. Combined with the misspecification
#      above, the linear term forced `married` to absorb a compensating coefficient and
#      report an odds ratio of 4.83, implying marriage nearly quintuples churn odds. That
#      was an artifact, not a finding: the bivariate churn rate for married customers is
#      20.2% against 36.7% for unmarried.
#
# Banding referrals removes the artifact. `married` falls to OR 1.54 with p = 0.077, i.e.
# no significant independent association once advocacy behaviour is accounted for, and
# cross-validated AUC is unchanged (0.9114 versus 0.9117). The evidence for this decision
# is regenerated into outputs/tables/model_specification_comparison.csv on every run.
MODEL_NUMERIC_FEATURES = [
    "age", "num_dependents", "tenure_months",
    "avg_monthly_long_distance", "avg_monthly_gb", "monthly_charge",
]

MODEL_CATEGORICAL_FEATURES = [
    "gender", "married", "referral_group", "offer", "phone_service", "multiple_lines",
    "internet_type", "online_security", "online_backup", "device_protection",
    "premium_tech_support", "streaming_tv", "streaming_movies", "streaming_music",
    "unlimited_data", "contract", "paperless_billing", "payment_method",
]

# Reference level for each categorical, so odds ratios read against a deliberate baseline
# ("versus a month-to-month contract") instead of whichever level sorts first.
CATEGORICAL_REFERENCE = {
    "gender": "Male",
    "married": "No",
    "referral_group": "No referrals",
    "offer": "None",
    "phone_service": "No",
    "multiple_lines": "No",
    # DSL rather than "No internet service". The business question is which access
    # technology churns, so fibre should be compared against another paying technology.
    # Against the no-internet group the ratio would conflate "owns internet at all" with
    # "which technology", and that group also has the lowest spend in the base.
    "internet_type": "DSL",
    "online_security": "No",
    "online_backup": "No",
    "device_protection": "No",
    "premium_tech_support": "No",
    "streaming_tv": "No",
    "streaming_movies": "No",
    "streaming_music": "No",
    "unlimited_data": "No",
    "contract": "Month-to-Month",
    "paperless_billing": "No",
    "payment_method": "Credit Card",
}

# Alternative specifications the model stage fits and reports, so the choice above is
# evidenced rather than asserted. Each entry is (label, numeric override, categorical
# override) applied on top of the lists above.
SPECIFICATION_TESTS = [
    ("A: num_referrals as a linear term (rejected)", ["num_referrals"], ["referral_group"]),
    ("B: referral_group banded (chosen)", [], []),
]

# --------------------------------------------------------------------------------------
# Modelling choices
# --------------------------------------------------------------------------------------

RANDOM_STATE = 42
TEST_SIZE = 0.20
CV_FOLDS = 5

# Inverse regularisation strength. A very large C is effectively an unpenalised fit, which
# keeps odds ratios unbiased. churn_model.py cross-validates the grid and reports whether
# a regularised optimum predicts materially better before this choice is accepted.
LOGREG_C = 1.0e6
LOGREG_C_GRID = [0.01, 0.1, 1.0, 10.0, 100.0, 1.0e6]
LOGREG_MAX_ITER = 5000

# Variance inflation factor above this is reported as a collinearity warning.
VIF_WARN_THRESHOLD = 5.0

# Business-meaningful increment for reporting each numeric feature's odds ratio.
#
# A per-unit odds ratio is technically correct but can be actively misleading. Tenure has
# an odds ratio of 0.961 per MONTH, which looks like "no material effect" next to a
# contract dummy of 0.075 - yet compounded over a year it is 0.961^12, a ~38% reduction in
# churn odds, and it is the most statistically significant continuous term in the model.
# Reporting each numeric driver on the increment a business reader would actually use
# prevents that misreading.
NUMERIC_OR_INCREMENT = {
    "tenure_months": 12,               # per additional year of tenure
    "monthly_charge": 10,              # per $10 of monthly charge
    "age": 10,                         # per decade of age
    "num_dependents": 1,               # per additional dependent
    "avg_monthly_gb": 10,              # per 10 GB of monthly download
    "avg_monthly_long_distance": 10,   # per $10 of long-distance spend
}
NUMERIC_INCREMENT_LABEL = {
    "tenure_months": "per additional 12 months of tenure",
    "monthly_charge": "per additional $10 monthly charge",
    "age": "per additional 10 years of age",
    "num_dependents": "per additional dependent",
    "avg_monthly_gb": "per additional 10 GB monthly download",
    "avg_monthly_long_distance": "per additional $10 long-distance spend",
}

# An odds ratio inside this band is treated as no material association, applied to the
# SCALED ratio so the band is not sensitive to a feature's unit of measurement.
MATERIAL_EFFECT_BAND = (0.95, 1.05)

# Operational risk flag used by the dashboard and FR-01. 0.50 is the textbook cut-off;
# the model stage also measures the F1-optimal and the net-benefit-optimal threshold so
# the operating point is evidence-based rather than assumed.
RISK_THRESHOLD = 0.50

# --------------------------------------------------------------------------------------
# Business assumptions
# --------------------------------------------------------------------------------------
# The values in this block are NOT measured in the dataset. They are planning assumptions
# needed to convert model output into money. Each is justified in docs/assumptions.md,
# each is varied in the sensitivity analysis, and the break-even value of the most
# important one (save rate) is computed rather than assumed. No value here was chosen to
# make the payback period look good.
# --------------------------------------------------------------------------------------

# Horizon over which retained revenue is credited. 12 months keeps the benefit comparable
# to an ARR figure and avoids the discounting and survival assumptions a multi-year
# customer-lifetime-value model would require.
REVENUE_HORIZON_MONTHS = 12

# ASSUMPTION 1 - Save rate: the share of contacted customers who would have churned and
# stay because of the intervention. The data contains no campaign history, so this cannot
# be measured. 0.25 is the central planning value; the grid drives sensitivity analysis.
SAVE_RATE = 0.25
SAVE_RATE_GRID = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35]

# ASSUMPTION 2 - Cost of one retention contact: fully loaded agent time.
CONTACT_MINUTES = 15
AGENT_HOURLY_COST = 30.0

# ASSUMPTION 3 - Retention incentive: a one-off bill credit offered to a contacted
# customer. Charged against EVERY contacted customer, not only those who stay. This is
# deliberately conservative: it assumes the company pays the incentive even when the
# customer leaves anyway.
INCENTIVE_COST_PER_CONTACT = 50.0

# ASSUMPTION 4 - One-off cost to implement the retention-alert workflow.
IMPLEMENTATION_HOURS = 320
BLENDED_HOURLY_RATE = 75.0
TOOLING_INTEGRATION_COST = 8_000.0
TRAINING_CHANGE_MGMT_COST = 6_000.0

# Outreach capacity, used to check the recommended save list is actually deliverable and
# to cap it if it is not.
RETENTION_AGENTS = 5
CONTACTS_PER_AGENT_PER_DAY = 10
WORKING_DAYS_PER_MONTH = 20

# --------------------------------------------------------------------------------------
# Segmentation cut points
# --------------------------------------------------------------------------------------
# Value split uses the median annual revenue of the active base, computed from the data at
# runtime rather than hard-coded, so "high value" always means "above the median customer"
# for whatever population the pipeline is run against.
VALUE_SPLIT_QUANTILE = 0.50


# --------------------------------------------------------------------------------------
# Derived economics
# --------------------------------------------------------------------------------------

def contact_cost() -> float:
    """Fully loaded cost of a single retention contact."""
    return AGENT_HOURLY_COST * (CONTACT_MINUTES / 60.0)


def cost_per_contacted_customer() -> float:
    """Total variable cost of putting one customer through the retention workflow."""
    return contact_cost() + INCENTIVE_COST_PER_CONTACT


def implementation_cost() -> float:
    """One-off cost of building the retention-alert workflow."""
    return (
        IMPLEMENTATION_HOURS * BLENDED_HOURLY_RATE
        + TOOLING_INTEGRATION_COST
        + TRAINING_CHANGE_MGMT_COST
    )


def annual_contact_capacity() -> int:
    """Retention contacts the team can complete in a year."""
    return RETENTION_AGENTS * CONTACTS_PER_AGENT_PER_DAY * WORKING_DAYS_PER_MONTH * 12


# --------------------------------------------------------------------------------------
# Presentation
# --------------------------------------------------------------------------------------

FIGURE_DPI = 150
FIGURE_SIZE = (10, 6)
PALETTE = ["#2E5C8A", "#C44E52", "#55A868", "#8172B2", "#CCB974", "#64B5CD"]
CHURN_COLORS = {"Stayed": "#2E5C8A", "Churned": "#C44E52", "Joined": "#55A868"}
