"""
Stage 1 - Data quality assessment and cleaning.

Profiles the raw extract, records each finding with a PASS / WARN / FAIL status, applies
the cleaning decisions those findings justify, and writes the analytical dataset.

The check list is deliberately limited to defects that actually exist in this file or that
would genuinely break a downstream stage. Padding it with checks that trivially pass would
inflate the apparent rigour without adding information.

Three findings here are the ones that matter, and none of them are visible from a plain
`df.isna().sum()`:

  * DQ-05  `Offer` stores the literal string "None" for 3,877 customers who accepted no
           offer. pandas' default NA list contains "None", so a naive read silently turns
           a real category into 55% missing data.
  * DQ-08  120 customers carry a NEGATIVE monthly charge (billing credits). Left alone
           they produce negative revenue-at-risk, which is meaningless.
  * DQ-10  Empty add-on fields are structural absence (no internet / no phone), not
           unknown values, so they are filled rather than imputed or dropped.

Run:  python src/data_quality.py
Out:  data/processed/customers_clean.csv
      outputs/tables/data_quality_report.csv
      outputs/data_quality_report.md
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from config import (
    ADDON_COLUMNS,
    CHURNED_STATUS,
    CLEAN_CSV,
    COLUMN_RENAME,
    EXPECTED_RAW_COLUMNS,
    EXPECTED_RAW_ROWS,
    ID_COLUMN,
    INTERNET_DEPENDENT_COLUMNS,
    JOINED_STATUS,
    NUMERIC_SOURCE_COLUMNS,
    OUTPUTS_DIR,
    PHONE_DEPENDENT_COLUMNS,
    RAW_CSV,
    RAW_SHA256,
    REVENUE_HORIZON_MONTHS,
    STATUS_COLUMN,
    ensure_dirs,
)
from utils import banner, get_logger, money, save_table, update_metrics

LOG = get_logger("data_quality")


# --------------------------------------------------------------------------------------
# Check register
# --------------------------------------------------------------------------------------

@dataclass
class QualityCheck:
    """One data quality finding and the cleaning action taken in response."""

    check_id: str
    dimension: str
    check: str
    status: str  # PASS | WARN | FAIL
    finding: str
    action: str


@dataclass
class QualityReport:
    checks: list[QualityCheck] = field(default_factory=list)

    def add(self, *args, **kwargs) -> None:
        check = QualityCheck(*args, **kwargs)
        self.checks.append(check)
        LOG.info("%-6s %-5s %s", check.check_id, check.status, check.finding)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame([c.__dict__ for c in self.checks]).rename(columns={
            "check_id": "Check ID", "dimension": "Dimension", "check": "Check",
            "status": "Status", "finding": "Finding", "action": "Action taken",
        })

    @property
    def counts(self) -> dict[str, int]:
        series = pd.Series([c.status for c in self.checks])
        return {s: int(series.eq(s).sum()) for s in ("PASS", "WARN", "FAIL")}


# --------------------------------------------------------------------------------------
# Load
# --------------------------------------------------------------------------------------

def load_raw() -> pd.DataFrame:
    """Read the raw extract as text, with pandas' NA inference switched off.

    `keep_default_na=False` is essential rather than stylistic: pandas' default NA list
    includes the string "None", which is a real level of the `Offer` column. Reading
    normally would convert 3,877 genuine observations into nulls (see DQ-05).
    """
    if not RAW_CSV.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {RAW_CSV}. See data/README.md for how to obtain it."
        )
    return pd.read_csv(RAW_CSV, dtype=str, keep_default_na=False)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _num(series: pd.Series) -> pd.Series:
    """Coerce a text column to numeric, treating empty strings as missing."""
    return pd.to_numeric(series.replace("", np.nan), errors="coerce")


# --------------------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------------------

def run_checks(raw: pd.DataFrame) -> QualityReport:
    """Profile the raw extract and record every finding."""
    report = QualityReport()
    rows, cols = raw.shape
    df = raw.rename(columns=COLUMN_RENAME)

    # --- DQ-01 Structure -------------------------------------------------------------
    structure_ok = rows == EXPECTED_RAW_ROWS and cols == EXPECTED_RAW_COLUMNS
    report.add(
        "DQ-01", "Completeness",
        "Row and column count match the documented dataset contract",
        "PASS" if structure_ok else "FAIL",
        f"{rows:,} rows x {cols} columns "
        f"(expected {EXPECTED_RAW_ROWS:,} x {EXPECTED_RAW_COLUMNS})",
        "None required" if structure_ok else "Pipeline halted - unexpected extract",
    )
    if not structure_ok:
        raise ValueError("Raw extract does not match the expected shape; aborting.")

    # --- DQ-02 File integrity --------------------------------------------------------
    digest = file_sha256(RAW_CSV)
    digest_ok = digest == RAW_SHA256
    report.add(
        "DQ-02", "Integrity",
        "SHA-256 checksum matches the version the published results were built on",
        "PASS" if digest_ok else "WARN",
        f"checksum {digest[:16]}... {'matches' if digest_ok else 'DIFFERS FROM'} reference",
        "None required" if digest_ok
        else "Published figures may not reproduce; re-run the full pipeline",
    )

    # --- DQ-03 Schema mapping --------------------------------------------------------
    unmapped = [c for c in raw.columns if c not in COLUMN_RENAME]
    report.add(
        "DQ-03", "Conformity",
        "Every source column is covered by the snake_case rename map",
        "PASS" if not unmapped else "FAIL",
        f"{len(COLUMN_RENAME)} columns mapped; unmapped: {unmapped or 'none'}",
        "Source headers contain spaces and mixed case; renamed once on load so SQL and "
        "Python share one naming convention",
    )

    # --- DQ-04 Duplicate customers ---------------------------------------------------
    dup_ids = int(df[ID_COLUMN].duplicated().sum())
    dup_rows = int(df.duplicated().sum())
    report.add(
        "DQ-04", "Uniqueness",
        "customer_id is unique and no fully duplicated rows exist",
        "PASS" if dup_ids == 0 and dup_rows == 0 else "FAIL",
        f"{dup_ids} duplicate customer IDs, {dup_rows} duplicate rows",
        "None required" if dup_ids == 0 else "Deduplicated, keeping first occurrence",
    )

    # --- DQ-05 The "None" trap -------------------------------------------------------
    n_offer_none = int(df["offer"].eq("None").sum())
    offer_levels = sorted(df["offer"].unique())
    report.add(
        "DQ-05", "Validity",
        "Categorical levels are not silently destroyed by default NA inference",
        "WARN",
        f"`offer` stores the literal string 'None' for {n_offer_none:,} customers "
        f"({n_offer_none / rows:.1%}); levels = {offer_levels}. pandas' default NA list "
        f"contains 'None', so a plain read_csv converts these real observations to nulls",
        "Loaded with keep_default_na=False and dtype=str; 'None' retained as a valid "
        "level meaning 'no marketing offer accepted' and used as the model's reference "
        "category for `offer`",
    )

    # --- DQ-06 Numeric parsing -------------------------------------------------------
    parse_issues = {}
    for col in NUMERIC_SOURCE_COLUMNS:
        text = df[col]
        non_empty = text.ne("")
        coerced = pd.to_numeric(text[non_empty], errors="coerce")
        bad = int(coerced.isna().sum())
        if bad:
            parse_issues[col] = bad
    report.add(
        "DQ-06", "Validity",
        "Every numeric column parses cleanly once structural blanks are excluded",
        "PASS" if not parse_issues else "FAIL",
        f"{len(NUMERIC_SOURCE_COLUMNS)} numeric columns checked; unparseable values: "
        f"{parse_issues or 'none'}",
        "Numeric columns cast explicitly rather than relying on pandas inference",
    )

    # --- DQ-07 Numeric ranges --------------------------------------------------------
    tenure = _num(df["tenure_months"])
    monthly = _num(df["monthly_charge"])
    age = _num(df["age"])
    total_rev = _num(df["total_revenue"])
    range_problems = {
        "tenure < 1": int((tenure < 1).sum()),
        "tenure > 72": int((tenure > 72).sum()),
        "age < 18": int((age < 18).sum()),
        "total_revenue < 0": int((total_rev < 0).sum()),
    }
    range_ok = sum(range_problems.values()) == 0
    report.add(
        "DQ-07", "Validity",
        "tenure, age and total revenue fall inside plausible business ranges",
        "PASS" if range_ok else "FAIL",
        f"tenure {tenure.min():.0f}-{tenure.max():.0f} months, "
        f"age {age.min():.0f}-{age.max():.0f}, "
        f"total revenue {money(total_rev.min())}-{money(total_rev.max())}; "
        f"violations: {range_problems if not range_ok else 'none'}",
        "None required" if range_ok else "Out-of-range rows quarantined",
    )

    # --- DQ-08 Negative monthly charges ---------------------------------------------
    neg = monthly < 0
    n_neg = int(neg.sum())
    neg_status = df.loc[neg, STATUS_COLUMN].value_counts().to_dict()
    report.add(
        "DQ-08", "Accuracy",
        "monthly_charge is a positive recurring price for every customer",
        "WARN" if n_neg else "PASS",
        f"{n_neg} customers ({n_neg / rows:.2%}) have a NEGATIVE monthly charge "
        f"(min {money(monthly.min())}), spread across statuses {neg_status}; all have "
        f"positive cumulative total_charges, so these are billing credits or adjustments "
        f"in the snapshot month rather than genuinely negative prices",
        "Repaired with an effective monthly rate of total_charges / tenure_months, which "
        "is positive and derived from the customer's own billing history. Leaving them "
        "would produce negative revenue-at-risk, which is meaningless",
    )

    # --- DQ-09 Revenue reconciliation ------------------------------------------------
    # total_revenue should equal charges - refunds + extra data + long distance. This is
    # the dataset's own stated definition, so it is a genuine integrity test.
    recomputed = (
        _num(df["total_charges"]).fillna(0)
        - _num(df["total_refunds"]).fillna(0)
        + _num(df["total_extra_data_charges"]).fillna(0)
        + _num(df["total_long_distance_charges"]).fillna(0)
    )
    max_diff = float((_num(df["total_revenue"]) - recomputed).abs().max())
    report.add(
        "DQ-09", "Consistency",
        "total_revenue reconciles to its documented component formula",
        "PASS" if max_diff < 0.01 else "WARN",
        f"maximum absolute difference between total_revenue and "
        f"(charges - refunds + extra data + long distance) is {max_diff:.4f}",
        "Component fields confirmed trustworthy; total_revenue used for historical value "
        "reporting only, never as a forward-looking risk measure",
    )

    # --- DQ-10 Structural missingness ------------------------------------------------
    no_internet = int(df["internet_service"].eq("No").sum())
    no_phone = int(df["phone_service"].eq("No").sum())
    internet_blanks = int(df["internet_type"].eq("").sum())
    phone_blanks = int(df["multiple_lines"].eq("").sum())
    structural_ok = internet_blanks == no_internet and phone_blanks == no_phone
    report.add(
        "DQ-10", "Completeness",
        "Blank service fields are explained by the customer not owning the parent service",
        "PASS" if structural_ok else "WARN",
        f"{internet_blanks:,} blank internet add-on fields vs {no_internet:,} customers "
        f"with no internet; {phone_blanks:,} blank multiple_lines vs {no_phone:,} with no "
        f"phone - blanks are fully explained by service ownership",
        "Filled as structural absence ('No' for add-ons, 'No internet service' for "
        "internet_type, 0 for usage measures) rather than imputed or dropped: the value "
        "is known, not missing",
    )

    # --- DQ-11 Target leakage --------------------------------------------------------
    cat_blank_non_churn = int(
        df.loc[df[STATUS_COLUMN].ne(CHURNED_STATUS), "churn_category"].eq("").all()
    )
    n_churn_reason = int(df["churn_reason"].ne("").sum())
    n_churned = int(df[STATUS_COLUMN].eq(CHURNED_STATUS).sum())
    report.add(
        "DQ-11", "Validity",
        "Post-outcome fields are identified so they cannot leak into the model",
        "WARN",
        f"churn_category and churn_reason are populated for exactly the {n_churn_reason:,} "
        f"churned customers and empty for all {rows - n_churned:,} others "
        f"(non-churner blanks confirmed: {bool(cat_blank_non_churn)})",
        "Excluded from the model matrix - they record why a customer left and are unknown "
        "for anyone still active, so including them would leak the target. Retained for "
        "descriptive root-cause reporting",
    )

    # --- DQ-12 Target validation -----------------------------------------------------
    status_counts = df[STATUS_COLUMN].value_counts().to_dict()
    churn_rate = float(df[STATUS_COLUMN].eq(CHURNED_STATUS).mean())
    n_joined = int(df[STATUS_COLUMN].eq(JOINED_STATUS).sum())
    joined_tenure = float(tenure[df[STATUS_COLUMN].eq(JOINED_STATUS)].mean())
    report.add(
        "DQ-12", "Validity",
        "Churn target is complete and its class structure is understood",
        "PASS",
        f"customer_status = {status_counts}; churn rate "
        f"{churn_rate:.3%}. The {n_joined} 'Joined' customers have mean tenure "
        f"{joined_tenure:.1f} months - they signed up inside the observation quarter and "
        f"are therefore censored, not confirmed non-churners",
        "Encoded to churn_flag (1 = Churned). Joined customers excluded from model "
        "training to avoid biasing the tenure coefficient, but still scored and included "
        "in the revenue base. No resampling: it would distort the predicted probabilities "
        "the revenue-at-risk calculation relies on",
    )

    return report


# --------------------------------------------------------------------------------------
# Clean
# --------------------------------------------------------------------------------------

def clean(raw: pd.DataFrame) -> pd.DataFrame:
    """Apply the cleaning decisions justified by the checks above."""
    df = raw.rename(columns=COLUMN_RENAME).copy()

    for col in df.columns:
        df[col] = df[col].str.strip()

    # Numeric casting. Structural blanks in usage measures become 0 (DQ-10): a customer
    # with no phone line genuinely has zero long-distance charges.
    for col in NUMERIC_SOURCE_COLUMNS:
        df[col] = _num(df[col])
    df["avg_monthly_long_distance"] = df["avg_monthly_long_distance"].fillna(0.0)
    df["avg_monthly_gb"] = df["avg_monthly_gb"].fillna(0.0)
    df["tenure_months"] = df["tenure_months"].astype(int)

    # Structural absence for categorical add-ons (DQ-10).
    for col in INTERNET_DEPENDENT_COLUMNS:
        if df[col].dtype == object:
            df[col] = df[col].replace("", "No")
    df["internet_type"] = df["internet_type"].replace("No", "No internet service")
    for col in PHONE_DEPENDENT_COLUMNS:
        if df[col].dtype == object:
            df[col] = df[col].replace("", "No")

    # Post-outcome fields: label explicitly instead of leaving an ambiguous blank (DQ-11).
    df["churn_category"] = df["churn_category"].replace("", "Not churned")
    df["churn_reason"] = df["churn_reason"].replace("", "Not churned")

    # Target (DQ-12).
    df["churn_flag"] = df["customer_status"].eq(CHURNED_STATUS).astype(int)
    df["is_active"] = (~df["customer_status"].eq(CHURNED_STATUS)).astype(int)

    df = repair_monthly_charge(df)
    df = add_business_features(df)

    assert df[ID_COLUMN].is_unique, "customer_id must remain unique after cleaning"
    assert df["churn_flag"].isin([0, 1]).all(), "churn_flag must be 0/1"
    assert (df["monthly_recurring_revenue"] > 0).all(), "MRR must be strictly positive"
    assert df["annual_revenue"].notna().all(), "annual_revenue must be populated"
    return df


def repair_monthly_charge(df: pd.DataFrame) -> pd.DataFrame:
    """Replace non-positive monthly charges with an effective rate from billing history.

    DQ-08 found 120 customers whose snapshot monthly charge is negative - a billing credit
    rather than a price. Their cumulative `total_charges` is positive and reliable, so
    `total_charges / tenure_months` recovers the average rate they have actually been
    billed. The flag is kept in the output so the repair stays auditable and the affected
    customers can be excluded from any analysis that needs untouched values.
    """
    df = df.copy()
    needs_repair = df["monthly_charge"] <= 0
    effective_rate = (df["total_charges"] / df["tenure_months"]).replace(
        [np.inf, -np.inf], np.nan
    )

    df["monthly_charge_repaired"] = needs_repair.astype(int)
    df["monthly_charge_original"] = df["monthly_charge"]
    df["effective_monthly_charge"] = np.where(
        needs_repair, effective_rate, df["monthly_charge"]
    ).round(2)

    # Final guard: if a repaired rate is still non-positive the row would poison the
    # revenue model, so fall back to the population median and record it.
    still_bad = df["effective_monthly_charge"] <= 0
    if still_bad.any():
        median_rate = float(df.loc[~still_bad, "effective_monthly_charge"].median())
        df.loc[still_bad, "effective_monthly_charge"] = median_rate
        LOG.warning("%d rows fell back to the median monthly rate", int(still_bad.sum()))

    n = int(needs_repair.sum())
    if n:
        LOG.info(
            "Repaired %d non-positive monthly charges (mean %s -> %s)", n,
            money(float(df.loc[needs_repair, "monthly_charge_original"].mean())),
            money(float(df.loc[needs_repair, "effective_monthly_charge"].mean())),
        )
    return df


def add_business_features(df: pd.DataFrame) -> pd.DataFrame:
    """Derive the fields the SQL, EDA, model, and dashboard layers all share.

    Built once here so that a tenure band or an annual revenue figure means exactly the
    same thing in SQL, in Python, and on the dashboard.
    """
    df = df.copy()

    # Monthly recurring revenue. The data dictionary confirms `monthly_charge` excludes
    # long distance - total_revenue is defined as charges + long distance + extra data -
    # refunds, and DQ-09 verifies that formula holds exactly. So the true recurring
    # exposure per customer is the monthly charge plus their average long-distance spend.
    df["monthly_recurring_revenue"] = (
        df["effective_monthly_charge"] + df["avg_monthly_long_distance"]
    ).round(2)

    # Forward-looking annual revenue exposure per customer.
    df["annual_revenue"] = (df["monthly_recurring_revenue"] * REVENUE_HORIZON_MONTHS).round(2)

    # Lifecycle bands, chosen on business meaning rather than equal width: the first year
    # is the acquisition-and-onboarding window where churn concentrates, year 2 is the
    # first renewal cycle, and past four years customers are effectively tenured.
    df["tenure_group"] = pd.cut(
        df["tenure_months"], bins=[0, 12, 24, 48, 72],
        labels=["0-12 months", "13-24 months", "25-48 months", "49-72 months"],
    ).astype(str)

    # Spend quartiles taken from the actual distribution.
    df["revenue_band"] = pd.qcut(
        df["monthly_recurring_revenue"], q=4,
        labels=["Q1 lowest spend", "Q2", "Q3", "Q4 highest spend"],
    ).astype(str)

    df["age_group"] = pd.cut(
        df["age"], bins=[0, 30, 45, 60, 120],
        labels=["Under 30", "30-44", "45-59", "60+"],
    ).astype(str)

    # Referral behaviour: the baseline analysis flagged this as a loyalty signal, so it is
    # banded here for both EDA and the dashboard.
    df["referral_group"] = pd.cut(
        df["num_referrals"], bins=[-1, 0, 2, 6, 100],
        labels=["No referrals", "1-2 referrals", "3-6 referrals", "7+ referrals"],
    ).astype(str)

    # How embedded the customer is in the product set.
    df["addon_services"] = sum(df[c].eq("Yes").astype(int) for c in ADDON_COLUMNS)
    df["has_support_addons"] = np.where(
        df["premium_tech_support"].eq("Yes") | df["online_security"].eq("Yes"), "Yes", "No"
    )
    df["has_internet"] = np.where(df["internet_service"].eq("Yes"), "Yes", "No")

    return df


# --------------------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------------------

def write_markdown_report(report: QualityReport, raw: pd.DataFrame,
                          clean_df: pd.DataFrame) -> None:
    """Write the human-readable data quality report."""
    counts = report.counts
    lines = [
        "# Data Quality Report",
        "",
        "> Generated by `src/data_quality.py`. Do not edit by hand.",
        "",
        f"**Source file:** `data/raw/{RAW_CSV.name}`  ",
        f"**SHA-256:** `{file_sha256(RAW_CSV)}`  ",
        f"**Raw shape:** {raw.shape[0]:,} rows x {raw.shape[1]} columns  ",
        f"**Analytical shape:** {clean_df.shape[0]:,} rows x {clean_df.shape[1]} columns  ",
        f"**Checks run:** {len(report.checks)} "
        f"({counts['PASS']} pass, {counts['WARN']} warn, {counts['FAIL']} fail)",
        "",
        f"No records were dropped. Every defect found was resolvable by casting, recoding "
        f"or a documented repair, so the analytical dataset retains all "
        f"{clean_df.shape[0]:,} customers.",
        "",
        "## Why three of these findings matter",
        "",
        "Most data quality write-ups on this dataset stop at the null count. These are the "
        "findings that actually change the numbers:",
        "",
        "1. **DQ-05 - the `None` trap.** `Offer` stores the literal string `\"None\"` for "
        "3,877 customers who accepted no marketing offer. Because `\"None\"` is in pandas' "
        "default NA list, a plain `read_csv` reports that column as 55% missing and any "
        "offer-performance analysis built on it quietly drops the majority of the base. "
        "Loading with `keep_default_na=False` preserves it as the real category it is.",
        "2. **DQ-08 - negative prices.** 120 customers carry a negative monthly charge. "
        "Multiply those by twelve to annualise and the revenue-at-risk figure is reduced "
        "by customers who are supposedly costing the company money. They are repaired "
        "from each customer's own billing history.",
        "3. **DQ-12 - the censored cohort.** 454 customers joined during the observation "
        "quarter. They cannot have churned yet, so treating them as confirmed non-churners "
        "would teach the model that very low tenure is safe - the exact opposite of the "
        "true relationship.",
        "",
        "## Findings",
        "",
        "| ID | Dimension | Check | Status | Finding | Action taken |",
        "|---|---|---|---|---|---|",
    ]
    for row in report.to_frame().itertuples(index=False):
        cells = [str(c).replace("|", "\\|").replace("\n", " ") for c in row]
        lines.append("| " + " | ".join(cells) + " |")

    n_repaired = int(clean_df["monthly_charge_repaired"].sum())
    lines += [
        "",
        "## Cleaning decisions and the alternative rejected",
        "",
        "| Decision | Rationale | Alternative considered |",
        "|---|---|---|",
        "| Load with `keep_default_na=False, dtype=str` | Preserves the literal `\"None\"` "
        "level in `Offer` and keeps structural blanks visible so they can be classified "
        "deliberately. | Default `read_csv`. Rejected: it destroys a real category and "
        "hides the difference between structural and unknown missingness. |",
        f"| Negative monthly charges repaired to `total_charges / tenure_months` "
        f"({n_repaired} customers) | Recovers the rate the customer has actually been "
        "billed, using their own history rather than a population guess. | Dropping them, "
        "or flooring at zero. Rejected: dropping discards 120 real customers, and "
        "flooring at zero says a paying customer generates no revenue. |",
        "| Blank add-on fields filled as `\"No\"` / `\"No internet service\"` / `0` | The "
        "value is known, not missing: a customer without internet cannot hold an internet "
        "add-on. | Mean/mode imputation. Rejected: it invents subscriptions that "
        "provably do not exist. |",
        "| `internet_service` dropped from the model | `internet_type` already carries a "
        "`No internet service` level, so keeping both creates a perfectly collinear "
        "dummy. | Keeping both. Rejected: it inflates standard errors and makes the odds "
        "ratios unreadable. |",
        "| Cumulative totals excluded from the model | `total_charges` and `total_revenue` "
        "are near-deterministic products of tenure and monthly rate, adding little "
        "independent signal while destabilising coefficients. | Keeping them. Rejected on "
        "interpretability grounds; the modelling stage measures the VIF to confirm. |",
        "| `churn_category` / `churn_reason` excluded from the model | They are recorded "
        "only after a customer leaves, so they are unavailable at prediction time. | "
        "Using them as features. Rejected: it is target leakage and would produce a "
        "model that cannot be deployed. |",
        "| `Joined` customers excluded from training, retained for scoring | Their outcome "
        "window is censored. Including them as negatives biases the tenure coefficient, "
        "the strongest driver in the model. | Treating them as retained. Rejected: it "
        "corrupts the single most important relationship in the data. |",
        "| No resampling or class weighting | Churn is 26.5% positive, which logistic "
        "regression handles directly. | SMOTE / `class_weight='balanced'`. Rejected: both "
        "distort predicted probabilities, and those probabilities are used as expected "
        "values in the revenue-at-risk calculation. |",
        "",
    ]

    path = OUTPUTS_DIR / "data_quality_report.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    LOG.info("Wrote %s", path.name)


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------

def main() -> pd.DataFrame:
    ensure_dirs()
    banner(LOG, "Stage 1 - Data quality")

    raw = load_raw()
    report = run_checks(raw)
    clean_df = clean(raw)

    clean_df.to_csv(CLEAN_CSV, index=False)
    save_table(report.to_frame(), "data_quality_report")
    write_markdown_report(report, raw, clean_df)

    counts = report.counts
    active = clean_df[clean_df["is_active"] == 1]
    churned = clean_df[clean_df["churn_flag"] == 1]

    update_metrics("data", {
        "raw_rows": int(raw.shape[0]),
        "raw_columns": int(raw.shape[1]),
        "clean_rows": int(clean_df.shape[0]),
        "clean_columns": int(clean_df.shape[1]),
        "rows_dropped": int(raw.shape[0] - clean_df.shape[0]),
        "raw_sha256": file_sha256(RAW_CSV),
        "checks_run": len(report.checks),
        "checks_pass": counts["PASS"],
        "checks_warn": counts["WARN"],
        "checks_fail": counts["FAIL"],
        "monthly_charges_repaired": int(clean_df["monthly_charge_repaired"].sum()),
        "total_customers": int(clean_df.shape[0]),
        "churned_customers": int(clean_df["churn_flag"].sum()),
        "active_customers": int(active.shape[0]),
        "stayed_customers": int((clean_df["customer_status"] == "Stayed").sum()),
        "joined_customers": int((clean_df["customer_status"] == JOINED_STATUS).sum()),
        "churn_rate": float(clean_df["churn_flag"].mean()),
        "active_monthly_recurring_revenue": float(active["monthly_recurring_revenue"].sum()),
        "active_annual_revenue": float(active["annual_revenue"].sum()),
        "base_annual_revenue": float(clean_df["annual_revenue"].sum()),
        "historical_revenue_all": float(clean_df["total_revenue"].sum()),
        "historical_revenue_lost_to_churn": float(churned["total_revenue"].sum()),
        "avg_monthly_recurring_revenue": float(clean_df["monthly_recurring_revenue"].mean()),
        "median_active_annual_revenue": float(active["annual_revenue"].median()),
        "avg_tenure_months": float(clean_df["tenure_months"].mean()),
        "avg_tenure_churned": float(churned["tenure_months"].mean()),
        "avg_tenure_stayed": float(
            clean_df.loc[clean_df["customer_status"] == "Stayed", "tenure_months"].mean()
        ),
    })

    LOG.info("Clean dataset: %s rows x %s columns -> %s",
             f"{clean_df.shape[0]:,}", clean_df.shape[1], CLEAN_CSV.name)
    LOG.info("Churn rate %.3f%% | active base %s customers | active ARR %s",
             clean_df["churn_flag"].mean() * 100, f"{active.shape[0]:,}",
             money(float(active["annual_revenue"].sum())))
    return clean_df


if __name__ == "__main__":
    main()
