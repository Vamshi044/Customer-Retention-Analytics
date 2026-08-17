-- =====================================================================================
-- 01 - CUSTOMER PROFILE
-- Who is in the base, what do they buy, and what do they pay?
--
-- These queries establish the denominators every later analysis divides by. Nothing here
-- depends on the model, so this file runs immediately after src/build_database.py.
--
-- Convention: each query is introduced by a "-- name:" / "-- question:" header. The
-- runner (sql/run_sql_analysis.py) parses those to name the exported result files.
-- =====================================================================================


-- -------------------------------------------------------------------------------------
-- name: customer_base_summary
-- question: How big is the base, what does it bill, and how much has already left?
--
-- Two churn rates are reported deliberately. The headline rate divides by the whole base,
-- which is the convention used in most published analysis of this dataset. The exposed
-- rate excludes customers who joined inside the observation quarter: they could not have
-- churned yet, so including them in the denominator understates the true rate. Quoting
-- both makes the difference explicit instead of hiding it in a definition.
-- -------------------------------------------------------------------------------------
SELECT
    COUNT(*)                                                    AS total_customers,
    SUM(CASE WHEN customer_status = 'Stayed'  THEN 1 ELSE 0 END) AS stayed_customers,
    SUM(CASE WHEN customer_status = 'Joined'  THEN 1 ELSE 0 END) AS joined_customers,
    SUM(churn_flag)                                             AS churned_customers,
    ROUND(100.0 * SUM(churn_flag) / COUNT(*), 2)                AS churn_rate_pct,
    ROUND(100.0 * SUM(churn_flag)
          / SUM(CASE WHEN customer_status IN ('Churned', 'Stayed') THEN 1 ELSE 0 END), 2)
                                                                AS churn_rate_exposed_pct,
    ROUND(AVG(tenure_months), 1)                                AS avg_tenure_months,
    ROUND(AVG(monthly_recurring_revenue), 2)                    AS avg_mrr_per_customer,
    -- Forward-looking: recurring revenue the company still holds.
    ROUND(SUM(CASE WHEN is_active = 1 THEN monthly_recurring_revenue ELSE 0 END), 2)
                                                                AS active_mrr,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                                AS active_annualised_revenue,
    -- Backward-looking: revenue already billed, and the share of it tied to leavers.
    ROUND(SUM(total_revenue), 2)                                AS lifetime_revenue_billed,
    ROUND(SUM(CASE WHEN churn_flag = 1 THEN total_revenue ELSE 0 END), 2)
                                                                AS lifetime_revenue_lost
FROM customers;


-- -------------------------------------------------------------------------------------
-- name: customers_by_contract
-- question: How is the base split across contract types, and how does spend differ?
-- -------------------------------------------------------------------------------------
SELECT
    contract,
    COUNT(*)                                                        AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)              AS pct_of_base,
    ROUND(AVG(tenure_months), 1)                                    AS avg_tenure_months,
    ROUND(AVG(monthly_recurring_revenue), 2)                        AS avg_mrr,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                                    AS active_annual_revenue,
    ROUND(100.0 * SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END)
          / SUM(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END)) OVER (), 2)
                                                                    AS pct_of_active_revenue
FROM customers
GROUP BY contract
ORDER BY customers DESC;


-- -------------------------------------------------------------------------------------
-- name: customers_by_tenure_group
-- question: How is the base distributed across the customer lifecycle?
-- -------------------------------------------------------------------------------------
SELECT
    tenure_group,
    COUNT(*)                                            AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)  AS pct_of_base,
    ROUND(AVG(monthly_recurring_revenue), 2)            AS avg_mrr,
    ROUND(AVG(total_revenue), 2)                        AS avg_revenue_billed_to_date,
    ROUND(AVG(num_referrals), 2)                        AS avg_referrals,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                        AS active_annual_revenue
FROM customers
GROUP BY tenure_group
ORDER BY
    -- Lifecycle order, not alphabetical order.
    CASE tenure_group
        WHEN '0-12 months'  THEN 1
        WHEN '13-24 months' THEN 2
        WHEN '25-48 months' THEN 3
        WHEN '49-72 months' THEN 4
    END;


-- -------------------------------------------------------------------------------------
-- name: customers_by_internet_type
-- question: Which access technology does the base sit on, and what does each earn?
-- -------------------------------------------------------------------------------------
SELECT
    internet_type,
    COUNT(*)                                            AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)  AS pct_of_base,
    ROUND(AVG(monthly_recurring_revenue), 2)            AS avg_mrr,
    ROUND(AVG(avg_monthly_gb), 1)                       AS avg_monthly_gb,
    ROUND(AVG(addon_services), 2)                       AS avg_addon_services,
    ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                                                        AS active_annual_revenue
FROM customers
GROUP BY internet_type
ORDER BY customers DESC;


-- -------------------------------------------------------------------------------------
-- name: customers_by_payment_method
-- question: How do customers pay, and is payment method linked to tenure?
-- -------------------------------------------------------------------------------------
SELECT
    payment_method,
    COUNT(*)                                                        AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)              AS pct_of_base,
    SUM(CASE WHEN paperless_billing = 'Yes' THEN 1 ELSE 0 END)      AS paperless_customers,
    ROUND(AVG(tenure_months), 1)                                    AS avg_tenure_months,
    ROUND(AVG(monthly_recurring_revenue), 2)                        AS avg_mrr
FROM customers
GROUP BY payment_method
ORDER BY customers DESC;


-- -------------------------------------------------------------------------------------
-- name: service_adoption
-- question: What is the penetration of each add-on service, and does adoption track churn?
--
-- The six paid add-ons live in six separate columns, so they are unpivoted with UNION ALL
-- into one comparable row per service. Denominators use the internet-enabled base only:
-- a customer without internet cannot buy an internet add-on, and including them would
-- understate real penetration.
-- -------------------------------------------------------------------------------------
WITH internet_base AS (
    SELECT
        COUNT(*)        AS internet_customers,
        SUM(churn_flag) AS internet_churned
    FROM customers
    WHERE has_internet = 'Yes'
),
adoption AS (
    SELECT 'Online Security'      AS service,
           SUM(CASE WHEN online_security      = 'Yes' THEN 1 ELSE 0 END) AS subscribers,
           SUM(CASE WHEN online_security      = 'Yes' THEN churn_flag ELSE 0 END) AS churned
    FROM customers WHERE has_internet = 'Yes'
    UNION ALL
    SELECT 'Online Backup',
           SUM(CASE WHEN online_backup        = 'Yes' THEN 1 ELSE 0 END),
           SUM(CASE WHEN online_backup        = 'Yes' THEN churn_flag ELSE 0 END)
    FROM customers WHERE has_internet = 'Yes'
    UNION ALL
    SELECT 'Device Protection',
           SUM(CASE WHEN device_protection    = 'Yes' THEN 1 ELSE 0 END),
           SUM(CASE WHEN device_protection    = 'Yes' THEN churn_flag ELSE 0 END)
    FROM customers WHERE has_internet = 'Yes'
    UNION ALL
    SELECT 'Premium Tech Support',
           SUM(CASE WHEN premium_tech_support = 'Yes' THEN 1 ELSE 0 END),
           SUM(CASE WHEN premium_tech_support = 'Yes' THEN churn_flag ELSE 0 END)
    FROM customers WHERE has_internet = 'Yes'
    UNION ALL
    SELECT 'Streaming TV',
           SUM(CASE WHEN streaming_tv         = 'Yes' THEN 1 ELSE 0 END),
           SUM(CASE WHEN streaming_tv         = 'Yes' THEN churn_flag ELSE 0 END)
    FROM customers WHERE has_internet = 'Yes'
    UNION ALL
    SELECT 'Streaming Movies',
           SUM(CASE WHEN streaming_movies     = 'Yes' THEN 1 ELSE 0 END),
           SUM(CASE WHEN streaming_movies     = 'Yes' THEN churn_flag ELSE 0 END)
    FROM customers WHERE has_internet = 'Yes'
)
SELECT
    a.service,
    a.subscribers,
    b.internet_customers,
    ROUND(100.0 * a.subscribers / b.internet_customers, 2)   AS penetration_pct,
    ROUND(100.0 * a.churned / a.subscribers, 2)              AS subscriber_churn_rate_pct,
    ROUND(100.0 * (b.internet_churned - a.churned)
          / (b.internet_customers - a.subscribers), 2)       AS non_subscriber_churn_rate_pct,
    -- Percentage-point gap. Descriptive only: subscribers self-select, so this is an
    -- association, not the causal effect of selling the add-on.
    ROUND(100.0 * a.churned / a.subscribers
          - 100.0 * (b.internet_churned - a.churned)
            / (b.internet_customers - a.subscribers), 2)     AS churn_gap_pp
FROM adoption a
CROSS JOIN internet_base b
ORDER BY churn_gap_pp;


-- -------------------------------------------------------------------------------------
-- name: geographic_concentration
-- question: Where is the base concentrated, and does local penetration vary?
--
-- Demonstrates the join to the zip-code population lookup. Penetration is reported for
-- cities with a meaningful footprint only; with fewer than 25 customers the ratio is too
-- noisy to act on.
-- -------------------------------------------------------------------------------------
WITH city_customers AS (
    SELECT
        city,
        COUNT(*)          AS customers,
        SUM(churn_flag)   AS churned,
        ROUND(SUM(CASE WHEN is_active = 1 THEN annual_revenue ELSE 0 END), 2)
                          AS active_annual_revenue
    FROM customers
    GROUP BY city
),
-- Population must be aggregated over the DISTINCT zips in a city. Joining the lookup
-- directly to customers and summing would count a zip's population once per customer
-- living in it, inflating the figure by orders of magnitude.
city_population AS (
    SELECT
        cz.city,
        SUM(z.population) AS covered_population
    FROM (SELECT DISTINCT city, zip_code FROM customers) AS cz
    JOIN zip_population z ON cz.zip_code = z.zip_code
    GROUP BY cz.city
)
SELECT
    cc.city,
    cc.customers,
    ROUND(100.0 * cc.churned / cc.customers, 2)             AS churn_rate_pct,
    cc.active_annual_revenue,
    ROUND(100.0 * cc.active_annual_revenue
          / SUM(cc.active_annual_revenue) OVER (), 2)       AS pct_of_active_revenue,
    cp.covered_population,
    -- Customers per 10,000 residents in the zips the company actually serves.
    ROUND(10000.0 * cc.customers / cp.covered_population, 2) AS customers_per_10k_residents
FROM city_customers cc
JOIN city_population cp ON cc.city = cp.city
WHERE cc.customers >= 25
ORDER BY cc.active_annual_revenue DESC
LIMIT 15;
