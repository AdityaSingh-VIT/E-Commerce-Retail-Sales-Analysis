-- ============================================================================
-- 04_customer_behavior.sql
-- Phase 3: Customer Behavior, Retention & Product Ranking (PostgreSQL Syntax)
-- ============================================================================

-- 1. Average Order Value (AOV) & Basket Size by Region
WITH order_totals AS (
    SELECT
        o.order_id,
        c.region,
        SUM(oi.quantity)                                                      AS basket_units,
        SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct))            AS order_revenue,
        SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)
            - oi.quantity * p.unit_cost)                                      AS order_profit
    FROM orders o
    JOIN customers c    ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p     ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
    GROUP BY o.order_id, c.region
)
SELECT
    region,
    COUNT(*)                            AS completed_orders,
    ROUND(AVG(basket_units), 2)         AS avg_basket_size,
    ROUND(AVG(order_revenue), 2)        AS avg_order_value,
    ROUND(SUM(order_revenue), 2)        AS total_net_revenue,
    ROUND(SUM(order_profit), 2)         AS total_gross_profit
FROM order_totals
GROUP BY region
ORDER BY total_net_revenue DESC;


-- 2. Repeat Buyer Rate & Revenue Share (One-Time vs. Repeat Buyers)
WITH customer_orders AS (
    SELECT
        c.customer_id,
        c.full_name,
        c.region,
        COUNT(DISTINCT o.order_id)                                            AS order_count,
        SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct))            AS total_spent
    FROM customers c
    JOIN orders o       ON c.customer_id = o.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p     ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
    GROUP BY c.customer_id, c.full_name, c.region
),
buyer_segments AS (
    SELECT
        *,
        CASE WHEN order_count > 1 THEN 'Repeat Buyer' ELSE 'One-Time Buyer' END AS buyer_type
    FROM customer_orders
)
SELECT
    buyer_type,
    COUNT(*)                                                                  AS customer_count,
    ROUND(COUNT(*) * 100.0 / NULLIF(SUM(COUNT(*)) OVER (), 0), 2)             AS pct_of_customers,
    SUM(order_count)                                                          AS total_orders,
    ROUND(SUM(total_spent), 2)                                                AS segment_revenue,
    ROUND(SUM(total_spent) * 100.0 / NULLIF(SUM(SUM(total_spent)) OVER (), 0), 2) AS revenue_share_pct,
    ROUND(AVG(total_spent), 2)                                                AS avg_lifetime_value
FROM buyer_segments
GROUP BY buyer_type
ORDER BY segment_revenue DESC;


-- 3. Top 3 Most Profitable Products per Category (DENSE_RANK)
WITH product_profits AS (
    SELECT
        p.product_id,
        p.product_name,
        p.category,
        SUM(oi.quantity)                                                      AS units_sold,
        ROUND(SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)), 2)  AS net_revenue,
        ROUND(
            SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)
                - oi.quantity * p.unit_cost),
            2
        )                                                                     AS total_profit
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p     ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
    GROUP BY p.product_id, p.product_name, p.category
),
ranked_products AS (
    SELECT
        *,
        DENSE_RANK() OVER (PARTITION BY category ORDER BY total_profit DESC) AS profit_rank
    FROM product_profits
)
SELECT
    category,
    profit_rank,
    product_name,
    units_sold,
    net_revenue,
    total_profit
FROM ranked_products
WHERE profit_rank <= 3
ORDER BY category, profit_rank;
