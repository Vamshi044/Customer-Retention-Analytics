# Methodology

Every substantive decision in this project, the alternative that was considered, and why it was
rejected. Anything defensible in an interview has to be a decision someone made for a reason, not
a default that happened to be in the tutorial.

---

## 1. Target definition: three statuses, two classes

`customer_status` has three levels: `Churned` (1,869), `Stayed` (4,720), `Joined` (454).

**Decision.** Train and evaluate on **Churned vs Stayed only**. Score all 7,043, including the
`Joined` cohort.

**Why.** `Joined` customers signed up *during* the observation quarter — mean tenure 1.7 months.
They had only a fraction of the window in which they could have churned, so their outcome is
**censored**, not observed. Labelling them retained treats a censored observation as a confirmed
negative.

That matters more than it sounds because tenure is the strongest continuous signal in the data. 454
guaranteed-negatives at near-zero tenure would push the tenure coefficient toward zero and weaken
the most important relationship in the model — teaching it that very low tenure is *safe*, the
exact inverse of the truth.

**Alternative rejected.** Treat `Joined` as retained (the obvious reading of a
Churned/Not-Churned binary). Rejected on the reasoning above.

**Consequence handled, not hidden.** The 454 are still part of the revenue base a retention
programme must protect, so they are scored. Their scores are flagged
`score_basis = extrapolated_new_customer` because their tenure sits below the range the model was
fitted on, and they contribute **$182,440** of the $968,105 revenue-at-risk figure. The excluding
figure (**$785,665**) is published alongside it.

**Two churn rates, both reported.** 26.54% over the whole base (the convention in most published
analysis of this dataset) and 28.37% over the exposed base. Segment comparisons use the exposed
rate, because new customers are not distributed evenly across segments, so including them dilutes
each segment's rate by a different amount.

---

## 2. Revenue measurement

### Which revenue field

The dataset offers several. `total_revenue` is cumulative lifetime revenue — historical, and a
function of how long a customer has been present. It is the wrong basis for a forward-looking
measure.

**Decision.** Build a forward-looking recurring measure:

```text
monthly_recurring_revenue = effective_monthly_charge + avg_monthly_long_distance
annual_revenue            = monthly_recurring_revenue × 12
```

**Why include long distance.** The data dictionary states `total_revenue` =
`total_charges − refunds + extra data + long distance`, which implies `monthly_charge` *excludes*
long distance. This was verified rather than assumed: recomputing `total_revenue` from its stated
components matches the recorded value with a **maximum absolute difference of 0.0000** across all
7,043 rows (DQ-09). Long distance is therefore genuine recurring revenue that `monthly_charge`
omits, and excluding it would understate exposure.

### The revenue-at-risk definition — the central decision

```text
Expected Annual Revenue at Risk = P(churn) × annual_revenue,  summed over ACTIVE customers only
```

**The alternative, and why it is wrong.** Reporting revenue at risk as the historical revenue of
already-churned customers gives **$3,684,460** here. That number is backward-looking: those
customers are gone and no intervention can recover a dollar of it. Presenting it as "at risk"
overstates the addressable opportunity nearly fourfold and would justify a programme budget the
real opportunity cannot support.

Three quantities, kept separate throughout:

| Measure | Value | Direction | Recoverable |
|---|---|---|---|
| Lifetime revenue billed by churned customers | $3,684,460 | Historical | No |
| Annualised recurring revenue lost to churn | $2,188,962 | Historical | No |
| **Expected revenue at risk** | **$968,105** | **Forward-looking** | **Yes** |

**This is only valid because the probabilities are calibrated.** Multiplying a probability by a
dollar amount produces an expected value only if the probability means what it says. That is why
calibration is measured explicitly (§5) rather than assumed — an uncalibrated model would still
rank customers correctly and still produce a wrong revenue figure.

### Horizon: 12 months

Keeps the benefit comparable to an ARR figure and avoids the discount-rate and survival
assumptions a multi-year CLV model needs. **Conservative on benefit** — a retained customer
plausibly generates revenue for years — and deliberately so, because extending the horizon means
assuming how long saved customers survive, which a single-quarter cross-section cannot support.

---

## 3. Model choice: logistic regression

**Decision.** Logistic regression, unpenalised maximum likelihood, via statsmodels.

**Why not gradient boosting.** It would likely score marginally higher AUC. It could not produce
the sentence the business actually needs: *"customers on a two-year contract have 0.075 times the
churn odds of month-to-month customers, holding everything else constant, with a 95% confidence
interval of 0.052 to 0.107."* Two properties are binding here:

1. **Interpretable coefficients.** The brief is to identify churn drivers, not only to rank
   customers. SHAP values on a tree ensemble approximate local attributions; they do not give a
   population-level odds ratio with a confidence interval.
2. **Calibrated probabilities.** They are multiplied by revenue. Tree ensembles typically need
   post-hoc calibration; logistic regression optimises log-loss and is calibrated by construction.

The simpler model is the *correct* model here, not a compromise — and that is a stronger interview
answer than reaching for the most powerful available algorithm.

**The choice is tested, not asserted.** A cross-validated L2 penalty grid
(C ∈ {0.01 … 10⁶}) finds the unpenalised fit is the best performer at CV AUC **0.91146**. Interpretability
costs nothing here, and `outputs/tables/model_regularisation_comparison.csv` is the evidence.

**Why statsmodels rather than scikit-learn for the fit.** scikit-learn always applies some L2
penalty and does not return standard errors. Penalisation biases coefficients toward zero,
biasing the odds ratios that are the main deliverable. statsmodels gives an unpenalised MLE with
standard errors, p-values and confidence intervals directly. scikit-learn is still used for
cross-validation, splitting and metrics, where it is better suited.

---

## 4. Feature engineering decisions

### The one that changed a headline conclusion

`num_referrals` was initially included as a linear term. That produced an odds ratio of **4.83**
for `married` — implying marriage nearly quintuples churn odds. The bivariate data says the
opposite: married customers churn at **20.2%** against **36.7%** for unmarried.

Investigation found two things:

1. **The relationship is non-monotonic.** Churn by referral band: 36.1% (none) → **41.0% (1–2)** →
   8.3% (3–6) → 1.4% (7+). It rises, then collapses. No single slope can represent that.
2. **The variables are structurally nested.** All **3,641 unmarried customers have exactly zero
   referrals** — referrals exist only among married customers.

Combined, the linear term misfits badly and `married` absorbs the error as a compensating
coefficient. The fix was to band the variable:

| Specification | CV AUC | `married_Yes` odds ratio | p-value |
|---|---|---|---|
| A: `num_referrals` linear (**rejected**) | 0.91167 | **4.830** | 9.7e-44 |
| B: `referral_group` banded (**chosen**) | 0.91146 | 1.543 | 0.077 |

Banding removes the artifact for **0.0002 AUC**. The honest answer emerges: `married` has **no
significant independent association** with churn once advocacy behaviour is accounted for. What
looked like a marriage effect was a referral effect.

Both specifications are refitted on every run into
`outputs/tables/model_specification_comparison.csv`, so the rejected version stays visible rather
than being described in a comment.

**The generalisable lesson:** a coefficient that contradicts the bivariate relationship is a
symptom to investigate, not a "surprising insight" to report.

### Other feature decisions

| Decision | Reason | Alternative rejected |
|---|---|---|
| Cumulative totals excluded | Near-deterministic products of tenure × monthly rate; little independent signal, and they destabilise coefficients | Keeping them. VIF is measured to confirm the exclusion worked |
| `internet_service` dropped | Perfectly implied by `internet_type = 'No internet service'` | Keeping both — creates a perfectly collinear dummy |
| `addon_services` count excluded | Redundant with the six individual add-on flags | Including both — the count is their sum |
| Post-outcome fields excluded | `churn_category` / `churn_reason` exist only for churners, so they are unavailable at scoring time | Using them — target leakage; the model could not be deployed |
| Explicit reference levels | So each odds ratio reads against a deliberate baseline | `drop_first=True` — drops whichever level sorts first, making ratios read against an arbitrary comparison |
| `internet_type` reference = DSL | The business question is fibre vs another paying technology | Reference = no internet service, which conflates "owns internet at all" with "which technology" |

### Multicollinearity

VIF is computed for all 34 features. Six exceed 5.0, the highest being `married_Yes` at 10.1 —
which is *expected*, and is the structural nesting described above rather than an unnoticed
problem. It does not bias predictions; it inflates that coefficient's standard error, which is why
`married` is reported as non-significant rather than as a finding. High-VIF coefficients are
flagged as less precise rather than quietly quoted.

---

## 5. Validation

### Calibration, treated as a first-class requirement

| Risk band | Predicted | Observed | Gap |
|---|---|---|---|
| Very low (0-20%) | 4.24% | 4.94% | +0.70 pp |
| Low (20-40%) | 29.63% | 28.83% | −0.80 pp |
| Medium (40-60%) | 50.39% | 46.43% | −3.95 pp |
| High (60-80%) | 70.74% | 68.96% | −1.78 pp |
| Very high (80-100%) | 87.48% | 90.08% | +2.61 pp |

Brier score **0.1089**. Computed in Python and again independently in SQL
(`sql/04_retention_priority.sql`) — deliberate redundancy, because a reviewer should be able to
verify the property every revenue figure depends on without running any Python.

### Out-of-fold scoring

Every customer used downstream is scored by a model that **never saw them** (5-fold stratified,
out-of-fold AUC 0.9112). In-sample predictions would give training customers optimistically low
risk scores and quietly understate revenue at risk across the whole base.

### No resampling or class weighting

Churn is 28.4% positive in the training population — imbalanced, but well within what logistic
regression handles directly.

**Alternative rejected:** SMOTE or `class_weight='balanced'`. Both raise recall, and both
**distort predicted probabilities**. Since those probabilities are multiplied by revenue,
better recall would be bought at the cost of a wrong revenue figure. The operating point is moved
with a **threshold** instead, which changes the decision rule while leaving the probabilities
intact. This is the single most consequential modelling decision after the choice of algorithm.

### Threshold selection

Reported at 0.50 (precision 70.7%, recall 69.5%) and at the F1-optimal 0.35 (65.6%, 80.8%), with a
full sweep in `outputs/tables/model_threshold_sweep.csv`. Presented as a business trade-off for the
Retention Manager rather than resolved statistically.

---

## 6. Prioritisation

### Ranking rule

```text
Expected Retained Revenue = P(churn) × annual_revenue × save_rate
```

**Why not rank by probability.** It sends the team after customers very likely to leave but barely
worth keeping. **Why not rank by revenue.** It sends them after expensive customers who were never
going to leave. Expected value is the only ranking that respects both, and the effect is visible:
the save list averages **0.498** churn probability against **0.175** for the active base, and
**$1,217** annual revenue against a **$1,041** median. It selects on both dimensions.

### Inclusion rule — economic, not arbitrary

A customer enters the list only when expected retained revenue exceeds the **$57.50** cost of
contacting them. Below that line, contacting destroys value.

**The list length is therefore an output of the analysis, not an input:** 1,321 customers. That is
the difference between "we chose to contact the top 1,000" and "1,321 customers are worth
contacting under these economics" — and it is why the list shortens automatically to 584 if the
save rate turns out to be 10%.

### Segmentation cut points

- **Risk axis:** the model's operating threshold, so segmentation and the FR-01 alerting rule
  always agree.
- **Value axis:** the **median annualised revenue of the active base** ($1,040.52), computed at run
  time. "High value" therefore always means "above the typical active customer" for whatever
  population the pipeline runs against, rather than a hard-coded figure that silently ages.

**Why not k-means.** It was considered and rejected. Clusters on these features would not align
with the two axes the business acts on, would shift between runs, and would need explaining before
they could be used. A 2×2 on risk and value is directly actionable and needs no explanation — which
matters more than sophistication for a segmentation whose entire purpose is to route customers to a
treatment.

---

## 7. Business case

**Time model.** One annual cycle over the current active base: a one-off implementation cost plus a
variable cost per contacted customer, against expected retained revenue over 12 months. Payback
divides the one-off cost by the **monthly net operating benefit**, so the recurring campaign cost
is already netted off.

**Conservative choices, made deliberately:**

| Choice | Conservative direction |
|---|---|
| Incentive charged on **every** contact, not only successful saves | Overstates cost by ~$57,800 at a 25% save rate |
| 12-month horizon | Ignores all revenue beyond year one |
| Revenue assumed unchanged by the intervention | A retention discount would reduce protected revenue — flagged as a limitation rather than modelled favourably |

**The break-even framing.** Rather than defending a 25% save rate that this dataset cannot
validate, the analysis solves for the rate at which the programme covers its full cost:
**13.6%**. Solved by bisection, because the list length itself changes with the save rate, so
there is no closed form.

That is the honest way to present an assumption-driven case. It replaces *"trust this
assumption"* with *"here is the bar the campaign must clear"* — a claim that does not depend on
assuming the answer.

---

## 8. Reproducibility

| Mechanism | Purpose |
|---|---|
| All randomness seeded (`RANDOM_STATE = 42`) | Identical results on every run |
| Input validated on rows, columns and SHA-256 | Aborts rather than silently producing different numbers |
| Every assumption in `src/config.py` | One place to change; the whole project including the business case markdown regenerates |
| `outputs/metrics.json` register | Single source of truth; documentation quotes only values that exist in it |
| Generated documents carry "do not edit by hand" | Prevents drift between the analysis and its write-up |
| 57 regression tests | Assert the invariants the documentation depends on |

Two documents that quote numbers — `business_analysis/business_case.md` and
`docs/data_dictionary.md` — are **generated from the analysis**, not written by hand, precisely
because hand-transcribed figures drift.

---

## 9. What this methodology cannot do

Stated because these are the limits a reviewer should hold the work to:

- **No causal claims.** One observational cross-section, no randomised intervention. Every
  driver is an association. The protective service effects (tech support 15.5% vs 44.5%) are
  **upper bounds** inflated by self-selection, not effect estimates.
- **No timing.** The model identifies who *resembles* a churner, not *when* they will leave.
  Survival analysis (Cox proportional hazards) would answer that and is the top future improvement.
- **No uplift.** "Who will churn" is not the same question as "whose behaviour will an
  intervention change". Uplift modelling requires the holdout data FR-11 would generate.
- **Unverified save rate.** No campaign history exists in the data. Break-even is published so the
  case does not rest on trusting a number that cannot be checked.
- **Fictional data.** A real deployment would need consent rules, contact-frequency caps and drift
  monitoring on live data.
