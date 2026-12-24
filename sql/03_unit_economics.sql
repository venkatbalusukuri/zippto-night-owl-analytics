-- Zippto Night Owl: Unit Economics Buildup by Hour Band & City (Since Launch)

-- 1. Margin bridge by Hour Band
SELECT
    hour_band,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(gmv - discount), 2) AS avg_discounted_gmv,
    ROUND(AVG(goods_margin), 2) AS avg_goods_margin_22pct,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost), 2) AS avg_night_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_contribution_margin,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin
FROM orders_clean
WHERE since_launch
GROUP BY hour_band
ORDER BY MIN(hour_ist);

-- 2. Margin bridge by City x Period (Day vs Night)
SELECT
    city,
    period_type,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS avg_gmv,
    ROUND(AVG(discount), 2) AS avg_discount,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
    ROUND(AVG(net_revenue), 2) AS avg_net_revenue,
    ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
    ROUND(AVG(packaging_cost), 2) AS avg_packaging_cost,
    ROUND(AVG(night_store_cost), 2) AS avg_night_store_cost,
    ROUND(AVG(contribution_margin), 2) AS avg_contribution_margin,
    ROUND(SUM(contribution_margin), 2) AS total_contribution_margin
FROM orders_clean
WHERE since_launch
GROUP BY city, period_type
ORDER BY city, period_type;
