# Interview Preparation

Answers to the questions this project will actually be asked. Each is written to be *said out
loud* — short enough to deliver, with the supporting number attached.

Use this to learn the project, not to recite it. Anything here you cannot explain in your own words
is something to go and understand in the code first.

---

## The 45-second summary

> I analysed 7,043 telecom customers to find out how much recurring revenue was genuinely at risk
> from churn and which customers a retention team should contact first.
>
> The churn rate was 26.5%, and the customers leaving were paying *more* than the ones staying. I
> built a logistic regression model — ROC-AUC 0.91 — and used its calibrated probabilities to
> quantify expected revenue at risk at **$968,000**, which is 18.5% of the active revenue base.
>
> The important part is that the obvious way to measure this gives $3.68 million, because it totals
> the historical revenue of customers who have already left. That money is gone; it isn't at risk.
> Correcting the definition changed the size of the opportunity nearly fourfold.
>
> I then built a save list of 1,321 customers ranked by expected retained revenue, which covers 81%
> of the total exposure, and a business case showing $82,000 net benefit with a 3.8-month payback —
> plus the break-even save rate of 13.6%, which is the number I'd actually ask a business to commit
> to, because the 25% save rate is an assumption I couldn't validate from the data.

---

## Model questions

### Why logistic regression and not XGBoost?

> Because the brief needed two things a tree ensemble doesn't give directly: interpretable
> coefficients and calibrated probabilities.
>
> The business didn't just want a ranking, it wanted to know *what* drives churn. Logistic
> regression gives me "a two-year contract carries 0.075 times the churn odds of month-to-month,
> confidence interval 0.052 to 0.107" — a sentence a retention manager can act on.
>
> The second reason matters more. I multiply the predicted probability by annual revenue to get
> expected revenue at risk. That's only valid if the probability means what it says. Logistic
> regression optimises log-loss so it's calibrated by construction; tree ensembles usually need
> post-hoc calibration.
>
> And I tested it rather than assuming — I cross-validated an L2 penalty grid and the unpenalised
> fit was the best performer at 0.911 AUC. Interpretability cost me nothing.

**If pushed — "but would XGBoost beat it?"**

> Probably, by a small margin — on this dataset I'd expect one to three AUC points. I'd genuinely
> like to quantify it, and it's in my future-improvements list as a benchmark. But I'd still deploy
> the logistic model, because a two-point AUC gain doesn't compensate for losing the odds ratios
> and the calibration that the revenue figure depends on.

### How do you know the model is calibrated?

> Two ways. The Brier score is 0.109, and I bucketed the hold-out predictions into deciles and
> compared predicted against observed churn rates. The largest gap across five risk bands was 3.95
> percentage points — in the 40-60% band, where predicted was 50.4% and observed 46.4%.
>
> I also reimplemented that check in SQL, so anyone can verify it against the database without
> running my Python. That felt worth the redundancy because every revenue number in the project
> depends on it.

### Why didn't you balance the classes?

> This is the decision I'd most want to defend. Churn is 28% positive, which logistic regression
> handles fine.
>
> SMOTE or class weighting would have raised recall — and distorted the predicted probabilities.
> Since I multiply those probabilities by revenue, better recall would have bought me a *wrong
> revenue figure*. So I left the probabilities alone and moved the operating point with a threshold
> instead. That changes the decision rule without touching the probabilities.
>
> If I only needed a ranking, class weighting would have been fine. Because I needed expected
> values, it wasn't.

### Your `married` coefficient was 4.83. Explain that.

*(This is the strongest story in the project. Know it cold.)*

> That was a bug I caught, and the answer is interesting.
>
> The model was saying married customers had almost five times the churn odds. But the raw data says
> the opposite — married customers churn at 20.2% against 36.7% for unmarried. When a coefficient
> contradicts the bivariate relationship, something's wrong with the specification, not with the
> data.
>
> Two things were going on. Referral counts are non-monotonic in churn — 36% at zero referrals, but
> **41% at one-to-two**, then 8% at three-to-six and 1.4% at seven-plus. It rises then collapses, and
> a single linear slope can't fit that. And separately, all 3,641 unmarried customers have exactly
> zero referrals, so the two variables are structurally nested.
>
> The linear referral term misfitted, and `married` absorbed the error as a compensating
> coefficient. I banded referrals instead, and it cost 0.0002 AUC. `married` dropped to 1.54 with a
> p-value of 0.077 — not significant.
>
> So the honest finding is that marriage has no independent association with churn once you account
> for advocacy behaviour. What looked like a marriage effect was a referral effect. I keep both
> specifications in the repo so the rejected one stays visible.

### Why exclude the 454 "Joined" customers?

> Their outcome is censored. They signed up during the observation quarter — average tenure 1.7
> months — so they hadn't had a realistic opportunity to churn yet.
>
> Labelling them as retained would treat a censored observation as a confirmed negative, and that
> matters here because tenure is my strongest continuous driver. 454 guaranteed-negatives at
> near-zero tenure would drag the tenure coefficient toward zero and teach the model that very low
> tenure is *safe* — the exact opposite of the truth.
>
> But they're still revenue I'd want to protect, so I score them and flag them as extrapolations.
> They contribute $182,000 of the $968,000, and I publish the figure excluding them — $786,000 — so
> the effect of that choice is visible rather than buried.

---

## Revenue-at-risk questions

### How did you calculate revenue at risk?

> Churn probability times annualised recurring revenue, summed over customers who are **still
> active**. That gives $968,105, which is 18.5% of the active revenue base.
>
> Annualised recurring revenue is monthly charge plus average long-distance spend, times twelve. I
> added long distance because the data dictionary implies monthly charge excludes it — and I verified
> that by recomputing total revenue from its stated components; it matched to within 0.0000 across
> all 7,043 rows.

### Why not just use the revenue of the customers who churned?

*(The single most important answer in the project.)*

> Because that's backward-looking. It gives $3.68 million, and it's the number I'd have reported if
> I hadn't thought about it — it's the total historical revenue of customers who have already left.
>
> Those customers are gone. No retention programme recovers a dollar of it. Calling it "at risk"
> overstates the addressable opportunity nearly fourfold, and you'd size a programme budget against
> money you can't influence.
>
> So I report three separate figures and never combine them: $3.68M lifetime revenue billed by
> churned customers, $2.19M annualised run-rate lost, and $968K genuinely at risk going forward.
> Only the last one is a target.

### Isn't $968K just a smaller, less impressive number?

> It's a *correct* number, and it's the one that survives scrutiny. If I presented $3.68M to a CFO
> and they asked "so if the programme works perfectly, we recover that?" — the answer would be no,
> and the whole case would collapse.
>
> And the $968K is still concentrated enough to act on: 663 high-risk customers, 12.8% of the base,
> carry 52.7% of it. 428 customers who are both high-risk and high-value carry 41.3%. That's a
> targetable opportunity, which a bigger unrecoverable number isn't.

---

## Prioritisation questions

### How did you decide who to contact first?

> Expected retained revenue: churn probability times annual revenue times the save rate.
>
> The reason it isn't just probability is that ranking on probability alone sends the team after
> customers who are very likely to leave but barely worth keeping. Ranking on revenue alone sends
> them after expensive customers who were never going to leave. Expected value respects both — and
> you can see it working: my save list averages 0.50 churn probability against 0.17 for the active
> base, and $1,217 annual revenue against a $1,041 median. It's selecting on both dimensions.

### Why 1,321 customers? Where did that number come from?

> It's an output, not a choice. A customer goes on the list only if their expected retained revenue
> exceeds the $57.50 it costs to contact them — below that line, contacting them destroys value.
> 1,321 customers clear it.
>
> That's a deliberate difference from "we decided to contact the top thousand". And it self-corrects:
> if the save rate turns out to be 10% rather than 25%, the list automatically shortens to 584,
> because fewer customers are worth contacting.

### How did you set the value threshold for "high value"?

> The median annualised revenue of the active base, $1,040, computed at run time rather than
> hard-coded. So "high value" always means "above the typical active customer" for whatever
> population I run it against, instead of a number that silently goes stale.

### Why a 2×2 and not clustering?

> I considered k-means and rejected it. Clusters on these features wouldn't line up with the two
> axes the business actually acts on — risk and value — they'd shift between runs, and they'd need
> explaining before anyone could use them.
>
> The whole purpose of this segmentation is to route a customer to a treatment. A 2×2 on risk and
> value does that and needs no explanation. Sophistication would have made it worse.

---

## Business case questions

### Where does the 25% save rate come from?

*(Answer this honestly. It's a test of intellectual honesty, and the honest answer is stronger.)*

> It's an assumption, and I can't validate it from this dataset — there's no campaign history in the
> data, so nothing records who was contacted or what happened. It's unobservable in principle here,
> not just unmeasured. 25% sits in the middle of the range published for proactive telecom retention
> campaigns, but that's context, not evidence.
>
> So rather than defend it, I solved for the number that doesn't depend on assuming the answer: the
> programme breaks even at a **13.6% save rate**. That's what I'd put in front of a business. The 25%
> planning value gives a 1.8× margin of safety against it.
>
> And I'd run the first cycle against a randomised holdout specifically to measure the real rate —
> that's a functional requirement, not an afterthought, because it's what turns the assumption into a
> measured metric.

### Walk me through the payback calculation.

> $38,000 of one-off cost — build, integration, training — divided by $10,000 of monthly net
> operating benefit, which is the $195,953 expected retained revenue minus the $75,958 variable
> campaign cost, spread over twelve months. That's 3.8 months.
>
> The recurring cost is netted off before dividing, so it's answering "how long until the build pays
> for itself", not a gross figure.

### Is your business case optimistic?

> I made three conservative choices deliberately.
>
> I charge the $50 retention incentive against *every* contacted customer, not just the ones who
> stay. That overstates cost by about $58,000 at a 25% save rate. Charging it only on saves would
> roughly triple the net benefit, but it needs an extra assumption about offer take-up, and I didn't
> want to make the case look better by assuming the cheaper path.
>
> I capped the benefit horizon at twelve months, so I'm ignoring all revenue from a saved customer
> beyond year one.
>
> And there's one place I'm *not* conservative, which I flag as a limitation: I assume the retention
> offer doesn't reduce the revenue I'm protecting. In reality a discount does exactly that. I don't
> model it, and I say so.

---

## Data and process questions

### What data quality problems did you find?

> Three that actually changed numbers, and none of them shows up in a null count.
>
> The `Offer` column stores the literal string `"None"` for 3,877 customers, meaning they accepted no
> offer. `"None"` is in pandas' default NA list, so a normal `read_csv` turns 55% of that column into
> nulls and any offer analysis silently drops most of the base. I load with
> `keep_default_na=False`.
>
> 120 customers have a *negative* monthly charge — billing credits. Annualise those and they reduce
> revenue at risk, as though they were paying the company to leave. I repaired them using
> total charges divided by tenure, so it's their own billed rate rather than a population guess, and
> I flag every repaired row.
>
> And the censored-joiner issue, which is really a study-design problem rather than a data defect.

### Any finding that contradicted the obvious reading?

> Yes — offer performance. On raw churn rates Offer A looks like the best offer, 6.7% churn, and
> Offer E the worst at 67.6%. But the correlation between an offer's average customer tenure and its
> churn rate is **−0.86**. Offer A holders average 70 months of tenure; Offer E holders average 4.
>
> So the ranking is mostly measuring *who accepted each offer*, not what the offer did. Once you
> control for tenure, Offer A is associated with *higher* churn odds.
>
> I'm careful about that one though — the estimate rests on very little independent variation, so I
> wouldn't recommend withdrawing Offer A on the strength of it. My recommendation is to re-measure
> offer performance with tenure controlled by design before anyone makes an offer decision.

### What would you do differently with more time?

> Three things, in order.
>
> Survival analysis — Cox proportional hazards — because my model tells you *who* resembles a
> churner but not *when*. Timing is what would let a retention team intervene at the right moment
> rather than just contacting a list monthly.
>
> Uplift modelling, once holdout data exists. "Who will churn" and "whose behaviour will an
> intervention change" are different questions, and the second is the one a campaign actually needs.
> Some of my highest-probability customers are probably unsaveable.
>
> And I'd model the discount cost endogenously, so protected revenue is net of the incentive rather
> than assumed unchanged.

### What's the weakest part of this project?

*(Have a real answer. "Nothing" reads as not understanding it.)*

> The save rate. Everything downstream of it — the $196,000 retained revenue, the net benefit, the
> payback — scales with a number I couldn't measure. Publishing the break-even rate is the best
> mitigation I had, but it's a mitigation, not a fix.
>
> Second would be that it's a single cross-section, so there's no timing and no trend features.
> Payment lateness or a usage decline would almost certainly be strong predictors and would give
> more lead time, and I have neither.

---

## Curveballs

**"Your model has 70% precision. Isn't that bad?"**
> It means roughly three in ten contacts go to someone who wasn't going to leave. That's expected and
> it's priced into the business case — the economics still work because the contact cost is $57.50
> against an average expected retained revenue well above it. The real risk isn't the arithmetic,
> it's that agents lose faith in the list. So I flagged communicating that number to agents before
> go-live as the top change-management risk.

**"Could you have got a higher AUC?"**
> Probably a little, with a tree ensemble. But 0.91 is already high, and past a point the constraint
> isn't model accuracy — it's whether the intervention works, which is the save rate, and no model
> improves that.

**"How do you know contract type causes lower churn? Maybe loyal customers just choose long
contracts."**
> You're right, and I can't rule that out — it's selection, and my data is observational. That's why
> I write "associated with" throughout. Two-year contracts have 0.075 times the odds *holding the
> other attributes constant*, but the customers who choose them may differ in ways I don't observe.
> The way to settle it is a randomised contract-conversion offer, which is what I'd recommend before
> committing large spend to that lever.

**"What if the data were wrong?"**
> The pipeline validates row count, column count and a SHA-256 checksum before it does anything, and
> aborts if any of them fails. That's deliberate — the failure mode I care about is not a crash, it's
> a changed input silently producing different numbers that I then quote.

**"Explain revenue at risk to a non-technical executive."**
> For each customer still with us, I estimate the chance they'll leave and multiply it by what they
> pay us in a year. Add that up and you get $968,000 — the revenue we should expect to lose over the
> next twelve months if we do nothing. It's separate from the $2.2 million we've already lost, which
> we can't get back.

---

## Know your numbers

| | |
|---|---|
| Customers · churn rate | 7,043 · 26.54% (28.37% exposed) |
| Active base · annual revenue | 5,174 · $5,224,793 |
| **Revenue at risk** | **$968,105** (18.5% of active base) |
| Revenue already lost (annualised) | $2,188,962 |
| High-risk · share of risk | 663 (12.8%) · 52.7% |
| High risk + high value · share | 428 (8.3%) · 41.3% |
| ROC-AUC · Brier | 0.9083 · 0.1089 |
| Precision · recall @ 0.50 | 70.7% · 69.5% |
| Save list · coverage | 1,321 · 81.0% of risk |
| Cost · net benefit · payback | $113,958 · $81,996 · 3.8 months |
| **Break-even save rate** | **13.6%** (vs 25% assumed) |
| Strongest protective driver | 7+ referrals, OR 0.046 |
| Strongest actionable driver | Two-year contract, OR 0.075 |

If you remember only three: **$968,105 at risk**, **1,321 customers prioritised**, **13.6%
break-even**.
