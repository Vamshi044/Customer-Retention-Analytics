# Customer Retention Analytics & Revenue Intelligence

**Telecommunications churn and retention · SQL · Python · Logistic Regression · Power BI**

An end-to-end analysis of 7,043 telecom customers that quantifies how much recurring revenue is
genuinely at risk from churn, identifies which customer characteristics are associated with
leaving, and produces a prioritised retention list ranked by the revenue an intervention is
expected to preserve — supported by a full business analysis layer covering requirements, RACI,
acceptance criteria, UAT and change impact.

Every number in this README is produced by the code in this repository and stored in
[`outputs/metrics.json`](outputs/metrics.json). Nothing is hand-entered.

```bash
pip install -r requirements.txt
python src/run_all.py          # full pipeline, ~30 seconds
```

---

## Headline results

| | |
|---|---|
| Customers analysed | **7,043** |
| Churn rate | **26.54%** (28.37% excluding censored new joiners) |
| Active customers | **5,174** (4,720 retained + 454 joined mid-quarter) |
| Active revenue base | **$5,224,793** annualised recurring revenue |
| **Expected revenue at risk** | **$968,105** — 18.5% of the active base |
| Revenue already lost to churn | $2,188,962 annualised *(historical, reported separately)* |
| High-risk customers | **663** (12.8% of base) carrying **52.7%** of the exposure |
| High risk **and** high value | **428** customers (8.3%) carrying **41.3%** of the exposure |
| Model performance | **ROC-AUC 0.9083**, recall 69.5%, precision 70.7%, Brier 0.1089 |
| Prioritised save list | **1,321 customers**, covering **81.0%** of total revenue at risk |
| Business case | Cost $113,958 · net benefit **$81,996** · payback **3.8 months** |
| Break-even save rate | **13.6%** against a 25% planning assumption |

---

## Business Problem

The company loses roughly a quarter of its customers each observation period and only discovers a
customer is leaving when they call to cancel. By then the decision is made and the conversation is
a negotiation, not a save.

**1,869 of 7,043 customers churned**, taking $2,188,962 of annualised recurring revenue with
them. The company already holds contract, tenure, service, billing and referral data on every
customer — it simply never converts that data into an answer to one operational question:

> Of the customers we still have, which are about to leave, how much revenue do they represent,
> and who should we call first?

Two facts make the problem worse than a headline churn rate suggests. Churned customers were
paying **more** than retained ones ($97.60 vs $85.92 monthly), and churn **rises** with spend
band — so the business is disproportionately losing its most valuable customers.

## Objective

Move retention from reactive to proactive: score every active customer for churn risk, quantify
what each is worth, and hand the retention team a ranked list of who to contact — with a business
case honest enough to survive finance review.

## Dataset

**IBM Telco customer churn**, Q2 2022 California extract (7,043 customers × 38 columns) as
distributed by Maven Analytics. Fictional data published for training use.

Richer than the widely used 21-column version: it includes actual revenue components, referral
counts, marketing offers, internet technology, and — for churners — a **stated churn reason**,
which allows the model's statistical drivers to be sanity-checked against what customers
actually said.

See [`data/README.md`](data/README.md) and [`ATTRIBUTION.md`](ATTRIBUTION.md).

## Business Questions

1. What is the churn rate, and how should it be measured when some customers joined mid-quarter?
2. Which customer segments churn hardest, and which carry the most revenue?
3. Which characteristics are associated with churn once confounders are held constant?
4. How much recurring revenue is genuinely at risk — as opposed to already lost?
5. Which customers should a capacity-constrained retention team contact first?
6. Does a proactive retention programme pay for itself, and what save rate must it achieve?
7. What has to change operationally for the analysis to be actioned?

## Methodology

```text
  Business Problem
        │
        ▼
  Data Quality ─────────── 12 checks · 120 negative charges repaired · 0 rows dropped
        │
        ▼
  SQL Analysis ─────────── 36 queries on SQLite · profile, churn, revenue, retention
        │
        ▼
  Python EDA ───────────── 8 figures, each answering one business question
        │
        ▼
  Logistic Regression ──── ROC-AUC 0.9083 · calibration validated (Brier 0.1089)
        │
        ▼
  Churn Drivers ────────── odds ratios, 95% CIs, 23 significant of 34 features
        │
        ▼
  Revenue at Risk ──────── P(churn) × annualised revenue, ACTIVE customers only
        │
        ▼
  Risk / Value Segments ── 4 quadrants, value split at the active-base median
        │
        ▼
  Retention Save List ──── ranked by expected retained revenue, economic cut-off
        │
        ▼
  Business Case ────────── cost, benefit, payback, computed break-even save rate
        │
        ▼
  Requirements & UAT ───── 14 FRs · 14 acceptance criteria · 18 UAT cases
        │
        ▼
  Power BI Dashboard ───── 4 pages · data layer generated, report authored
        │
        ▼
  Recommendations
```

## Tech Stack

| Layer | Tool | Why |
|---|---|---|
| Analysis | Python 3.13, pandas, numpy | Standard, reproducible |
| Database | **SQLite** | Real, runnable SQL with zero setup for a reviewer |
| Modelling | statsmodels (inference), scikit-learn (validation) | statsmodels gives unpenalised coefficients with p-values and confidence intervals; sklearn provides cross-validation and metrics |
| Visualisation | matplotlib | Headless, scriptable, reproducible |
| Dashboard | Power BI | Executive and operational reporting |

Deliberately **not** used: Docker, cloud infrastructure, orchestration frameworks, gradient
boosting, deep learning. None would improve the answer to any question above, and each would
weaken interpretability or reproducibility. Total dependency count: five libraries.

## Data Quality

12 checks, 9 pass, 3 warn, 0 fail. **No rows dropped** — every defect was resolvable by casting,
recoding or a documented repair. Full report:
[`outputs/data_quality_report.md`](outputs/data_quality_report.md).

Three findings actually changed the numbers, and none is visible from a null count:

**1. The `"None"` trap.** `Offer` stores the literal string `"None"` for 3,877 customers (55%)
meaning "accepted no offer". Because `"None"` is in pandas' default NA list, a plain `read_csv`
reports the column as 55% missing — so any offer analysis silently discards most of the base.
Fixed by loading with `keep_default_na=False`.

**2. Negative prices.** **120 customers (1.70%) carry a negative monthly charge**, minimum −$10.
Annualise those and revenue at risk is reduced by customers apparently paying the company to
leave. Repaired to `total_charges / tenure_months` — an effective rate from each customer's own
billing history — and flagged per row so the repair stays auditable.

**3. The censored cohort.** 454 customers joined *during* the observation quarter (mean tenure
1.7 months). They could not have churned yet, so labelling them retained would teach the model
that very low tenure is safe — the exact inverse of the truth. Excluded from training, still
scored.

## SQL Analysis

36 named queries across four files, runnable with no database server:
[`sql/README.md`](sql/README.md) · results in
[`outputs/sql_analysis_report.md`](outputs/sql_analysis_report.md).

Selected findings:

| Segment | Churn rate | Churn index |
|---|---|---|
| Month-to-month contract | **51.69%** | 1.82× |
| One year contract | 10.88% | 0.38× |
| Two year contract | **2.58%** | 0.09× |
| Fibre optic | 42.13% | — |
| DSL | 19.97% | — |
| First year of tenure | **59.87%** | accounts for **55.5% of all churn** |
| No premium tech support | 44.52% | vs 15.52% with it |
| 7+ referrals | **1.35%** | vs 36.11% with none |

**Revenue is not concentrated.** The top 20% of customers hold only **30.4%** of revenue, and
churn is *higher* in the top revenue deciles (30–37%) than the bottom (16–20%). This rules out
targeting on value alone and is precisely why the save list ranks on risk × value together.

## Churn Model

**Logistic regression, unpenalised maximum likelihood.**

Why not a gradient-boosted tree? It would likely score marginally higher AUC and could not answer
the actual business question — "which characteristics are associated with leaving, and by how
much" — as a sentence a retention manager can act on. Two properties are binding here:
**interpretable coefficients** and **calibrated probabilities**, because those probabilities get
multiplied by revenue. The simpler model is the correct model, not a compromise.

The choice is tested, not asserted: a cross-validated L2 penalty grid finds the unpenalised fit
is the best performer (CV AUC 0.91146), so interpretability costs nothing.

| Metric | Value |
|---|---|
| Hold-out ROC-AUC | **0.9083** |
| Out-of-fold ROC-AUC (all 6,589) | 0.9112 |
| PR-AUC | 0.8047 |
| **Brier score** | **0.1089** |
| Precision / Recall / F1 @ 0.50 | 70.7% / 69.5% / 70.1% |
| Precision / Recall / F1 @ 0.35 (F1-optimal) | 65.6% / 80.8% / 72.4% |
| Confusion matrix @ 0.50 | TP 260 · FP 108 · FN 114 · TN 836 |

**Calibration is validated, not assumed** — in Python and again independently in SQL. Largest
gap across five risk bands: 3.95 pp. Without this, every revenue-at-risk figure would be
unfounded.

Design decisions: trained on Churned vs Stayed only; **no class weighting or resampling**
(both distort probabilities, and the operating point can be moved with a threshold instead); all
customers scored **out-of-fold** so no score is optimistically low.

## Churn Drivers

Odds ratio = exp(coefficient). Above 1 = higher churn odds; below 1 = lower; ≈1 = no material
association. Numeric features are reported on business-meaningful increments — tenure per *year*,
not per month, because 0.961 per month reads as negligible when the annual effect is a 38%
reduction.

| Driver | Comparison | Odds ratio | 95% CI | Interpretation | Business implication |
|---|---|---|---|---|---|
| 7+ referrals | vs no referrals | **0.046** | 0.022–0.098 | ~95% lower churn odds | Advocacy is the strongest retention signal in the data — invest in referral programmes |
| Two year contract | vs month-to-month | **0.075** | 0.052–0.107 | ~93% lower churn odds | Contract conversion is the single highest-leverage retention action |
| One year contract | vs month-to-month | **0.257** | 0.205–0.322 | ~74% lower churn odds | Even a one-year term materially reduces risk |
| 3–6 referrals | vs no referrals | 0.310 | 0.181–0.531 | ~69% lower churn odds | Advocacy benefit begins at ~3 referrals |
| Tenure | per +12 months | **0.624** | 0.579–0.672 | ~38% lower churn odds per year | Onboarding and the first year are where retention is won |
| Number of dependents | per dependent | 0.529 | 0.468–0.599 | ~47% lower churn odds | Household accounts are stickier |
| Premium tech support | vs none | 0.647 | 0.532–0.786 | ~35% lower churn odds | Support attachment is protective; consider bundling |
| Online security | vs none | 0.662 | 0.546–0.802 | ~34% lower churn odds | Security attachment is protective |
| **Offer A** | vs no offer | **3.249** | 1.994–5.296 | ~3.2× higher churn odds | ⚠ Confounded — see below |
| Mailed check | vs credit card | 2.534 | 1.823–3.524 | ~2.5× higher churn odds | Migrate to automatic payment |
| 1–2 referrals | vs no referrals | 2.065 | 1.264–3.374 | ~2× higher churn odds | Non-monotonic — light referrers churn *more* |
| Offer E | vs no offer | 1.675 | 1.307–2.147 | ~68% higher churn odds | Review offer targeting |
| Fibre optic | vs DSL | 1.445 | 1.085–1.924 | ~45% higher churn odds | Highest-revenue technology also the riskiest — service quality review |
| Bank withdrawal | vs credit card | 1.443 | 1.214–1.715 | ~44% higher churn odds | Payment friction |
| Paperless billing | vs paper | 1.294 | 1.092–1.535 | ~29% higher churn odds | Proxy for digital, lower-touch relationships |
| Monthly charge | per +$10 | 1.142 | 1.059–1.231 | ~14% higher churn odds | Price sensitivity is real but modest once services are controlled |
| Gender | female vs male | 1.000 | 0.861–1.162 | none | No association — do not segment on it |

23 of 34 features are significant at the 5% level. Full table:
[`outputs/tables/odds_ratios.csv`](outputs/tables/odds_ratios.csv).

**Language is deliberately associational.** This is one observational cross-section with no
randomised intervention, so these are associations, not proven causes. Customers who buy tech
support differ systematically from those who don't; the odds ratio is an upper bound on any
retention effect, not an estimate of it.

### Two findings that correct a naive reading

**Marketing offers are a tenure artefact.** On raw churn rates Offer A looks best (6.7%) and
Offer E worst (67.6%). But the correlation between an offer's average customer tenure and its
churn rate is **−0.86** — Offer A holders average **70.0 months** of tenure, Offer E holders
**4.3**. The ranking mostly measures *who accepted each offer*. Holding tenure constant, Offer A
is associated with **higher** churn odds. Its estimate rests on little independent variation and
should be treated as low-confidence, not as a recommendation to withdraw the offer.

**Referrals are non-monotonic, and getting this wrong corrupts other coefficients.** Churn by
band runs 36.1% (none) → **41.0% (1–2)** → 8.3% (3–6) → 1.4% (7+). Fitting a single linear slope
through that shape misfits badly enough that `married` absorbed the error and reported an odds
ratio of **4.83** — implying marriage nearly quintuples churn odds, when married customers
actually churn at 20.2% vs 36.7%. Banding the variable removes the artifact entirely: `married`
falls to 1.54 (p = 0.077, not significant) at a cost of 0.0003 AUC. Both specifications are
refitted on every run into
[`outputs/tables/model_specification_comparison.csv`](outputs/tables/model_specification_comparison.csv)
so the rejected version stays visible.

Root causes reported by customers corroborate the model: **45.0% of churners cite a competitor**
($1,014,824 annualised), the largest single category.

## Revenue at Risk

**This is the definition the project exists to correct.**

It is common to report revenue at risk as the total historical revenue of already-churned
customers — here **$3,684,460**. That figure is backward-looking. Those customers are gone and no
retention programme can recover a dollar of it, so presenting it as "at risk" overstates the
addressable opportunity nearly fourfold and would justify a budget the real opportunity cannot
support.

```text
Expected Annual Revenue at Risk = P(churn) × Annualised Recurring Revenue
                                  summed over ACTIVE customers only
```

This is a genuine expected value **because** the model's calibration was validated.

| Measure | Value | Direction | Recoverable |
|---|---|---|---|
| Lifetime revenue billed by churned customers | $3,684,460 | Historical | No |
| Annualised recurring revenue lost to churn | $2,188,962 | Historical | No |
| **Expected revenue at risk** | **$968,105** | **Forward-looking** | **Yes — the target** |

Annualised recurring revenue is `(monthly charge + average long-distance spend) × 12`. The
long-distance component is included because the data dictionary confirms monthly charge excludes
it — verified by reconciling `total_revenue` to its component formula exactly (max difference
0.0000).

| Exposure by contract | Active customers | High-risk | Revenue at risk | Share of risk | Risk as % of own revenue |
|---|---|---|---|---|---|
| Month-to-month | 1,955 | 630 | **$753,330** | **77.8%** | 39.2% |
| One year | 1,384 | 30 | $153,775 | 15.9% | 10.6% |
| Two year | 1,835 | 3 | $61,000 | 6.3% | 3.3% |

Month-to-month customers hold 37.8% of the active base but **77.8% of the exposure**, and 39.2%
of their own revenue is expected to be lost — against 3.3% for two-year customers. Only 3 of
1,835 two-year customers are flagged high risk.

**Caveat stated plainly:** the 454 censored new joiners contribute $182,440 of the $968,105.
Excluding them gives **$785,665**. Both figures are published; their scores are extrapolations
beyond the tenure range the model was fitted on.

## Customer Prioritisation

### Risk / value segmentation

Risk boundary = the model's 0.50 operating threshold. Value boundary = the **active-base median**
annualised revenue ($1,040.52), computed at run time rather than hard-coded.

| Segment | Customers | % of base | Revenue at risk | % of risk | Treatment |
|---|---|---|---|---|---|
| **High Risk / High Value** | **428** | 8.3% | **$399,844** | **41.3%** | Priority outbound call, contract-conversion offer |
| High Risk / Low Value | 235 | 4.5% | $110,091 | 11.4% | Automated email/SMS, self-service offer |
| Low Risk / High Value | 2,160 | 41.8% | $315,107 | 32.5% | Relationship maintenance, monitor for movement |
| Low Risk / Low Value | 2,351 | 45.4% | $143,064 | 14.8% | Standard service, no intervention |

**8.3% of the base carries 41.3% of the exposure** — the concentration that makes targeting
viable. The Low Risk / High Value quadrant holds 32.5% of exposure through volume alone: manage
by exception, don't campaign to it.

### The save list

```text
Expected Retained Revenue = P(churn) × Annual Revenue × Save Rate
```

Ranked on **expected value**, not probability. Ranking by probability alone chases cheap customers
likely to leave; by revenue alone, expensive customers who were never going to go.

A customer enters the list only when expected retained revenue exceeds the **$57.50** cost of
contacting them. **The list length is therefore an output of the economics, not a round number:**
1,321 customers.

| | |
|---|---|
| Customers on list | **1,321** (25.5% of active base) |
| Share of total revenue at risk covered | **81.0%** |
| Expected retained revenue | **$195,953** |
| Average churn probability on list | 0.498 *(vs 0.175 across the active base)* |
| Average annual revenue on list | $1,217 *(vs $1,041 median)* |
| Capacity check | 12,000 annual contacts available — not binding |

Selecting on both dimensions is visible in those averages: the list is 2.8× riskier **and**
higher-value than the base.

## Business Case

One annual cycle over the current active base. Full detail:
[`business_analysis/business_case.md`](business_analysis/business_case.md).

| Item | Amount |
|---|---|
| Analytics and workflow build (320 h × $75) | $24,000 |
| Tooling and CRM integration | $8,000 |
| Training and change management | $6,000 |
| Agent time (1,321 × $7.50) | $9,908 |
| Retention incentives (1,321 × $50) | $66,050 |
| **Total cost** | **$113,958** |
| Expected retained revenue (12 months) | $195,953 |
| **Net benefit** | **$81,996** |
| ROI | 72% · benefit:cost 1.72:1 |
| **Payback period** | **3.8 months** |

Payback = $38,000 one-off ÷ $10,000 monthly net operating benefit, with recurring campaign cost
already netted off. The incentive is charged against **every** contacted customer, not only
successful saves — deliberately conservative.

### The number to actually negotiate

The save rate is an **assumption**. This dataset contains no campaign history, so it cannot be
measured here. Rather than defend 25%, the analysis computes the bar the programme must clear:

> **Break-even save rate: 13.6%** — a 1.8× margin of safety against the 25% planning assumption.

That is the honest way to present an assumption-driven case, and the first production cycle
should be run against a randomised holdout specifically to measure the truth (FR-11).

## Retention Workflow

```text
Monthly scoring → revenue weighting → risk/value segmentation → prioritised save list
      → CRM work queue + dashboard → agent contact → outcome logged
      → save rate MEASURED → model retrained ─┐
      └───────────────────────────────────────┘
```

The feedback loop is the most important element and the easiest to omit: it converts the save
rate from a planning assumption into a measured operating metric. Specified across
[14 functional requirements](business_analysis/requirements.md),
[14 acceptance criteria](business_analysis/acceptance_criteria.md) and
[18 UAT cases](business_analysis/uat_test_cases.md) (16 pass, 2 blocked on external
dependencies, 0 fail).

## Dashboard

Four pages — Executive Overview, Churn Analysis, Revenue Risk, Retention Operations — specified
in [`dashboard/README.md`](dashboard/README.md) with ~40 DAX measures in
[`dashboard/dax_measures.md`](dashboard/dax_measures.md).

**Stated honestly:** the data layer and all KPI values are generated automatically by the
pipeline, and the KPI cards bind to values computed from `outputs/metrics.json` so a card cannot
disagree with the analysis. **The `.pbix` file itself must be authored manually in Power BI
Desktop** — the format has no supported open authoring API. This repository ships the
specification, the data and the measures, not the binary. That is a real limitation, documented
rather than glossed over.

## Key Findings

1. **Revenue at risk is $968,105, not $3.68M.** Distinguishing forward-looking exposure from
   historical loss is the single most consequential correction in the project.
2. **Contract structure dominates.** Two-year contracts carry 0.075× the churn odds of
   month-to-month — the largest actionable effect available.
3. **The first year is where churn is won or lost.** 59.9% churn in year one, 55.5% of all churn.
4. **Referral behaviour is the strongest signal, and it is non-monotonic.** 7+ referrals →
   1.4% churn; but 1–2 referrals churn *more* than none.
5. **Exposure is concentrated in a targetable group.** 8.3% of customers hold 41.3% of risk.
6. **Value alone cannot target the programme.** Top 20% of customers = only 30.4% of revenue, and
   high-spend customers churn *more*.
7. **Offer performance rankings are largely a tenure artefact** (correlation −0.86).
8. **Support and security attachment coincide with far lower churn** (15.5% vs 44.5%).
9. **Payment friction matters.** Mailed check 2.53× and bank withdrawal 1.44× vs credit card.
10. **The programme breaks even at a 13.6% save rate** — a modest bar, published instead of
    assumed.

## Business Recommendations

| # | Recommendation | Basis | Expected impact |
|---|---|---|---|
| 1 | Launch the retention alert workflow against the 428 high-risk/high-value customers first | 41.3% of exposure in 8.3% of the base | Addresses the largest concentration of recoverable revenue |
| 2 | Run a contract-conversion campaign for month-to-month customers | Two-year OR 0.075; month-to-month holds 64.5% of exposure | Highest-leverage structural fix available |
| 3 | Rebuild first-year onboarding | 59.9% year-one churn, 55.5% of all churn; each year of tenure cuts odds ~38% | Attacks churn at its origin rather than its symptom |
| 4 | Bundle premium tech support and online security into at-risk plans | 15.5% vs 44.5% churn | Protective association; measure causally via A/B, don't assume |
| 5 | Migrate mailed-check and bank-withdrawal customers to card autopay | OR 2.53 and 1.44 | Low-cost, operational, no discount required |
| 6 | Commission a fibre service-quality review | 42.1% vs 20.0% DSL, highest revenue per customer | Protects the most valuable technology segment |
| 7 | Build a referral programme, targeting the 3+ referral threshold | 3–6 referrals OR 0.31; 7+ OR 0.046 | Strongest signal in the data; note the 1–2 band is a risk zone |
| 8 | **Re-measure offer performance with tenure controlled before any offer decision** | Tenure/churn correlation −0.86 | Prevents an expensive decision on a confounded ranking |
| 9 | Run cycle one as a measurement exercise with a randomised holdout | Save rate unverified; break-even 13.6% | Converts the core assumption into a measured metric |
| 10 | Do not segment on gender | OR 1.000 | Avoids a useless and reputationally risky dimension |

## Project Structure

```text
customer-retention-analytics/
├── data/
│   ├── raw/                      3 source CSVs (committed, checksum-verified)
│   └── processed/                generated: clean data, scores, save list, SQLite db
├── src/
│   ├── config.py                 every path, choice and assumption, defined once
│   ├── utils.py                  logging, artifact writers, metrics register
│   ├── data_quality.py           1 · 12 checks, cleaning, feature engineering
│   ├── build_database.py         2 · load SQLite with explicit DDL
│   ├── eda.py                    3 · 8 business-question figures
│   ├── churn_model.py            4 · logistic regression, odds ratios, scoring
│   ├── revenue_risk.py           5 · revenue at risk, segmentation, save list
│   ├── business_case.py          6 · cost, benefit, payback, break-even
│   ├── dashboard_exports.py      7 · Power BI input layer
│   └── run_all.py                orchestrates all 8 stages
├── sql/
│   ├── 01_customer_profile.sql   7 queries
│   ├── 02_churn_analysis.sql     11 queries
│   ├── 03_revenue_analysis.sql   7 queries
│   ├── 04_retention_priority.sql 11 queries (joins model output)
│   └── run_sql_analysis.py       parses, executes, reports
├── business_analysis/
│   ├── business_problem.md       problem, impact, stakeholders, success metrics
│   ├── current_state_and_gap_analysis.md   10 gaps, current vs target process
│   ├── requirements.md           7 BRs, 14 FRs, 8 NFRs, traceability
│   ├── raci.md                   31 activities, decision rights, escalation
│   ├── business_case.md          generated from the assumption register
│   ├── acceptance_criteria.md    14 Given/When/Then criteria
│   ├── uat_test_cases.md         18 cases: 16 pass, 2 blocked, 0 fail
│   └── change_impact.md          people, process, technology, reporting, operations
├── dashboard/
│   ├── README.md                 4-page build specification
│   ├── dax_measures.md           ~40 documented DAX measures
│   └── data/                     6 generated CSVs
├── docs/
│   ├── assumptions.md            the assumption register, with justification
│   ├── data_dictionary.md        source → analytical field mapping
│   ├── methodology.md            decisions, alternatives, rejected options
│   ├── model_card.md             intended use, performance, limitations
│   └── interview_prep.md         defensible answers to the hard questions
├── outputs/
│   ├── metrics.json              single source of truth for every quoted number
│   ├── data_quality_report.md    generated
│   ├── sql_analysis_report.md    generated
│   ├── figures/                  20 PNGs
│   ├── tables/                   64 CSVs
│   └── models/                   fitted coefficients
├── tests/test_pipeline.py        regression tests
├── ATTRIBUTION.md                provenance: what was inherited, what was built
├── LICENSE                       MIT (scoped — see ATTRIBUTION.md)
└── requirements.txt              5 libraries, verified against actual imports
```

## How to Run

```bash
git clone <repository-url>
cd customer-retention-analytics
pip install -r requirements.txt

python src/run_all.py            # everything, ~30 seconds
```

Individual stages (in dependency order):

```bash
python src/data_quality.py       # → data/processed/customers_clean.csv
python src/build_database.py     # → data/processed/novatel.db
python src/eda.py                # → outputs/figures/eda_*.png
python src/churn_model.py        # → data/processed/customer_scores.csv
python src/revenue_risk.py       # → data/processed/retention_save_list.csv
python src/business_case.py      # → business_analysis/business_case.md
python src/dashboard_exports.py  # → dashboard/data/*.csv
python sql/run_sql_analysis.py   # → outputs/sql_analysis_report.md
```

Tests:

```bash
pytest tests/ -v
```

**Reproducibility.** All randomness is seeded (`RANDOM_STATE = 42`); repeat runs are identical.
Input is validated on row count, column count and SHA-256 before use, and the run aborts on a
mismatch rather than quietly producing different numbers. Every assumption lives in
`src/config.py` — change one value and the entire project, including the business case markdown,
regenerates consistently.

**The dashboard requires a manual Power BI Desktop step.** The data and measures are generated;
the `.pbix` is not. See [`dashboard/README.md`](dashboard/README.md).

## Limitations

Stated because a reviewer will find them anyway, and they are part of the analysis:

- **Single cross-section.** One quarterly snapshot. The model identifies who *resembles* a
  churner, not *when* a customer will leave. Survival analysis would answer timing.
- **Association, not causation.** No randomised intervention. Odds ratios describe association;
  the protective service effects are upper bounds inflated by self-selection.
- **The save rate is unverified.** No campaign history exists in the data. Break-even (13.6%) is
  published so the case does not rest on trusting 25%.
- **Retention discounts are not modelled.** A discount reduces the very revenue being protected;
  the expected-value arithmetic assumes revenue is unchanged.
- **Censored joiners.** 454 customers contribute $182,440 of risk by extrapolation beyond the
  fitted tenure range. The excluding figure ($785,665) is published alongside.
- **Fictional data.** Real-world deployment would need consent rules, contact-frequency caps,
  and drift monitoring on live data.

## Future Improvements

Only what would genuinely add value:

1. **Survival analysis (Cox proportional hazards)** to model *time to churn*, enabling
   intervention timing rather than just targeting.
2. **Uplift modelling** once holdout data exists — the right question is not "who will churn" but
   "whose behaviour will an intervention change".
3. **Measure the save rate** from cycle-one outcomes and replace the assumption everywhere.
4. **Model discount cost endogenously**, so protected revenue is net of the incentive.
5. **Add a gradient-boosted benchmark** purely to quantify the interpretability trade-off — worth
   knowing whether it is 0.01 or 0.05 AUC.
6. **Drift monitoring** on feature distributions, not just calibration.

---

## Attribution

This project builds on a public descriptive-BI repository as a starting reference. What was
inherited, what was rebuilt, and three analytical corrections made to the baseline's conclusions
are documented specifically in **[ATTRIBUTION.md](ATTRIBUTION.md)**. The dataset is published by
Maven Analytics and is not covered by this repository's licence.
