-- =====================================================================================
-- 03 - REVENUE ANALYSIS
-- What does the base earn, what has churn already cost, and what is genuinely exposed?
--
-- -------------------------------------------------------------------------------------
-- THE MEASURE THAT MATTERS MOST IN THIS FILE
-- -------------------------------------------------------------------------------------
-- It is easy - and common - to report "revenue at risk" as the total historical revenue of
-- customers who have already churned. That number is backward-looking. Those customers are
-- gone; their revenue is lost, not at risk. Presenting it as risk overstates what a
-- retention programme can still influence, because no intervention can recover it.
--
-- This file separates three distinct quantities and names each one for what it is:
--
--   1. lifetime_revenue_billed   - cumulative revenue collected to date (historical fact)
--   2. revenue_already_lost      - the annualised recurring revenue of customers who have
--                                  already left (historical, unrecoverable)
--   3. revenue_at_risk           - the expected annualised recurring revenue of customers
--                                  who are STILL ACTIVE, weighted by their modelled churn
--                                  probability (forward-looking, and the only one a
--                                  retention programme can act on)
--
-- Quantity 3 requires the model, so it lives in 04_retention_priority.sql. This file
-- establishes 1 and 2, and sizes the active revenue base that quantity 3 is drawn from.
-- =====================================================================================


-- -------------------------------------------------------------------------------------
-- name: revenue_summary
-- question: How much revenue does the base represent on each of the three measures?
-- -------------------------------------------------------------------------------------
SELECT
    -- Forward-looking recurring revenue still under contract.
    ROUND(SUM(CASE WHEN is_active = 1 THEN monthly_recurring_revenue ELSE 0 END), 2)
                                                        AS active_monthly_recurring_revenue,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                        AS active_annualised_revenue,
    -- Historical: revenue already collected from everyone, ever.
    ROUND(SUM(total_revenue), 2)                        AS lifetime_revenue_billed,
    -- Historical: what the leavers had already paid, and the run-rate they took with them.
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN total_revenue ELSE 0 END), 2)
                                                        AS lifetime_revenue_from_churned,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                        AS annualised_revenue_already_lost,
    -- The run-rate loss as a share of what the company would hold if nobody had left.
    ROUND(100.0 * SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END)
          / SUM(annual_revenue), 2)                     AS pct_of_run_rate_lost,
    ROUND(AVG(CASE WHEN is_active = 1 THEN annual_revenue END), 2)
                                                        AS avg_active_annual_revenue,
    ROUND(AVG(CASE WHEN churn_flag = 1 THEN annual_revenue END), 2)
                                                        AS avg_churned_annual_revenue
FROM customers;


-- -------------------------------------------------------------------------------------
-- name: revenue_by_status
-- question: How does revenue split across retained, churned and newly joined customers?
-- -------------------------------------------------------------------------------------
SELECT
    customer_status,
    COUNT(*)                                                AS customers,
    ROUND(SUM(total_revenue), 2)                            AS lifetime_revenue_billed,
    ROUND(100.0 * SUM(total_revenue) / SUM(SUM(total_revenue)) OVER (), 2)
                                                            AS pct_of_lifetime_revenue,
    ROUND(AVG(total_revenue), 2)                            AS avg_lifetime_revenue,
    ROUND(SUM(annual_revenue), 2)                           AS annualised_run_rate,
    ROUND(AVG(tenure_months), 1)                            AS avg_tenure_months
FROM customers
GROUP BY customer_status
ORDER BY lifetime_revenue_billed DESC;


-- -------------------------------------------------------------------------------------
-- name: revenue_lost_by_contract
-- question: Which contract type has cost the most recurring revenue through churn?
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    SUM(churn_flag)                                         AS churned_customers,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost,
    ROUND(100.0 * SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END)
          / SUM(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END)) OVER (), 2)
                                                            AS pct_of_lost_revenue,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS active_annual_revenue,
    -- Run-rate loss relative to the revenue the contract type still holds. A high ratio
    -- means the segment is bleeding fast compared with what is left to protect.
    ROUND(100.0 * SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END)
          / NULLIF(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 0), 2)
                                                            AS lost_to_held_ratio_pct
FROM customers
GROUP BY contract
ORDER BY annualised_revenue_lost DESC;


-- -------------------------------------------------------------------------------------
-- name: revenue_lost_by_tenure_group
-- question: At which lifecycle stage does churn destroy the most recurring revenue?
-- -------------------------------------------------------------------------------------
SELECT
    tenure_group,
    SUM(churn_flag)                                         AS churned_customers,
    ROUND(AVG(CASE WHEN churn_flag = 1 THEN annual_revenue END), 2)
                                                            AS avg_annual_revenue_churned,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost,
    ROUND(100.0 * SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END)
          / SUM(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END)) OVER (), 2)
                                                            AS pct_of_lost_revenue,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS active_annual_revenue
FROM customers
GROUP BY tenure_group
ORDER BY
    CASE tenure_group
        WHEN '0-12 months'  THEN 1
        WHEN '13-24 months' THEN 2
        WHEN '25-48 months' THEN 3
        WHEN '49-72 months' THEN 4
    END;


-- -------------------------------------------------------------------------------------
-- name: revenue_concentration
-- question: How concentrated is revenue, and does the top decile churn?
--
-- NTILE splits the active base into ten equal-sized revenue deciles. Concentration decides
-- whether a targeted retention programme is even viable: if the top 10% of customers carry
-- a disproportionate share of revenue, a small contact list can protect a large amount of
-- money, which is the core economic premise of the save list in 04.
-- -------------------------------------------------------------------------------------
WITH deciles AS (
    SELECT
        customer_id,
        annual_revenue,
        churn_flag,
        NTILE(10) OVER (ORDER BY annual_revenue DESC) AS revenue_decile
    FROM customers
    WHERE customer_status IN ('Churned', 'Stayed')
)
SELECT
    revenue_decile,
    COUNT(*)                                                AS customers,
    ROUND(MIN(annual_revenue), 2)                           AS min_annual_revenue,
    ROUND(MAX(annual_revenue), 2)                           AS max_annual_revenue,
    ROUND(SUM(annual_revenue), 2)                           AS annualised_revenue,
    ROUND(100.0 * SUM(annual_revenue) / SUM(SUM(annual_revenue)) OVER (), 2)
                                                            AS pct_of_revenue,
    -- Running share of total revenue as deciles accumulate: a Pareto curve in SQL.
    ROUND(100.0 * SUM(SUM(annual_revenue)) OVER (ORDER BY revenue_decile)
          / SUM(SUM(annual_revenue)) OVER (), 2)            AS cumulative_pct_of_revenue,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct
FROM deciles
GROUP BY revenue_decile
ORDER BY revenue_decile;


-- -------------------------------------------------------------------------------------
-- name: active_revenue_base_by_segment
-- question: Where does the revenue a retention programme can still protect actually sit?
--
-- This is the population the forward-looking revenue-at-risk figure is calculated over, so
-- it is the bridge from descriptive SQL to the model-driven analysis in 04.
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    tenure_group,
    COUNT(*)                                                AS active_customers,
    ROUND(SUM(monthly_recurring_revenue), 2)                AS active_mrr,
    ROUND(SUM(annual_revenue), 2)                           AS active_annual_revenue,
    ROUND(100.0 * SUM(annual_revenue) / SUM(SUM(annual_revenue)) OVER (), 2)
                                                            AS pct_of_active_revenue,
    ROUND(AVG(annual_revenue), 2)                           AS avg_annual_revenue
FROM customers
WHERE is_active = 1
GROUP BY contract, tenure_group
ORDER BY active_annual_revenue DESC;


-- -------------------------------------------------------------------------------------
-- name: revenue_by_offer
-- question: Which marketing offers sit on the highest-value and best-retained customers?
--
-- Interpret with care. Offers were not randomly assigned, so a low churn rate against an
-- offer may reflect who accepted it rather than what it did. Average tenure is shown
-- alongside precisely so that selection effect stays visible.
-- -------------------------------------------------------------------------------------
SELECT
    offer,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND(AVG(tenure_months), 1)                            AS avg_tenure_months,
    ROUND(AVG(monthly_recurring_revenue), 2)                AS avg_mrr,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS active_annual_revenue
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY offer
ORDER BY churn_rate_pct DESC;
