# Business Problem Definition

| | |
|---|---|
| **Document** | Business Problem Definition |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Domain** | Telecommunications - consumer broadband, phone and streaming |
| **Data basis** | 7,043 customers, Q2 2022 California extract |
| **Status** | Baselined |

All figures in this document are produced by the analysis in `src/` and stored in
`outputs/metrics.json`. Anything that is an assumption rather than a measurement is labelled
as such.

---

## 1. Problem statement

The company loses roughly a quarter of its customer base each observation period and only
learns that a customer is leaving when that customer calls to cancel. By then the decision is
effectively made, the conversation is a negotiation rather than a save, and the revenue is
already committed to a competitor.

**1,869 of 7,043 customers (26.54%) churned in the observation quarter.** Measured against
only those customers who had a genuine opportunity to leave - excluding the 454 who joined
inside the quarter and could not yet have churned - the rate is **28.37%**.

The core problem is not a lack of data. The company holds contract, tenure, service, billing
and referral data on every customer. The problem is that none of it is converted into a
ranked, revenue-weighted answer to a single operational question:

> Of the customers we still have, which ones are about to leave, how much revenue do they
> represent, and who should we call first?

## 2. Business impact

### Revenue already lost

The customers who churned were paying **$2,188,962 in annualised recurring revenue** at the
point they left. Across their full lifetimes they had billed **$3,684,460**. That money is
gone and no retention programme can recover it - it sizes the problem, it is not a target.

### Revenue still exposed

Of the **5,174 customers still active**, carrying **$5,224,793** of annualised recurring
revenue, an expected **$968,105 is at risk over the next twelve months** - **18.5% of the
active revenue base**. This is the figure the business can actually act on, calculated as
each active customer's churn probability multiplied by their annualised revenue.

### The exposure is concentrated, which is what makes it addressable

| Group | Customers | Share of active base | Expected revenue at risk | Share of total risk |
|---|---|---|---|---|
| High-risk (probability ≥ 0.50) | 663 | 12.8% | $509,934 | 52.7% |
| High risk **and** high value | 428 | 8.3% | $399,844 | 41.3% |

**8.3% of the active base carries 41.3% of the exposure.** A programme that contacts a
minority of customers can therefore address the majority of the risk, which is the entire
economic premise of the proposed solution.

### A compounding factor

Churned customers were paying **more** than retained ones - $97.60 versus $85.92 in monthly
recurring revenue - and churn rises with spend band. The company is not losing its cheapest
customers; it is disproportionately losing its most valuable ones.

## 3. Root causes visible in the data

| Cause | Evidence | Type |
|---|---|---|
| Contract structure | Month-to-month customers churn at **51.7%** versus **2.6%** on two-year contracts | Measured association |
| Early lifecycle failure | First-year customers churn at **59.9%** and account for **55.5%** of all churn | Measured association |
| Competitive pressure | **45.0%** of churners cite a competitor - the largest single category, worth **$1,014,824** in annualised revenue | Customer-stated reason |
| Fibre service experience | Fibre customers churn at **42.1%** versus **20.0%** on DSL, and pay the most | Measured association |
| Weak product attachment | Customers without premium tech support churn at **44.5%** versus **15.5%** with it | Measured association |
| No advocacy relationship | Customers with no referrals churn at **36.1%**; those with 7+ churn at **1.4%** | Measured association |

These are associations from a single cross-sectional snapshot, not established causes. They
identify where to look; the logistic regression in `src/churn_model.py` isolates each one
holding the others constant.

## 4. Objective

Reduce revenue lost to churn by moving retention from reactive to proactive: identify
customers at risk **before** they cancel, quantify what each is worth, and give the retention
team a prioritised list ranked by the revenue an intervention is expected to preserve.

### In scope

- Churn risk scoring for every active customer
- Revenue-at-risk quantification at customer and segment level
- A prioritised retention save list refreshed on a monthly cycle
- A Power BI dashboard for executive and operational use
- Outcome tracking so campaign effectiveness becomes measurable

### Out of scope

- Real-time or event-triggered scoring
- Automated outbound contact without human review
- Pricing or product changes
- Acquisition and win-back campaigns

## 5. Stakeholders

| Stakeholder | Interest | What they need from this initiative |
|---|---|---|
| Chief Revenue Officer (sponsor) | Protecting recurring revenue | Credible revenue-at-risk figure and a defensible business case |
| Retention Manager | Team productivity and save rate | A ranked, actionable daily contact list with context per customer |
| Customer Support Lead | Call handling and agent scripting | Advance warning and reason codes so conversations are informed |
| Marketing Manager | Offer and campaign design | Which segments respond, and honest measurement of offer performance |
| Data Analyst | Analytical integrity | Reproducible pipeline, documented assumptions, verifiable numbers |
| Data / ML Team | Model ownership | Interpretable model, monitoring, retraining path |
| IT / Engineering | Systems and delivery | Integration into CRM with acceptable operational load |
| Finance | Investment governance | Cost, benefit, payback, and clarity on what is assumed |

## 6. Success metrics

| # | Metric | Baseline | Target | Measurement |
|---|---|---|---|---|
| SM-1 | Overall churn rate | 26.54% | Reduce by ≥ 2 percentage points within 4 quarters | Quarterly customer status |
| SM-2 | Revenue retained through intervention | $0 (no programme) | ≥ $195,953 expected in year one | Save-list outcome tracking |
| SM-3 | Save rate on contacted customers | Not measured | Establish a measured baseline, then exceed **13.6%** break-even | Campaign outcomes vs holdout |
| SM-4 | Share of churners identified in advance | 0% | ≥ 69% (model recall at the 0.50 threshold) | Model monitoring |
| SM-5 | High-value churn | 428 high-risk/high-value customers exposed | Reduce exposure by ≥ 25% | Monthly segment tracking |
| SM-6 | Alert-to-contact time | n/a (reactive) | ≤ 5 working days from alert to contact | CRM workflow logging |

SM-3 is the metric that matters most, and it is deliberately framed as "establish a
baseline". The save rate is currently an **assumption**, not a measurement - the dataset
contains no campaign history. The business case shows the programme covers its full cost at a
save rate of **13.6%**, so the first production cycle should be run against a holdout group
specifically to measure whether that bar is cleared.

## 7. Why act now

- The exposure is quantified and concentrated: **$968,105**, with 41.3% of it sitting in
  428 identifiable customers.
- The economics are favourable under conservative assumptions: **$81,996 net benefit** and a
  **3.8 month payback** on a $38,000 build.
- The required save rate is modest: **13.6%** to break even, against a planning assumption of
  25%.
- The data and model already exist. The gap is process, not analytics.
