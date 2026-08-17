-- =====================================================================================
-- 02 - CHURN ANALYSIS
-- Who is leaving, and which segments leave at rates worth acting on?
--
-- Every rate in this file is a descriptive association measured on a single quarterly
-- snapshot. None of it establishes causation: segments differ in many ways at once, so a
-- high churn rate identifies where to look, not why. The logistic regression in
-- src/churn_model.py is what isolates each driver holding the others constant.
--
-- Churn rates here use the EXPOSED base (Churned + Stayed) and exclude the 454 customers
-- who joined inside the observation quarter, because those customers had no realistic
-- opportunity to churn and would dilute every rate unevenly across segments.
-- =====================================================================================


-- -------------------------------------------------------------------------------------
-- name: churn_overview
-- question: What is the overall churn rate and what did it cost in billed revenue?
-- -------------------------------------------------------------------------------------
SELECT
    COUNT(*)                                            AS exposed_customers,
    SUM(churn_flag)                                     AS churned_customers,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)        AS churn_rate_pct,
    ROUND(AVG(CASE WHEN churn_flag = 1 THEN tenure_months END), 1)
                                                        AS avg_tenure_churned,
    ROUND(AVG(CASE WHEN churn_flag = 0 THEN tenure_months END), 1)
                                                        AS avg_tenure_retained,
    ROUND(AVG(CASE WHEN churn_flag = 1 THEN monthly_recurring_revenue END), 2)
                                                        AS avg_mrr_churned,
    ROUND(AVG(CASE WHEN churn_flag = 0 THEN monthly_recurring_revenue END), 2)
                                                        AS avg_mrr_retained,
    -- Recurring revenue that walked out of the door: the monthly rate the churned
    -- customers were paying, annualised. This is revenue ALREADY LOST, not at risk.
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                        AS annualised_revenue_lost
FROM customers
WHERE customer_status IN ('Churned', 'Stayed');


-- -------------------------------------------------------------------------------------
-- name: churn_by_contract
-- question: Which contract type leaks customers, and how does it compare to the base?
--
-- `churn_index` expresses each segment's rate as a multiple of the overall rate, computed
-- with a window function so the comparison needs no hard-coded constant. An index of 1.7
-- means the segment churns 70% more often than the average customer.
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND(100.0 * SUM(SUM(churn_flag)) OVER () / SUM(COUNT(*)) OVER (), 2)
                                                            AS overall_churn_rate_pct,
    ROUND((1.0 * SUM(churn_flag) / COUNT(*))
          / (1.0 * SUM(SUM(churn_flag)) OVER () / SUM(COUNT(*)) OVER ()), 2)
                                                            AS churn_index,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY contract
ORDER BY churn_rate_pct DESC;


-- -------------------------------------------------------------------------------------
-- name: churn_by_tenure_group
-- question: When in the lifecycle do customers leave?
-- -------------------------------------------------------------------------------------
SELECT
    tenure_group,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    -- Share of all churn that comes from this band, which is what tells the retention
    -- team where the volume is rather than just where the rate is highest.
    ROUND(100.0 * SUM(churn_flag) / SUM(SUM(churn_flag)) OVER (), 2)
                                                            AS pct_of_all_churn,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY tenure_group
ORDER BY
    CASE tenure_group
        WHEN '0-12 months'  THEN 1
        WHEN '13-24 months' THEN 2
        WHEN '25-48 months' THEN 3
        WHEN '49-72 months' THEN 4
    END;


-- -------------------------------------------------------------------------------------
-- name: churn_by_payment_method
-- question: Is payment method associated with churn?
-- -------------------------------------------------------------------------------------
SELECT
    payment_method,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND((1.0 * SUM(churn_flag) / COUNT(*))
          / (1.0 * SUM(SUM(churn_flag)) OVER () / SUM(COUNT(*)) OVER ()), 2)
                                                            AS churn_index,
    ROUND(AVG(tenure_months), 1)                            AS avg_tenure_months
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY payment_method
ORDER BY churn_rate_pct DESC;


-- -------------------------------------------------------------------------------------
-- name: churn_by_internet_type
-- question: Does access technology relate to churn, and what revenue sits behind it?
-- -------------------------------------------------------------------------------------
SELECT
    internet_type,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND((1.0 * SUM(churn_flag) / COUNT(*))
          / (1.0 * SUM(SUM(churn_flag)) OVER () / SUM(COUNT(*)) OVER ()), 2)
                                                            AS churn_index,
    ROUND(AVG(monthly_recurring_revenue), 2)                AS avg_mrr,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY internet_type
ORDER BY churn_rate_pct DESC;


-- -------------------------------------------------------------------------------------
-- name: churn_by_support_services
-- question: Do protection and support add-ons coincide with lower churn?
--
-- Read as association only. Customers who buy support differ systematically from those who
-- do not - they tend to be longer-tenured and on longer contracts - so the gap below is an
-- upper bound on any retention effect, not an estimate of it.
-- -------------------------------------------------------------------------------------
SELECT
    premium_tech_support,
    online_security,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND(AVG(tenure_months), 1)                            AS avg_tenure_months,
    ROUND(AVG(monthly_recurring_revenue), 2)                AS avg_mrr
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
  AND has_internet = 'Yes'
GROUP BY premium_tech_support, online_security
ORDER BY churn_rate_pct DESC;


-- -------------------------------------------------------------------------------------
-- name: churn_by_revenue_band
-- question: Do higher-spending customers churn more or less?
-- -------------------------------------------------------------------------------------
SELECT
    revenue_band,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND(MIN(monthly_recurring_revenue), 2)                AS band_min_mrr,
    ROUND(MAX(monthly_recurring_revenue), 2)                AS band_max_mrr,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY revenue_band
ORDER BY band_min_mrr;


-- -------------------------------------------------------------------------------------
-- name: churn_by_referrals
-- question: Does advocacy behaviour track retention?
-- -------------------------------------------------------------------------------------
SELECT
    referral_group,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND(AVG(tenure_months), 1)                            AS avg_tenure_months
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY referral_group
ORDER BY
    CASE referral_group
        WHEN 'No referrals'   THEN 1
        WHEN '1-2 referrals'  THEN 2
        WHEN '3-6 referrals'  THEN 3
        WHEN '7+ referrals'   THEN 4
    END;


-- -------------------------------------------------------------------------------------
-- name: churn_reasons
-- question: What did the customers who left actually say?
--
-- This uses the post-outcome fields that are deliberately excluded from the model. They
-- cannot predict anything - they only exist for customers who have already gone - but they
-- are the best available evidence on root cause, and they let the model's statistical
-- drivers be sanity-checked against what customers reported.
-- -------------------------------------------------------------------------------------
SELECT
    churn_category,
    churn_reason,
    COUNT(*)                                                AS churned_customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)      AS pct_of_churn,
    ROUND(SUM(annual_revenue), 2)                           AS annualised_revenue_lost,
    ROUND(AVG(tenure_months), 1)                            AS avg_tenure_months
FROM customers
WHERE churn_flag = 1
GROUP BY churn_category, churn_reason
ORDER BY churned_customers DESC
LIMIT 15;


-- -------------------------------------------------------------------------------------
-- name: churn_category_rollup
-- question: Which broad reason category costs the most recurring revenue?
-- -------------------------------------------------------------------------------------
SELECT
    churn_category,
    COUNT(*)                                                AS churned_customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)      AS pct_of_churn,
    ROUND(SUM(annual_revenue), 2)                           AS annualised_revenue_lost,
    ROUND(SUM(total_revenue), 2)                            AS lifetime_revenue_lost,
    ROUND(AVG(monthly_recurring_revenue), 2)                AS avg_mrr
FROM customers
WHERE churn_flag = 1
GROUP BY churn_category
ORDER BY annualised_revenue_lost DESC;


-- -------------------------------------------------------------------------------------
-- name: highest_risk_segments
-- question: Which contract x tenure x internet combinations churn hardest?
--
-- A minimum segment size is enforced so the ranking cannot be topped by a three-customer
-- cell that happens to show 100% churn. Without the HAVING clause this query produces
-- confident-looking nonsense.
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    tenure_group,
    internet_type,
    COUNT(*)                                                AS customers,
    SUM(churn_flag)                                         AS churned,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)            AS churn_rate_pct,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_lost,
    ROUND(SUM(CASE WHEN churn_flag = 0 THEN annual_revenue ELSE 0 END), 2)
                                                            AS annualised_revenue_still_held
FROM customers
WHERE customer_status IN ('Churned', 'Stayed')
GROUP BY contract, tenure_group, internet_type
HAVING COUNT(*) >= 50
ORDER BY churn_rate_pct DESC
LIMIT 15;
