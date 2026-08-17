# Power BI Dashboard — Build Guide and Specification

## Read this first: what is and is not automated

| Component | Status |
|---|---|
| Data layer (`dashboard/data/*.csv`) | **Generated automatically** by `python src/dashboard_exports.py` |
| KPI values | **Generated automatically** from `outputs/metrics.json`, so cards cannot disagree with the analysis |
| DAX measure definitions | **Supplied** in `dax_measures.md`, ready to paste |
| Page layout and visual specification | **Supplied** below |
| The `.pbix` report file | **Authored manually** in Power BI Desktop by following this guide |

Power BI report files are a proprietary binary format with no supported open authoring API, so
the report itself cannot be generated from a script. Rather than pretend otherwise, this guide
makes the manual step explicit and reduces it to following a specification. Anyone who works
through it will produce a report whose numbers provably match the pipeline, because every card
binds to a value the pipeline computed.

Expect roughly 2-3 hours to build all four pages.

---

## 1. Data model

Load the six CSV files from `dashboard/data/`.

```text
                    ┌──────────────────────┐
                    │   zip_population     │   1,671 rows
                    │  zip_code (key)      │   dimension
                    │  population          │
                    └───────────┬──────────┘
                                │ 1
                                │
                                │ *
   ┌────────────────────────────┴─────────────────────────────┐
   │                      customers                            │  7,043 rows
   │  customer_id (key)                                        │  fact table
   │  churn_probability, risk_band, risk_value_segment         │
   │  annual_revenue, expected_revenue_at_risk                 │
   │  contract, tenure_group, internet_type, payment_method... │
   └────────────────────────────┬─────────────────────────────┘
                                │ 1
                                │
                                │ 1
                    ┌───────────┴──────────┐
                    │    save_list         │   1,321 rows
                    │  customer_id (key)   │   filtered subset
                    │  priority_rank       │
                    │  expected_retained_revenue │
                    └──────────────────────┘

   Disconnected helper tables (no relationships - used for display only):
     kpi_summary    20 rows   headline KPIs sourced from the metrics register
     churn_drivers  34 rows   odds ratios for the driver visual
     assumptions     9 rows   assumption register for the transparency panel
```

### Relationships to create

| From | To | Cardinality | Direction |
|---|---|---|---|
| `customers[zip_code]` | `zip_population[zip_code]` | Many-to-one | Single |
| `customers[customer_id]` | `save_list[customer_id]` | One-to-one | Single |

### Why a flat fact table rather than a star schema

At 7,043 rows with low-cardinality attributes, snowflaking contract, tenure band and internet
type into separate dimensions would add relationship management and DAX complexity while saving
a negligible amount of memory — Power BI compresses this table to a few hundred kilobytes. A
single flat fact table at customer grain is the right engineering choice at this scale. The one
genuine dimension, zip-code population, is kept separate because it is a real many-to-one
lookup with its own grain.

This is worth being able to say out loud: choosing *not* to build a star schema, and knowing
why, is a stronger answer than building one to look thorough.

### Column formatting to set on load

| Column | Format |
|---|---|
| `churn_probability` | Percentage, 1 decimal |
| `annual_revenue`, `expected_revenue_at_risk`, `monthly_recurring_revenue`, `total_revenue`, `revenue_already_lost` | Currency, 0 decimals |
| `expected_retained_revenue`, `net_expected_value` | Currency, 0 decimals |
| `latitude`, `longitude` | Decimal number, and set Data Category to Latitude / Longitude |
| `zip_code` | Text (prevents Power BI summing postal codes) |
| `is_high_risk`, `churn_flag`, `is_active` | Whole number, summarisation set to **Don't summarize** |

### Sort orders to fix

Power BI sorts text alphabetically, which puts tenure and risk bands in the wrong order. Create
a small sort-order column or use *Sort by column* for:

- `tenure_group`: `0-12 months` → `13-24 months` → `25-48 months` → `49-72 months`
- `risk_band`: `Very low (0-20%)` → `Low (20-40%)` → `Medium (40-60%)` → `High (60-80%)` → `Very high (80-100%)`
- `referral_group`: `No referrals` → `1-2 referrals` → `3-6 referrals` → `7+ referrals`
- `revenue_band`: `Q1 lowest spend` → `Q2` → `Q3` → `Q4 highest spend`

---

## 2. Page 1 — Executive Overview

**Purpose:** size the problem and the recoverable opportunity in ten seconds.

### KPI cards (top row)

| Card | Measure | Note |
|---|---|---|
| Total Customers | `Total Customers` | 7,043 |
| Churn Rate | `Churn Rate` | 26.54% |
| Active Customers | `Active Customers` | 5,174 |
| Customers at Risk | `High Risk Customers` | 663 |
| **Revenue at Risk** | `Revenue at Risk` | **$968,105 — the headline number** |
| Revenue Already Lost | `Revenue Already Lost` | $2,188,962 |

**The two revenue cards must sit side by side with distinct labels.** Place a text box between
them reading:

> *Revenue at risk is forward-looking: the expected loss from customers who are still active.
> Revenue already lost is historical and cannot be recovered. They are never added together.*

This single annotation is the most important piece of text on the dashboard. It is the
distinction the whole project turns on, and without it a reader will assume the two figures sum
to a $3.1M problem.

### Visuals

| Visual | Type | Fields |
|---|---|---|
| Churn rate by contract | Clustered column | Axis `contract`, value `Churn Rate (Exposed)` |
| Revenue at risk by contract | Clustered bar | Axis `contract`, value `Revenue at Risk` |
| Risk / value segment mix | Donut or treemap | Legend `risk_value_segment`, value `Revenue at Risk` |
| Churn by tenure band | Line and clustered column | Axis `tenure_group`, column `Active Customers`, line `Churn Rate (Exposed)` |
| Revenue lost by churn category | Clustered bar | Axis `churn_category`, value `Revenue Already Lost`, filter out `Not churned` |

### Slicers (sync across all pages)

`contract` · `tenure_group` · `internet_type` · `payment_method` · `risk_band` ·
`risk_value_segment`

Use *Sync slicers* so a filter set on one page persists across the report, and add a
**Clear all slicers** bookmark button.

---

## 3. Page 2 — Churn Analysis

**Purpose:** explain who is leaving and why, with the confounding warnings visible.

| Visual | Type | Fields |
|---|---|---|
| Churn rate by contract and tenure | Matrix with conditional formatting | Rows `tenure_group`, columns `contract`, value `Churn Rate (Exposed)` |
| Churn rate by internet type | Clustered column | Axis `internet_type`, value `Churn Rate (Exposed)` |
| Churn rate by payment method | Clustered bar | Axis `payment_method`, value `Churn Rate (Exposed)` |
| Support and security impact | Clustered column | Axis `premium_tech_support`, legend `online_security`, value `Churn Rate (Exposed)` |
| Top churn reasons | Clustered bar, Top 10 by count | Axis `churn_reason`, value `Churned Customers` |
| **Churn drivers (odds ratios)** | Clustered bar from `churn_drivers` | Axis `feature`, value `odds_ratio_scaled`, filtered to `significant_at_05 = TRUE` |
| Referral pattern | Clustered column | Axis `referral_group`, value `Churn Rate (Exposed)` |

### Two annotations that must appear on this page

Next to the odds-ratio visual:

> *Odds ratios come from a logistic regression holding all other attributes constant. Above 1
> means higher churn odds, below 1 means lower. These are associations measured on one quarterly
> snapshot, not proven causes.*

Next to the referral visual:

> *Not monotonic: customers with 1-2 referrals churn more (41.0%) than customers with none
> (36.1%), while 7+ referrals churn at 1.4%.*

### Reference line

Add a constant line at 28.37% (`Churn Rate (Exposed)` for the whole base) to every churn-rate
visual, so each bar reads against the average rather than in isolation.

---

## 4. Page 3 — Revenue Risk

**Purpose:** show where the recoverable money sits.

| Visual | Type | Fields |
|---|---|---|
| Revenue at risk by segment | Clustered bar | Axis `risk_value_segment`, value `Revenue at Risk` |
| Revenue at risk by contract | Clustered bar | Axis `contract`, value `Revenue at Risk` |
| Revenue at risk by tenure band | Clustered column | Axis `tenure_group`, value `Revenue at Risk` |
| Risk intensity by segment | Clustered bar | Axis `risk_value_segment`, value `Risk as % of Segment Revenue` |
| Risk band distribution | Clustered column | Axis `risk_band`, columns `Active Customers` and `Revenue at Risk` |
| High-value / high-risk customers | Table, top 25 by `Revenue at Risk` | `customer_id`, `churn_probability`, `annual_revenue`, `expected_revenue_at_risk`, `contract`, `tenure_months`, `internet_type` |
| Geographic exposure | Map | Location `latitude` / `longitude`, size `Revenue at Risk`, tooltip `city` |

### Annotation

> *Low Risk / High Value holds 32.5% of total exposure through volume alone, not through
> individual risk. Manage this quadrant by exception and monitor for score movement — do not
> campaign to it.*

---

## 5. Page 4 — Retention Operations

**Purpose:** the page the retention team actually works from.

| Visual | Type | Fields |
|---|---|---|
| Save list size | Card | `Save List Size` (1,321) |
| Expected retained revenue | Card | `Expected Retained Revenue` ($195,953) |
| Programme net benefit | Card | from `kpi_summary` ($81,996) |
| Payback period | Card | from `kpi_summary` (3.8 months) |
| **Prioritised save list** | Table, sorted by `priority_rank` | `priority_rank`, `customer_id`, `churn_probability`, `annual_revenue`, `expected_retained_revenue`, `risk_value_segment`, `contract`, `tenure_months`, `payment_method`, `premium_tech_support`, `city` |
| Save list by segment | Clustered bar | Axis `risk_value_segment`, value `Expected Retained Revenue` |
| Save list composition | Matrix | Rows `contract`, columns `tenure_group`, value `Customers on List` |
| Cumulative value curve | Line | Axis `priority_rank`, value `cumulative_expected_retained_revenue` |
| Assumption panel | Table from `assumptions` | `assumption`, `value`, `status`, `note` |

### The assumption panel is not optional

It is what lets a viewer see at a glance that the save rate is `ASSUMED` while churn probability
is `MEASURED`. A dashboard that presents $195,953 of expected retained revenue without
disclosing that it rests on an unverified 25% save rate is misleading, however good the
underlying analysis.

### Conditional formatting on the save list table

- `churn_probability`: colour scale, blue → red
- `expected_retained_revenue`: data bars
- `risk_value_segment`: red background for `High Risk / High Value`

---

## 6. Build checklist

- [ ] Six CSVs loaded from `dashboard/data/`
- [ ] Two relationships created as specified
- [ ] Column formats and data categories set
- [ ] Sort orders fixed on the four banded columns
- [ ] Measures from `dax_measures.md` added
- [ ] Four pages built
- [ ] Slicers synced; **Clear all slicers** button added
- [ ] Page navigation buttons added
- [ ] Revenue-at-risk versus revenue-already-lost annotation placed on page 1
- [ ] Odds-ratio and referral annotations placed on page 2
- [ ] Assumption panel placed on page 4
- [ ] **Every KPI card cross-checked against `outputs/metrics.json`**
- [ ] Tooltips added to non-obvious measures
- [ ] Saved as `dashboard/customer_retention_dashboard.pbix`

The second-to-last item is the one that protects the project's credibility. Any card that
disagrees with the metrics register is a defect, not a rounding difference.

## 7. Verifying the numbers

After building, confirm these against `outputs/metrics.json`:

| KPI | Expected |
|---|---|
| Total customers | 7,043 |
| Churn rate | 26.54% |
| Active customers | 5,174 |
| Revenue at risk | $968,105 |
| Revenue already lost (annualised) | $2,188,962 |
| High-risk customers | 663 |
| High risk / high value customers | 428 |
| Save list size | 1,321 |
| Expected retained revenue | $195,953 |

## 8. Refreshing after a pipeline change

```bash
python src/run_all.py
```

Then refresh in Power BI Desktop. The CSV schemas are stable, so visuals do not need rebuilding
— but re-run the verification table above, because changing an assumption in `src/config.py`
legitimately changes the KPI values.
