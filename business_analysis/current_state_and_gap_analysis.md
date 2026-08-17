# Current State and Gap Analysis

| | |
|---|---|
| **Document** | Current State Assessment and Gap Analysis |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Status** | Baselined |

---

## 1. Current state process

Retention today is triggered by the customer, not by the company.

```text
                          CUSTOMER-INITIATED (reactive)
  ┌──────────────┐
  │  Customer    │  decides to leave, often after weeks of
  │  disengages  │  dissatisfaction that generates no internal signal
  └──────┬───────┘
         │  (no visibility - the company sees nothing here)
         v
  ┌──────────────┐
  │  Customer    │  inbound call, chat, or online cancellation
  │  calls to    │
  │  cancel      │
  └──────┬───────┘
         │
         v
  ┌──────────────┐     ┌─────────────────────────────┐
  │  Support     │────>│ Agent judgement:            │
  │  agent takes │     │ offer a discount, or let    │
  │  the call    │     │ the customer go             │
  └──────┬───────┘     └─────────────────────────────┘
         │              no revenue context, no risk score,
         │              no consistent offer rules
         v
  ┌──────────────┐
  │  Outcome     │  mostly cancellation; occasional ad-hoc save
  │  recorded as │  reason captured after the fact, unused
  │  a reason    │
  └──────────────┘

                          REPORTING (backward-looking)
  Monthly churn report -> what happened last month -> no action list
```

### Characteristics of the current state

| Aspect | Current reality |
|---|---|
| Trigger | Customer-initiated cancellation |
| Timing | At the moment of cancellation, when intent is already formed |
| Targeting | None; every cancelling customer gets the same conversation |
| Revenue awareness | Agent cannot see what the customer is worth |
| Offer decision | Agent discretion, inconsistent between agents |
| Prioritisation | First-come, first-served by inbound queue |
| Measurement | Churn counted after the fact; save rate not measured |
| Analytics | Descriptive monthly reporting only; no prediction |

## 2. What the current state costs

The evidence that reactive retention is failing is in the outcome data:

- **1,869 customers (26.54%) churned** in a single quarter.
- Those customers were paying **$2,188,962 in annualised recurring revenue**.
- **55.5% of all churn happened in the first year** of tenure - the window where an early
  intervention has the most room to work and where the current process is silent.
- **45.0% of churners cited a competitor**, worth **$1,014,824** in annualised revenue.
  Competitive switching is precisely the churn type where advance warning matters most,
  because once a customer has signed elsewhere the conversation is over.
- Churned customers paid **$97.60** monthly against **$85.92** for retained customers, so the
  process is failing hardest on the most valuable customers.

## 3. Gap analysis

| # | Capability required | Current state | Target state | Gap | Severity |
|---|---|---|---|---|---|
| G-1 | Know which customers are likely to leave | No prediction of any kind | Churn probability on every active customer, refreshed monthly | **No predictive capability exists** | Critical |
| G-2 | Know what each at-risk customer is worth | Agents cannot see customer revenue | Annualised revenue and expected revenue at risk on every record | No revenue context at point of contact | Critical |
| G-3 | Prioritise limited retention capacity | Inbound queue order | Ranked by expected retained revenue | Effort is not aligned to value | Critical |
| G-4 | Distinguish revenue lost from revenue at risk | Reporting conflates the two | Separate backward-looking and forward-looking measures | **Misstates what is recoverable, so investment cases are built on the wrong number** | High |
| G-5 | Understand churn drivers with confounders controlled | Single-variable breakdowns only | Logistic regression odds ratios with confidence intervals | Naive comparisons produce wrong conclusions (see §4) | High |
| G-6 | Contact customers before they decide | Contact only at cancellation | Proactive outreach on a monthly cycle | No proactive trigger exists | Critical |
| G-7 | Apply consistent, justified retention offers | Agent discretion | Offer tiered by risk/value segment | Inconsistent spend, unmeasurable effect | Medium |
| G-8 | Measure whether retention activity works | Save rate not measured | Outcome tracking against a holdout group | Cannot tell effectiveness from noise | High |
| G-9 | Give executives a live view of exposure | Static monthly churn report | Power BI dashboard with drill-down | Reporting cannot support a decision | Medium |
| G-10 | Detect model and data drift | n/a | Calibration and performance monitoring | Would degrade silently once deployed | Medium |

## 4. Two gaps worth expanding, because they change conclusions

### G-4: "Revenue at risk" has been measured backwards

It is common to report revenue at risk as the total historical revenue of customers who have
already churned - in this dataset, **$3,684,460**. That figure is backward-looking. Those
customers are gone, and no retention programme can recover a dollar of it. Presenting it as
"at risk" overstates the addressable opportunity by nearly four times and would justify a
programme budget that the real opportunity cannot support.

The forward-looking figure, computed over the active base only, is **$968,105**. It is
smaller, and it is the only one a retention business case can honestly be built on.

| Measure | Value | Direction | Recoverable? |
|---|---|---|---|
| Lifetime revenue billed by churned customers | $3,684,460 | Historical | No |
| Annualised recurring revenue lost to churn | $2,188,962 | Historical | No |
| **Expected revenue at risk** | **$968,105** | **Forward-looking** | **Yes - this is the target** |

### G-5: Single-variable comparisons produce wrong answers

Two examples from this dataset where the naive reading is actively misleading:

**Marketing offers.** Ranked on raw churn rate, Offer A looks like the best-performing offer
(6.7% churn) and Offer E the worst (67.6%). But the correlation between an offer's average
customer tenure and its churn rate is **-0.86**: offers are almost perfectly ordered by how
long their holders have been customers. Offer A holders average **70.0 months** of tenure,
Offer E holders **4.3 months**. The ranking mostly measures who accepted each offer, not what
the offer achieved. With tenure and the other attributes held constant, Offer A is associated
with *higher* churn odds, not lower.

**Referral behaviour.** Churn by referral band is **not** monotonic: 36.1% with no referrals,
**41.0% with 1-2 referrals**, 8.3% with 3-6, and 1.4% with 7+. A model that fits a single
straight line through that shape misfits badly enough to distort other coefficients - in
testing, it forced the `married` variable to report an odds ratio of 4.83, implying marriage
nearly quintuples churn odds, when married customers actually churn at 20.2% against 36.7%
for unmarried. Banding the variable removes the artifact entirely.

Both cases show the same thing: the current state's descriptive reporting is capable of
producing confident, quotable, wrong conclusions, and a multivariate model is the control.

## 5. Target state process

```text
                         COMPANY-INITIATED (proactive)
  ┌──────────────────┐
  │ Monthly scoring  │  every active customer scored for churn probability
  │ run              │  (logistic regression, out-of-fold validated)
  └────────┬─────────┘
           v
  ┌──────────────────┐
  │ Revenue          │  expected revenue at risk =
  │ weighting        │  churn probability x annualised revenue
  └────────┬─────────┘
           v
  ┌──────────────────┐
  │ Risk / value     │  four quadrants, each with a defined treatment
  │ segmentation     │
  └────────┬─────────┘
           v
  ┌──────────────────┐
  │ Prioritised      │  ranked by expected retained revenue; a customer
  │ save list        │  enters only if expected value > contact cost
  └────────┬─────────┘
           v
  ┌──────────────────┐     ┌──────────────────────────────┐
  │ CRM work queue   │────>│ Agent contacts customer with  │
  │ + dashboard      │     │ risk reason and offer tier    │
  └────────┬─────────┘     └──────────────┬───────────────┘
           │                              v
           │                     ┌──────────────────┐
           │                     │ Outcome logged   │
           │                     │ (saved / lost)   │
           │                     └────────┬─────────┘
           │                              v
           │                     ┌──────────────────┐
           └────────────────────>│ Save rate becomes│
             feedback loop       │ MEASURED, model  │
                                 │ retrained        │
                                 └──────────────────┘
```

The feedback loop is the most important element and the easiest to omit. It is what converts
the save rate from a planning assumption into a measured operating metric, and therefore what
turns this from a one-off analysis into a process that improves.

## 6. Treatment model by segment

| Segment | Customers | Expected revenue at risk | Treatment | Rationale |
|---|---|---|---|---|
| High Risk / High Value | 428 (8.3%) | $399,844 (41.3%) | Priority outbound call from a senior agent; contract-conversion offer authorised | Highest expected value per contact; justifies the most expensive channel |
| High Risk / Low Value | 235 (4.5%) | $110,091 (11.4%) | Automated email or SMS with a self-service offer | Real risk, but expected value will not cover a manual call for many of these customers |
| Low Risk / High Value | 2,160 (41.8%) | $315,107 (32.5%) | Relationship maintenance; monitor for score movement | Large aggregate exposure from low individual risk - manage by exception, not by campaign |
| Low Risk / Low Value | 2,351 (45.4%) | $143,064 (14.8%) | Standard service; no intervention | Intervention cost would exceed expected value |

The Low Risk / High Value quadrant deserves comment: it holds 32.5% of total exposure purely
through volume. It should not be campaigned to, but it does need monitoring, because a
customer crossing into high risk from this group represents a larger loss than one crossing
from the low-value group.

## 7. Gap closure summary

| Gap | Closed by |
|---|---|
| G-1, G-5 | `src/churn_model.py` - logistic regression with odds ratios and confidence intervals |
| G-2, G-4 | `src/revenue_risk.py` - forward-looking expected revenue at risk, reported separately from revenue already lost |
| G-3 | `data/processed/retention_save_list.csv` - ranked by expected retained revenue with an economic entry threshold |
| G-6, G-7 | `business_analysis/requirements.md` - the retention alert workflow and segment treatment rules |
| G-8 | FR-11 outcome logging plus the holdout design in the business case |
| G-9 | `dashboard/` - Power BI specification, DAX measures, and exported data layer |
| G-10 | FR-12 monitoring requirement; calibration test already implemented in `sql/04_retention_priority.sql` and `src/churn_model.py` |
