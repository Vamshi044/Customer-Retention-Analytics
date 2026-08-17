# Acceptance Criteria

| | |
|---|---|
| **Document** | Acceptance Criteria (Given / When / Then) |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Status** | Baselined for UAT |

Each criterion is testable and traces to a functional requirement in `requirements.md` and a
test case in `uat_test_cases.md`. Where a criterion has been verified against the current
build, the verified value is shown.

---

## AC-01 — Churn risk scoring (FR-01)

> **Given** an active customer with a complete attribute record
> **When** the monthly scoring run executes
> **Then** the customer is assigned a churn probability between 0 and 1 inclusive,
> **And** the customer is flagged high risk if and only if that probability ≥ 0.50,
> **And** every active customer in the base receives exactly one score.

**Verified:** all 7,043 customers scored, no nulls, no values outside [0, 1]; 663 of 5,174
active customers flagged high risk.

---

## AC-02 — Revenue-at-risk calculation (FR-02)

> **Given** an active customer with a churn probability and an annualised recurring revenue
> **When** expected revenue at risk is calculated
> **Then** the result equals `churn_probability x annual_revenue` to two decimal places,
> **And** the value is zero for any customer who has already churned,
> **And** the sum across the active base equals the reported total revenue at risk.

**Verified:** active-base total $968,105.36, reconciling to the sum of customer-level values.

---

## AC-03 — Forward-looking and historical measures kept separate (FR-03)

> **Given** a report or dashboard that presents revenue exposure
> **When** revenue at risk is displayed
> **Then** it is calculated over active customers only,
> **And** revenue associated with already-churned customers is shown as a separate measure
> with a distinct label,
> **And** no single figure combines the two.

**Verified:** revenue at risk $968,105 (forward-looking, active base) reported separately from
$2,188,962 annualised revenue already lost and $3,684,460 lifetime revenue billed by churned
customers.

---

## AC-04 — Risk and value segmentation (FR-04)

> **Given** the active customer base
> **When** segmentation is applied
> **Then** each active customer belongs to exactly one of the four risk/value segments,
> **And** the value boundary equals the median annualised revenue of the active base,
> **And** the segment counts sum to the active customer count,
> **And** already-churned customers are excluded and labelled separately.

**Verified:** value split $1,040.52; segments 428 + 235 + 2,160 + 2,351 = 5,174 active
customers.

---

## AC-05 — Save list ranked by expected value (FR-05)

> **Given** a set of active customers eligible for retention contact
> **When** the save list is generated
> **Then** customers are ordered by descending expected retained revenue,
> **And** expected retained revenue equals `churn_probability x annual_revenue x save_rate`,
> **And** priority rank 1 has the highest expected retained revenue of any customer on the list,
> **And** rank is strictly sequential with no gaps or duplicates.

**Verified:** 1,321 customers ranked 1 to 1,321, monotonically decreasing expected retained
revenue.

---

## AC-06 — Economic inclusion threshold (FR-06)

> **Given** the variable cost of contacting a customer is $57.50
> **When** the save list is generated
> **Then** every customer on the list has an expected retained revenue greater than $57.50,
> **And** no customer below that threshold appears on the list,
> **And** the list length is reported rather than fixed in advance.

**Verified:** minimum expected retained revenue on the list exceeds the $57.50 contact cost;
1,321 of 5,174 active customers qualify at a 25% save rate.

---

## AC-07 — Capacity constraint (FR-07)

> **Given** an annual outreach capacity of 12,000 contacts
> **When** the number of economically eligible customers exceeds that capacity
> **Then** the list is truncated to the highest-ranked customers within capacity,
> **And** the number of eligible customers excluded is reported,
> **And** where eligibility is below capacity, no truncation occurs and this is stated.

**Verified:** 1,321 eligible customers against 12,000 capacity - not binding at present, and
the run log states so explicitly.

---

## AC-08 — Churn driver reporting (FR-08)

> **Given** a fitted churn model
> **When** driver output is published
> **Then** every feature has an odds ratio, a 95% confidence interval, a p-value, and a
> statistical significance flag,
> **And** each categorical ratio names the reference level it is measured against,
> **And** each numeric ratio names the increment it is measured over,
> **And** numeric ratios are reported on a business-meaningful increment rather than per unit.

**Verified:** 34 features published; 23 significant at the 5% level; tenure reported per
additional 12 months (odds ratio 0.624) rather than per month (0.961).

---

## AC-09 — Assumption disclosure (FR-09)

> **Given** any monetary output of the analysis
> **When** it is presented in a document or on the dashboard
> **Then** values derived from planning assumptions are distinguishable from measured values,
> **And** the assumption register is published with its values and rationale,
> **And** the break-even value of the save rate is stated alongside the assumed value.

**Verified:** `dashboard/data/assumptions.csv` labels each input MEASURED, DERIVED, CHOSEN or
ASSUMED; break-even save rate 13.6% published against the 25% planning assumption.

---

## AC-10 — No post-outcome data in the model (FR-10)

> **Given** the model's input feature list
> **When** the feature set is inspected
> **Then** churn category and churn reason are absent,
> **And** customer status is absent,
> **And** no feature is populated only for churned customers.

**Verified:** 34 model features; churn category, churn reason and customer status all excluded
and documented as post-outcome fields.

---

## AC-11 — Outcome capture and holdout (FR-11)

> **Given** a customer appears on the save list
> **When** the retention workflow processes them
> **Then** contact date, offer presented and retention outcome are recordable against that
> customer,
> **And** a randomly assigned holdout group can be flagged as deliberately not contacted,
> **And** the save rate can be calculated as the difference in retention between contacted and
> holdout customers.

**Status:** design accepted; requires CRM implementation. Not verifiable in the analytical
build, and recorded as such rather than claimed as complete.

---

## AC-12 — Model monitoring (FR-12)

> **Given** a scoring cycle with realised churn outcomes
> **When** calibration is assessed
> **Then** predicted and observed churn rates are compared by risk band,
> **And** an alert is raised where any band's gap exceeds 10 percentage points,
> **And** the comparison is reproducible directly against the database.

**Verified:** calibration by risk band computed in both Python and SQL. Largest gap 3.95
percentage points (Medium 40-60% band), well inside the 10-point tolerance.

---

## AC-13 — Dashboard delivery (FR-13)

> **Given** the exported dashboard data layer
> **When** the Power BI report is opened
> **Then** an executive overview presents total customers, churn rate, customers at risk,
> revenue at risk and high-risk customer count,
> **And** churn analysis, revenue-risk and retention pages are present,
> **And** filters for contract, tenure band, internet type, payment method, risk band and
> segment apply across pages,
> **And** every KPI card matches the corresponding value in `outputs/metrics.json`.

**Status:** data layer, measure definitions and page specification delivered and verified
(`dashboard/`). The `.pbix` file requires manual authoring in Power BI Desktop - see
`dashboard/README.md`. This is stated plainly rather than described as automated.

---

## AC-14 — Reproducibility (FR-14)

> **Given** a clean checkout and the raw data in place
> **When** `python src/run_all.py` is executed
> **Then** the pipeline completes without manual intervention,
> **And** all outputs are regenerated,
> **And** re-running produces identical figures,
> **And** the run aborts with a clear error if the input row count, column count or checksum
> does not match the documented contract.

**Verified:** full pipeline completes in approximately 30 seconds from a cleared output
directory; row count, column count and SHA-256 asserted at load; all randomness seeded from
`RANDOM_STATE = 42`.

---

## Definition of done

The initiative is accepted when:

1. AC-01 to AC-10, AC-12 and AC-14 pass — **all currently verified**.
2. AC-13 passes once the `.pbix` is authored from the delivered specification.
3. AC-11 passes once CRM outcome capture is implemented.
4. All UAT cases in `uat_test_cases.md` are executed with defects closed or accepted.
5. The Retention Manager confirms the save list is workable in its delivered form.
6. Finance confirms the cost assumptions and accepts the break-even framing.

## Explicitly not claimed

- No claim that the programme *will* achieve a 25% save rate. That is an assumption; 13.6% is
  the break-even bar and the first cycle exists to measure the truth.
- No claim that the model establishes causation. Odds ratios are associations from one
  cross-sectional quarter.
- No claim that the dashboard is automatically generated end to end. The data layer is; the
  report file is authored by hand.
