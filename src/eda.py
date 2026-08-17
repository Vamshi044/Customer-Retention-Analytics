"""
Stage 3 - Exploratory data analysis.

Eight figures, each answering one business question that the retention programme needs an
answer to. Charts that would only decorate the README are not produced: a correlation
heatmap of thirty mostly-binary dummies, or a gender split that the model shows has an odds
ratio of 1.00, add length without adding a decision.

Two of these figures exist specifically to correct conclusions that a naive reading of this
dataset produces:

  * `eda_07_referral_pattern` shows churn by referral band is NOT monotonic - 1-2 referrals
    churn more than none - which is why the model bands the variable instead of fitting a
    slope through it.
  * `eda_08_offer_confounding` shows marketing offers are almost perfectly ordered by
    customer tenure, so ranking offers on raw churn rate measures who accepted them rather
    than how well they worked.

Run:  python src/eda.py
Out:  outputs/figures/eda_*.png
      outputs/tables/eda_*.csv
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import (
    ADDON_COLUMNS,
    CHURN_COLORS,
    CLEAN_CSV,
    FIGURE_SIZE,
    PALETTE,
    TRAINING_STATUSES,
    ensure_dirs,
)
from utils import banner, get_logger, money, save_figure, save_table, update_metrics

LOG = get_logger("eda")

TENURE_ORDER = ["0-12 months", "13-24 months", "25-48 months", "49-72 months"]
REFERRAL_ORDER = ["No referrals", "1-2 referrals", "3-6 referrals", "7+ referrals"]


def load_exposed() -> pd.DataFrame:
    """Load the cleaned data, restricted to customers with a genuine churn outcome.

    The 454 'Joined' customers are excluded from every rate in this file for the same
    reason they are excluded from model training: they joined inside the observation window
    and could not have churned, so including them would dilute each rate by an amount that
    varies from segment to segment.
    """
    df = pd.read_csv(CLEAN_CSV, keep_default_na=False, na_values=[""])
    return df[df["customer_status"].isin(TRAINING_STATUSES)].reset_index(drop=True)


# --------------------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------------------

def fig_contract_tenure(df: pd.DataFrame) -> pd.DataFrame:
    """Q1: Which contract and lifecycle combination is losing customers?"""
    pivot = (
        df.pivot_table(index="tenure_group", columns="contract",
                       values="churn_flag", aggfunc="mean")
        .reindex(TENURE_ORDER) * 100
    )
    counts = df.pivot_table(index="tenure_group", columns="contract",
                            values="churn_flag", aggfunc="size").reindex(TENURE_ORDER)

    fig, ax = plt.subplots(figsize=(11, 6))
    x = np.arange(len(pivot.index))
    width = 0.26
    for i, col in enumerate(pivot.columns):
        bars = ax.bar(x + (i - 1) * width, pivot[col], width, label=col, color=PALETTE[i])
        for bar, n in zip(bars, counts[col]):
            if not np.isnan(bar.get_height()):
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                        f"{bar.get_height():.0f}%\nn={int(n):,}", ha="center",
                        va="bottom", fontsize=7.5)
    ax.set_xticks(x, pivot.index)
    ax.set_ylabel("Churn rate (%)")
    ax.set_xlabel("Tenure band")
    ax.set_title("Churn concentrates in month-to-month contracts in the first year\n"
                 "Churn rate by contract type and tenure band")
    ax.legend(title="Contract")
    ax.grid(alpha=0.3, axis="y")
    ax.set_ylim(0, max(pivot.max()) * 1.25)
    save_figure(fig, "eda_01_churn_by_contract_and_tenure")
    return pivot.round(2).reset_index()


def fig_tenure_curve(df: pd.DataFrame) -> pd.DataFrame:
    """Q2: How does churn risk decay as a customer matures?"""
    curve = df.groupby("tenure_months").agg(
        customers=("churn_flag", "size"), churn_rate=("churn_flag", "mean")
    ).reset_index()
    curve["churn_rate"] *= 100
    # Rolling mean smooths month-to-month sampling noise without hiding the shape.
    curve["smoothed"] = curve["churn_rate"].rolling(5, center=True, min_periods=1).mean()

    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    ax.plot(curve["tenure_months"], curve["churn_rate"], color=PALETTE[0], alpha=0.35,
            lw=1, label="Observed churn rate by tenure month")
    ax.plot(curve["tenure_months"], curve["smoothed"], color=PALETTE[1], lw=2.5,
            label="5-month rolling average")
    ax.axhline(df["churn_flag"].mean() * 100, ls="--", color="grey", lw=1,
               label=f"Overall churn rate ({df['churn_flag'].mean():.1%})")
    ax.axvspan(0, 12, color=PALETTE[1], alpha=0.07)
    ax.text(6, ax.get_ylim()[1] * 0.92, "First year:\nhighest risk", ha="center",
            fontsize=9, color=PALETTE[1])
    ax.set_xlabel("Tenure (months)")
    ax.set_ylabel("Churn rate (%)")
    ax.set_title("Churn risk falls steeply with tenure\n"
                 "Every extra year of tenure is associated with ~38% lower churn odds")
    ax.legend()
    ax.grid(alpha=0.3)
    save_figure(fig, "eda_02_churn_rate_by_tenure_month")
    return curve.round(2)


def fig_revenue_vs_churn(df: pd.DataFrame) -> pd.DataFrame:
    """Q3: Are the customers we lose the ones worth keeping?"""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))

    data = [df.loc[df["churn_flag"] == 0, "monthly_recurring_revenue"],
            df.loc[df["churn_flag"] == 1, "monthly_recurring_revenue"]]
    parts = axes[0].boxplot(data, tick_labels=["Retained", "Churned"], patch_artist=True,
                            medianprops={"color": "black"})
    for patch, colour in zip(parts["boxes"], [CHURN_COLORS["Stayed"], CHURN_COLORS["Churned"]]):
        patch.set_facecolor(colour)
        patch.set_alpha(0.75)
    axes[0].set_ylabel("Monthly recurring revenue ($)")
    axes[0].set_title("Churned customers pay MORE, not less")
    axes[0].grid(alpha=0.3, axis="y")

    band = df.groupby("revenue_band").agg(
        customers=("churn_flag", "size"), churn_rate=("churn_flag", "mean")
    ).reset_index().sort_values("revenue_band")
    axes[1].bar(band["revenue_band"], band["churn_rate"] * 100, color=PALETTE[0])
    for i, row in enumerate(band.itertuples()):
        axes[1].text(i, row.churn_rate * 100 + 0.6, f"{row.churn_rate:.1%}",
                     ha="center", fontsize=9)
    axes[1].set_ylabel("Churn rate (%)")
    axes[1].set_title("Churn rises with spend band")
    axes[1].tick_params(axis="x", rotation=20)
    axes[1].grid(alpha=0.3, axis="y")

    fig.suptitle("Revenue exposure and churn risk point the same way - "
                 "the customers most likely to leave are the ones paying most",
                 fontsize=12)
    save_figure(fig, "eda_03_revenue_and_churn")
    return band.round(4)


def fig_service_protection(df: pd.DataFrame) -> pd.DataFrame:
    """Q4: Do protection and support add-ons coincide with retention?"""
    internet = df[df["has_internet"] == "Yes"]
    records = []
    for col in ADDON_COLUMNS:
        subscribed = internet[internet[col] == "Yes"]["churn_flag"]
        not_subscribed = internet[internet[col] == "No"]["churn_flag"]
        records.append({
            "service": col.replace("_", " ").title(),
            "subscribers": len(subscribed),
            "subscriber_churn_rate": subscribed.mean(),
            "non_subscriber_churn_rate": not_subscribed.mean(),
            "gap_pp": (subscribed.mean() - not_subscribed.mean()) * 100,
        })
    frame = pd.DataFrame(records).sort_values("gap_pp")

    fig, ax = plt.subplots(figsize=(11, 6))
    y = np.arange(len(frame))
    ax.barh(y - 0.2, frame["non_subscriber_churn_rate"] * 100, 0.4,
            label="Does not subscribe", color=PALETTE[1])
    ax.barh(y + 0.2, frame["subscriber_churn_rate"] * 100, 0.4,
            label="Subscribes", color=PALETTE[2])
    for i, row in enumerate(frame.itertuples()):
        ax.text(row.non_subscriber_churn_rate * 100 + 0.5, i - 0.2,
                f"{row.non_subscriber_churn_rate:.1%}", va="center", fontsize=8)
        ax.text(row.subscriber_churn_rate * 100 + 0.5, i + 0.2,
                f"{row.subscriber_churn_rate:.1%}", va="center", fontsize=8)
    ax.set_yticks(y, frame["service"])
    ax.set_xlabel("Churn rate (%)")
    ax.set_title("Security and support subscribers churn far less; streaming shows little gap\n"
                 "Association only - subscribers self-select, so this is an upper bound")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3, axis="x")
    save_figure(fig, "eda_04_service_protection_and_churn")
    return frame.round(4)


def fig_churn_reasons(df: pd.DataFrame) -> pd.DataFrame:
    """Q5: What did the customers who left actually say?"""
    churned = df[df["churn_flag"] == 1]
    reasons = (
        churned.groupby("churn_reason")
        .agg(customers=("churn_flag", "size"),
             annual_revenue_lost=("annual_revenue", "sum"))
        .sort_values("customers", ascending=False).head(10).reset_index()
    )
    category = (
        churned.groupby("churn_category")
        .agg(customers=("churn_flag", "size"),
             annual_revenue_lost=("annual_revenue", "sum"))
        .sort_values("annual_revenue_lost", ascending=False).reset_index()
    )

    fig, axes = plt.subplots(1, 2, figsize=(15, 6))
    axes[0].barh(reasons["churn_reason"][::-1], reasons["customers"][::-1], color=PALETTE[1])
    axes[0].set_xlabel("Customers who churned")
    axes[0].set_title("Top 10 stated churn reasons")
    axes[0].grid(alpha=0.3, axis="x")
    axes[0].tick_params(axis="y", labelsize=8.5)

    axes[1].barh(category["churn_category"][::-1],
                 category["annual_revenue_lost"][::-1] / 1000, color=PALETTE[0])
    for i, row in enumerate(category[::-1].itertuples()):
        axes[1].text(row.annual_revenue_lost / 1000 + 8, i,
                     f"{money(row.annual_revenue_lost)}", va="center", fontsize=8.5)
    axes[1].set_xlabel("Annualised recurring revenue lost ($000s)")
    axes[1].set_title("Revenue lost by churn category")
    axes[1].grid(alpha=0.3, axis="x")

    fig.suptitle("Competitor switching is the single largest cause of churn and of lost "
                 "recurring revenue", fontsize=12)
    save_figure(fig, "eda_05_churn_reasons")
    return category.round(2)


def fig_revenue_pareto(df: pd.DataFrame) -> pd.DataFrame:
    """Q6: Is revenue concentrated enough for targeted retention to be worthwhile?"""
    ordered = df.sort_values("annual_revenue", ascending=False).reset_index(drop=True)
    ordered["customer_pct"] = (ordered.index + 1) / len(ordered) * 100
    ordered["revenue_pct"] = (
        ordered["annual_revenue"].cumsum() / ordered["annual_revenue"].sum() * 100
    )
    decile = ordered.assign(
        decile=pd.qcut(ordered.index, 10, labels=range(1, 11))
    ).groupby("decile", observed=True).agg(
        customers=("annual_revenue", "size"),
        annual_revenue=("annual_revenue", "sum"),
        churn_rate=("churn_flag", "mean"),
    ).reset_index()

    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    ax.plot(ordered["customer_pct"], ordered["revenue_pct"], color=PALETTE[0], lw=2.5,
            label="Cumulative share of annualised revenue")
    ax.plot([0, 100], [0, 100], "--", color="grey", lw=1, label="Perfectly even distribution")
    top20 = float(np.interp(20, ordered["customer_pct"], ordered["revenue_pct"]))
    ax.plot(20, top20, "o", color=PALETTE[1], ms=9)
    ax.annotate(f"Top 20% of customers\ncarry {top20:.0f}% of revenue",
                xy=(20, top20), xytext=(30, top20 - 18), fontsize=9.5,
                arrowprops={"arrowstyle": "->", "color": PALETTE[1]})
    ax.set_xlabel("Cumulative share of customers (%), ranked by annual revenue")
    ax.set_ylabel("Cumulative share of annualised revenue (%)")
    ax.set_title("Revenue is only mildly concentrated, so value alone cannot target the "
                 "programme\nRisk has to be combined with value - which is what the save "
                 "list does")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3)
    save_figure(fig, "eda_06_revenue_concentration")

    decile["churn_rate"] = decile["churn_rate"].round(4)
    return decile.round(2)


def fig_referral_pattern(df: pd.DataFrame) -> pd.DataFrame:
    """Q7: Does advocacy predict retention, and is the relationship linear?

    It is not, and that matters: a linear term through this shape misfits badly enough to
    corrupt the `married` coefficient in the model. See config.SPECIFICATION_TESTS.
    """
    frame = df.groupby("referral_group").agg(
        customers=("churn_flag", "size"), churn_rate=("churn_flag", "mean"),
        avg_tenure=("tenure_months", "mean"),
    ).reindex(REFERRAL_ORDER).reset_index()

    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    bars = ax.bar(frame["referral_group"], frame["churn_rate"] * 100, color=PALETTE[0])
    bars[1].set_color(PALETTE[1])  # highlight the non-monotonic band
    for i, row in enumerate(frame.itertuples()):
        ax.text(i, row.churn_rate * 100 + 1, f"{row.churn_rate:.1%}\nn={row.customers:,}",
                ha="center", fontsize=9)
    ax.annotate("Not monotonic: customers with 1-2 referrals\nchurn MORE than customers "
                "with none.\nA linear referral term cannot fit this.",
                xy=(1, frame.loc[1, "churn_rate"] * 100),
                xytext=(1.45, frame["churn_rate"].max() * 100 * 0.72), fontsize=9,
                color=PALETTE[1],
                arrowprops={"arrowstyle": "->", "color": PALETTE[1]})
    ax.set_ylabel("Churn rate (%)")
    ax.set_title("Referral behaviour is the strongest retention signal - but not linearly")
    ax.grid(alpha=0.3, axis="y")
    ax.set_ylim(0, frame["churn_rate"].max() * 100 * 1.3)
    save_figure(fig, "eda_07_referral_pattern")
    return frame.round(4)


def fig_offer_confounding(df: pd.DataFrame) -> pd.DataFrame:
    """Q8: Can marketing offers be ranked on their raw churn rates?

    No. Offers are almost perfectly ordered by the tenure of the customers holding them, so
    a raw churn ranking mostly measures who accepted each offer.
    """
    frame = df.groupby("offer").agg(
        customers=("churn_flag", "size"), churn_rate=("churn_flag", "mean"),
        avg_tenure=("tenure_months", "mean"), avg_mrr=("monthly_recurring_revenue", "mean"),
    ).reset_index()

    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    scatter = ax.scatter(frame["avg_tenure"], frame["churn_rate"] * 100,
                         s=frame["customers"] / 2.2, c=range(len(frame)),
                         cmap="viridis", alpha=0.85, edgecolors="black", linewidths=0.8)
    for row in frame.itertuples():
        ax.annotate(f"{row.offer}\n({row.customers:,} cust.)",
                    xy=(row.avg_tenure, row.churn_rate * 100),
                    xytext=(6, 6), textcoords="offset points", fontsize=8.5)
    corr = float(frame["avg_tenure"].corr(frame["churn_rate"]))
    ax.set_xlabel("Average tenure of customers holding the offer (months)")
    ax.set_ylabel("Churn rate (%)")
    ax.set_title("Offer 'performance' is largely a tenure artefact\n"
                 f"Correlation between an offer's average tenure and its churn rate: "
                 f"{corr:.2f} (bubble size = customers)")
    ax.grid(alpha=0.3)
    save_figure(fig, "eda_08_offer_confounding")

    frame["churn_rate"] = frame["churn_rate"].round(4)
    return frame.round(2)


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------

def main() -> None:
    ensure_dirs()
    banner(LOG, "Stage 3 - Exploratory data analysis")

    df = load_exposed()
    LOG.info("EDA population: %s customers with a realised outcome (%.2f%% churn)",
             f"{len(df):,}", df["churn_flag"].mean() * 100)

    outputs = {
        "eda_churn_by_contract_tenure": fig_contract_tenure(df),
        "eda_churn_by_tenure_month": fig_tenure_curve(df),
        "eda_churn_by_revenue_band": fig_revenue_vs_churn(df),
        "eda_service_protection": fig_service_protection(df),
        "eda_churn_categories": fig_churn_reasons(df),
        "eda_revenue_deciles": fig_revenue_pareto(df),
        "eda_referral_pattern": fig_referral_pattern(df),
        "eda_offer_confounding": fig_offer_confounding(df),
    }
    for name, frame in outputs.items():
        save_table(frame, name)
    LOG.info("Wrote %d figures and %d tables", len(outputs), len(outputs))

    # Headline EDA facts the README quotes.
    internet = df[df["has_internet"] == "Yes"]
    m2m = df[df["contract"] == "Month-to-Month"]
    first_year = df[df["tenure_group"] == "0-12 months"]
    ordered = df.sort_values("annual_revenue", ascending=False)
    top20_share = float(
        ordered["annual_revenue"].head(int(len(ordered) * 0.2)).sum()
        / ordered["annual_revenue"].sum()
    )
    offers = df.groupby("offer").agg(rate=("churn_flag", "mean"),
                                     tenure=("tenure_months", "mean"))

    update_metrics("eda", {
        "exposed_population": int(len(df)),
        "exposed_churn_rate": round(float(df["churn_flag"].mean()), 4),
        "month_to_month_churn_rate": round(float(m2m["churn_flag"].mean()), 4),
        "two_year_churn_rate": round(
            float(df.loc[df["contract"] == "Two Year", "churn_flag"].mean()), 4),
        "first_year_churn_rate": round(float(first_year["churn_flag"].mean()), 4),
        "first_year_share_of_all_churn": round(
            float(first_year["churn_flag"].sum() / df["churn_flag"].sum()), 4),
        "fiber_churn_rate": round(
            float(df.loc[df["internet_type"] == "Fiber Optic", "churn_flag"].mean()), 4),
        "dsl_churn_rate": round(
            float(df.loc[df["internet_type"] == "DSL", "churn_flag"].mean()), 4),
        "tech_support_subscriber_churn": round(
            float(internet.loc[internet["premium_tech_support"] == "Yes", "churn_flag"].mean()), 4),
        "tech_support_non_subscriber_churn": round(
            float(internet.loc[internet["premium_tech_support"] == "No", "churn_flag"].mean()), 4),
        "avg_mrr_churned": round(
            float(df.loc[df["churn_flag"] == 1, "monthly_recurring_revenue"].mean()), 2),
        "avg_mrr_retained": round(
            float(df.loc[df["churn_flag"] == 0, "monthly_recurring_revenue"].mean()), 2),
        "top20pct_revenue_share": round(top20_share, 4),
        "competitor_share_of_churn": round(float(
            df.loc[df["churn_flag"] == 1, "churn_category"].eq("Competitor").mean()), 4),
        "referral_7plus_churn_rate": round(
            float(df.loc[df["referral_group"] == "7+ referrals", "churn_flag"].mean()), 4),
        "referral_none_churn_rate": round(
            float(df.loc[df["referral_group"] == "No referrals", "churn_flag"].mean()), 4),
        "offer_tenure_churn_correlation": round(
            float(offers["tenure"].corr(offers["rate"])), 3),
    })


if __name__ == "__main__":
    main()
