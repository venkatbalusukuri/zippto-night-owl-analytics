-- Zippto Night Owl: Reference SQL Cleaning Pipeline (DuckDB)
-- Demonstrates full raw -> clean transformation directly in SQL.

CREATE OR REPLACE VIEW v_raw_standardized AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    CASE lower(trim(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
    END AS city,
    city AS city_raw,
    created_at,
    source_system,
    (source_system = 'legacy_pos') AS was_utc,
    -- Convert UTC ('legacy_pos', trailing Z) to IST (+05:30); keep 'app' as IST
    CASE
        WHEN source_system = 'legacy_pos'
            THEN CAST(created_at AS TIMESTAMPTZ) AT TIME ZONE 'Asia/Kolkata'
        ELSE CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM raw_orders;

-- Deduplicate by order_id (preferring 'app' IST row when identical copies exist across systems)
CREATE OR REPLACE VIEW v_orders_dedup AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY was_utc ASC) AS rn
    FROM v_raw_standardized
)
WHERE rn = 1;

-- Remove QA/test orders
CREATE OR REPLACE VIEW v_orders_no_test AS
SELECT *
FROM v_orders_dedup
WHERE NOT is_test;

-- Separate refund rows and attach to parent DELIVERED order via base order_id
-- (preserves parent order's IST timestamp, hour band, city, and week despite +6h refund lag)
CREATE OR REPLACE VIEW v_refunds_by_order AS
SELECT
    regexp_replace(order_id, '-R$', '') AS parent_order_id,
    -gmv AS refund_gmv,
    created_at_ist AS refunded_at_ist
FROM v_orders_no_test
WHERE status = 'REFUNDED';

-- Final delivered orders view enriched with dimensions, refunds, and unit economics
CREATE OR REPLACE VIEW v_delivered_enriched AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date,
    EXTRACT(hour FROM o.created_at_ist)::INT AS hour_ist,
    (EXTRACT(hour FROM o.created_at_ist) BETWEEN 0 AND 3) AS is_night,
    (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    o.gmv,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    o.gmv - COALESCE(r.refund_gmv, 0.0) AS net_gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS on_time,
    rc.rider_cost_per_order,
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    7.0 AS packaging_cost,
    s.night_enabled,
    e.experiment_group
FROM v_orders_no_test o
LEFT JOIN v_refunds_by_order r ON o.order_id = r.parent_order_id
LEFT JOIN cost_rider_by_hour rc ON EXTRACT(hour FROM o.created_at_ist)::INT = rc.hour
LEFT JOIN stores s ON o.store_id = s.store_id
LEFT JOIN experiment_assignment e ON o.customer_id = e.customer_id
WHERE o.status = 'DELIVERED';
