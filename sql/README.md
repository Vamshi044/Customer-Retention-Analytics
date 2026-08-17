# SQL Analysis Layer

**36 named queries across 4 files**, executed against SQLite by `run_sql_analysis.py`.

```bash
python sql/run_sql_analysis.py
```

Results are written to `outputs/tables/sql_*.csv` (full) and assembled into
`outputs/sql_analysis_report.md` (readable on GitHub, no database required).

---

## Why SQLite

A reviewer can run every query in this directory with nothing installed beyond the Python
standard library. For a portfolio project that matters more than demonstrating one vendor's
dialect: the alternative is SQL that nobody can execute without provisioning a server.

The queries use standard SQL — CTEs, window functions, `CASE`, aggregates, joins, `NTILE`,
`HAVING` — and run unchanged on PostgreSQL or SQL Server apart from the differences noted at the
bottom of this file.

## Files

| File | Queries | Depends on | Purpose |
|---|---|---|---|
| `01_customer_profile.sql` | 7 | `customers` | Base composition, spend, service adoption, geography |
| `02_churn_analysis.sql` | 11 | `customers` | Churn rates by segment, stated reasons, highest-risk combinations |
| `03_revenue_analysis.sql` | 7 | `customers` | Revenue measures, loss attribution, concentration |
| `04_retention_priority.sql` | 11 | `customer_scores`, `retention_save_list` | Forward-looking revenue at risk, segmentation, save list, calibration check |

`04` joins model output, so it requires the scoring stages. Run the full pipeline
(`python src/run_all.py`) and the SQL suite executes last against a complete database. If the
score tables are absent, the runner reports those queries as **SKIPPED** with an explanatory
message rather than failing the run.

## Query convention

Each query is introduced by a header comment the runner parses:

```sql
-- -------------------------------------------------------------------
-- name: churn_by_contract
-- question: Which contract type leaks customers?
-- -------------------------------------------------------------------
SELECT ...
;
```

`name` becomes the export filename (`sql_02_churn_by_contract.csv`); `question` becomes the
heading in the generated report. Writing the business question above every query keeps the SQL
honest — a query that cannot be given a one-line question usually should not exist.

## Three conventions that affect every number

### 1. Churn rates use the exposed base

`02` and most of `03` filter to `customer_status IN ('Churned', 'Stayed')`, excluding the 454
customers who joined during the observation quarter. Those customers had no realistic
opportunity to churn, so including them in a denominator understates every rate — and
understates it unevenly, because new customers are not spread evenly across segments.

Both figures are published in `customer_base_summary`:

| Measure | Value |
|---|---|
| Churn rate (whole base) | 26.54% |
| Churn rate (exposed base) | 28.37% |

The first matches the convention used in most published analysis of this dataset; the second is
the analytically correct one for segment comparison.

### 2. Revenue at risk is forward-looking and covers active customers only

The measure that matters is computed over customers who are **still active**:

```text
expected revenue at risk = churn_probability x annual_revenue
```

It is reported separately from, and never combined with, the historical revenue of customers who
have already churned. `03_revenue_analysis.sql` opens with a comment block spelling out the three
distinct quantities, because conflating them changes the addressable opportunity from $968,105
to $3,684,460 — a nearly fourfold overstatement of what a retention programme can influence.

### 3. Minimum segment sizes are enforced

`highest_risk_segments` carries `HAVING COUNT(*) >= 50`. Without it, the ranking is topped by
three-customer cells showing 100% churn. A confident-looking result computed on a handful of
rows is worse than no result.

## SQL features used, and where

| Feature | Example |
|---|---|
| Common table expressions | `service_adoption`, `revenue_concentration`, `geographic_concentration` |
| Window functions — `SUM() OVER ()` | Share-of-total calculations throughout |
| Window functions — `NTILE(10)` | `revenue_concentration`, `save_list_coverage_curve` |
| Running totals — `SUM() OVER (ORDER BY ...)` | Cumulative Pareto and coverage curves |
| Nested aggregate over window | `churn_index` — segment rate against the overall rate with no hard-coded constant |
| `UNION ALL` unpivoting | `service_adoption` — six add-on columns into one row per service |
| Multi-table joins | `geographic_concentration`, `high_value_high_risk_customers` |
| `LEFT JOIN` with null handling | `high_value_high_risk_customers` (customers not on the save list) |
| `HAVING` for statistical validity | `highest_risk_segments` |
| `NULLIF` for division safety | `revenue_lost_by_contract` |
| Custom `CASE` ordering | Lifecycle-ordered tenure bands rather than alphabetical |

## A join bug worth documenting

`geographic_concentration` aggregates zip-code population over the **distinct** zips in a city:

```sql
FROM (SELECT DISTINCT city, zip_code FROM customers) AS cz
JOIN zip_population z ON cz.zip_code = z.zip_code
```

Joining `zip_population` directly to `customers` and summing would count each zip's population
once per customer living in it, inflating city population by orders of magnitude and making the
resulting penetration ratio meaningless. The first version of this query had that defect; it is
called out here because it is an easy mistake to make and an easy one to miss in review.

## Calibration check in SQL

`model_score_validation` compares predicted churn probability against observed churn rate by
risk band, directly in the database:

| Risk band | Predicted | Observed | Gap |
|---|---|---|---|
| Very low (0-20%) | 4.24% | 4.94% | +0.70 pp |
| Low (20-40%) | 29.63% | 28.83% | −0.80 pp |
| Medium (40-60%) | 50.39% | 46.43% | −3.95 pp |
| High (60-80%) | 70.74% | 68.96% | −1.78 pp |
| Very high (80-100%) | 87.48% | 90.08% | +2.61 pp |

This duplicates a check that `src/churn_model.py` already performs, deliberately. The
probabilities are multiplied by revenue to produce every risk figure in the project, so being
able to verify calibration against the warehouse — without running any Python — is worth the
redundancy.

## Portability notes

Written for SQLite; to run elsewhere:

| SQLite | PostgreSQL | SQL Server |
|---|---|---|
| `1.0 * a / b` | `a::numeric / b` | `CAST(a AS FLOAT) / b` |
| `ROUND(x, 2)` | `ROUND(x::numeric, 2)` | `ROUND(x, 2)` |
| `LIMIT 15` | `LIMIT 15` | `TOP 15` or `FETCH FIRST 15 ROWS ONLY` |

Integer division is the only real portability trap: SQLite returns an integer for `a / b` when
both operands are integers, so every ratio in these files is written with an explicit `1.0 *` or
`100.0 *` multiplier. That is also correct in the other two dialects, so no change is needed.
