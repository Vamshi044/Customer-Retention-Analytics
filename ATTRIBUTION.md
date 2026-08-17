# Attribution and Provenance

This file exists so that anyone reading this repository — a recruiter, an interviewer, or the
author of the work it builds on — can see exactly what was inherited and what was built here.
It is deliberately specific.

---

## 1. Dataset

**IBM Telco customer churn**, Q2 2022 California extract (7,043 customers, 38 columns), as
distributed by **Maven Analytics**.

| File | SHA-256 |
|---|---|
| `telecom_customer_churn.csv` | `9309f4308b9111da3604c1b13c337de40fd2de16c9dd75904f3b0d2bf5b5beed` |
| `telecom_data_dictionary.csv` | `c54e0d89a371e43b12e80da5798990926af49dc702278076f19852a271d9afce` |
| `telecom_zipcode_population.csv` | `adea1be4e6fe0d01f3c633b71a584a6439c49a7af1fedbab336415c47fcfc709` |

The data is fictional, published for training and portfolio use. The company name used in any
narrative framing is fictional and does not refer to a real telecommunications provider. The
raw files are committed unmodified; all cleaning happens in code so the transformation is
auditable.

## 2. Baseline repository

This project began from:

> **NovaTel Customer Retention & Revenue Intelligence**
> https://github.com/shivammahawar123/NovaTel-Customer-Retention-Revenue-Intelligence
> Author: Shivam Mahawar

That repository contained a SQL-and-Power-BI descriptive analytics project: five SQL analysis
files, five Jupyter notebooks covering audit, cleaning, modelling and KPI framing, a Power BI
`.pbix` with four dashboard pages, and supporting markdown reports.

**Licence status:** at the time of cloning, the upstream repository contained **no licence
file**. No explicit permission to reuse, modify or redistribute its code or creative assets was
granted. That constrained how it could be used here, and the approach below reflects that
constraint rather than working around it.

### What was inherited

| Inherited | How it is used here |
|---|---|
| The dataset (three raw CSVs) | Committed unmodified. Independently licensed by its publisher, not by the baseline repository. |
| The problem framing — telecom churn as a retention and revenue-intelligence question | Retained as the domain and narrative frame. |
| The analytical agenda — customer profile, churn breakdowns, revenue analysis, loyalty and product angles | Retained as the set of questions worth asking, and extended. |
| Verified factual findings (churn rate 26.54%; month-to-month is the highest-risk contract; fibre is the highest-risk technology; competitor switching is the largest churn category) | Independently reproduced from the raw data before being used. Each was confirmed to be a correct reading of the data. |

### What was **not** carried forward, and why

| Not carried forward | Reason |
|---|---|
| The five original Jupyter notebooks | Replaced by an eight-stage scripted pipeline in `src/`. With no licence granting reuse, and with the notebooks superseded by the new pipeline, carrying them would have meant redistributing someone else's code without permission and duplicating functionality. |
| The five original SQL files | The SQL here was written from scratch against a new snake_case schema, with new queries (window functions, NTILE concentration analysis, calibration validation) and corrected definitions. The *questions* were influenced by the baseline; the code is not derived from it. |
| The `.pbix` file and the five dashboard screenshots | These are another author's creative output. Presenting them in a portfolio repository — where a reader would reasonably assume the repository owner built them — would misrepresent authorship. Replaced by a complete build specification, a generated data layer and DAX definitions, so the dashboard is authored by whoever uses this repository and is genuinely theirs. |
| The original README | Rewritten. |

## 3. What was built here

Everything in the following directories is original work written for this project:

```text
src/                  8-stage reproducible pipeline (config, data quality, SQL loading,
                      EDA, logistic regression, revenue risk, business case, exports)
sql/                  4 SQL analysis files (36 named queries) + Python runner
business_analysis/    8 business analysis documents
dashboard/            Power BI specification, DAX measures, generated data layer
docs/                 assumptions, data dictionary, methodology, model card, interview prep
tests/                pipeline regression tests
```

### Substantive additions absent from the baseline

The baseline was descriptive analytics. It contained no predictive model, and therefore none of
the analysis that depends on one.

| Addition | Detail |
|---|---|
| **Churn prediction model** | Logistic regression (unpenalised MLE, statsmodels), hold-out ROC-AUC 0.9083, PR-AUC 0.8047, out-of-fold AUC 0.9112 |
| **Calibration validation** | Brier score 0.1089, calibration curve by decile, and an independent SQL calibration check — necessary because the probabilities are used as expected values against revenue |
| **Churn driver quantification** | Odds ratios for 34 features with 95% confidence intervals and p-values; 23 significant at the 5% level |
| **Corrected revenue-at-risk definition** | Forward-looking expected loss over the active base ($968,105), reported separately from revenue already lost ($2,188,962 annualised) |
| **Risk/value segmentation** | Four quadrants using a data-derived value threshold (active-base median, $1,040.52) |
| **Prioritised save list** | 1,321 customers ranked by expected retained revenue, with an economic inclusion threshold and a capacity constraint |
| **Business case** | Cost $113,958, net benefit $81,996, payback 3.8 months, and a computed break-even save rate of 13.6% |
| **Full business analysis layer** | Business problem, gap analysis, 14 functional requirements, RACI, 14 acceptance criteria, 18 UAT cases, change impact |
| **Reproducible pipeline** | Single-command execution, seeded randomness, checksum-validated input, metrics register |

### Analytical corrections made to the baseline's conclusions

Three findings here contradict or materially qualify the baseline. Each is reproducible from the
code in this repository.

1. **"Revenue at risk = $3.68M" was the historical revenue of customers who had already
   churned.** That figure is backward-looking and unrecoverable. The forward-looking expected
   loss over the still-active base is **$968,105**. The baseline's arithmetic was correct; the
   label was not, and the difference matters because it is the number a retention business case
   would be sized against.

2. **"Offer A is the best-performing offer" is largely a tenure artefact.** The correlation
   between an offer's average customer tenure and its churn rate is **-0.86**; Offer A holders
   average 70.0 months of tenure against 4.3 for Offer E. Holding tenure and other attributes
   constant, Offer A is associated with *higher* churn odds (odds ratio 3.25, 95% CI 1.99–5.30).

3. **Two data quality defects were not caught by the baseline's audit.** 120 customers carry a
   *negative* monthly charge, which would depress any annualised revenue figure; and the
   `Offer` column stores the literal string `"None"` for 3,877 customers, which pandas' default
   NA handling silently converts to null, making a real category look like 55% missing data.

None of this is a criticism of the baseline as a descriptive BI project, which reproduces its
figures accurately. The corrections are what became visible once a multivariate model and a
forward-looking revenue definition were added.

## 4. Licence

The original work in this repository is released under the MIT Licence (see `LICENSE`).

That licence covers **only** the code and documentation authored here. It does not extend to:

- the dataset, which remains subject to its publisher's terms;
- any part of the upstream NovaTel repository, which carries no licence and whose author retains
  all rights.

## 5. How to describe this project honestly

Suggested framing for a CV, portfolio or interview:

> Built an end-to-end customer retention analytics and revenue intelligence project on the IBM
> Telco churn dataset, starting from a public descriptive-BI repository as a reference point and
> extending it with a calibrated logistic regression churn model, a corrected forward-looking
> revenue-at-risk framework, an expected-value retention prioritisation model, and a full
> business analysis layer.

What should **not** be claimed:

- that the dataset was collected or created here;
- that the project was built with no reference to prior work;
- that the Power BI `.pbix` exists in this repository (it does not — a specification does);
- that the save rate, and therefore the projected retained revenue, has been empirically
  validated. It is a documented planning assumption, and the break-even value is published
  precisely so the assumption does not have to be taken on trust.
