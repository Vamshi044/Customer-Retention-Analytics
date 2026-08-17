-- =====================================================================================
-- 04 - RETENTION PRIORITY
-- Which customers should the retention team contact first, and what is the exposure?
--
-- This file joins model output to customer attributes, so it requires the tables written by
-- the scoring stages:
--     customer_scores        every customer with an out-of-fold churn probability
--     retention_save_list    the prioritised contact list
--
-- Run `python src/run_all.py` (or stages 4 and 5) before this file. The runner reports these
-- queries as SKIPPED rather than failing if the tables are absent.
--
-- Definition reminder, because it is the point of the whole project: revenue at risk here is
-- FORWARD-LOOKING and calculated only over customers who are still active -
--     churn_probability x annual_revenue
-- It is not the historical revenue of customers who have already left. That figure is
-- reported separately in 03_revenue_analysis.sql as revenue already lost.
-- =====================================================================================


-- -------------------------------------------------------------------------------------
-- name: revenue_at_risk_summary
-- question: How much forward-looking revenue is at risk, and how concentrated is it?
-- -------------------------------------------------------------------------------------
SELECT
    COUNT(*)                                                    AS active_customers,
    ROUND(SUM(annual_revenue), 2)                               AS active_annual_revenue,
    ROUND(SUM(expected_revenue_at_risk), 2)                     AS expected_revenue_at_risk,
    ROUND(100.0 * SUM(expected_revenue_at_risk) / SUM(annual_revenue), 2)
                                                                AS risk_pct_of_active_base,
    SUM(is_high_risk)                                           AS high_risk_customers,
    ROUND(100.0 * SUM(is_high_risk) / COUNT(*), 2)              AS high_risk_pct_of_base,
    ROUND(SUM(CASE WHEN is_high_risk = 1 THEN expected_revenue_at_risk ELSE 0 END), 2)
                                                                AS high_risk_revenue_at_risk,
    -- The concentration ratio that justifies targeting rather than mass campaigns.
    ROUND(100.0 * SUM(CASE WHEN is_high_risk = 1 THEN expected_revenue_at_risk ELSE 0 END)
          / SUM(expected_revenue_at_risk), 2)                   AS high_risk_share_of_risk,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability
FROM customer_scores
WHERE is_active = 1;


-- -------------------------------------------------------------------------------------
-- name: revenue_at_risk_by_contract
-- question: Which contract type carries the most forward-looking exposure?
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    COUNT(*)                                                    AS active_customers,
    SUM(is_high_risk)                                           AS high_risk_customers,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability,
    ROUND(SUM(annual_revenue), 2)                               AS active_annual_revenue,
    ROUND(SUM(expected_revenue_at_risk), 2)                     AS expected_revenue_at_risk,
    ROUND(100.0 * SUM(expected_revenue_at_risk)
          / SUM(SUM(expected_revenue_at_risk)) OVER (), 2)      AS pct_of_total_risk,
    -- Risk intensity: what share of this segment's own revenue is expected to be lost.
    ROUND(100.0 * SUM(expected_revenue_at_risk) / SUM(annual_revenue), 2)
                                                                AS risk_pct_of_own_revenue
FROM customer_scores
WHERE is_active = 1
GROUP BY contract
ORDER BY expected_revenue_at_risk DESC;


-- -------------------------------------------------------------------------------------
-- name: revenue_at_risk_by_tenure
-- question: At which lifecycle stage is the most future revenue exposed?
-- -------------------------------------------------------------------------------------
SELECT
    tenure_group,
    COUNT(*)                                                    AS active_customers,
    SUM(is_high_risk)                                           AS high_risk_customers,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability,
    ROUND(SUM(annual_revenue), 2)                               AS active_annual_revenue,
    ROUND(SUM(expected_revenue_at_risk), 2)                     AS expected_revenue_at_risk,
    ROUND(100.0 * SUM(expected_revenue_at_risk)
          / SUM(SUM(expected_revenue_at_risk)) OVER (), 2)      AS pct_of_total_risk
FROM customer_scores
WHERE is_active = 1
GROUP BY tenure_group
ORDER BY
    CASE tenure_group
        WHEN '0-12 months'  THEN 1
        WHEN '13-24 months' THEN 2
        WHEN '25-48 months' THEN 3
        WHEN '49-72 months' THEN 4
    END;


-- -------------------------------------------------------------------------------------
-- name: risk_value_segment_summary
-- question: How does exposure split across the risk/value quadrants?
--
-- This is the table behind the retention strategy: it shows how few customers sit in the
-- top-right quadrant and how much of the total exposure they carry, which is what makes a
-- differentiated treatment plan cheaper than treating the whole base equally.
-- -------------------------------------------------------------------------------------
SELECT
    risk_value_segment,
    COUNT(*)                                                    AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)          AS pct_of_active_base,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability,
    ROUND(AVG(annual_revenue), 2)                               AS avg_annual_revenue,
    ROUND(SUM(annual_revenue), 2)                               AS active_annual_revenue,
    ROUND(SUM(expected_revenue_at_risk), 2)                     AS expected_revenue_at_risk,
    ROUND(100.0 * SUM(expected_revenue_at_risk)
          / SUM(SUM(expected_revenue_at_risk)) OVER (), 2)      AS pct_of_total_risk
FROM customer_scores
WHERE is_active = 1
GROUP BY risk_value_segment
ORDER BY expected_revenue_at_risk DESC;


-- -------------------------------------------------------------------------------------
-- name: risk_band_distribution
-- question: How is the active base spread across risk bands?
-- -------------------------------------------------------------------------------------
SELECT
    risk_band,
    COUNT(*)                                                    AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)          AS pct_of_active_base,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability,
    ROUND(SUM(annual_revenue), 2)                               AS active_annual_revenue,
    ROUND(SUM(expected_revenue_at_risk), 2)                     AS expected_revenue_at_risk
FROM customer_scores
WHERE is_active = 1
GROUP BY risk_band
ORDER BY avg_churn_probability;


-- -------------------------------------------------------------------------------------
-- name: save_list_summary
-- question: What does the prioritised contact list contain in aggregate?
-- -------------------------------------------------------------------------------------
SELECT
    COUNT(*)                                                    AS customers_on_list,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability,
    ROUND(AVG(annual_revenue), 2)                               AS avg_annual_revenue,
    ROUND(SUM(annual_revenue), 2)                               AS annual_revenue_on_list,
    ROUND(SUM(expected_revenue_at_risk), 2)                     AS revenue_at_risk_on_list,
    ROUND(SUM(expected_retained_revenue), 2)                    AS expected_retained_revenue,
    ROUND(MIN(expected_retained_revenue), 2)                    AS min_expected_retained,
    ROUND(MAX(expected_retained_revenue), 2)                    AS max_expected_retained
FROM retention_save_list;


-- -------------------------------------------------------------------------------------
-- name: save_list_composition
-- question: Who is on the list, so the retention team knows what conversation to have?
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    tenure_group,
    COUNT(*)                                                    AS customers_on_list,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)          AS pct_of_list,
    ROUND(AVG(churn_probability), 4)                            AS avg_churn_probability,
    ROUND(SUM(expected_retained_revenue), 2)                    AS expected_retained_revenue
FROM retention_save_list
GROUP BY contract, tenure_group
ORDER BY expected_retained_revenue DESC;


-- -------------------------------------------------------------------------------------
-- name: save_list_top_25
-- question: Who does the retention team call first on Monday morning?
--
-- Ordered by expected retained revenue, not by churn probability. Ranking on probability
-- alone would send the team after customers who are very likely to leave but are barely
-- worth keeping; ranking on revenue alone would send them after expensive customers who
-- were never going to leave. Expected value is the only ranking that respects both.
-- -------------------------------------------------------------------------------------
SELECT
    priority_rank,
    customer_id,
    ROUND(churn_probability, 4)                                 AS churn_probability,
    ROUND(annual_revenue, 2)                                    AS annual_revenue,
    ROUND(expected_revenue_at_risk, 2)                          AS expected_revenue_at_risk,
    ROUND(expected_retained_revenue, 2)                         AS expected_retained_revenue,
    contract,
    tenure_months,
    internet_type,
    payment_method,
    referral_group,
    premium_tech_support,
    city
FROM retention_save_list
ORDER BY priority_rank
LIMIT 25;


-- -------------------------------------------------------------------------------------
-- name: save_list_coverage_curve
-- question: How much of the recoverable revenue is captured by contacting only the top N?
--
-- Demonstrates diminishing returns and gives the retention manager a defensible basis for
-- stopping early if capacity is tighter than assumed.
-- -------------------------------------------------------------------------------------
WITH deciles AS (
    SELECT
        NTILE(10) OVER (ORDER BY priority_rank) AS list_decile,
        expected_retained_revenue,
        expected_revenue_at_risk
    FROM retention_save_list
)
SELECT
    list_decile,
    COUNT(*)                                                    AS customers,
    ROUND(SUM(expected_retained_revenue), 2)                    AS expected_retained_revenue,
    ROUND(100.0 * SUM(expected_retained_revenue)
          / SUM(SUM(expected_retained_revenue)) OVER (), 2)     AS pct_of_expected_value,
    ROUND(100.0 * SUM(SUM(expected_retained_revenue)) OVER (ORDER BY list_decile)
          / SUM(SUM(expected_retained_revenue)) OVER (), 2)     AS cumulative_pct_of_value
FROM deciles
GROUP BY list_decile
ORDER BY list_decile;


-- -------------------------------------------------------------------------------------
-- name: high_value_high_risk_customers
-- question: Which high-value customers are most exposed, for executive review?
-- -------------------------------------------------------------------------------------
SELECT
    s.customer_id,
    ROUND(s.churn_probability, 4)                               AS churn_probability,
    ROUND(s.annual_revenue, 2)                                  AS annual_revenue,
    ROUND(s.expected_revenue_at_risk, 2)                        AS expected_revenue_at_risk,
    s.contract,
    s.tenure_months,
    s.internet_type,
    s.payment_method,
    s.addon_services,
    s.city,
    l.priority_rank
FROM customer_scores s
LEFT JOIN retention_save_list l ON s.customer_id = l.customer_id
WHERE s.is_active = 1
  AND s.risk_value_segment = 'High Risk / High Value'
ORDER BY s.expected_revenue_at_risk DESC
LIMIT 25;


-- -------------------------------------------------------------------------------------
-- name: model_score_validation
-- question: Do the model's predicted probabilities match observed churn in the data?
--
-- A calibration check written in SQL as well as Python. If predicted and observed rates
-- diverge, every revenue-at-risk figure in this project is wrong, so it is worth being able
-- to verify it directly against the warehouse rather than only inside a notebook.
-- Restricted to customers with a realised outcome, since only they have an observed rate.
-- -------------------------------------------------------------------------------------
SELECT
    risk_band,
    COUNT(*)                                                    AS customers,
    ROUND(AVG(churn_probability), 4)                            AS mean_predicted_probability,
    ROUND(1.0 * SUM(churn_flag) / COUNT(*), 4)                  AS observed_churn_rate,
    ROUND(1.0 * SUM(churn_flag) / COUNT(*) - AVG(churn_probability), 4)
                                                                AS calibration_gap
FROM customer_scores
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY risk_band
ORDER BY mean_predicted_probability;
