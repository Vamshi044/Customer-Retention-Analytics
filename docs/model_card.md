# Model Card — Customer Churn Risk Model

| | |
|---|---|
| **Model** | Customer churn risk classifier |
| **Type** | Logistic regression, unpenalised maximum likelihood (statsmodels `Logit`) |
| **Version** | 1.0 |
| **Owner** | Data / ML team (see `business_analysis/raci.md`) |
| **Training data** | IBM Telco customer churn, Q2 2022 California extract |
| **Reproduce** | `python src/churn_model.py` |

---

## 1. Intended use

**Primary use.** Score active customers each month for churn probability, so that expected revenue
at risk can be quantified and a prioritised retention contact list produced.

**Secondary use.** Quantify which customer characteristics are associated with churn, as odds
ratios with confidence intervals, to inform retention strategy.

**Users.** Retention Manager (operational), Chief Revenue Officer and Finance (exposure and
business case), Marketing (segment and offer design).

### Out of scope

| Not for | Why |
|---|---|
| Predicting **when** a customer will churn | Trained on a single cross-section; carries no timing information. Survival analysis would be required |
| Estimating the **causal effect** of an intervention | Observational data with no randomised treatment. See §6 |
| Automated action without human review | Precision is 70.7%; roughly three in ten flagged customers would not have churned |
| Pricing, credit or eligibility decisions | Never validated for those purposes, and using a churn model to set prices would be inappropriate |
| Individual performance management | Scores describe customers, not agents |

---

## 2. Model details

**Algorithm.** Binary logistic regression fitted by unpenalised maximum likelihood.

**Why this algorithm.** The business question requires interpretable coefficients *and* calibrated
probabilities — the latter because predicted probabilities are multiplied by revenue to produce
expected values. A gradient-boosted tree would likely score marginally higher AUC while providing
neither property directly. The choice was tested rather than assumed: a cross-validated L2 penalty
grid found the unpenalised fit best at CV AUC 0.91146, so interpretability costs nothing here.

**Features.** 34 model columns from 6 numeric and 18 categorical source fields. Categorical
features are one-hot encoded against explicit reference levels
(`docs/data_dictionary.md` §4) so each odds ratio reads against a deliberate baseline.

**Not used as features:** `churn_category`, `churn_reason`, `customer_status` (post-outcome —
would leak the target); cumulative revenue totals (near-deterministic in tenure × rate);
`internet_service` (perfectly collinear with `internet_type`); identifiers and geography;
`num_referrals` as a raw count (enters banded — see §5).

**Training population.** 6,589 customers (1,869 churned, 28.37%) — `Churned` versus `Stayed`.
The 454 `Joined` customers are excluded from training because their outcome window is censored.

**Preprocessing.** No scaling (unnecessary for an unpenalised fit and it would make coefficients
harder to read); no resampling or class weighting.

**Hyperparameters.** `C = 1e6` (effectively unpenalised), `max_iter = 5000`,
`random_state = 42`, 5-fold stratified cross-validation, 80/20 stratified hold-out.

---

## 3. Performance

Hold-out set: 1,318 customers, stratified, never used in fitting.

| Metric | Value |
|---|---|
| ROC-AUC | **0.9083** |
| Out-of-fold ROC-AUC (all 6,589) | 0.9112 |
| PR-AUC (average precision) | 0.8047 |
| **Brier score** | **0.1089** |
| Log loss | 0.3399 |
| Accuracy @ 0.50 | 83.16% |
| Precision @ 0.50 | 70.65% |
| Recall @ 0.50 | 69.52% |
| F1 @ 0.50 | 0.7008 |
| F1-optimal threshold | 0.35 → precision 65.65%, recall 80.75%, F1 0.7242 |

**Confusion matrix at 0.50** (n = 1,318):

| | Predicted retained | Predicted churn |
|---|---|---|
| **Actually retained** | 836 | 108 |
| **Actually churned** | 114 | 260 |

Base rate is 28.4%, so accuracy of 83.2% is meaningfully above the 71.6% a
predict-everyone-stays baseline would achieve — but accuracy is the wrong headline metric on
imbalanced data and is reported only for completeness.

### Calibration

The property the revenue figures depend on. Predicted versus observed churn by risk band:

| Risk band | Customers | Predicted | Observed | Gap |
|---|---|---|---|---|
| Very low (0-20%) | 3,701 | 4.24% | 4.94% | +0.70 pp |
| Low (20-40%) | 784 | 29.63% | 28.83% | −0.80 pp |
| Medium (40-60%) | 631 | 50.39% | 46.43% | −3.95 pp |
| High (60-80%) | 757 | 70.74% | 68.96% | −1.78 pp |
| Very high (80-100%) | 716 | 87.48% | 90.08% | +2.61 pp |

Maximum gap 3.95 pp, well inside the 10 pp tolerance set by FR-12. Verified independently in SQL
so it can be checked without running Python.

---

## 4. Key drivers

Odds ratios with 95% confidence intervals; 23 of 34 features significant at p < 0.05. Numeric
features are reported on business-meaningful increments.

| Direction | Driver | Odds ratio | 95% CI |
|---|---|---|---|
| **Protective** | 7+ referrals (vs none) | 0.046 | 0.022–0.098 |
| | Two-year contract (vs month-to-month) | 0.075 | 0.052–0.107 |
| | One-year contract (vs month-to-month) | 0.257 | 0.205–0.322 |
| | 3–6 referrals (vs none) | 0.310 | 0.181–0.531 |
| | Number of dependents (per dependent) | 0.529 | 0.468–0.599 |
| | Tenure (per +12 months) | 0.624 | 0.579–0.672 |
| | Premium tech support | 0.647 | 0.532–0.786 |
| | Online security | 0.662 | 0.546–0.802 |
| **Risk-increasing** | Offer A (vs no offer) ⚠ | 3.249 | 1.994–5.296 |
| | Mailed check (vs credit card) | 2.534 | 1.823–3.524 |
| | 1–2 referrals (vs none) | 2.065 | 1.264–3.374 |
| | Offer E (vs no offer) | 1.675 | 1.307–2.147 |
| | Fibre optic (vs DSL) | 1.445 | 1.085–1.924 |
| | Bank withdrawal (vs credit card) | 1.443 | 1.214–1.715 |
| | Paperless billing | 1.294 | 1.092–1.535 |
| | Monthly charge (per +$10) | 1.142 | 1.059–1.231 |
| **No association** | Gender (female vs male) | 1.000 | 0.861–1.162 |

⚠ **Offer A should not be acted on from this coefficient.** Offers are almost perfectly ordered by
their holders' tenure (correlation −0.86); Offer A holders average 70.0 months against 4.3 for
Offer E. The estimate rests on little independent variation. Offer performance needs re-measuring
with tenure controlled by design, not inferred from this model.

---

## 5. Known quirks a reviewer should be told about

**`married` looks harmless now, and that is the point.** With `num_referrals` as a linear term the
model reported `married` at odds ratio **4.83** — implying marriage nearly quintuples churn odds,
against a bivariate reality of 20.2% versus 36.7%. The cause: referral counts are non-monotonic in
churn (36.1% → 41.0% → 8.3% → 1.4%) *and* structurally nested inside marital status (all 3,641
unmarried customers have exactly zero referrals). The linear term misfits, and `married` absorbed
the error. Banding referrals removes the artifact for 0.0002 AUC, and `married` becomes
non-significant (1.54, p = 0.077). Both fits are regenerated every run into
`outputs/tables/model_specification_comparison.csv`.

**Six features exceed VIF 5.0**, highest `married_Yes` at 10.1. This is the same structural nesting,
and it is why `married` is reported as imprecise rather than as a finding. Collinearity does not
bias predictions; it inflates standard errors.

**454 customers are scored by extrapolation** beyond the fitted tenure range, flagged
`score_basis = extrapolated_new_customer`. They contribute $182,440 of the $968,105 revenue at
risk; the excluding figure of $785,665 is published alongside.

---

## 6. Limitations

| Limitation | Consequence |
|---|---|
| **Single cross-section** | No timing information. Identifies who resembles a churner, not when they will act |
| **Association, not causation** | No randomised intervention. Protective service effects are upper bounds inflated by self-selection: customers who buy tech support differ systematically from those who do not |
| **Not an uplift model** | Predicts who will churn, not whose behaviour an intervention would change. The two are different, and the second is what a campaign actually needs |
| **Intervention effects unmodelled** | The expected-value arithmetic assumes revenue is unchanged by the retention offer. A discount reduces the very revenue being protected |
| **Fictional training data** | Coefficients should not be transferred to a real customer base without refitting |
| **Snapshot features only** | No behavioural trend data (usage decline, complaint history, payment lateness), which would likely improve both accuracy and lead time |
| **No fairness audit** | Gender shows no association (OR 1.000) and age does (1.155 per decade). Age-based targeting has not been reviewed for regulatory or ethical acceptability and should be before deployment |

---

## 7. Ethical and operational considerations

**Roughly three in ten flagged customers would not have churned.** At 0.50, precision is 70.7%.
Those customers receive an unsolicited retention call and possibly a discount they did not need.
This is priced into the business case, but it has a customer-experience cost the model cannot see,
and it must be communicated to agents before go-live or they will conclude the list is unreliable.

**Age is a significant driver** (1.155 per decade). Using it to target retention spend differently
by age warrants a deliberate policy decision, not silent implementation.

**Gender must not be used for segmentation.** The odds ratio is 1.000 (95% CI 0.861–1.162) —
there is no signal, so segmenting on it would add reputational risk for no analytical gain.

**Scores are commercially sensitive.** The save list carries customer identifiers, revenue and risk
scores. Access should be restricted to the retention and analytics functions.

---

## 8. Monitoring and maintenance

| Check | Frequency | Threshold | Owner |
|---|---|---|---|
| Calibration by risk band (FR-12) | Monthly | Alert if any band's gap > 10 pp | Data/ML |
| Discrimination (ROC-AUC) | Quarterly | Investigate below 0.85 | Data/ML |
| Feature distribution drift | Quarterly | Investigate material shifts | Data/ML |
| Realised save rate vs holdout | Quarterly | Escalate below 13.6% break-even | Retention Manager |
| Full retrain and revalidation | Half-yearly | — | Data/ML |

**Retirement.** The model should be retired or rebuilt if the calibration alert fires for two
consecutive cycles, if AUC falls below 0.85, or if the product or pricing structure changes enough
that the contract and service features no longer mean what they meant at training time.

---

## 9. Reproducibility

```bash
python src/churn_model.py
```

Deterministic: `RANDOM_STATE = 42` seeds the split and the folds. Input is validated on row count,
column count and SHA-256 before fitting, so a changed extract fails loudly rather than silently
producing different coefficients. Fitted coefficients are written to
`outputs/models/logistic_regression_coefficients.csv`.
