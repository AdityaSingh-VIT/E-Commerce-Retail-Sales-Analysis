"""SQLite database initialization, seeding, and analytical query helpers."""

from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(__file__).resolve().parent / "ecommerce_sales.db"
SEED_SQL_PATH = PROJECT_ROOT / "01_schema_and_seed.sql"


def get_connection(enforce_fk: bool = True) -> sqlite3.Connection:
    """Open a SQLite connection with row dictionary access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(f"PRAGMA foreign_keys = {'ON' if enforce_fk else 'OFF'};")
    return conn


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    """Convert SQLite Row objects into plain JSON-serializable dicts."""
    return [dict(row) for row in rows]


def _extract_insert_statements(sql_text: str) -> list[str]:
    """Extract INSERT INTO statements from the PostgreSQL seed script."""
    pattern = re.compile(r"INSERT\s+INTO\s+.*?;", re.IGNORECASE | re.DOTALL)
    return pattern.findall(sql_text)


def init_database(force_reset: bool = False) -> None:
    """Create the 4-table schema in SQLite and load seed data if empty or resetting."""
    if force_reset and DB_PATH.exists():
        DB_PATH.unlink()

    is_new = not DB_PATH.exists()
    conn = get_connection(enforce_fk=True)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name   TEXT NOT NULL,
                email       TEXT NOT NULL UNIQUE,
                region      TEXT NOT NULL,
                signup_date TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS products (
                product_id    INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name  TEXT NOT NULL,
                category      TEXT NOT NULL,
                unit_cost     REAL NOT NULL,
                selling_price REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                order_id     INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
                order_date   TEXT NOT NULL,
                order_status TEXT NOT NULL CHECK (order_status IN ('Completed', 'Returned', 'Cancelled'))
            );

            CREATE TABLE IF NOT EXISTS order_items (
                item_id      INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id     INTEGER NOT NULL REFERENCES orders(order_id),
                product_id   INTEGER NOT NULL REFERENCES products(product_id),
                quantity     INTEGER NOT NULL,
                discount_pct REAL NOT NULL DEFAULT 0.0
            );

            CREATE INDEX IF NOT EXISTS idx_orders_customer_id ON orders(customer_id);
            CREATE INDEX IF NOT EXISTS idx_orders_order_date  ON orders(order_date);
            CREATE INDEX IF NOT EXISTS idx_orders_status      ON orders(order_status);
            CREATE INDEX IF NOT EXISTS idx_order_items_order  ON order_items(order_id);
            CREATE INDEX IF NOT EXISTS idx_order_items_prod   ON order_items(product_id);
            """
        )

        existing = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if is_new or force_reset or existing == 0:
            seed_sql = SEED_SQL_PATH.read_text(encoding="utf-8")
            for stmt in _extract_insert_statements(seed_sql):
                conn.execute(stmt)
            conn.commit()
    finally:
        conn.close()


def run_data_audit(conn: sqlite3.Connection) -> dict[str, Any]:
    """Execute Phase 1 data-quality checks and return summary + offending rows."""
    checks_sql = """
    SELECT 'customers_nulls' AS check_name, 'Null Check' AS category,
           'Critical fields missing in customers' AS description,
           COUNT(*) AS issue_count
    FROM customers
    WHERE full_name IS NULL OR TRIM(full_name) = '' OR email IS NULL OR TRIM(email) = ''
       OR region IS NULL OR TRIM(region) = '' OR signup_date IS NULL

    UNION ALL
    SELECT 'products_nulls', 'Null Check',
           'Critical fields missing in products',
           COUNT(*)
    FROM products
    WHERE product_name IS NULL OR TRIM(product_name) = '' OR category IS NULL
       OR unit_cost IS NULL OR selling_price IS NULL

    UNION ALL
    SELECT 'orders_nulls', 'Null Check',
           'Critical fields missing in orders',
           COUNT(*)
    FROM orders
    WHERE customer_id IS NULL OR order_date IS NULL OR order_status IS NULL

    UNION ALL
    SELECT 'order_items_nulls', 'Null Check',
           'Critical fields missing in order_items',
           COUNT(*)
    FROM order_items
    WHERE order_id IS NULL OR product_id IS NULL OR quantity IS NULL OR discount_pct IS NULL

    UNION ALL
    SELECT 'duplicate_order_ids', 'Uniqueness',
           'Duplicate order_id values in orders',
           COUNT(*)
    FROM (SELECT order_id FROM orders GROUP BY order_id HAVING COUNT(*) > 1)

    UNION ALL
    SELECT 'duplicate_customer_emails', 'Uniqueness',
           'Duplicate customer email addresses (case-insensitive)',
           COUNT(*)
    FROM (SELECT LOWER(email) FROM customers GROUP BY LOWER(email) HAVING COUNT(*) > 1)

    UNION ALL
    SELECT 'orphan_orders_customer', 'Referential Integrity',
           'Orders pointing to a missing customer_id',
           COUNT(*)
    FROM orders o
    LEFT JOIN customers c ON o.customer_id = c.customer_id
    WHERE c.customer_id IS NULL

    UNION ALL
    SELECT 'orphan_items_order', 'Referential Integrity',
           'Order items pointing to a missing order_id',
           COUNT(*)
    FROM order_items oi
    LEFT JOIN orders o ON oi.order_id = o.order_id
    WHERE o.order_id IS NULL

    UNION ALL
    SELECT 'orphan_items_product', 'Referential Integrity',
           'Order items pointing to a missing product_id',
           COUNT(*)
    FROM order_items oi
    LEFT JOIN products p ON oi.product_id = p.product_id
    WHERE p.product_id IS NULL

    UNION ALL
    SELECT 'orders_out_of_date_bounds', 'Date Bounds',
           'Orders dated before 2025-01-01 or in the future',
           COUNT(*)
    FROM orders
    WHERE order_date < '2025-01-01' OR order_date > MAX(DATE('now'), '2026-12-14')

    UNION ALL
    SELECT 'orders_before_customer_signup', 'Date Bounds',
           'Orders placed before the customer signup_date',
           COUNT(*)
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    WHERE o.order_date < c.signup_date

    UNION ALL
    SELECT 'invalid_item_quantity', 'Numeric Sanity',
           'Order items with zero or negative quantity',
           COUNT(*)
    FROM order_items
    WHERE quantity <= 0

    UNION ALL
    SELECT 'invalid_discount_pct', 'Numeric Sanity',
           'Order items with discount < 0% or > 100%',
           COUNT(*)
    FROM order_items
    WHERE discount_pct < 0 OR discount_pct > 1.0

    UNION ALL
    SELECT 'invalid_product_pricing', 'Numeric Sanity',
           'Products with negative cost, <=0 price, or price < cost',
           COUNT(*)
    FROM products
    WHERE unit_cost < 0 OR selling_price <= 0 OR selling_price < unit_cost;
    """
    checks = rows_to_dicts(conn.execute(checks_sql).fetchall())
    for c in checks:
        c["status"] = "PASS" if c["issue_count"] == 0 else "FAIL"

    # Fetch detailed anomalous rows so users can inspect & remediate them
    anomalous_items = rows_to_dicts(
        conn.execute(
            """
            SELECT
                oi.item_id,
                oi.order_id,
                oi.product_id,
                p.product_name,
                oi.quantity,
                oi.discount_pct,
                CASE
                    WHEN o.order_id IS NULL THEN 'Orphan order_id'
                    WHEN p.product_id IS NULL THEN 'Orphan product_id'
                    WHEN oi.quantity <= 0 THEN 'Non-positive quantity'
                    WHEN oi.discount_pct < 0 OR oi.discount_pct > 1.0 THEN 'Discount outside 0-100%'
                END AS issue_reason
            FROM order_items oi
            LEFT JOIN orders o   ON oi.order_id = o.order_id
            LEFT JOIN products p ON oi.product_id = p.product_id
            WHERE o.order_id IS NULL
               OR p.product_id IS NULL
               OR oi.quantity <= 0
               OR oi.discount_pct < 0
               OR oi.discount_pct > 1.0
            ORDER BY oi.item_id DESC;
            """
        ).fetchall()
    )

    anomalous_orders = rows_to_dicts(
        conn.execute(
            """
            SELECT
                o.order_id,
                o.customer_id,
                c.full_name AS customer_name,
                c.signup_date,
                o.order_date,
                o.order_status,
                CASE
                    WHEN c.customer_id IS NULL THEN 'Orphan customer_id'
                    WHEN o.order_date < '2025-01-01' OR o.order_date > MAX(DATE('now'), '2026-12-14') THEN 'Order date out of bounds'
                    WHEN o.order_date < c.signup_date THEN 'Order date before signup_date'
                END AS issue_reason
            FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.customer_id
            WHERE c.customer_id IS NULL
               OR o.order_date < '2025-01-01'
               OR o.order_date > MAX(DATE('now'), '2026-12-14')
               OR o.order_date < c.signup_date
            ORDER BY o.order_id DESC;
            """
        ).fetchall()
    )

    status_breakdown = rows_to_dicts(
        conn.execute(
            """
            SELECT
                o.order_status,
                COUNT(DISTINCT o.order_id) AS order_count,
                ROUND(
                    COUNT(DISTINCT o.order_id) * 100.0
                    / NULLIF((SELECT COUNT(*) FROM orders), 0),
                    2
                ) AS pct_of_orders,
                ROUND(COALESCE(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)), 0), 2) AS net_order_value
            FROM orders o
            LEFT JOIN order_items oi ON o.order_id = oi.order_id
            LEFT JOIN products p     ON oi.product_id = p.product_id
            GROUP BY o.order_status
            ORDER BY order_count DESC;
            """
        ).fetchall()
    )

    total_issues = sum(c["issue_count"] for c in checks)
    return {
        "total_issues": total_issues,
        "health_status": "Healthy" if total_issues == 0 else "Attention Required",
        "checks": checks,
        "anomalous_items": anomalous_items,
        "anomalous_orders": anomalous_orders,
        "status_breakdown": status_breakdown,
    }


def compute_analytics(
    conn: sqlite3.Connection,
    region: str | None = None,
    category: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Compute Phase 2 & Phase 3 KPIs, trends, segments, rankings, and dynamic summary."""
    where_clauses = ["1=1"]
    params: list[Any] = []
    if region and region != "All":
        where_clauses.append("c.region = ?")
        params.append(region)
    if category and category != "All":
        where_clauses.append("p.category = ?")
        params.append(category)
    if start_date:
        where_clauses.append("o.order_date >= ?")
        params.append(start_date)
    if end_date:
        where_clauses.append("o.order_date <= ?")
        params.append(end_date)

    filter_sql = " AND ".join(where_clauses)
    valid_item_guard = "oi.quantity > 0 AND oi.discount_pct BETWEEN 0.0 AND 1.0"

    # 1. Executive KPIs (Completed orders)
    kpi_row = conn.execute(
        f"""
        SELECT
            COUNT(DISTINCT CASE WHEN o.order_status = 'Completed' THEN o.order_id END) AS completed_orders,
            COUNT(DISTINCT CASE WHEN o.order_status = 'Returned'  THEN o.order_id END) AS returned_orders,
            COUNT(DISTINCT CASE WHEN o.order_status = 'Cancelled' THEN o.order_id END) AS cancelled_orders,
            COALESCE(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard} THEN oi.quantity ELSE 0 END), 0) AS total_units_sold,
            ROUND(COALESCE(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard} THEN oi.quantity * p.selling_price ELSE 0 END), 0), 2) AS gross_revenue,
            ROUND(COALESCE(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard} THEN oi.quantity * p.selling_price * oi.discount_pct ELSE 0 END), 0), 2) AS total_discounts_given,
            ROUND(COALESCE(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard} THEN oi.quantity * p.selling_price * (1.0 - oi.discount_pct) ELSE 0 END), 0), 2) AS net_revenue,
            ROUND(COALESCE(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard} THEN oi.quantity * p.unit_cost ELSE 0 END), 0), 2) AS total_cogs
        FROM orders o
        JOIN customers c    ON o.customer_id = c.customer_id
        JOIN order_items oi ON o.order_id = oi.order_id
        JOIN products p     ON oi.product_id = p.product_id
        WHERE {filter_sql};
        """,
        params,
    ).fetchone()

    kpis = dict(kpi_row)
    net_rev = kpis["net_revenue"] or 0.0
    cogs = kpis["total_cogs"] or 0.0
    gross_profit = round(net_rev - cogs, 2)
    kpis["gross_profit"] = gross_profit
    kpis["gross_margin_pct"] = round((gross_profit / net_rev * 100.0) if net_rev > 0 else 0.0, 2)
    fulfilled_base = (kpis["completed_orders"] or 0) + (kpis["returned_orders"] or 0)
    kpis["return_rate_pct"] = round(
        ((kpis["returned_orders"] or 0) / fulfilled_base * 100.0) if fulfilled_base > 0 else 0.0,
        2,
    )
    kpis["avg_order_value"] = round(
        (net_rev / kpis["completed_orders"]) if (kpis["completed_orders"] or 0) > 0 else 0.0,
        2,
    )

    # 2. Monthly Trends & MoM Growth (CTE + LAG)
    monthly_trends = rows_to_dicts(
        conn.execute(
            f"""
            WITH monthly_sales AS (
                SELECT
                    strftime('%Y-%m', o.order_date) AS sales_month,
                    COUNT(DISTINCT o.order_id) AS order_count,
                    SUM(oi.quantity) AS units_sold,
                    ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)), 2) AS net_revenue,
                    ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct) - oi.quantity * p.unit_cost), 2) AS gross_profit
                FROM orders o
                JOIN customers c    ON o.customer_id = c.customer_id
                JOIN order_items oi ON o.order_id = oi.order_id
                JOIN products p     ON oi.product_id = p.product_id
                WHERE o.order_status = 'Completed' AND {valid_item_guard} AND {filter_sql}
                GROUP BY 1
            )
            SELECT
                sales_month,
                order_count,
                units_sold,
                net_revenue,
                gross_profit,
                ROUND(gross_profit * 100.0 / NULLIF(net_revenue, 0), 2) AS gross_margin_pct,
                ROUND(
                    (net_revenue - LAG(net_revenue) OVER (ORDER BY sales_month))
                    * 100.0 / NULLIF(LAG(net_revenue) OVER (ORDER BY sales_month), 0),
                    2
                ) AS mom_growth_pct
            FROM monthly_sales
            ORDER BY sales_month;
            """,
            params,
        ).fetchall()
    )

    # 3. Category Performance & Return Rates
    category_performance = rows_to_dicts(
        conn.execute(
            f"""
            SELECT
                p.category,
                COUNT(DISTINCT CASE WHEN o.order_status = 'Completed' THEN o.order_id END) AS completed_orders,
                COUNT(DISTINCT CASE WHEN o.order_status = 'Returned'  THEN o.order_id END) AS returned_orders,
                COUNT(DISTINCT o.order_id) AS total_orders,
                ROUND(
                    COUNT(DISTINCT CASE WHEN o.order_status = 'Returned' THEN o.order_id END) * 100.0
                    / NULLIF(COUNT(DISTINCT CASE WHEN o.order_status IN ('Completed', 'Returned') THEN o.order_id END), 0),
                    2
                ) AS return_rate_pct,
                ROUND(AVG(CASE WHEN {valid_item_guard} THEN oi.discount_pct ELSE NULL END) * 100.0, 2) AS avg_discount_pct,
                ROUND(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard}
                               THEN oi.quantity * p.selling_price * (1.0 - oi.discount_pct) ELSE 0 END), 2) AS net_revenue,
                ROUND(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard}
                               THEN oi.quantity * p.selling_price * (1.0 - oi.discount_pct) - oi.quantity * p.unit_cost ELSE 0 END), 2) AS gross_profit,
                ROUND(
                    SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard}
                             THEN oi.quantity * p.selling_price * (1.0 - oi.discount_pct) - oi.quantity * p.unit_cost ELSE 0 END)
                    * 100.0 / NULLIF(SUM(CASE WHEN o.order_status = 'Completed' AND {valid_item_guard}
                                              THEN oi.quantity * p.selling_price * (1.0 - oi.discount_pct) ELSE 0 END), 0),
                    2
                ) AS gross_margin_pct
            FROM orders o
            JOIN customers c    ON o.customer_id = c.customer_id
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p     ON oi.product_id = p.product_id
            WHERE {filter_sql}
            GROUP BY p.category
            ORDER BY net_revenue DESC;
            """,
            params,
        ).fetchall()
    )

    # 4. Regional AOV & Basket Size
    regional_aov = rows_to_dicts(
        conn.execute(
            f"""
            WITH order_totals AS (
                SELECT
                    o.order_id,
                    c.region,
                    SUM(oi.quantity) AS basket_units,
                    SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)) AS order_revenue,
                    SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct) - oi.quantity * p.unit_cost) AS order_profit
                FROM orders o
                JOIN customers c    ON o.customer_id = c.customer_id
                JOIN order_items oi ON o.order_id = oi.order_id
                JOIN products p     ON oi.product_id = p.product_id
                WHERE o.order_status = 'Completed' AND {valid_item_guard} AND {filter_sql}
                GROUP BY o.order_id, c.region
            )
            SELECT
                region,
                COUNT(*) AS completed_orders,
                ROUND(AVG(basket_units), 2) AS avg_basket_size,
                ROUND(AVG(order_revenue), 2) AS avg_order_value,
                ROUND(SUM(order_revenue), 2) AS total_net_revenue,
                ROUND(SUM(order_profit), 2) AS total_gross_profit
            FROM order_totals
            GROUP BY region
            ORDER BY total_net_revenue DESC;
            """,
            params,
        ).fetchall()
    )

    # 5. Repeat Buyer Rate & Revenue Share
    buyer_segments = rows_to_dicts(
        conn.execute(
            f"""
            WITH customer_orders AS (
                SELECT
                    c.customer_id,
                    c.full_name,
                    c.region,
                    COUNT(DISTINCT o.order_id) AS order_count,
                    SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)) AS total_spent
                FROM customers c
                JOIN orders o       ON c.customer_id = o.customer_id
                JOIN order_items oi ON o.order_id = oi.order_id
                JOIN products p     ON oi.product_id = p.product_id
                WHERE o.order_status = 'Completed' AND {valid_item_guard} AND {filter_sql}
                GROUP BY c.customer_id, c.full_name, c.region
            ),
            segmented AS (
                SELECT
                    *,
                    CASE WHEN order_count > 1 THEN 'Repeat Buyer' ELSE 'One-Time Buyer' END AS buyer_type
                FROM customer_orders
            )
            SELECT
                buyer_type,
                COUNT(*) AS customer_count,
                ROUND(COUNT(*) * 100.0 / NULLIF(SUM(COUNT(*)) OVER (), 0), 2) AS pct_of_customers,
                SUM(order_count) AS total_orders,
                ROUND(SUM(total_spent), 2) AS segment_revenue,
                ROUND(SUM(total_spent) * 100.0 / NULLIF(SUM(SUM(total_spent)) OVER (), 0), 2) AS revenue_share_pct,
                ROUND(AVG(total_spent), 2) AS avg_lifetime_value
            FROM segmented
            GROUP BY buyer_type
            ORDER BY segment_revenue DESC;
            """,
            params,
        ).fetchall()
    )

    repeat_row = next((b for b in buyer_segments if b["buyer_type"] == "Repeat Buyer"), None)
    kpis["repeat_buyer_rate_pct"] = repeat_row["pct_of_customers"] if repeat_row else 0.0
    kpis["repeat_revenue_share_pct"] = repeat_row["revenue_share_pct"] if repeat_row else 0.0

    # 6. Top 3 Products per Category (DENSE_RANK)
    top_products = rows_to_dicts(
        conn.execute(
            f"""
            WITH product_profits AS (
                SELECT
                    p.product_id,
                    p.product_name,
                    p.category,
                    SUM(oi.quantity) AS units_sold,
                    ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)), 2) AS net_revenue,
                    ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct) - oi.quantity * p.unit_cost), 2) AS total_profit
                FROM orders o
                JOIN customers c    ON o.customer_id = c.customer_id
                JOIN order_items oi ON o.order_id = oi.order_id
                JOIN products p     ON oi.product_id = p.product_id
                WHERE o.order_status = 'Completed' AND {valid_item_guard} AND {filter_sql}
                GROUP BY p.product_id, p.product_name, p.category
            ),
            ranked AS (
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
            FROM ranked
            WHERE profit_rank <= 3
            ORDER BY category, profit_rank;
            """,
            params,
        ).fetchall()
    )

    # 7. Top Customers
    top_customers = rows_to_dicts(
        conn.execute(
            f"""
            SELECT
                c.customer_id,
                c.full_name,
                c.region,
                COUNT(DISTINCT o.order_id) AS completed_orders,
                SUM(oi.quantity) AS total_units,
                ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)), 2) AS lifetime_spend
            FROM customers c
            JOIN orders o       ON c.customer_id = o.customer_id
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p     ON oi.product_id = p.product_id
            WHERE o.order_status = 'Completed' AND {valid_item_guard} AND {filter_sql}
            GROUP BY c.customer_id, c.full_name, c.region
            ORDER BY lifetime_spend DESC
            LIMIT 8;
            """,
            params,
        ).fetchall()
    )

    # 8. Dynamic Executive Summary & Business Recommendations
    recommendations = _build_recommendations(
        kpis=kpis,
        monthly_trends=monthly_trends,
        category_performance=category_performance,
        regional_aov=regional_aov,
        buyer_segments=buyer_segments,
        top_products=top_products,
    )

    return {
        "kpis": kpis,
        "monthly_trends": monthly_trends,
        "category_performance": category_performance,
        "regional_aov": regional_aov,
        "buyer_segments": buyer_segments,
        "top_products": top_products,
        "top_customers": top_customers,
        "recommendations": recommendations,
    }


def _build_recommendations(
    kpis: dict[str, Any],
    monthly_trends: list[dict[str, Any]],
    category_performance: list[dict[str, Any]],
    regional_aov: list[dict[str, Any]],
    buyer_segments: list[dict[str, Any]],
    top_products: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Generate live business recommendations derived directly from query outputs."""
    recs: list[dict[str, str]] = []

    if category_performance:
        highest_return_cat = max(category_performance, key=lambda c: c.get("return_rate_pct") or 0)
        if (highest_return_cat.get("return_rate_pct") or 0) > 0:
            recs.append(
                {
                    "title": f"Curb Discounting & Address Returns in {highest_return_cat['category']}",
                    "metric": f"{highest_return_cat['return_rate_pct']}% return rate | {highest_return_cat['avg_discount_pct']}% avg discount",
                    "insight": (
                        f"{highest_return_cat['category']} carries the highest return rate "
                        f"({highest_return_cat['return_rate_pct']}%) alongside heavy average discounting "
                        f"({highest_return_cat['avg_discount_pct']}%). Audit sizing/product descriptions "
                        "and tighten promo eligibility to protect gross margin."
                    ),
                    "priority": "High",
                }
            )

        best_margin_cat = max(category_performance, key=lambda c: c.get("gross_profit") or 0)
        recs.append(
            {
                "title": f"Double Down on High-Profit Category: {best_margin_cat['category']}",
                "metric": f"${best_margin_cat['gross_profit']:,.2f} profit ({best_margin_cat['gross_margin_pct']}% margin)",
                "insight": (
                    f"{best_margin_cat['category']} leads total gross profit at "
                    f"${best_margin_cat['gross_profit']:,.2f} with a {best_margin_cat['return_rate_pct']}% return rate. "
                    "Prioritize bundle cross-sells and ad spend around its top-ranked SKUs."
                ),
                "priority": "Opportunity",
            }
        )

    if monthly_trends:
        peak_month = max(monthly_trends, key=lambda m: m.get("net_revenue") or 0)
        growth_str = (
            f"{peak_month['mom_growth_pct']:+.1f}% MoM"
            if peak_month.get("mom_growth_pct") is not None
            else "Baseline month"
        )
        recs.append(
            {
                "title": f"Plan Inventory Ahead of Peak Month ({peak_month['sales_month']})",
                "metric": f"${peak_month['net_revenue']:,.2f} net revenue ({growth_str})",
                "insight": (
                    f"{peak_month['sales_month']} is the strongest revenue month with "
                    f"{peak_month['order_count']} completed orders and ${peak_month['net_revenue']:,.2f} in net sales. "
                    "Front-load supplier restocking 4–6 weeks prior to avoid stockouts on top sellers."
                ),
                "priority": "Planning",
            }
        )

    repeat_seg = next((b for b in buyer_segments if b["buyer_type"] == "Repeat Buyer"), None)
    if repeat_seg:
        recs.append(
            {
                "title": "Expand Post-Purchase Retention for One-Time Buyers",
                "metric": f"{repeat_seg['revenue_share_pct']}% of revenue from {repeat_seg['pct_of_customers']}% repeat buyers",
                "insight": (
                    f"Repeat customers drive {repeat_seg['revenue_share_pct']}% of completed revenue with an average LTV of "
                    f"${repeat_seg['avg_lifetime_value']:,.2f}. Trigger 30-day follow-up offers on complementary "
                    "Accessories to convert first-time buyers into repeat purchasers."
                ),
                "priority": "Growth",
            }
        )

    if regional_aov:
        top_region = regional_aov[0]
        recs.append(
            {
                "title": f"Replicate {top_region['region']} Region Merchandising Playbook",
                "metric": f"${top_region['avg_order_value']:,.2f} AOV | {top_region['avg_basket_size']} items/order",
                "insight": (
                    f"{top_region['region']} leads regional net revenue at ${top_region['total_net_revenue']:,.2f}. "
                    "Use its basket-building bundles in lower-AOV regions to lift order values."
                ),
                "priority": "Regional",
            }
        )

    return recs
