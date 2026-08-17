# Requirements Specification

| | |
|---|---|
| **Document** | Business and Functional Requirements |
| **Initiative** | Customer Retention Analytics & Revenue Intelligence |
| **Solution** | Proactive Retention Alert Workflow |
| **Status** | Baselined for UAT |

Traceability: every functional requirement maps to a gap in
`current_state_and_gap_analysis.md`, to acceptance criteria in `acceptance_criteria.md`, and
to at least one UAT case in `uat_test_cases.md`.

---

## 1. Business requirements

| ID | Requirement | Gap | Success measure |
|---|---|---|---|
| BR-01 | The business shall identify customers at risk of churning **before** they initiate cancellation | G-1, G-6 | ≥ 69% of churners flagged in advance |
| BR-02 | The business shall quantify the recurring revenue exposed to churn, distinguishing revenue at risk from revenue already lost | G-2, G-4 | Both measures reported separately every cycle |
| BR-03 | The business shall direct finite retention capacity to the customers where intervention preserves the most revenue | G-3 | Save list ranked by expected retained revenue |
| BR-04 | The business shall understand which customer characteristics are associated with churn, controlling for confounding factors | G-5 | Odds ratios with confidence intervals published each retrain |
| BR-05 | The business shall apply retention offers consistently according to a customer's risk and value | G-7 | 100% of contacts mapped to a segment treatment |
| BR-06 | The business shall measure the effectiveness of retention activity so the save rate becomes a measured value | G-8 | Save rate reported against a holdout group |
| BR-07 | Leadership shall have a self-service view of churn and revenue exposure | G-9 | Dashboard adopted by sponsor and retention manager |

## 2. Functional requirements

### Scoring and risk identification

**FR-01 — Churn risk scoring**
The system shall calculate a churn probability between 0 and 1 for every active customer on
each monthly cycle, and shall flag as *high risk* any customer whose probability meets or
exceeds the configured threshold (default **0.50**).
*Rationale:* the threshold is configurable because it is a business trade-off, not a
statistical constant. At 0.50 the model achieves 70.7% precision and 69.5% recall; at 0.35 it
achieves 65.6% precision and 80.8% recall. Which is preferable depends on the cost of a
wasted contact versus a missed churner.
*Traces to:* BR-01, G-1 · *Verified by:* AC-01, UAT-01, UAT-02, UAT-04

**FR-02 — Revenue-at-risk calculation**
The system shall calculate, for every active customer, an expected annual revenue at risk
equal to `churn_probability x annualised recurring revenue`, where annualised recurring
revenue is the customer's monthly recurring revenue multiplied by 12.
*Rationale:* the product of a calibrated probability and a revenue amount is an expected
value, which is only valid because the model's calibration is explicitly validated (Brier
score 0.1089, calibration curve by decile).
*Traces to:* BR-02, G-2 · *Verified by:* AC-02, UAT-05

**FR-03 — Separation of forward-looking risk from historical loss**
The system shall report expected revenue at risk over the active customer base only, and
shall report the revenue associated with already-churned customers as a separate, distinctly
labelled measure. The two shall never be combined into a single figure.
*Rationale:* this is the definitional error the initiative exists to correct. Conflating them
overstates the addressable opportunity from $968,105 to $3,684,460.
*Traces to:* BR-02, G-4 · *Verified by:* AC-03, UAT-06

### Segmentation and prioritisation

**FR-04 — Risk and value segmentation**
The system shall assign every active customer to exactly one of four segments based on the
churn-risk threshold and a value threshold set at the median annualised revenue of the active
base: High Risk / High Value, High Risk / Low Value, Low Risk / High Value, Low Risk / Low
Value. Customers who have already churned shall be excluded from these segments and labelled
separately.
*Rationale:* the value threshold is computed from the population at run time rather than
hard-coded, so "high value" always means "above the typical active customer".
*Traces to:* BR-03, BR-05, G-3, G-7 · *Verified by:* AC-04, UAT-07

**FR-05 — Prioritised retention save list**
The system shall produce a save list of active customers ranked in descending order of
**expected retained revenue**, calculated as
`churn_probability x annual_revenue x save_rate`.
*Rationale:* ranking by probability alone directs effort at cheap customers likely to leave;
ranking by revenue alone directs it at expensive customers who were never going to leave.
Expected value is the only ranking that respects both.
*Traces to:* BR-03, G-3 · *Verified by:* AC-05, UAT-08

**FR-06 — Economic inclusion threshold**
The system shall include a customer on the save list only where their expected retained
revenue exceeds the variable cost of contacting them (currently **$57.50**), and shall
exclude customers below that line.
*Rationale:* contacting a customer whose expected retained revenue is below the contact cost
destroys value. The length of the list is therefore an output of the economics, not a target
chosen in advance.
*Traces to:* BR-03 · *Verified by:* AC-06, UAT-09

**FR-07 — Capacity constraint**
Where the number of economically eligible customers exceeds the retention team's configured
outreach capacity, the system shall truncate the save list to the highest-ranked customers
within capacity and shall report the number of eligible customers excluded.
*Traces to:* BR-03 · *Verified by:* AC-07, UAT-10

### Interpretation and transparency

**FR-08 — Churn driver reporting**
The system shall publish, for every model feature, an odds ratio with a 95% confidence
interval, a p-value, the reference level or increment the ratio is measured against, and a
flag indicating statistical significance at the 5% level.
*Rationale:* an odds ratio without its reference level or its confidence interval is not
interpretable. Numeric features shall be reported on a business-meaningful increment - per
year of tenure, not per month - because a per-unit ratio of 0.961 reads as negligible when the
annual effect is a 38% reduction in churn odds.
*Traces to:* BR-04, G-5 · *Verified by:* AC-08, UAT-11

**FR-09 — Assumption disclosure**
The system shall distinguish measured values from planning assumptions wherever a monetary
figure is presented, and shall publish the assumption register alongside the results.
*Rationale:* the save rate, contact cost, incentive cost and implementation cost are all
assumptions. A reader who cannot tell which numbers are assumed cannot evaluate the case.
*Traces to:* BR-06 · *Verified by:* AC-09, UAT-12

**FR-10 — Exclusion of post-outcome data from scoring**
The system shall exclude any field that is populated only after a customer churns -
specifically churn category and churn reason - from the model's input features.
*Rationale:* these fields are unavailable for active customers at scoring time. Including
them would leak the target and produce a model that cannot be deployed.
*Traces to:* BR-01 · *Verified by:* AC-10, UAT-13

### Operations and governance

**FR-11 — Outcome capture**
The workflow shall record, for every customer contacted, the contact date, the offer
presented, and the retention outcome, and shall support a randomly assigned holdout group
that receives no contact.
*Rationale:* without a holdout, any observed retention among contacted customers cannot be
separated from customers who would have stayed anyway. This requirement is what makes BR-06
achievable and converts the save rate from assumed to measured.
*Traces to:* BR-06, G-8 · *Verified by:* AC-11, UAT-14

**FR-12 — Model monitoring**
The system shall compare predicted churn probability against observed churn rate by risk band
on each cycle, and shall raise an alert where the calibration gap in any band exceeds 10
percentage points.
*Rationale:* a miscalibrated model does not just rank badly, it makes every revenue-at-risk
figure wrong, because the probabilities are used as expected values.
*Traces to:* G-10 · *Verified by:* AC-12, UAT-15

**FR-13 — Dashboard delivery**
The system shall provide a Power BI dashboard with an executive overview, churn analysis,
revenue-risk and retention pages, filterable by contract, tenure band, internet type, payment
method, risk band and segment.
*Traces to:* BR-07, G-9 · *Verified by:* AC-13, UAT-16

**FR-14 — Reproducibility**
The analysis shall be re-runnable end to end by a single command, shall produce identical
results given identical input, and shall fail loudly if the input data does not match its
documented row count, column count and checksum.
*Rationale:* a business case that cannot be regenerated cannot be audited.
*Traces to:* all · *Verified by:* AC-14, UAT-17

## 3. Non-functional requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-01 | Full pipeline runtime | ≤ 5 minutes on a standard laptop (currently ~30 seconds) |
| NFR-02 | Scoring cycle frequency | Monthly, completing within one working day |
| NFR-03 | Alert-to-contact latency | ≤ 5 working days |
| NFR-04 | Model interpretability | Every prediction explainable via published odds ratios |
| NFR-05 | Reproducibility | Identical outputs from identical inputs; all randomness seeded |
| NFR-06 | Data integrity | Input validated on checksum, row count and column count before use |
| NFR-07 | Dependencies | Standard open-source Python and SQLite only; no paid services for the analysis |
| NFR-08 | Auditability | Every published figure traceable to `outputs/metrics.json` |

## 4. Assumptions and dependencies

**Assumptions**

| Assumption | Value | Basis |
|---|---|---|
| Save rate on contacted customers | 25% | Planning value; **not measurable from this dataset**. Break-even is 13.6% |
| Cost per retention contact | $57.50 | 15 min agent time at $30/hr ($7.50) plus a $50 incentive |
| Incentive charged on every contact | Yes | Conservative: assumes the incentive is paid even when the customer still leaves |
| One-off implementation cost | $38,000 | 320 build hours at $75/hr, plus $8,000 tooling and $6,000 training |
| Outreach capacity | 12,000 contacts/year | 5 agents x 10 contacts/day x 20 days x 12 months |
| Revenue horizon | 12 months | Keeps benefit comparable to ARR; avoids multi-year survival assumptions |

**Dependencies**

- Monthly refresh of customer, billing and service data
- CRM capable of receiving a ranked work queue and recording outcomes
- Retention agent capacity available to work the list
- Power BI Desktop for dashboard authoring; Power BI Service for distribution
- Authority to offer the retention incentive within the assumed cost envelope

## 5. Constraints

- The analysis is built on a single quarterly cross-section. It cannot model *when* a customer
  will churn, only who resembles a churner.
- The dataset contains no campaign history, so the save rate cannot be validated before the
  first production cycle.
- 454 customers joined during the observation window and have censored outcomes. They are
  scored by extrapolation and contribute $182,440 of the $968,105 revenue-at-risk figure;
  excluding them gives $785,665. Both figures are reported.
- Customer contact is subject to marketing consent and contact-frequency rules that sit
  outside this initiative.
