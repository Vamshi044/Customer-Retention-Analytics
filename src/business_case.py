"""
Stage 6 - Business case: cost, benefit, net benefit, payback, and break-even.

Every cost figure here is built from the assumption register in config.py, and every
benefit figure is built from the save list produced in stage 5. Nothing is entered by hand,
so the business case cannot drift away from the analysis that supports it.

WHAT IS MEASURED AND WHAT IS ASSUMED
------------------------------------
Measured from the data:
    the active revenue base, each customer's annualised revenue, each customer's churn
    probability, and therefore the expected revenue at risk.

Assumed (documented in docs/assumptions.md, varied in the sensitivity analysis):
    the save rate, the cost of a retention contact, the incentive cost, the one-off
    implementation cost, and the team's outreach capacity.

The most important consequence of that split is handled explicitly rather than hidden: the
save rate cannot be measured from this dataset, and the whole case is sensitive to it. So
instead of defending one value, this stage computes the BREAK-EVEN save rate - the level the
programme must achieve to cover its own cost - and reports it as the number the business
should actually be asked to sign up to.

TIME MODEL
----------
One annual programme cycle over the current active base. Costs are a one-off
implementation charge plus a variable cost for every customer contacted. Benefit is the
expected revenue retained over a 12-month horizon. Payback divides the one-off cost by the
monthly net operating benefit, so it answers "how long until the build has paid for
itself", with the recurring campaign cost already netted off.

Run:  python src/business_case.py
Out:  outputs/tables/business_case_*.csv
      outputs/figures/case_*.png
      business_analysis/business_case.md
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import (
    AGENT_HOURLY_COST,
    BLENDED_HOURLY_RATE,
    CONTACT_MINUTES,
    IMPLEMENTATION_HOURS,
    INCENTIVE_COST_PER_CONTACT,
    PALETTE,
    PROJECT_ROOT,
    REVENUE_HORIZON_MONTHS,
    SAVE_LIST_CSV,
    SAVE_RATE,
    SAVE_RATE_GRID,
    SCORED_CSV,
    TOOLING_INTEGRATION_COST,
    TRAINING_CHANGE_MGMT_COST,
    annual_contact_capacity,
    contact_cost,
    cost_per_contacted_customer,
    ensure_dirs,
    implementation_cost,
)
from utils import banner, get_logger, money, pct, save_figure, save_table, update_metrics

LOG = get_logger("business_case")

INCENTIVE_GRID = [25.0, 50.0, 75.0, 100.0]


# --------------------------------------------------------------------------------------
# Core economics
# --------------------------------------------------------------------------------------

def cost_breakdown(n_contacts: int) -> pd.DataFrame:
    """Itemise every cost in the programme, one-off and variable."""
    rows = [
        {
            "category": "One-off", "item": "Analytics and workflow build",
            "basis": f"{IMPLEMENTATION_HOURS} hours x {money(BLENDED_HOURLY_RATE)}/hour "
                     f"blended rate",
            "cost": IMPLEMENTATION_HOURS * BLENDED_HOURLY_RATE,
        },
        {
            "category": "One-off", "item": "Tooling and CRM integration",
            "basis": "Licence and integration work to surface the save list in the CRM",
            "cost": TOOLING_INTEGRATION_COST,
        },
        {
            "category": "One-off", "item": "Training and change management",
            "basis": "Agent training, playbook, and process rollout",
            "cost": TRAINING_CHANGE_MGMT_COST,
        },
        {
            "category": "Variable", "item": "Retention agent time",
            "basis": f"{n_contacts:,} contacts x {CONTACT_MINUTES} min x "
                     f"{money(AGENT_HOURLY_COST)}/hour = {money(contact_cost())} each",
            "cost": n_contacts * contact_cost(),
        },
        {
            "category": "Variable", "item": "Retention incentives",
            "basis": f"{n_contacts:,} contacts x {money(INCENTIVE_COST_PER_CONTACT)} "
                     f"one-off credit, charged on EVERY contact (conservative: assumes the "
                     f"incentive is paid even when the customer still leaves)",
            "cost": n_contacts * INCENTIVE_COST_PER_CONTACT,
        },
    ]
    frame = pd.DataFrame(rows)
    frame["cost"] = frame["cost"].round(2)
    return frame


def evaluate_programme(active: pd.DataFrame, save_rate: float,
                       incentive: float = INCENTIVE_COST_PER_CONTACT,
                       one_off: float | None = None) -> dict[str, float]:
    """Full economics of one annual cycle at a given save rate and incentive cost.

    The contact list is re-derived at every parameter combination, because the set of
    customers worth contacting is itself a function of the economics: a lower save rate or a
    higher incentive makes marginal customers unprofitable and shortens the list.
    """
    one_off = implementation_cost() if one_off is None else one_off
    variable_per_contact = contact_cost() + incentive

    expected_retained = active["churn_probability"] * active["annual_revenue"] * save_rate
    eligible = expected_retained > variable_per_contact
    selected = expected_retained[eligible].nlargest(annual_contact_capacity())

    n = int(len(selected))
    benefit = float(selected.sum())
    variable_cost = n * variable_per_contact
    total_cost = one_off + variable_cost
    net = benefit - total_cost

    # Monthly net operating benefit excludes the one-off build, which is what payback
    # measures against. If it is not positive, the programme never pays back and the
    # calculation is reported as undefined rather than as a misleading large number.
    monthly_operating_net = (benefit - variable_cost) / REVENUE_HORIZON_MONTHS
    payback = one_off / monthly_operating_net if monthly_operating_net > 0 else float("nan")

    return {
        "save_rate": round(save_rate, 4),
        "incentive_cost": round(incentive, 2),
        "customers_contacted": n,
        "expected_retained_revenue": round(benefit, 2),
        "one_off_cost": round(one_off, 2),
        "variable_cost": round(variable_cost, 2),
        "total_cost": round(total_cost, 2),
        "net_benefit": round(net, 2),
        "roi_pct": round(net / total_cost * 100, 2) if total_cost else float("nan"),
        "benefit_cost_ratio": round(benefit / total_cost, 3) if total_cost else float("nan"),
        "monthly_operating_net": round(monthly_operating_net, 2),
        "payback_months": round(payback, 2) if np.isfinite(payback) else float("nan"),
        "expected_customers_saved": round(float(
            (active.loc[eligible, "churn_probability"].nlargest(n) * save_rate).sum()
        ), 1),
    }


def break_even_save_rate(active: pd.DataFrame) -> float:
    """Solve for the save rate at which the programme exactly covers its total cost.

    This is the headline number to negotiate with the business. Rather than defending a
    chosen save rate, it states the bar the campaign has to clear, which is a far more
    honest way to present an assumption-driven case. Solved by bisection because the list
    length changes with the save rate, so there is no closed form.
    """
    low, high = 0.0001, 1.0
    if evaluate_programme(active, high)["net_benefit"] < 0:
        return float("nan")  # never breaks even, even at a 100% save rate

    for _ in range(80):
        mid = (low + high) / 2
        if evaluate_programme(active, mid)["net_benefit"] < 0:
            low = mid
        else:
            high = mid
    return (low + high) / 2


# --------------------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------------------

def plot_break_even(scenarios: pd.DataFrame, break_even: float) -> None:
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(scenarios["save_rate"] * 100, scenarios["expected_retained_revenue"],
            "o-", color=PALETTE[2], lw=2.5, label="Expected retained revenue (benefit)")
    ax.plot(scenarios["save_rate"] * 100, scenarios["total_cost"],
            "s-", color=PALETTE[1], lw=2.5, label="Total programme cost")
    ax.fill_between(
        scenarios["save_rate"] * 100, scenarios["total_cost"],
        scenarios["expected_retained_revenue"],
        where=scenarios["expected_retained_revenue"] >= scenarios["total_cost"],
        color=PALETTE[2], alpha=0.15, label="Net positive",
    )
    if np.isfinite(break_even):
        ax.axvline(break_even * 100, ls="--", color="black", lw=1.4)
        ax.annotate(f"Break-even save rate\n{break_even:.1%}",
                    xy=(break_even * 100, ax.get_ylim()[1] * 0.55),
                    xytext=(break_even * 100 + 3.5, ax.get_ylim()[1] * 0.65),
                    fontsize=9.5, arrowprops={"arrowstyle": "->", "color": "black"})
    ax.axvline(SAVE_RATE * 100, ls=":", color=PALETTE[0], lw=1.6)
    ax.text(SAVE_RATE * 100 + 0.4, ax.get_ylim()[1] * 0.08,
            f"Planning\nassumption\n{SAVE_RATE:.0%}", fontsize=8.5, color=PALETTE[0])
    ax.set_xlabel("Save rate achieved by the retention campaign (%)")
    ax.set_ylabel("Annual value ($)")
    ax.set_title("The programme pays for itself above the break-even save rate\n"
                 "Costs fall with the save rate because a lower rate shortens the "
                 "contact list")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    save_figure(fig, "case_01_break_even")


def plot_sensitivity_grid(grid: pd.DataFrame) -> None:
    """Net benefit across save rate and incentive cost."""
    pivot = grid.pivot(index="incentive_cost", columns="save_rate", values="net_benefit")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    im = ax.imshow(pivot.to_numpy() / 1000, cmap="RdYlGn", aspect="auto")
    ax.set_xticks(range(len(pivot.columns)), [f"{c:.0%}" for c in pivot.columns])
    ax.set_yticks(range(len(pivot.index)), [money(i) for i in pivot.index])
    for i in range(len(pivot.index)):
        for j in range(len(pivot.columns)):
            value = pivot.iloc[i, j] / 1000
            ax.text(j, i, f"{value:,.0f}k", ha="center", va="center", fontsize=9,
                    color="black")
    ax.set_xlabel("Assumed save rate")
    ax.set_ylabel("Retention incentive per contact")
    ax.set_title("Net benefit ($000s) across the two most uncertain assumptions\n"
                 "Green is value-creating, red is value-destroying")
    fig.colorbar(im, ax=ax, label="Net benefit ($000s)")
    save_figure(fig, "case_02_sensitivity_grid")


# --------------------------------------------------------------------------------------
# Markdown business case
# --------------------------------------------------------------------------------------

def write_business_case(base: dict[str, float], breakdown: pd.DataFrame,
                        scenarios: pd.DataFrame, break_even: float,
                        risk_metrics: dict[str, float]) -> None:
    """Write business_analysis/business_case.md from the computed figures."""
    one_off = breakdown.loc[breakdown["category"] == "One-off", "cost"].sum()
    variable = breakdown.loc[breakdown["category"] == "Variable", "cost"].sum()

    payback_text = (
        f"**{base['payback_months']:.1f} months**"
        if np.isfinite(base["payback_months"]) else "not achievable at this save rate"
    )

    lines = [
        "# Business Case: Proactive Retention Alert Workflow",
        "",
        "> Generated by `src/business_case.py` from the assumption register in "
        "`src/config.py` and the save list in `data/processed/retention_save_list.csv`. "
        "Do not edit by hand - change the assumptions and re-run.",
        "",
        "## 1. Current state",
        "",
        f"- The company serves **{risk_metrics['active_customers']:,} active customers** "
        f"generating **{money(risk_metrics['active_annual_revenue'])}** of annualised "
        f"recurring revenue.",
        f"- **{risk_metrics['churned_customers']:,} customers churned** in the observation "
        f"quarter, a churn rate of **{risk_metrics['churn_rate']:.2%}**, taking "
        f"**{money(risk_metrics['revenue_already_lost_annualised'])}** of annualised "
        f"recurring revenue with them. That revenue is already lost and is not recoverable "
        f"by this programme.",
        f"- Of the revenue still held, an expected "
        f"**{money(risk_metrics['expected_revenue_at_risk'])}** is at risk over the next "
        f"12 months - **{risk_metrics['revenue_at_risk_pct_of_active_base']:.1%}** of the "
        f"active base.",
        f"- Risk is concentrated: **{risk_metrics['high_risk_customers']:,} high-risk "
        f"customers** ({risk_metrics['high_risk_pct_of_active']:.1%} of the base) carry "
        f"**{risk_metrics['high_risk_share_of_total_risk']:.1%}** of that exposure, which "
        f"is what makes targeted intervention viable.",
        "- Retention today is reactive: the company learns a customer is leaving when the "
        "customer calls to cancel, at which point the decision is largely made. There is no "
        "ranked list of who to contact first and no revenue-weighted prioritisation.",
        "",
        "## 2. Proposed solution",
        "",
        "A monthly scoring and alerting workflow that:",
        "",
        "1. scores every active customer for churn probability using the logistic "
        "regression model;",
        "2. multiplies that probability by the customer's annualised revenue to quantify "
        "expected revenue at risk;",
        "3. ranks customers by **expected retained revenue** and emits a prioritised save "
        "list to the CRM;",
        "4. reports outcomes so the save rate becomes a measured value instead of an "
        "assumption.",
        "",
        "Step 4 matters more than it looks: it is what converts this case from a projection "
        "into a self-correcting process.",
        "",
        "## 3. Costs",
        "",
        "| Category | Item | Basis | Cost |",
        "|---|---|---|---|",
    ]
    for row in breakdown.itertuples(index=False):
        lines.append(f"| {row.category} | {row.item} | {row.basis} | {money(row.cost)} |")
    lines += [
        f"| **Total** | | | **{money(one_off + variable)}** |",
        "",
        f"One-off: {money(one_off)}. Variable: {money(variable)} across "
        f"{base['customers_contacted']:,} contacted customers "
        f"({money(cost_per_contacted_customer())} each).",
        "",
        "## 4. Benefits",
        "",
        f"At the planning save rate of **{SAVE_RATE:.0%}**:",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Customers contacted | {base['customers_contacted']:,} |",
        f"| Expected customers retained | {base['expected_customers_saved']:,.0f} |",
        f"| Expected retained revenue (12 months) | {money(base['expected_retained_revenue'])} |",
        f"| Total programme cost | {money(base['total_cost'])} |",
        f"| **Net benefit** | **{money(base['net_benefit'])}** |",
        f"| Return on investment | {base['roi_pct']:.0f}% |",
        f"| Benefit-to-cost ratio | {base['benefit_cost_ratio']:.2f}:1 |",
        f"| Monthly net operating benefit | {money(base['monthly_operating_net'])} |",
        f"| **Payback period** | **{payback_text}** |",
        "",
        f"Payback divides the one-off build cost of {money(one_off)} by the monthly net "
        f"operating benefit of {money(base['monthly_operating_net'])}, so the recurring "
        f"campaign cost is already netted off.",
        "",
        "## 5. The number to actually negotiate: break-even save rate",
        "",
    ]
    if np.isfinite(break_even):
        lines += [
            f"The programme covers its full cost - including the one-off build - at a save "
            f"rate of **{break_even:.1%}**.",
            "",
            f"That is the figure to put in front of the business, because it is the only "
            f"one that does not depend on assuming the answer. The planning value of "
            f"{SAVE_RATE:.0%} is roughly "
            f"{SAVE_RATE / break_even:.1f}x the break-even bar, which is the margin of "
            f"safety in the case.",
            "",
            "Published telecom retention campaigns commonly report save rates in the 15-30% "
            "range for proactively contacted at-risk customers. That is context, not "
            "evidence: this dataset contains no campaign history, so the assumption is "
            "unverified here and the first production cycle should be run as a measurement "
            "exercise against a holdout group.",
        ]
    else:
        lines.append(
            "The programme does not break even at any save rate up to 100% under the "
            "current cost assumptions. The incentive cost or the contact cost would have to "
            "fall before it could be recommended."
        )

    lines += [
        "",
        "## 6. Sensitivity",
        "",
        "| Save rate | Customers contacted | Expected retained revenue | Total cost | "
        "Net benefit | ROI | Payback (months) |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in scenarios.itertuples(index=False):
        payback = (f"{row.payback_months:.1f}" if np.isfinite(row.payback_months) else "n/a")
        flag = " **(planning case)**" if abs(row.save_rate - SAVE_RATE) < 1e-9 else ""
        lines.append(
            f"| {row.save_rate:.0%}{flag} | {row.customers_contacted:,} | "
            f"{money(row.expected_retained_revenue)} | {money(row.total_cost)} | "
            f"{money(row.net_benefit)} | {row.roi_pct:.0f}% | {payback} |"
        )

    lines += [
        "",
        "A second sensitivity across save rate and incentive cost is in "
        "`outputs/figures/case_02_sensitivity_grid.png` and "
        "`outputs/tables/business_case_sensitivity_grid.csv`.",
        "",
        "## 7. Assumptions and limitations",
        "",
        "| Assumption | Value | Status |",
        "|---|---|---|",
        f"| Save rate | {SAVE_RATE:.0%} | **Assumed.** Not measurable from this dataset. "
        f"Break-even is {break_even:.1%}. |",
        f"| Cost per contact | {money(contact_cost())} | Assumed: "
        f"{CONTACT_MINUTES} minutes of agent time at {money(AGENT_HOURLY_COST)}/hour. |",
        f"| Incentive per contact | {money(INCENTIVE_COST_PER_CONTACT)} | Assumed, and "
        f"charged on every contact rather than only on successful saves - deliberately "
        f"conservative. |",
        f"| One-off implementation | {money(implementation_cost())} | Assumed build, "
        f"integration and training effort. |",
        f"| Outreach capacity | {annual_contact_capacity():,} contacts/year | Assumed team "
        f"of 5 agents. Not binding at the current list size. |",
        f"| Revenue horizon | {REVENUE_HORIZON_MONTHS} months | Chosen to keep the benefit "
        f"comparable to an ARR figure and to avoid multi-year survival assumptions. |",
        "",
        "**Limitations that a reviewer should hold this case to:**",
        "",
        "- Churn probabilities come from a single cross-sectional quarter. They describe "
        "who resembles a churner, not when a given customer will leave.",
        "- The expected-value arithmetic assumes the intervention does not change a "
        "customer's revenue. A retention discount would reduce the revenue being protected, "
        "and that effect is not modelled.",
        "- Contacting a customer is not costless in goodwill terms; the model cannot see "
        "customers who would have stayed anyway and are annoyed by an unnecessary call.",
        "- The 12-month horizon ignores any revenue beyond year one, so the case is "
        "conservative on benefit as well as on cost.",
        "",
    ]

    path = PROJECT_ROOT / "business_analysis" / "business_case.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    LOG.info("Wrote %s", path.relative_to(PROJECT_ROOT))


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------

def main() -> dict[str, float]:
    ensure_dirs()
    banner(LOG, "Stage 6 - Business case")

    if not SCORED_CSV.exists() or not SAVE_LIST_CSV.exists():
        raise FileNotFoundError("Run `python src/revenue_risk.py` before the business case.")

    scored = pd.read_csv(SCORED_CSV, keep_default_na=False, na_values=[""])
    active = scored[scored["is_active"] == 1].copy()

    base = evaluate_programme(active, SAVE_RATE)
    breakdown = cost_breakdown(base["customers_contacted"])
    scenarios = pd.DataFrame([evaluate_programme(active, r) for r in SAVE_RATE_GRID])
    grid = pd.DataFrame([
        evaluate_programme(active, r, incentive=i)
        for i in INCENTIVE_GRID for r in SAVE_RATE_GRID
    ])
    break_even = break_even_save_rate(active)

    LOG.info("Cost .................. %s (one-off %s + variable %s)",
             money(base["total_cost"]), money(implementation_cost()),
             money(base["variable_cost"]))
    LOG.info("Benefit ............... %s expected retained revenue over %d months",
             money(base["expected_retained_revenue"]), REVENUE_HORIZON_MONTHS)
    LOG.info("Net benefit ........... %s (ROI %.0f%%, benefit:cost %.2f:1)",
             money(base["net_benefit"]), base["roi_pct"], base["benefit_cost_ratio"])
    LOG.info("Payback ............... %.2f months (monthly operating net %s)",
             base["payback_months"], money(base["monthly_operating_net"]))
    LOG.info("Break-even save rate .. %s (planning assumption %s, margin %.1fx)",
             pct(break_even, 1), pct(SAVE_RATE, 0), SAVE_RATE / break_even)

    save_table(breakdown, "business_case_cost_breakdown")
    save_table(scenarios, "business_case_scenarios")
    save_table(grid, "business_case_sensitivity_grid")
    save_table(pd.DataFrame([base]), "business_case_summary")

    plot_break_even(scenarios, break_even)
    plot_sensitivity_grid(grid)

    from utils import load_metrics
    risk_metrics = {**load_metrics().get("revenue_risk", {}),
                    **load_metrics().get("data", {})}
    write_business_case(base, breakdown, scenarios, break_even, risk_metrics)

    update_metrics("business_case", {
        "implementation_cost": round(implementation_cost(), 2),
        "cost_per_contact": round(cost_per_contacted_customer(), 2),
        "customers_contacted": base["customers_contacted"],
        "expected_customers_saved": base["expected_customers_saved"],
        "expected_retained_revenue": base["expected_retained_revenue"],
        "variable_cost": base["variable_cost"],
        "total_cost": base["total_cost"],
        "net_benefit": base["net_benefit"],
        "roi_pct": base["roi_pct"],
        "benefit_cost_ratio": base["benefit_cost_ratio"],
        "monthly_operating_net": base["monthly_operating_net"],
        "payback_months": base["payback_months"],
        "break_even_save_rate": round(float(break_even), 4),
        "margin_of_safety_multiple": round(SAVE_RATE / break_even, 2),
        "save_rate_assumed": SAVE_RATE,
    })

    return base


if __name__ == "__main__":
    main()
