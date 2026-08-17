# DAX Measures

Paste these into Power BI Desktop. Every measure carries a comment explaining what it computes
and, where it matters, why it is written that way.

Two conventions run through the whole set:

1. **Churn rates use the exposed base.** The 454 customers who joined during the observation
   quarter could not yet have churned, so including them in a denominator understates the rate —
   and understates it unevenly across segments, because new customers are not distributed
   evenly. Every churn-rate measure filters to `customer_status IN {"Churned", "Stayed"}`.
2. **Revenue at risk uses the active base only.** A churned customer's revenue is lost, not at
   risk. Mixing the two is the definitional error this project exists to correct.

---

## 1. Customer counts

```dax
Total Customers =
DISTINCTCOUNT ( customers[customer_id] )
```

```dax
Active Customers =
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[is_active] = 1
)
```

```dax
Churned Customers =
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[churn_flag] = 1
)
```

```dax
Stayed Customers =
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[customer_status] = "Stayed"
)
```

```dax
Joined Customers =
-- Customers who signed up inside the observation quarter. Reported separately because their
-- churn outcome is censored: they are not confirmed non-churners.
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[customer_status] = "Joined"
)
```

```dax
Exposed Customers =
-- The denominator for every churn rate: customers who had a genuine opportunity to churn.
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[customer_status] IN { "Churned", "Stayed" }
)
```

---

## 2. Churn rates

```dax
Churn Rate =
-- Headline rate over the whole base. Matches the convention used in most published analysis
-- of this dataset (26.54%), so it is the figure an external reader will expect to see.
DIVIDE ( [Churned Customers], [Total Customers] )
```

```dax
Churn Rate (Exposed) =
-- The analytically correct rate: excludes censored new joiners (28.37%). Use this measure in
-- every segment comparison, because the headline rate dilutes segments unevenly.
DIVIDE ( [Churned Customers], [Exposed Customers] )
```

```dax
Churn Index =
-- Segment churn rate as a multiple of the overall exposed rate. 1.8 means the segment churns
-- 80% more often than average. ALLSELECTED respects slicers while removing the visual's own
-- grouping, so the comparison base stays the filtered population rather than the single bar.
VAR SegmentRate = [Churn Rate (Exposed)]
VAR OverallRate =
    CALCULATE ( [Churn Rate (Exposed)], ALLSELECTED ( customers ) )
RETURN
    DIVIDE ( SegmentRate, OverallRate )
```

```dax
Share of All Churn =
-- What proportion of total churn comes from this segment. Answers "where is the volume",
-- which is a different question from "where is the rate" and often gives a different answer.
DIVIDE (
    [Churned Customers],
    CALCULATE ( [Churned Customers], ALLSELECTED ( customers ) )
)
```

---

## 3. Revenue measures

```dax
Active Annual Revenue =
-- Forward-looking annualised recurring revenue the company still holds.
CALCULATE (
    SUM ( customers[annual_revenue] ),
    customers[is_active] = 1
)
```

```dax
Revenue at Risk =
-- THE headline measure. Expected annual revenue loss from customers who are STILL ACTIVE:
--     sum of ( churn probability x annualised revenue )
-- The per-customer product is precomputed in the pipeline, so this is a plain SUM. It is a
-- genuine expected value because the model's calibration is validated (Brier 0.1089).
CALCULATE (
    SUM ( customers[expected_revenue_at_risk] ),
    customers[is_active] = 1
)
```

```dax
Revenue Already Lost =
-- HISTORICAL and unrecoverable: the annualised run-rate of customers who have already gone.
-- Never add this to [Revenue at Risk]. Reporting the sum of the two would overstate the
-- addressable opportunity roughly threefold.
CALCULATE (
    SUM ( customers[annual_revenue] ),
    customers[churn_flag] = 1
)
```

```dax
Lifetime Revenue Billed =
-- Cumulative revenue collected to date across all customers. Descriptive only: it is a
-- different time horizon from the annualised measures and must not be mixed with them.
SUM ( customers[total_revenue] )
```

```dax
Risk as % of Active Base =
-- What share of the revenue we still hold is expected to be lost. The single most useful
-- normalisation on the report: 18.5% across the whole base.
DIVIDE ( [Revenue at Risk], [Active Annual Revenue] )
```

```dax
Risk as % of Segment Revenue =
-- Risk intensity within a segment, rather than the segment's share of total risk. Separates
-- "this segment is bleeding fast" from "this segment is simply large".
DIVIDE ( [Revenue at Risk], [Active Annual Revenue] )
```

```dax
Share of Total Risk =
-- This segment's contribution to total exposure, respecting slicers.
DIVIDE (
    [Revenue at Risk],
    CALCULATE ( [Revenue at Risk], ALLSELECTED ( customers ) )
)
```

```dax
Avg Revenue per Active Customer =
DIVIDE ( [Active Annual Revenue], [Active Customers] )
```

---

## 4. Risk measures

```dax
High Risk Customers =
-- Active customers at or above the operating threshold (0.50). The threshold is a business
-- trade-off between wasted contacts and missed churners, not a statistical constant.
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[is_high_risk] = 1,
    customers[is_active] = 1
)
```

```dax
High Risk % of Active Base =
DIVIDE ( [High Risk Customers], [Active Customers] )
```

```dax
High Risk Revenue at Risk =
CALCULATE (
    SUM ( customers[expected_revenue_at_risk] ),
    customers[is_high_risk] = 1,
    customers[is_active] = 1
)
```

```dax
High Risk Share of Risk =
-- The concentration ratio that justifies targeting rather than mass campaigns: 12.8% of the
-- active base carries 52.7% of the exposure.
DIVIDE ( [High Risk Revenue at Risk], [Revenue at Risk] )
```

```dax
Avg Churn Probability =
-- AVERAGE, not a weighted figure. Deliberate: this describes the typical customer's risk.
-- For a revenue-weighted view use [Risk as % of Active Base] instead.
CALCULATE (
    AVERAGE ( customers[churn_probability] ),
    customers[is_active] = 1
)
```

```dax
HRHV Customers =
-- High Risk / High Value: the priority quadrant. 428 customers holding 41.3% of exposure.
CALCULATE (
    DISTINCTCOUNT ( customers[customer_id] ),
    customers[risk_value_segment] = "High Risk / High Value"
)
```

```dax
HRHV Revenue at Risk =
CALCULATE (
    SUM ( customers[expected_revenue_at_risk] ),
    customers[risk_value_segment] = "High Risk / High Value"
)
```

---

## 5. Save list measures

```dax
Save List Size =
DISTINCTCOUNT ( save_list[customer_id] )
```

```dax
Customers on List =
-- Alias used in composition matrices, so the field label reads naturally in a visual header.
[Save List Size]
```

```dax
Expected Retained Revenue =
-- Revenue the programme expects to preserve:
--     sum of ( churn probability x annual revenue x save rate )
-- The save rate is an ASSUMPTION (25%), not a measured value. The assumption panel on page 4
-- must be visible wherever this measure is displayed.
SUM ( save_list[expected_retained_revenue] )
```

```dax
Revenue at Risk on List =
-- How much of total exposure the contact list actually covers: 81.0%.
SUM ( save_list[expected_revenue_at_risk] )
```

```dax
Risk Coverage of Save List =
DIVIDE (
    [Revenue at Risk on List],
    CALCULATE ( [Revenue at Risk], ALL ( save_list ) )
)
```

```dax
Avg Expected Retained per Customer =
DIVIDE ( [Expected Retained Revenue], [Save List Size] )
```

```dax
Cumulative Expected Retained =
-- Diminishing-returns curve down the list. Lets the retention manager see how much value is
-- captured by stopping early if capacity turns out to be tighter than planned.
VAR CurrentRank = MAX ( save_list[priority_rank] )
RETURN
    CALCULATE (
        SUM ( save_list[expected_retained_revenue] ),
        FILTER ( ALLSELECTED ( save_list ), save_list[priority_rank] <= CurrentRank )
    )
```

```dax
Total Contact Cost =
-- Variable cost of working the list: $57.50 per customer (15 min agent time plus a $50
-- incentive charged on every contact, which is deliberately conservative).
[Save List Size] * 57.5
```

```dax
Net Expected Value of List =
[Expected Retained Revenue] - [Total Contact Cost]
```

---

## 6. KPI passthrough measures

The `kpi_summary` table is disconnected from the model and holds values computed by the
pipeline. Binding cards to it guarantees a card and the README cannot disagree — which is the
most common way a portfolio dashboard loses credibility.

```dax
KPI Value =
-- Generic accessor. Place a card visual, put kpi_summary[kpi] in the filter pane, select the
-- KPI you want, and use this measure as the value.
SELECTEDVALUE ( kpi_summary[value] )
```

```dax
Programme Net Benefit =
CALCULATE (
    SELECTEDVALUE ( kpi_summary[value] ),
    kpi_summary[kpi] = "Programme net benefit"
)
```

```dax
Payback Months =
CALCULATE (
    SELECTEDVALUE ( kpi_summary[value] ),
    kpi_summary[kpi] = "Programme payback (months)"
)
```

```dax
Break Even Save Rate =
-- The number to negotiate with the business: 13.6%. Unlike the assumed 25% save rate, this
-- does not depend on assuming the answer — it states the bar the campaign must clear.
CALCULATE (
    SELECTEDVALUE ( kpi_summary[value] ),
    kpi_summary[kpi] = "Break-even save rate"
)
```

```dax
Model ROC AUC =
CALCULATE (
    SELECTEDVALUE ( kpi_summary[value] ),
    kpi_summary[kpi] = "Model ROC-AUC"
)
```

---

## 7. Driver visual measures

```dax
Odds Ratio =
-- From the churn_drivers table. Above 1 = higher churn odds, below 1 = lower, holding all
-- other model features constant. Numeric features are already scaled to a business-meaningful
-- increment (tenure per year, not per month), so bars are comparable across feature types.
SELECTEDVALUE ( churn_drivers[odds_ratio_scaled] )
```

```dax
Driver Effect Label =
-- Readable annotation for tooltips, expressing the ratio as a percentage change in odds.
VAR OR = SELECTEDVALUE ( churn_drivers[odds_ratio_scaled] )
VAR Comparison = SELECTEDVALUE ( churn_drivers[comparison] )
RETURN
    IF (
        ISBLANK ( OR ),
        BLANK (),
        FORMAT ( ABS ( OR - 1 ), "0.0%" )
            & IF ( OR > 1, " higher", " lower" )
            & " churn odds, " & Comparison
    )
```

---

## 8. Formatting reference

| Measure group | Format |
|---|---|
| Counts | Whole number, thousands separator |
| Rates and shares | Percentage, 1-2 decimals |
| Currency | `$#,0`, 0 decimals |
| Churn probability | Percentage, 1 decimal |
| Odds ratio | Decimal, 3 places |
| Payback months | Decimal, 1 place |

## 9. A note on measures that were deliberately not written

There is no `Revenue at Risk (All Customers)` measure, and no `Total Revenue Exposure` that
sums revenue at risk and revenue already lost. Both would be easy to write and both would be
wrong: they would present unrecoverable historical revenue as though a retention programme
could act on it. Leaving them out is a design decision, not an omission.
