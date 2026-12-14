-- ============================================================================
-- 03_kpi_and_revenue.sql
-- Phase 2: Core Revenue, Margin & Trend Analysis (PostgreSQL Syntax)
-- ============================================================================

-- 1. Executive KPI Summary (Completed Orders Only for Net Revenue & Profit)
SELECT
    COUNT(DISTINCT o.order_id)                                              AS completed_orders,
    SUM(oi.quantity)                                                        AS total_units_sold,
    ROUND(SUM(oi.quantity * p.selling_price), 2)                            AS gross_revenue,
    ROUND(SUM(oi.quantity * p.selling_price * oi.discount_pct), 2)          AS total_discounts_given,
    ROUND(SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)), 2)    AS net_revenue,
    ROUND(SUM(oi.quantity * p.unit_cost), 2)                                AS total_cogs,
    ROUND(
        SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct))
        - SUM(oi.quantity * p.unit_cost),
        2
    )                                                                       AS gross_profit,
    ROUND(
        (
            SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct))
            - SUM(oi.quantity * p.unit_cost)
        ) / NULLIF(SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)), 0) * 100,
        2
    )                                                                       AS gross_margin_pct
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p     ON oi.product_id = p.product_id
WHERE o.order_status = 'Completed';


-- 2. Monthly Revenue Trends & Month-over-Month (MoM) Growth
WITH monthly_sales AS (
    SELECT
        DATE_TRUNC('month', o.order_date)::DATE                               AS sales_month,
        COUNT(DISTINCT o.order_id)                                            AS order_count,
        ROUND(SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)), 2)  AS net_revenue,
        ROUND(
            SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct))
            - SUM(oi.quantity * p.unit_cost),
            2
        )                                                                     AS gross_profit
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p     ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
    GROUP BY 1
)
SELECT
    sales_month,
    order_count,
    net_revenue,
    gross_profit,
    ROUND(gross_profit / NULLIF(net_revenue, 0) * 100, 2) AS gross_margin_pct,
    ROUND(
        (net_revenue - LAG(net_revenue) OVER (ORDER BY sales_month))
        / NULLIF(LAG(net_revenue) OVER (ORDER BY sales_month), 0) * 100,
        2
    ) AS mom_growth_pct
FROM monthly_sales
ORDER BY sales_month;


-- 3. Category Performance, Discount Impact & Return Rates
SELECT
    p.category,
    COUNT(DISTINCT CASE WHEN o.order_status = 'Completed' THEN o.order_id END) AS completed_orders,
    COUNT(DISTINCT CASE WHEN o.order_status = 'Returned'  THEN o.order_id END) AS returned_orders,
    COUNT(DISTINCT o.order_id)                                                 AS total_orders,
    ROUND(
        COUNT(DISTINCT CASE WHEN o.order_status = 'Returned' THEN o.order_id END) * 100.0
        / NULLIF(COUNT(DISTINCT CASE WHEN o.order_status IN ('Completed', 'Returned') THEN o.order_id END), 0),
        2
    )                                                                          AS return_rate_pct,
    ROUND(AVG(oi.discount_pct) * 100, 2)                                       AS avg_discount_pct,
    ROUND(SUM(CASE WHEN o.order_status = 'Completed'
                   THEN oi.quantity * p.selling_price * (1 - oi.discount_pct) ELSE 0 END), 2) AS net_revenue,
    ROUND(SUM(CASE WHEN o.order_status = 'Completed'
                   THEN oi.quantity * p.selling_price * (1 - oi.discount_pct) - oi.quantity * p.unit_cost ELSE 0 END), 2) AS gross_profit,
    ROUND(
        SUM(CASE WHEN o.order_status = 'Completed'
                 THEN oi.quantity * p.selling_price * (1 - oi.discount_pct) - oi.quantity * p.unit_cost ELSE 0 END)
        / NULLIF(SUM(CASE WHEN o.order_status = 'Completed'
                          THEN oi.quantity * p.selling_price * (1 - oi.discount_pct) ELSE 0 END), 0) * 100,
        2
    )                                                                          AS gross_margin_pct
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p     ON oi.product_id = p.product_id
GROUP BY p.category
ORDER BY net_revenue DESC;
