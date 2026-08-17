"""
Stage 5 - Revenue at risk, risk/value segmentation, and the retention save list.

WHAT "REVENUE AT RISK" MEANS HERE, AND WHY THE DEFINITION MATTERS
-----------------------------------------------------------------
A common way to report revenue at risk is to total the historical revenue of customers who
have already churned. That number is backward-looking. Those customers are gone, and no
retention programme can recover a dollar of it, so presenting it as "at risk" overstates
what any intervention can influence.

This stage computes a forward-looking figure over the ACTIVE base only:

    Expected Annual Revenue at Risk = P(churn) x Annualised Recurring Revenue

summed across active customers. P(churn) comes from the calibrated logistic regression, and
because the model's probabilities are validated against observed rates (Brier score and a
calibration curve in stage 4), the product is a genuine expected value rather than a
weighting trick.

Both figures are reported side by side so the distinction is explicit rather than buried in
a definition:

    revenue_already_lost  historical, unrecoverable, annualised run-rate of churned customers
    revenue_at_risk       forward-looking expected loss from customers still active

THE SAVE LIST
-------------
The prioritisation rule is expected value, not probability. Ranking by churn probability
alone sends the team after cheap customers who happen to be likely to leave; ranking by
revenue alone sends them after expensive customers who were never going to go. The quantity
worth ranking on is:

    Expected Retained Revenue = P(churn) x Annual Revenue x Save Rate

A customer is worth contacting when that expected value exceeds the cost of contacting
them. That is an economic threshold derived from the cost assumptions rather than an
arbitrary probability cut-off, and it is why the list length is an output of the analysis
instead of a round number chosen in advance.

Save rate is an ASSUMPTION - the dataset contains no campaign history - so it is varied
across a grid and the break-even value is computed in stage 6.

Run:  python src/revenue_risk.py
Out:  data/processed/customer_scores.csv   (enriched with risk, value, segment, expected value)
      data/processed/retention_save_list.csv
      outputs/tables/revenue_at_risk_*.csv, segment_*.csv, save_list_*.csv
      outputs/figures/risk_*.png
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from build_database import connect, write_table
from config import (
    CLEAN_CSV,
    FIGURE_SIZE,
    ID_COLUMN,
    JOINED_STATUS,
    PALETTE,
    REVENUE_HORIZON_MONTHS,
    RISK_THRESHOLD,
    SAVE_LIST_CSV,
    SAVE_RATE,
    SAVE_RATE_GRID,
    SCORED_CSV,
    VALUE_SPLIT_QUANTILE,
    annual_contact_capacity,
    cost_per_contacted_customer,
    ensure_dirs,
)
from utils import banner, get_logger, money, money_m, pct, save_figure, save_table, update_metrics

LOG = get_logger("revenue_risk")

SEGMENT_ORDER = [
    "High Risk / High Value",
    "High Risk / Low Value",
    "Low Risk / High Value",
    "Low Risk / Low Value",
]


# --------------------------------------------------------------------------------------
# Assemble the scored customer base
# --------------------------------------------------------------------------------------

def build_scored_base() -> pd.DataFrame:
    """Join model scores onto the cleaned customer records and derive risk economics."""
    customers = pd.read_csv(CLEAN_CSV, keep_default_na=False, na_values=[""])
    if not SCORED_CSV.exists():
        raise FileNotFoundError(
            f"{SCORED_CSV} not found. Run `python src/churn_model.py` first."
        )
    scores = pd.read_csv(SCORED_CSV)

    df = customers.merge(scores, on=ID_COLUMN, how="left", validate="one_to_one")
    if df["churn_probability"].isna().any():
        raise ValueError("Some customers have no churn score; the model stage is incomplete.")

    # Expected annual revenue at risk, per customer. Only meaningful for active customers -
    # a churned customer's revenue is lost, not at risk - so it is zeroed for leavers and
    # the distinction is carried explicitly rather than left to the reader.
    df["expected_revenue_at_risk"] = np.where(
        df["is_active"] == 1, df["churn_probability"] * df["annual_revenue"], 0.0
    ).round(2)
    df["revenue_already_lost"] = np.where(
        df["churn_flag"] == 1, df["annual_revenue"], 0.0
    ).round(2)

    df["risk_band"] = pd.cut(
        df["churn_probability"], bins=[-0.001, 0.20, 0.40, 0.60, 0.80, 1.0],
        labels=["Very low (0-20%)", "Low (20-40%)", "Medium (40-60%)",
                "High (60-80%)", "Very high (80-100%)"],
    ).astype(str)
    df["is_high_risk"] = (df["churn_probability"] >= RISK_THRESHOLD).astype(int)

    return df


def add_segmentation(df: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Assign each active customer to a risk/value quadrant.

    The value cut point is the MEDIAN annual revenue of the active base, computed at
    runtime rather than hard-coded, so "high value" always means "above the typical
    customer" for whatever population the pipeline is run against. The risk cut point is
    the model's operating threshold, so the segmentation and the alerting rule in the
    requirements always agree.
    """
    active = df["is_active"] == 1
    value_split = float(df.loc[active, "annual_revenue"].quantile(VALUE_SPLIT_QUANTILE))

    high_risk = df["churn_probability"] >= RISK_THRESHOLD
    high_value = df["annual_revenue"] >= value_split

    df["value_tier"] = np.where(high_value, "High Value", "Low Value")
    df["risk_tier"] = np.where(high_risk, "High Risk", "Low Risk")
    df["risk_value_segment"] = df["risk_tier"] + " / " + df["value_tier"]
    # Churned customers are not a retention target; label them so dashboards cannot
    # accidentally include them in a contact list.
    df.loc[df["churn_flag"] == 1, "risk_value_segment"] = "Already churned"

    LOG.info("Value split at the active-base median annual revenue: %s", money(value_split))
    return df, value_split


# --------------------------------------------------------------------------------------
# Save list
# --------------------------------------------------------------------------------------

def build_save_list(df: pd.DataFrame, save_rate: float = SAVE_RATE) -> pd.DataFrame:
    """Rank active customers by expected retained revenue and apply the economic cut.

    A customer enters the list when the revenue the intervention is expected to preserve
    exceeds what it costs to contact them. Everything below that line destroys value, so
    the threshold - and therefore the length of the list - falls out of the economics
    rather than being chosen.
    """
    contact_cost = cost_per_contacted_customer()
    capacity = annual_contact_capacity()

    active = df[df["is_active"] == 1].copy()
    active["expected_retained_revenue"] = (
        active["churn_probability"] * active["annual_revenue"] * save_rate
    ).round(2)
    active["net_expected_value"] = (
        active["expected_retained_revenue"] - contact_cost
    ).round(2)

    worth_contacting = active[active["expected_retained_revenue"] > contact_cost].copy()
    worth_contacting = worth_contacting.sort_values(
        "expected_retained_revenue", ascending=False
    ).reset_index(drop=True)

    LOG.info("%s of %s active customers clear the %s contact cost at a %s save rate",
             f"{len(worth_contacting):,}", f"{int((df['is_active'] == 1).sum()):,}",
             money(contact_cost), pct(save_rate, 0))

    # Capacity is a real constraint: the team can only complete so many conversations.
    if len(worth_contacting) > capacity:
        LOG.warning("List of %s exceeds annual capacity of %s contacts - truncating to the "
                    "highest-value customers", f"{len(worth_contacting):,}", f"{capacity:,}")
        worth_contacting = worth_contacting.head(capacity)
    else:
        LOG.info("List fits inside the annual capacity of %s contacts", f"{capacity:,}")

    worth_contacting["priority_rank"] = np.arange(1, len(worth_contacting) + 1)
    worth_contacting["cumulative_expected_retained"] = (
        worth_contacting["expected_retained_revenue"].cumsum().round(2)
    )
    return worth_contacting


def save_rate_sensitivity(df: pd.DataFrame) -> pd.DataFrame:
    """How the list length and its expected value respond to the save-rate assumption.

    Save rate is the single most uncertain input in the whole business case, so its effect
    is measured across a grid rather than asserted at one value.
    """
    contact_cost = cost_per_contacted_customer()
    active = df[df["is_active"] == 1]
    records = []
    for rate in SAVE_RATE_GRID:
        expected = active["churn_probability"] * active["annual_revenue"] * rate
        eligible = expected > contact_cost
        selected = expected[eligible].nlargest(annual_contact_capacity())
        records.append({
            "save_rate": rate,
            "customers_worth_contacting": int(eligible.sum()),
            "customers_on_list": int(len(selected)),
            "expected_retained_revenue": round(float(selected.sum()), 2),
            "contact_cost": round(float(len(selected) * contact_cost), 2),
            "gross_margin": round(float(selected.sum() - len(selected) * contact_cost), 2),
        })
    return pd.DataFrame(records)


# --------------------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------------------

def plot_risk_value_matrix(df: pd.DataFrame, value_split: float) -> None:
    """Scatter of the active base with the segmentation cut lines drawn on."""
    active = df[df["is_active"] == 1]
    sample = active.sample(min(len(active), 4000), random_state=42)

    fig, ax = plt.subplots(figsize=(10.5, 7))
    colours = {"High Risk / High Value": PALETTE[1], "High Risk / Low Value": PALETTE[4],
               "Low Risk / High Value": PALETTE[0], "Low Risk / Low Value": PALETTE[5]}
    for segment, colour in colours.items():
        subset = sample[sample["risk_value_segment"] == segment]
        ax.scatter(subset["churn_probability"], subset["annual_revenue"], s=11,
                   alpha=0.5, color=colour, label=f"{segment} (n={int((active['risk_value_segment'] == segment).sum()):,})")

    ax.axvline(RISK_THRESHOLD, color="black", ls="--", lw=1.2)
    ax.axhline(value_split, color="black", ls="--", lw=1.2)
    ax.text(RISK_THRESHOLD + 0.01, ax.get_ylim()[1] * 0.97,
            f"Risk threshold {RISK_THRESHOLD:.2f}", fontsize=8.5, va="top")
    ax.text(0.01, value_split + 25, f"Median active annual revenue {money(value_split)}",
            fontsize=8.5)
    ax.set_xlabel("Predicted churn probability (out-of-fold)")
    ax.set_ylabel("Annualised recurring revenue ($)")
    ax.set_title("Risk / value segmentation of the active customer base\n"
                 "The top-right quadrant is where retention spend earns the most")
    ax.legend(loc="lower left", fontsize=8.5, markerscale=2)
    ax.grid(alpha=0.25)
    save_figure(fig, "risk_01_risk_value_matrix")


def plot_revenue_at_risk_by_segment(by_contract: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    ordered = by_contract.sort_values("expected_revenue_at_risk")
    bars = ax.barh(ordered["contract"], ordered["expected_revenue_at_risk"], color=PALETTE[1])
    for bar, row in zip(bars, ordered.itertuples()):
        ax.text(bar.get_width() * 1.01, bar.get_y() + bar.get_height() / 2,
                f"{money(row.expected_revenue_at_risk)}  "
                f"({row.pct_of_total_risk:.1f}% of risk)", va="center", fontsize=9)
    ax.set_xlabel("Expected annual revenue at risk ($)")
    ax.set_title("Expected revenue at risk by contract type\n"
                 "Forward-looking: churn probability x annualised revenue, active base only")
    ax.grid(alpha=0.3, axis="x")
    ax.set_xlim(0, ordered["expected_revenue_at_risk"].max() * 1.35)
    save_figure(fig, "risk_02_revenue_at_risk_by_contract")


def plot_save_list_curve(save_list: pd.DataFrame, total_risk: float) -> None:
    """Cumulative expected retained revenue as the team works down the list."""
    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    ax.plot(save_list["priority_rank"], save_list["cumulative_expected_retained"],
            color=PALETTE[2], lw=2.5)

    for share in (0.25, 0.50, 0.80):
        idx = int(len(save_list) * share) - 1
        if idx < 0:
            continue
        row = save_list.iloc[idx]
        ax.plot(row["priority_rank"], row["cumulative_expected_retained"], "o",
                color=PALETTE[1], ms=7)
        ax.annotate(
            f"Top {share:.0%} of list ({int(row['priority_rank']):,} customers)\n"
            f"= {money(row['cumulative_expected_retained'])} expected retained",
            xy=(row["priority_rank"], row["cumulative_expected_retained"]),
            xytext=(10, -28), textcoords="offset points", fontsize=8.5,
            arrowprops={"arrowstyle": "->", "color": PALETTE[1]},
        )

    ax.set_xlabel("Customers contacted, in priority order")
    ax.set_ylabel("Cumulative expected retained revenue ($)")
    ax.set_title("Diminishing returns down the save list\n"
                 "Prioritising by expected value front-loads the recoverable revenue")
    ax.grid(alpha=0.3)
    save_figure(fig, "risk_03_save_list_cumulative_value")


def plot_sensitivity(sensitivity: pd.DataFrame) -> None:
    fig, ax1 = plt.subplots(figsize=FIGURE_SIZE)
    ax1.plot(sensitivity["save_rate"] * 100, sensitivity["expected_retained_revenue"],
             "o-", color=PALETTE[0], lw=2.5, label="Expected retained revenue")
    ax1.set_xlabel("Assumed save rate (%)")
    ax1.set_ylabel("Expected retained revenue ($)", color=PALETTE[0])
    ax1.tick_params(axis="y", labelcolor=PALETTE[0])
    ax1.grid(alpha=0.3)

    ax2 = ax1.twinx()
    ax2.plot(sensitivity["save_rate"] * 100, sensitivity["customers_on_list"],
             "s--", color=PALETTE[1], lw=2, label="Customers on the list")
    ax2.set_ylabel("Customers on the save list", color=PALETTE[1])
    ax2.tick_params(axis="y", labelcolor=PALETTE[1])

    ax1.set_title("Sensitivity to the save-rate assumption\n"
                  "Save rate is a planning assumption, not a measured value")
    lines = ax1.get_lines() + ax2.get_lines()
    ax1.legend(lines, [line.get_label() for line in lines], loc="upper left")
    save_figure(fig, "risk_04_save_rate_sensitivity")


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------

def main() -> pd.DataFrame:
    ensure_dirs()
    banner(LOG, "Stage 5 - Revenue at risk, segmentation, save list")

    df = build_scored_base()
    df, value_split = add_segmentation(df)

    active = df[df["is_active"] == 1]
    churned = df[df["churn_flag"] == 1]

    # ---- The two headline revenue figures, deliberately side by side ------------------
    revenue_at_risk = float(active["expected_revenue_at_risk"].sum())
    revenue_already_lost = float(churned["annual_revenue"].sum())
    active_arr = float(active["annual_revenue"].sum())

    LOG.info("Active annualised revenue base ....... %s", money(active_arr))
    LOG.info("Expected revenue AT RISK (forward) ... %s  (%.1f%% of the active base)",
             money(revenue_at_risk), revenue_at_risk / active_arr * 100)
    LOG.info("Revenue ALREADY LOST (historical) .... %s  - not recoverable, reported "
             "separately", money(revenue_already_lost))

    # ---- Risk concentration ----------------------------------------------------------
    high_risk = active[active["is_high_risk"] == 1]
    LOG.info("High-risk active customers (p >= %.2f): %s (%.1f%% of active base) carrying "
             "%s of expected risk (%.1f%% of total)",
             RISK_THRESHOLD, f"{len(high_risk):,}", len(high_risk) / len(active) * 100,
             money(float(high_risk["expected_revenue_at_risk"].sum())),
             float(high_risk["expected_revenue_at_risk"].sum()) / revenue_at_risk * 100)

    # ---- Breakdowns ------------------------------------------------------------------
    by_contract = active.groupby("contract").agg(
        active_customers=(ID_COLUMN, "size"),
        high_risk_customers=("is_high_risk", "sum"),
        active_annual_revenue=("annual_revenue", "sum"),
        expected_revenue_at_risk=("expected_revenue_at_risk", "sum"),
        avg_churn_probability=("churn_probability", "mean"),
    ).reset_index()
    by_contract["pct_of_total_risk"] = (
        by_contract["expected_revenue_at_risk"] / revenue_at_risk * 100
    ).round(2)
    by_contract["risk_as_pct_of_own_revenue"] = (
        by_contract["expected_revenue_at_risk"] / by_contract["active_annual_revenue"] * 100
    ).round(2)

    by_tenure = active.groupby("tenure_group").agg(
        active_customers=(ID_COLUMN, "size"),
        high_risk_customers=("is_high_risk", "sum"),
        active_annual_revenue=("annual_revenue", "sum"),
        expected_revenue_at_risk=("expected_revenue_at_risk", "sum"),
        avg_churn_probability=("churn_probability", "mean"),
    ).reset_index()
    by_tenure["pct_of_total_risk"] = (
        by_tenure["expected_revenue_at_risk"] / revenue_at_risk * 100
    ).round(2)

    by_segment = active.groupby("risk_value_segment").agg(
        customers=(ID_COLUMN, "size"),
        active_annual_revenue=("annual_revenue", "sum"),
        expected_revenue_at_risk=("expected_revenue_at_risk", "sum"),
        avg_churn_probability=("churn_probability", "mean"),
        avg_annual_revenue=("annual_revenue", "mean"),
    ).reindex([s for s in SEGMENT_ORDER if s in set(active["risk_value_segment"])]).reset_index()
    by_segment["pct_of_customers"] = (
        by_segment["customers"] / len(active) * 100
    ).round(2)
    by_segment["pct_of_total_risk"] = (
        by_segment["expected_revenue_at_risk"] / revenue_at_risk * 100
    ).round(2)

    by_risk_band = active.groupby("risk_band").agg(
        customers=(ID_COLUMN, "size"),
        active_annual_revenue=("annual_revenue", "sum"),
        expected_revenue_at_risk=("expected_revenue_at_risk", "sum"),
    ).reset_index()

    for name, frame in {
        "revenue_at_risk_by_contract": by_contract,
        "revenue_at_risk_by_tenure": by_tenure,
        "revenue_at_risk_by_segment": by_segment,
        "revenue_at_risk_by_risk_band": by_risk_band,
    }.items():
        save_table(frame.round(2), name)

    LOG.info("Risk/value segments (active base):")
    for row in by_segment.itertuples():
        LOG.info("  %-24s %5s customers (%4.1f%%)  risk %s (%4.1f%% of total)",
                 row.risk_value_segment, f"{row.customers:,}", row.pct_of_customers,
                 money(row.expected_revenue_at_risk), row.pct_of_total_risk)

    # ---- Save list -------------------------------------------------------------------
    save_list = build_save_list(df, SAVE_RATE)
    sensitivity = save_rate_sensitivity(df)

    list_columns = [
        ID_COLUMN, "priority_rank", "churn_probability", "risk_band", "annual_revenue",
        "expected_revenue_at_risk", "expected_retained_revenue", "net_expected_value",
        "cumulative_expected_retained", "risk_value_segment", "contract", "tenure_months",
        "tenure_group", "internet_type", "payment_method", "referral_group",
        "premium_tech_support", "online_security", "customer_status", "score_basis", "city",
    ]
    save_list[list_columns].to_csv(SAVE_LIST_CSV, index=False)
    save_table(save_list[list_columns].head(50), "save_list_top50")
    save_table(sensitivity, "save_rate_sensitivity")

    expected_retained = float(save_list["expected_retained_revenue"].sum())
    LOG.info("Save list: %s customers, %s expected retained revenue at a %s save rate",
             f"{len(save_list):,}", money(expected_retained), pct(SAVE_RATE, 0))
    LOG.info("  list covers %.1f%% of total expected revenue at risk",
             float(save_list["expected_revenue_at_risk"].sum()) / revenue_at_risk * 100)

    # ---- Figures ---------------------------------------------------------------------
    plot_risk_value_matrix(df, value_split)
    plot_revenue_at_risk_by_segment(by_contract)
    plot_save_list_curve(save_list, revenue_at_risk)
    plot_sensitivity(sensitivity)

    # ---- Persist ---------------------------------------------------------------------
    df.to_csv(SCORED_CSV, index=False)
    with connect() as conn:
        write_table(df, "customer_scores", conn)
        write_table(save_list[list_columns], "retention_save_list", conn)

    joined = df[df["customer_status"] == JOINED_STATUS]
    hrhv = by_segment[by_segment["risk_value_segment"] == "High Risk / High Value"]

    update_metrics("revenue_risk", {
        "revenue_horizon_months": REVENUE_HORIZON_MONTHS,
        "active_customers": int(len(active)),
        "active_annual_revenue": round(active_arr, 2),
        "expected_revenue_at_risk": round(revenue_at_risk, 2),
        "revenue_at_risk_pct_of_active_base": round(revenue_at_risk / active_arr, 4),
        "revenue_already_lost_annualised": round(revenue_already_lost, 2),
        "high_risk_customers": int(len(high_risk)),
        "high_risk_pct_of_active": round(len(high_risk) / len(active), 4),
        "high_risk_revenue_at_risk": round(float(high_risk["expected_revenue_at_risk"].sum()), 2),
        "high_risk_share_of_total_risk": round(
            float(high_risk["expected_revenue_at_risk"].sum()) / revenue_at_risk, 4),
        "risk_threshold": RISK_THRESHOLD,
        "value_split_annual_revenue": round(value_split, 2),
        "hrhv_customers": int(hrhv["customers"].iloc[0]) if len(hrhv) else 0,
        "hrhv_revenue_at_risk": round(float(hrhv["expected_revenue_at_risk"].iloc[0]), 2)
        if len(hrhv) else 0.0,
        "hrhv_share_of_total_risk": round(float(hrhv["pct_of_total_risk"].iloc[0]) / 100, 4)
        if len(hrhv) else 0.0,
        "save_rate_assumed": SAVE_RATE,
        "contact_cost_per_customer": round(cost_per_contacted_customer(), 2),
        "annual_contact_capacity": annual_contact_capacity(),
        "save_list_size": int(len(save_list)),
        "save_list_expected_retained_revenue": round(expected_retained, 2),
        "save_list_share_of_risk_covered": round(
            float(save_list["expected_revenue_at_risk"].sum()) / revenue_at_risk, 4),
        "save_list_avg_churn_probability": round(
            float(save_list["churn_probability"].mean()), 4),
        "save_list_avg_annual_revenue": round(float(save_list["annual_revenue"].mean()), 2),
        "joined_customers_scored_by_extrapolation": int(len(joined)),
        "joined_revenue_at_risk": round(float(joined["expected_revenue_at_risk"].sum()), 2),
        "revenue_at_risk_excluding_joined": round(
            revenue_at_risk - float(joined["expected_revenue_at_risk"].sum()), 2),
    })

    return df


if __name__ == "__main__":
    main()
