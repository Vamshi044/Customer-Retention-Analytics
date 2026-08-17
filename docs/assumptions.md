# Assumption Register

Every number in this project is either **measured** from the data, **derived** from measured
values, or **assumed**. This file lists all the assumptions in one place, with the reasoning
behind each and its effect on the result.

All assumptions live in `src/config.py`. Change a value there and the entire project — including
the generated business case — regenerates consistently. There are no assumptions hidden in the
analysis code.

---

## 1. What is measured versus assumed

| Quantity | Status | Source |
|---|---|---|
| Customer count, churn rate, tenure, contract, services | **Measured** | Source data |
| Monthly recurring revenue, annualised revenue | **Measured** | `monthly_charge + avg_monthly_long_distance`, verified against the dataset's own revenue formula |
| Churn probability per customer | **Measured** (model output) | Out-of-fold logistic regression, calibration validated |
| Expected revenue at risk | **Derived** | `churn_probability × annual_revenue` |
| Risk threshold (0.50) | **Chosen** | A business trade-off; alternatives quantified |
| Value threshold ($1,040.52) | **Derived** | Median annualised revenue of the active base, computed at run time |
| **Save rate (25%)** | **ASSUMED** | Not measurable from this dataset |
| **Contact cost ($7.50)** | **ASSUMED** | Agent time estimate |
| **Incentive cost ($50)** | **ASSUMED** | Offer value estimate |
| **Implementation cost ($38,000)** | **ASSUMED** | Build effort estimate |
| **Outreach capacity (12,000/yr)** | **ASSUMED** | Team size estimate |
| Revenue horizon (12 months) | **Chosen** | Modelling convention |

The four assumptions in bold are the only ones that affect the business case. The analysis
itself — churn drivers, revenue at risk, segmentation, prioritisation ranking — depends on **none**
of them, with one exception: the save rate scales expected retained revenue linearly and sets the
economic cut-off that determines the save list's length.

---

## 2. Assumption 1 — Save rate: 25%

**Definition.** The proportion of contacted at-risk customers who would have churned and who stay
because of the intervention.

**Why it cannot be measured here.** The dataset is a single quarterly snapshot with no campaign
history: no record of who was contacted, what was offered, or what happened. Nothing in the data
identifies a retention attempt, so the save rate is unobservable in principle, not merely
unmeasured.

**Why 25%.** It sits in the middle of the range commonly reported for proactive outbound retention
campaigns in subscription telecoms (typically 15–30%). That is **context, not evidence** — it is
not measured in this dataset, and it should not be presented as though it were.

**How the uncertainty is handled.** Rather than defend a single value, the analysis computes the
value that matters:

> **Break-even save rate: 13.6%.** Below this the programme destroys value; above it, it creates
> value.

That is the number to put in front of a business, because it does not depend on assuming the
answer. The 25% planning value gives a **1.8× margin of safety** against it.

**Sensitivity** (`outputs/tables/business_case_scenarios.csv`):

| Save rate | Customers contacted | Expected retained | Total cost | Net benefit | ROI | Payback |
|---|---|---|---|---|---|---|
| 10% | 584 | $50,733 | $71,580 | **−$20,847** | −29% | 26.6 months |
| 15% | 898 | $98,518 | $89,635 | $8,883 | 10% | 9.7 months |
| 20% | 1,139 | $147,422 | $103,493 | $43,930 | 42% | 5.6 months |
| **25%** | **1,321** | **$195,953** | **$113,958** | **$81,996** | **72%** | **3.8 months** |
| 30% | 1,458 | $243,799 | $121,835 | $121,964 | 100% | 2.9 months |
| 35% | 1,599 | $293,204 | $129,943 | $163,261 | 126% | 2.3 months |

Note the list *shortens* as the save rate falls — 584 customers at 10% against 1,321 at 25% —
because fewer customers clear the contact cost, so cost falls with benefit. The programme degrades
gracefully rather than collapsing.

**Effect if wrong.** Benefit scales linearly, but cost partially self-corrects through the shorter
list. At 10% the programme destroys $20,847 of value in year one; at 15% it is marginally positive
(10% ROI, 9.7-month payback); by 20% it returns 42%. The direction of the recommendation reverses
only if the true rate falls below **13.6%**.

**How to remove this assumption.** FR-11: run the first cycle with a randomly assigned holdout
group and measure the retention difference. That converts the save rate to a measured value and
should be done before the programme is scaled.

---

## 3. Assumption 2 — Cost per retention contact: $7.50

**Definition.** Fully loaded agent cost of one retention conversation.

**Basis.** 15 minutes of agent time at $30/hour fully loaded (`CONTACT_MINUTES = 15`,
`AGENT_HOURLY_COST = 30.0`).

**Why these values.** 15 minutes is a realistic duration for a retention conversation involving a
saved-offer discussion — long enough to be substantive, short enough to be repeatable. $30/hour
fully loaded is a mid-range figure for a trained contact-centre agent in a developed market
including employment costs and overhead.

**Effect if wrong.** Small. Contact cost is 13% of the variable cost per customer; the $50
incentive dominates. Doubling agent time to 30 minutes raises the per-customer cost from $57.50 to
$65.00, shortens the list modestly, and leaves the recommendation unchanged.

---

## 4. Assumption 3 — Retention incentive: $50 per contact

**Definition.** One-off bill credit or equivalent offered to a contacted at-risk customer.

**Basis.** Roughly half of one month's average recurring revenue ($87.72), which is a plausible
retention offer that does not permanently reprice the customer.

**The conservative choice, made explicit.** The incentive is charged against **every contacted
customer**, not only those who stay. That assumes the company pays out even when the customer
leaves anyway. The alternative — charging it only on successful saves — would cut incentive cost
from $66,050 to about $8,225 at a 25% save rate and roughly triple the net benefit. That version
was rejected: it requires an extra assumption about offer take-up, and a business case should not
be made to look better by assuming the cheaper path.

**Effect if wrong.** This is the largest single cost line ($66,050, or 58% of total cost), so it
matters most after the save rate. The sensitivity grid in
`outputs/tables/business_case_sensitivity_grid.csv` varies it across $25–$100 against the save-rate
grid. At **$100 per contact with a 25% save rate the programme is still net positive**: the list
shortens to 824 customers, benefit falls to $156,661, cost rises to $126,580, and net benefit is
$30,081 (24% ROI). The recommendation survives a doubling of the incentive.

---

## 5. Assumption 4 — Implementation cost: $38,000

| Component | Value | Basis |
|---|---|---|
| Analytics and workflow build | $24,000 | 320 hours at $75/hour blended |
| Tooling and CRM integration | $8,000 | Licensing and integration effort |
| Training and change management | $6,000 | Agent training, playbook, rollout |

**Why 320 hours.** Roughly eight person-weeks: enough to productionise the scoring pipeline,
build the CRM work queue, author the dashboard and establish the monitoring routine. This
repository represents a meaningful portion of that effort already.

**Effect if wrong.** Affects payback, not the decision. Payback is
`implementation cost ÷ monthly net operating benefit`, so at $76,000 payback doubles to 7.6 months
and the programme still returns positively within year one.

---

## 6. Assumption 5 — Outreach capacity: 12,000 contacts per year

**Basis.** 5 agents × 10 completed contacts/day × 20 working days × 12 months.

**Currently not binding.** Only 1,321 customers clear the economic threshold, well inside
capacity. The constraint is implemented (FR-07) and tested so it behaves correctly if the
assumption changes, but it does not affect the present result.

---

## 7. Choice — Revenue horizon: 12 months

**Not strictly an assumption but a modelling decision.** Retained revenue is credited over 12
months.

**Why 12.** It makes the benefit figure directly comparable to an ARR number, and it avoids the
discount-rate and survival assumptions a multi-year customer-lifetime-value model would require.
A retained customer plausibly generates revenue for several years, so **this choice is
conservative on benefit** — a 24-month horizon would roughly double the stated benefit.

**Why not longer.** Extending the horizon requires assuming how long saved customers survive,
which is precisely what a single-quarter cross-section cannot support. Being conservative and
honest is worth more than a larger number that rests on a weaker assumption.

---

## 8. Choice — Risk threshold: 0.50

Used for the high-risk flag and the risk axis of the segmentation. It is a **business trade-off**
between wasted contacts and missed churners, not a statistical constant, so the alternatives are
quantified rather than assumed away:

| Threshold | Flagged | Precision | Recall | F1 |
|---|---|---|---|---|
| 0.25 | 538 | 61.2% | 88.0% | 0.722 |
| 0.35 | 460 | 65.6% | 80.8% | **0.724** (F1-optimal) |
| **0.50** | **368** | **70.7%** | **69.5%** | **0.701** |
| 0.65 | 300 | 74.3% | 62.7% | 0.680 |

*(hold-out set of 1,318 customers)*

0.50 is retained as the default because it balances the two errors and is the conventional
starting point, but the save list does not actually depend on it — the list is selected by
expected value, which is a strictly better rule. FR-01 makes the threshold configurable and the
RACI assigns the decision to the Retention Manager.

---

## 9. Assumptions deliberately **not** made

Listing these matters as much as listing the assumptions, because each is a place where a business
case could have been quietly inflated:

| Not assumed | Why it was avoided |
|---|---|
| That churn drivers are **causal** | This is one observational cross-section with no randomised intervention. All findings are stated as associations. |
| That protective service effects would transfer if sold to new customers | Customers who buy tech support self-select. The observed gap (15.5% vs 44.5%) is an upper bound, not an effect estimate. |
| That the model's probabilities need no validation | Calibration is measured explicitly (Brier 0.1089, plus a per-decile curve and an independent SQL check), because the probabilities are used as expected values against revenue. |
| That retained revenue is unaffected by the incentive | Flagged as a **limitation**, not modelled away. A discount reduces the revenue being protected. |
| That censored new joiners are safe | Excluded from training; their $182,440 contribution to revenue at risk is disclosed and the excluding figure ($785,665) is published. |
| That saved customers stay beyond 12 months | Horizon capped at 12 months rather than extrapolated. |
| That every eligible customer can be contacted | Consent and contact-frequency rules are acknowledged as out of scope, not assumed to be frictionless. |

---

## 10. Assumption review

| Assumption | Review trigger | Owner |
|---|---|---|
| Save rate | After the first campaign cycle — **replace with the measured value** | Finance / Data Analyst |
| Contact cost | Annually, or on any change to agent cost | Finance |
| Incentive cost | Whenever offer strategy changes | Marketing |
| Implementation cost | At project close, against actuals | Finance |
| Capacity | Whenever team size changes | Retention Manager |
| Risk threshold | Quarterly, against realised precision and recall | Retention Manager |

The first row is the important one. Until the save rate is measured, the projected retained
revenue of $195,953 is an **expected value under a documented assumption**, not a forecast — and
it should never be quoted as though it were.
