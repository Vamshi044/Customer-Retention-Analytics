# Data

## Source

**IBM Telco customer churn**, Q2 2022 California extract, as distributed by
**Maven Analytics**.

The data is fictional and published for training and portfolio use. It describes 7,043
residential telecommunications customers in California at the end of a single fiscal quarter,
covering demographics, subscribed services, billing, contract terms, referral behaviour, and —
for customers who left — a stated churn reason.

## Files in `raw/` (committed, unmodified)

| File | Rows | Description |
|---|---|---|
| `telecom_customer_churn.csv` | 7,043 | One row per customer, 38 columns |
| `telecom_data_dictionary.csv` | 40 | Field definitions from the publisher |
| `telecom_zipcode_population.csv` | 1,671 | Population by California zip code |

### Integrity

The pipeline verifies the primary file on every run and aborts on a shape mismatch:

| Check | Expected |
|---|---|
| Rows | 7,043 |
| Columns | 38 |
| SHA-256 | `9309f4308b9111da3604c1b13c337de40fd2de16c9dd75904f3b0d2bf5b5beed` |

The raw files are committed because the analysis is not reproducible without them and they
total under 1.5 MB. No cleaning is applied to them — every transformation happens in
`src/data_quality.py`, so the full path from source to result is auditable.

## Files in `processed/` (generated — not committed)

Regenerate with `python src/run_all.py`.

| File | Description |
|---|---|
| `customers_clean.csv` | 7,043 x 52 — cleaned and feature-engineered analytical dataset |
| `customer_scores.csv` | 7,043 x 61 — the above plus churn probability, risk band, segment and revenue at risk |
| `retention_save_list.csv` | 1,321 x 21 — prioritised contact list |
| `novatel.db` | SQLite database: `customers`, `zip_population`, `customer_scores`, `retention_save_list` |

## Loading caveat that changes results

Read the raw file with NA inference **switched off**:

```python
pd.read_csv(path, dtype=str, keep_default_na=False)
```

The `Offer` column stores the literal string `"None"` for 3,877 customers (55% of the base)
meaning "accepted no marketing offer". Because `"None"` is in pandas' default NA list, a plain
`read_csv` converts those real observations to nulls — so the column appears 55% missing and any
offer analysis silently drops the majority of customers. Keeping NA inference off also preserves
the distinction between genuinely empty fields (structural absence: no internet, no phone, did
not churn) and unknown values.

## Known defects and how they are handled

| Defect | Scale | Treatment |
|---|---|---|
| `Offer` = literal `"None"` misread as null | 3,877 customers | Loaded with `keep_default_na=False`; retained as a real category and used as the model's reference level |
| **Negative monthly charges** | 120 customers (1.70%), minimum −$10 | Repaired to `total_charges / tenure_months`, an effective rate from the customer's own billing history. Left alone they produce negative revenue at risk |
| Blank internet add-on fields | 1,526 customers | Structural absence (no internet service) — filled as `"No"` / `0`, not imputed |
| Blank `Multiple Lines` | 682 customers | Structural absence (no phone service) — filled as `"No"` |
| `Churn Category` / `Churn Reason` populated only for churners | 5,174 blanks | Post-outcome fields. Excluded from the model to prevent target leakage; retained for root-cause reporting |
| `Customer Status` = `Joined` | 454 customers | Censored outcomes — joined inside the observation quarter, so they could not yet churn. Excluded from model training, still scored |

Full detail, including the checks that passed, is in `outputs/data_quality_report.md`
(regenerated on every run).

## Field naming

Source headers are spaced and title-cased (`Tenure in Months`). They are mapped once, on load,
to snake_case (`tenure_months`) so SQL and Python share one convention. The complete mapping is
published in `docs/data_dictionary.md`.

## Licence

The dataset remains subject to its publisher's terms and is **not** covered by this
repository's MIT licence. See `../ATTRIBUTION.md`.
