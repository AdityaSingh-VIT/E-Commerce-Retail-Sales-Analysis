-- ============================================================================
-- 02_data_validation.sql
-- Phase 1: Data Validation & Cleaning (PostgreSQL Syntax)
-- Audits table integrity before any KPI or revenue calculations are trusted.
-- ============================================================================

-- 1. Null checks across critical columns
SELECT 'customers_nulls' AS check_name,
       COUNT(*) AS issue_count
FROM customers
WHERE full_name IS NULL OR email IS NULL OR region IS NULL OR signup_date IS NULL

UNION ALL
SELECT 'products_nulls',
       COUNT(*)
FROM products
WHERE product_name IS NULL OR category IS NULL OR unit_cost IS NULL OR selling_price IS NULL

UNION ALL
SELECT 'orders_nulls',
       COUNT(*)
FROM orders
WHERE customer_id IS NULL OR order_date IS NULL OR order_status IS NULL

UNION ALL
SELECT 'order_items_nulls',
       COUNT(*)
FROM order_items
WHERE order_id IS NULL OR product_id IS NULL OR quantity IS NULL OR discount_pct IS NULL;


-- 2. Duplicate primary key / business key checks
SELECT 'duplicate_order_ids' AS check_name,
       COUNT(*) AS issue_count
FROM (
    SELECT order_id
    FROM orders
    GROUP BY order_id
    HAVING COUNT(*) > 1
) dup_orders

UNION ALL
SELECT 'duplicate_customer_emails',
       COUNT(*)
FROM (
    SELECT LOWER(email)
    FROM customers
    GROUP BY LOWER(email)
    HAVING COUNT(*) > 1
) dup_emails;


-- 3. Orphan foreign key checks
SELECT 'orphan_orders_customer' AS check_name,
       COUNT(*) AS issue_count
FROM orders o
LEFT JOIN customers c ON o.customer_id = c.customer_id
WHERE c.customer_id IS NULL

UNION ALL
SELECT 'orphan_items_order',
       COUNT(*)
FROM order_items oi
LEFT JOIN orders o ON oi.order_id = o.order_id
WHERE o.order_id IS NULL

UNION ALL
SELECT 'orphan_items_product',
       COUNT(*)
FROM order_items oi
LEFT JOIN products p ON oi.product_id = p.product_id
WHERE p.product_id IS NULL;


-- 4. Date bounds & sequence checks
SELECT 'orders_out_of_date_bounds' AS check_name,
       COUNT(*) AS issue_count
FROM orders
WHERE order_date < DATE '2025-01-01'
   OR order_date > CURRENT_DATE

UNION ALL
SELECT 'orders_before_customer_signup',
       COUNT(*)
FROM orders o
JOIN customers c ON o.customer_id = c.customer_id
WHERE o.order_date < c.signup_date;


-- 5. Numeric & pricing sanity checks (negative quantity, >100% discount, negative margin)
SELECT 'invalid_item_quantity' AS check_name,
       COUNT(*) AS issue_count
FROM order_items
WHERE quantity <= 0

UNION ALL
SELECT 'invalid_discount_pct',
       COUNT(*)
FROM order_items
WHERE discount_pct < 0 OR discount_pct > 1.0

UNION ALL
SELECT 'invalid_product_pricing',
       COUNT(*)
FROM products
WHERE unit_cost < 0 OR selling_price <= 0 OR selling_price < unit_cost;


-- 6. Order Status Breakdown (Isolating Completed vs. Returned vs. Cancelled)
SELECT
    order_status,
    COUNT(DISTINCT o.order_id) AS order_count,
    ROUND(
        COUNT(DISTINCT o.order_id) * 100.0 / NULLIF(SUM(COUNT(DISTINCT o.order_id)) OVER (), 0),
        2
    ) AS pct_of_orders,
    ROUND(SUM(oi.quantity * p.selling_price * (1 - oi.discount_pct)), 2) AS net_order_value
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p     ON oi.product_id = p.product_id
GROUP BY order_status
ORDER BY order_count DESC;
