"""
Regenerate docs/data_dictionary.md from the actual schema.

    python docs/_generate_data_dictionary.py

The dictionary is generated rather than hand-written so it cannot drift from the code. Value
ranges and level counts are read from the produced datasets, the source descriptions come from
the publisher's own data dictionary, and the model membership flags come from `src/config.py`.
Requires the pipeline to have been run.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from config import (  # noqa: E402
    CATEGORICAL_REFERENCE,
    CLEAN_CSV,
    COLUMN_RENAME,
    EXCLUDED_FROM_MODEL,
    LEAKAGE_COLUMNS,
    MODEL_CATEGORICAL_FEATURES,
    MODEL_NUMERIC_FEATURES,
    RAW_DICT_CSV,
    SCORED_CSV,
)

DERIVED_FIELDS = {
    "churn_flag": "1 if `customer_status = 'Churned'`, else 0. The model target.",
    "is_active": "1 if the customer has not churned (Stayed or Joined). Defines the population "
                 "revenue at risk is computed over.",
    "monthly_charge_repaired": "1 where DQ-08 replaced a non-positive monthly charge. Kept so "
                               "the repair stays auditable.",
    "monthly_charge_original": "The pre-repair value, preserved for audit.",
    "effective_monthly_charge": "`monthly_charge`, or `total_charges / tenure_months` for the "
                                "120 customers whose charge was non-positive.",
    "monthly_recurring_revenue": "`effective_monthly_charge + avg_monthly_long_distance`. Long "
        "distance is added because the data dictionary confirms monthly charge excludes it - "
        "verified by reconciling `total_revenue` to its component formula exactly.",
    "annual_revenue": "`monthly_recurring_revenue x 12`. The forward-looking revenue exposure "
                      "per customer.",
    "tenure_group": "Lifecycle bands chosen on business meaning, not equal width: 0-12 "
        "(acquisition and onboarding), 13-24 (first renewal), 25-48, 49-72 (tenured).",
    "revenue_band": "Quartiles of `monthly_recurring_revenue`, from the actual distribution.",
    "age_group": "Under 30 / 30-44 / 45-59 / 60+.",
    "referral_group": "Banded referral count. Banded rather than linear because the relationship "
        "with churn is non-monotonic - see `docs/methodology.md`.",
    "addon_services": "Count of the six paid internet add-ons held. Excluded from the model to "
                      "avoid collinearity with the individual add-on flags.",
    "has_support_addons": "Yes if the customer holds premium tech support or online security.",
    "has_internet": "Yes if `internet_service = 'Yes'`.",
}

SCORING_FIELDS = {
    "churn_probability": "Out-of-fold logistic regression prediction for customers with a "
        "realised outcome; an extrapolated prediction from the final model for the 454 censored "
        "joiners.",
    "score_basis": "`out_of_fold` or `extrapolated_new_customer`. Makes the provenance of every "
                   "score explicit.",
    "risk_band": "Five probability bands, used for reporting and the calibration check.",
    "is_high_risk": "1 where `churn_probability >= 0.50` (FR-01).",
    "risk_tier": "High Risk / Low Risk, from the same threshold.",
    "value_tier": "High Value / Low Value, split at the median annual revenue of the ACTIVE base, "
                  "computed at run time.",
    "risk_value_segment": "The four-quadrant segment. Churned customers are labelled `Already "
                          "churned` and excluded.",
    "expected_revenue_at_risk": "`churn_probability x annual_revenue`, and **zero for churned "
        "customers** - their revenue is lost, not at risk.",
    "revenue_already_lost": "`annual_revenue` for churned customers, zero otherwise. Reported "
        "separately and never added to revenue at risk.",
}

EXCLUSION_NOTES = [
    ("`churn_category`, `churn_reason`, `customer_status`",
     "Populated only after a customer leaves, so unavailable at scoring time. Using them would "
     "leak the target. Retained for root-cause reporting."),
    ("`total_charges`, `total_revenue`, `total_refunds`, `total_extra_data_charges`, "
     "`total_long_distance_charges`",
     "Cumulative outcomes that are near-deterministic products of tenure and monthly rate. "
     "Little independent signal, and they destabilise the odds ratios."),
    ("`internet_service`",
     "Perfectly implied by `internet_type = 'No internet service'`; keeping both creates a "
     "perfectly collinear dummy."),
    ("`customer_id`, `city`, `zip_code`, `latitude`, `longitude`",
     "Identifiers and geography. High cardinality with no interpretable coefficient."),
    ("`num_referrals`",
     "Enters as the banded `referral_group` instead - the raw count has a non-monotonic "
     "relationship with churn that a linear term misfits, corrupting other coefficients."),
    ("`addon_services`", "Redundant with the six individual add-on flags."),
]


def summarise(series: pd.Series) -> str:
    """One-line description of a column's range or levels."""
    if pd.api.types.is_numeric_dtype(series):
        return f"min {series.min():,.2f} · median {series.median():,.2f} · max {series.max():,.2f}"
    counts = series.astype(str).value_counts()
    if len(counts) <= 6:
        return " · ".join(f"`{k}` ({v:,})" for k, v in counts.items())
    return f"{len(counts):,} distinct values"


def main() -> None:
    for path in (CLEAN_CSV, SCORED_CSV):
        if not path.exists():
            raise FileNotFoundError(f"{path} not found. Run `python src/run_all.py` first.")

    clean = pd.read_csv(CLEAN_CSV, keep_default_na=False, na_values=[""])
    scored = pd.read_csv(SCORED_CSV, keep_default_na=False, na_values=[""])
    # The publisher's dictionary contains non-UTF8 typographic apostrophes.
    source_dict = pd.read_csv(RAW_DICT_CSV, encoding="latin-1")
    descriptions = {
        row.Field: str(row.Description).replace("�", "'")
        for row in source_dict.itertuples()
    }

    model_features = set(MODEL_NUMERIC_FEATURES + MODEL_CATEGORICAL_FEATURES)

    def column(name: str) -> pd.Series:
        return clean[name] if name in clean.columns else scored[name]

    lines = [
        "# Data Dictionary",
        "",
        "> Generated by `docs/_generate_data_dictionary.py`. Do not edit by hand.",
        "",
        "Source headers are spaced and title-cased; they are mapped once on load to snake_case so "
        "SQL and",
        "Python share one naming convention. Descriptions in the first table are the publisher's "
        "own.",
        "",
        f"## 1. Source fields ({len(COLUMN_RENAME)})",
        "",
        "| Source column | Analytical name | In model? | Values / range | Publisher description |",
        "|---|---|---|---|---|",
    ]
    for source, analytical in COLUMN_RENAME.items():
        if analytical in model_features:
            flag = "**Yes**"
        elif analytical in LEAKAGE_COLUMNS:
            flag = "No — post-outcome"
        elif analytical in EXCLUDED_FROM_MODEL:
            flag = "No — excluded"
        else:
            flag = "No"
        text = descriptions.get(source, "")
        text = (text[:150] + "…") if len(text) > 150 else text
        lines.append(
            f"| `{source}` | `{analytical}` | {flag} | {summarise(column(analytical))} | {text} |"
        )

    lines += ["", "## 2. Derived analytical fields", "",
              "| Field | Values / range | Definition |", "|---|---|---|"]
    for name, note in DERIVED_FIELDS.items():
        lines.append(f"| `{name}` | {summarise(column(name))} | {note} |")

    lines += ["", "## 3. Model output fields", "",
              "| Field | Values / range | Definition |", "|---|---|---|"]
    for name, note in SCORING_FIELDS.items():
        lines.append(f"| `{name}` | {summarise(column(name))} | {note} |")

    lines += [
        "", "## 4. Model reference levels", "",
        "Odds ratios for categorical features are measured against these levels, chosen "
        "deliberately",
        "so each ratio has a quotable comparison rather than whichever level sorts first.", "",
        "| Feature | Reference level |", "|---|---|",
    ]
    for feature, reference in CATEGORICAL_REFERENCE.items():
        lines.append(f"| `{feature}` | `{reference}` |")

    lines += ["", "## 5. Fields excluded from the model, and why", "",
              "| Field(s) | Reason |", "|---|---|"]
    for fields, reason in EXCLUSION_NOTES:
        lines.append(f"| {fields} | {reason} |")
    lines.append("")

    output = Path(__file__).parent / "data_dictionary.md"
    output.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {output.relative_to(ROOT)}")
    print(f"{len(COLUMN_RENAME)} source fields · {len(DERIVED_FIELDS)} derived · "
          f"{len(SCORING_FIELDS)} model output")


if __name__ == "__main__":
    main()
