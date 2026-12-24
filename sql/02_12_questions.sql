-- Zippto Night Owl: Exact SQL Queries for All 12 Business Questions (DuckDB)
-- Definitions:
--   Night = orders placed 00:00 to 04:00 IST (hour_ist IN (0, 1, 2, 3))
--   Since launch = orders placed on or after 2026-09-28 00:00:00 IST (weeks 9-16)
--   Cleaned data = DELIVERED orders only, deduplicated, test removed, city standardized, IST timestamps.

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS cleaned_delivered_orders
FROM orders_clean;

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
SELECT
    ROW_NUMBER() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv
FROM orders_clean
WHERE since_launch
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    COUNT(*) AS total_orders_since_launch,
    SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
    SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
    ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM orders_clean
WHERE since_launch;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
SELECT
    period_type,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv,
    ROUND(AVG(net_gmv), 2) AS avg_order_value_net_gmv
FROM orders_clean
WHERE since_launch
GROUP BY period_type
ORDER BY period_type DESC;

-- Q5: What is the on-time % (delivered within promised minutes) for night and day orders since launch?
SELECT
    period_type,
    COUNT(*) AS orders,
    SUM(CASE WHEN on_time THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min
FROM orders_clean
WHERE since_launch
GROUP BY period_type
ORDER BY period_type DESC;

-- Q6: Contribution margin per order for night and day orders since launch
--     (net revenue after discounts, minus rider cost, packaging and night store cost,
--      including store-nights with no orders).
WITH store_night_pool AS (
    SELECT SUM(store_night_cost) AS total_night_store_cost,
           COUNT(*) AS total_store_nights,
           SUM(CASE WHEN night_orders = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM store_nights
),
by_period AS (
    SELECT
        period_type,
        COUNT(*) AS orders,
        SUM(net_revenue) AS total_net_revenue,
        SUM(rider_cost_per_order) AS total_rider_cost,
        SUM(packaging_cost) AS total_packaging_cost,
        SUM(cm_before_store) AS total_cm_before_store
    FROM orders_clean
    WHERE since_launch
    GROUP BY period_type
)
SELECT
    b.period_type,
    b.orders,
    ROUND(b.total_net_revenue / b.orders, 2) AS net_revenue_per_order,
    ROUND(b.total_rider_cost / b.orders, 2) AS rider_cost_per_order,
    ROUND(b.total_packaging_cost / b.orders, 2) AS packaging_cost_per_order,
    ROUND(CASE WHEN b.period_type = 'Night' THEN s.total_night_store_cost / b.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
    ROUND(
        (b.total_cm_before_store - CASE WHEN b.period_type = 'Night' THEN s.total_night_store_cost ELSE 0.0 END) / b.orders,
        2
    ) AS contribution_margin_per_order
FROM by_period b
CROSS JOIN store_night_pool s
ORDER BY b.period_type DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_store_nights AS (
    SELECT city, SUM(store_night_cost) AS total_night_store_cost, COUNT(*) AS store_nights
    FROM store_nights
    GROUP BY city
)
SELECT
    o.city,
    COUNT(*) AS night_orders,
    ROUND(AVG(o.net_revenue), 2) AS net_revenue_per_order,
    ROUND(AVG(o.rider_cost_per_order), 2) AS rider_cost_per_order,
    ROUND(AVG(o.packaging_cost), 2) AS packaging_cost_per_order,
    ROUND(c.total_night_store_cost / COUNT(*), 2) AS night_store_cost_per_order,
    ROUND((SUM(o.cm_before_store) - c.total_night_store_cost) / COUNT(*), 2) AS contribution_margin_per_night_order
FROM orders_clean o
JOIN city_store_nights c ON o.city = c.city
WHERE o.since_launch AND o.is_night
GROUP BY o.city, c.total_night_store_cost
ORDER BY contribution_margin_per_night_order ASC;

-- Q8: Night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT
    period_type,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct,
    ROUND(100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END), 2) AS refund_order_incidence_pct
FROM orders_clean
WHERE since_launch
GROUP BY period_type
ORDER BY period_type DESC;

-- Q10: How many duplicate order rows did you remove?
-- Counts all duplicate order_id rows across raw_orders (and breaks out non-test vs test duplicates)
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS total_duplicate_rows_removed,
    (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders WHERE NOT is_test) AS nontest_duplicate_rows,
    (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders WHERE is_test) AS test_duplicate_rows
FROM raw_orders;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_utc_rows,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS trailing_z_rows
FROM raw_orders
WHERE source_system = 'legacy_pos';

-- Q12: Experiment: night orders per assigned user in free_delivery vs control since launch, and % lift.
WITH assigned AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
night_orders AS (
    SELECT experiment_group, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY experiment_group
),
metrics AS (
    SELECT
        a.experiment_group,
        a.assigned_users,
        n.night_orders,
        1.0 * n.night_orders / a.assigned_users AS night_orders_per_user
    FROM assigned a
    JOIN night_orders n ON a.experiment_group = n.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 4) AS night_orders_per_assigned_user,
    ROUND(
        100.0 * (night_orders_per_user - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ())
        / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (),
        2
    ) AS pct_lift_vs_control
FROM metrics
ORDER BY experiment_group DESC;
