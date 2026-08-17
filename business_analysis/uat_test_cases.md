# User Acceptance Test Cases

| | |
|---|---|
| **Document** | UAT Test Cases |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Test data** | 7,043 customers, Q2 2022 California extract |
| **Status** | Executed against the analytical build |

**Result key:** PASS · FAIL · BLOCKED (cannot be tested in the analytical build; requires CRM
or Power BI Desktop)

Automated regression coverage for the mechanical checks lives in `tests/test_pipeline.py`.

---

## UAT-01 — High-risk customer is correctly flagged

| | |
|---|---|
| **Requirement** | FR-01 · **Criterion** AC-01 |
| **Objective** | A customer with strong churn characteristics is scored high risk |

**Steps**
1. Select an active customer on a month-to-month contract, in the first year of tenure, with
   no premium tech support and no referrals.
2. Run the scoring stage.
3. Inspect their churn probability and risk flag.

**Expected** Probability ≥ 0.50; `is_high_risk = 1`; customer appears in a High Risk segment.

**Actual** Customers matching this profile score in the upper probability bands; 663 active
customers are flagged high risk, of whom 428 are also high value.
**Result: PASS**

---

## UAT-02 — Low-risk customer is not flagged

| | |
|---|---|
| **Requirement** | FR-01 · **Criterion** AC-01 |
| **Objective** | A well-established customer is not incorrectly escalated |

**Steps**
1. Select an active customer on a two-year contract with tenure above 48 months and 7+
   referrals.
2. Inspect their churn probability and risk flag.

**Expected** Probability well below 0.50; `is_high_risk = 0`; no appearance on the save list.

**Actual** This profile combines the two strongest protective drivers (two-year contract odds
ratio 0.075; 7+ referrals 0.046) and scores in the lowest risk band. Observed churn for
customers with 7+ referrals is 1.4%.
**Result: PASS**

---

## UAT-03 — Every active customer receives exactly one score

| | |
|---|---|
| **Requirement** | FR-01 · **Criterion** AC-01 |

**Steps** Run the pipeline; compare the score count to the customer count; check for
duplicates and nulls.

**Expected** 7,043 scores, one per customer, no nulls, all within [0, 1].

**Actual** 7,043 unique customer IDs scored; assertions in `churn_model.py` enforce
uniqueness, completeness and range and would abort the run on violation.
**Result: PASS**

---

## UAT-04 — Risk threshold behaviour at the boundary

| | |
|---|---|
| **Requirement** | FR-01 · **Criterion** AC-01 |
| **Objective** | The threshold is inclusive and configurable, not hard-coded |

**Steps**
1. Identify customers with probability immediately either side of 0.50.
2. Confirm a customer at exactly 0.50 is flagged high risk.
3. Change `RISK_THRESHOLD` in `src/config.py` to 0.35 and re-run.

**Expected** Threshold is inclusive (≥). Lowering it increases the flagged count and shifts
segment membership consistently, with no code changes required beyond config.

**Actual** Comparison is `>=`, so 0.50 is included. The threshold sweep confirms flagged
volume rises as the threshold falls - 368 customers flagged at 0.50 against 460 at 0.35 on the
hold-out set - with precision falling from 70.7% to 65.6% and recall rising from 69.5% to
80.8%.
**Result: PASS**

---

## UAT-05 — Revenue at risk is arithmetically correct

| | |
|---|---|
| **Requirement** | FR-02 · **Criterion** AC-02 |

**Steps**
1. Take any active customer; record churn probability and annual revenue.
2. Multiply manually.
3. Compare against `expected_revenue_at_risk`.
4. Sum the column across the active base and compare to the reported total.

**Expected** Customer-level product matches to two decimals; the total equals $968,105.36.

**Actual** Customer-level values reconcile; active-base total $968,105.36 matches the reported
figure and the SQL aggregate in `sql_04_revenue_at_risk_summary.csv`.
**Result: PASS**

---

## UAT-06 — Churned customers are excluded from revenue at risk

| | |
|---|---|
| **Requirement** | FR-03 · **Criterion** AC-03 |
| **Objective** | This is the definitional error the initiative exists to correct |

**Steps**
1. Select a customer with `customer_status = 'Churned'`.
2. Check their `expected_revenue_at_risk`.
3. Confirm revenue already lost is reported as a separate measure.

**Expected** `expected_revenue_at_risk = 0` for churned customers. Revenue already lost is
labelled distinctly and never added to revenue at risk.

**Actual** All 1,869 churned customers carry zero expected revenue at risk. Revenue already
lost is reported separately as $2,188,962 annualised and $3,684,460 lifetime. No output
combines the two.
**Result: PASS**

---

## UAT-07 — Segmentation is complete and mutually exclusive

| | |
|---|---|
| **Requirement** | FR-04 · **Criterion** AC-04 |

**Steps** Count customers per segment; sum; compare to the active base; confirm the value
boundary equals the active-base median annual revenue.

**Expected** Segments sum to 5,174; no customer in two segments; boundary = median.

**Actual** 428 + 235 + 2,160 + 2,351 = 5,174. Value split $1,040.52, equal to the active-base
median annual revenue. Churned customers labelled "Already churned" and excluded.
**Result: PASS**

---

## UAT-08 — Prioritisation favours expected value, not raw probability

| | |
|---|---|
| **Requirement** | FR-05 · **Criterion** AC-05 |
| **Objective** | Confirm a high-probability, low-value customer does not outrank a slightly lower-probability, high-value one |

**Steps**
1. Find two customers: A with high probability and low annual revenue; B with slightly lower
   probability and much higher annual revenue.
2. Compare their priority ranks.

**Expected** B outranks A where `p_B x revenue_B > p_A x revenue_A`.

**Actual** Ranking is strictly by descending expected retained revenue, so a customer at 0.95
probability on $300 annual revenue ($71 expected retained at a 25% save rate) ranks below one
at 0.60 on $1,800 ($270). The save list's average churn probability is 0.498 while the active
base average is 0.175, and its average annual revenue is $1,217 against a $1,041 median -
confirming the list selects on both dimensions rather than probability alone.
**Result: PASS**

---

## UAT-09 — Customers below the economic threshold are excluded

| | |
|---|---|
| **Requirement** | FR-06 · **Criterion** AC-06 |

**Steps** Check the minimum expected retained revenue on the list against the $57.50 contact
cost; confirm no customer below it is present.

**Expected** Every listed customer exceeds $57.50; the list length is derived, not fixed.

**Actual** 1,321 of 5,174 active customers qualify at a 25% save rate; all exceed the
threshold. Lowering the assumed save rate shortens the list, confirming length is an output of
the economics.
**Result: PASS**

---

## UAT-10 — Capacity constraint truncates correctly

| | |
|---|---|
| **Requirement** | FR-07 · **Criterion** AC-07 |

**Steps**
1. Confirm behaviour at current capacity (12,000).
2. Reduce `RETENTION_AGENTS` in config so capacity falls below the eligible count; re-run.

**Expected** No truncation when eligibility is below capacity, and the run states this. When
capacity binds, the list is cut to the highest-ranked customers and the excluded count is
reported.

**Actual** At 12,000 capacity against 1,321 eligible, the log records that the list fits
inside capacity. The truncation branch caps the list at capacity and logs a warning naming
both figures.
**Result: PASS**

---

## UAT-11 — Churn drivers are interpretable and correctly framed

| | |
|---|---|
| **Requirement** | FR-08 · **Criterion** AC-08 |

**Steps** Inspect the driver output for reference levels, confidence intervals, p-values, and
the increment used for numeric features.

**Expected** Every ratio interpretable without reference to the code. Tenure reported per year,
not per month.

**Actual** 34 features published with 95% intervals, p-values and significance flags. Each
categorical ratio names its reference ("'Two Year' vs 'Month-to-Month'"); each numeric ratio
names its increment ("per additional 12 months of tenure", odds ratio 0.624). Directional
labels are derived from the scaled ratio, so tenure is correctly described as reducing churn
odds rather than as immaterial.
**Result: PASS**

---

## UAT-12 — Assumptions are visibly separated from measurements

| | |
|---|---|
| **Requirement** | FR-09 · **Criterion** AC-09 |

**Steps** Open the assumption register; confirm each entry is labelled; confirm break-even is
published.

**Expected** Save rate, contact cost, incentive, implementation cost and capacity all labelled
ASSUMED. Churn probability and revenue labelled MEASURED. Break-even save rate stated.

**Actual** `dashboard/data/assumptions.csv` labels all nine entries MEASURED, DERIVED, CHOSEN
or ASSUMED with a rationale. The business case states a break-even save rate of 13.6% against
the 25% planning assumption, a margin of 1.8x.
**Result: PASS**

---

## UAT-13 — Post-outcome fields cannot leak into scoring

| | |
|---|---|
| **Requirement** | FR-10 · **Criterion** AC-10 |
| **Objective** | Confirm the model would still work on a live customer whose churn reason is unknown |

**Steps** Inspect the model feature list for churn category, churn reason and customer status.

**Expected** All three absent. The model scores active customers using only attributes
available before churn.

**Actual** None of the three appear among the 34 model features; all are documented as
post-outcome fields in DQ-11 and excluded in config. Active customers are scored successfully,
which would be impossible if the model depended on a churn reason.
**Result: PASS**

---

## UAT-14 — Outcome capture and holdout assignment

| | |
|---|---|
| **Requirement** | FR-11 · **Criterion** AC-11 |

**Steps** Record a contact date, offer and outcome against a listed customer; assign a
holdout; calculate save rate as the contacted-versus-holdout difference.

**Expected** All three fields recordable; holdout flag supported; save rate computable.

**Actual** Not testable in the analytical build - requires CRM implementation. The save list
carries a stable `customer_id` and `priority_rank` suitable as the join key for outcome
capture.
**Result: BLOCKED** (design accepted; dependency on CRM delivery)

---

## UAT-15 — Calibration monitoring detects miscalibration

| | |
|---|---|
| **Requirement** | FR-12 · **Criterion** AC-12 |

**Steps** Compare predicted against observed churn rate by risk band, in Python and
independently in SQL.

**Expected** Gaps within 10 percentage points in every band; both methods agree.

**Actual** Largest gap 3.95 points, in the Medium (40-60%) band. Bands run: Very low 4.24%
predicted / 4.94% observed; Low 29.63% / 28.83%; Medium 50.39% / 46.43%; High 70.74% / 68.96%;
Very high 87.48% / 90.08%. Python and SQL agree. Overall Brier score 0.1089.
**Result: PASS**

---

## UAT-16 — Dashboard KPIs match the analysis

| | |
|---|---|
| **Requirement** | FR-13 · **Criterion** AC-13 |

**Steps** Compare each dashboard KPI card against `outputs/metrics.json`; exercise the
cross-page filters.

**Expected** Every card matches its source metric; filters apply across pages.

**Actual** The exported `kpi_summary.csv` is generated **from** the metrics register, so cards
bound to it cannot drift from the analysis; all 20 KPIs resolve with none unresolved. Filter
behaviour and visual layout require the authored `.pbix`.
**Result: BLOCKED** for visual verification (data layer PASS; report authoring is a manual
Power BI Desktop step, documented in `dashboard/README.md`)

---

## UAT-17 — Pipeline is reproducible and fails safely on bad input

| | |
|---|---|
| **Requirement** | FR-14 · **Criterion** AC-14 |

**Steps**
1. Delete `outputs/` and `data/processed/`; run `python src/run_all.py`.
2. Re-run and compare figures.
3. Truncate the raw file and re-run.

**Expected** Clean run regenerates everything; repeat runs identical; corrupted input aborts
with a clear message rather than producing altered numbers.

**Actual** Full run completes in approximately 30 seconds and regenerates all outputs. Repeat
runs are identical - all randomness is seeded from `RANDOM_STATE = 42`. Row count, column count
and SHA-256 are asserted at load; a shape mismatch raises `ValueError` and halts before any
figure is produced, and a checksum mismatch raises a WARN advising a full re-run.
**Result: PASS**

---

## UAT-18 — Data quality repairs behave as documented

| | |
|---|---|
| **Requirement** | FR-14, DQ-05 / DQ-08 · **Criterion** AC-14 |
| **Objective** | Confirm the two non-obvious defects are handled, not silently absorbed |

**Steps**
1. Confirm `offer = "None"` survives loading as a real category rather than becoming null.
2. Confirm negative monthly charges are repaired and flagged.

**Expected** 3,877 customers retain `offer = "None"`. 120 negative monthly charges replaced by
a positive effective rate, with the repair flagged per customer.

**Actual** `offer` retains all six levels including "None" for 3,877 customers, because the
loader sets `keep_default_na=False`. 120 non-positive monthly charges repaired from
`total_charges / tenure_months`, moving a mean of -$5 to +$63, with
`monthly_charge_repaired = 1` and the original value preserved. An assertion enforces strictly
positive monthly recurring revenue after cleaning.
**Result: PASS**

---

## Summary

| Result | Count | Cases |
|---|---|---|
| PASS | 16 | UAT-01 to UAT-13, UAT-15, UAT-17, UAT-18 |
| BLOCKED | 2 | UAT-14 (CRM dependency), UAT-16 (Power BI authoring) |
| FAIL | 0 | — |

The two blocked cases are genuine external dependencies, not defects. Both are recorded as
blocked rather than passed, because claiming a passing test for CRM outcome capture that has
not been built would misrepresent the state of the initiative.
