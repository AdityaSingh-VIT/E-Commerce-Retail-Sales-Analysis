"""FastAPI backend for E-Commerce & Retail Sales Analysis."""

from __future__ import annotations

import csv
import io
import sqlite3
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.db import (
    DB_PATH,
    PROJECT_ROOT,
    compute_analytics,
    get_connection,
    init_database,
    rows_to_dicts,
    run_data_audit,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="E-Commerce & Retail Sales Analysis",
    description="Interactive SQL analytics, data quality audit, and KPI dashboard",
    version="1.0.0",
)


@app.on_event("startup")
def on_startup() -> None:
    """Initialize and seed SQLite database on server start."""
    init_database(force_reset=False)


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------
class CustomerCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=160)
    region: str = Field(..., min_length=1, max_length=50)
    signup_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")


class ProductCreate(BaseModel):
    product_name: str = Field(..., min_length=1, max_length=150)
    category: str = Field(..., min_length=1, max_length=80)
    unit_cost: float = Field(..., ge=0)
    selling_price: float = Field(..., gt=0)


class OrderItemInput(BaseModel):
    product_id: int
    quantity: int
    discount_pct: float = 0.0  # decimal e.g. 0.10 = 10%


class OrderCreate(BaseModel):
    customer_id: int
    order_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    order_status: Literal["Completed", "Returned", "Cancelled"] = "Completed"
    items: list[OrderItemInput] = Field(..., min_length=1)
    allow_unvalidated: bool = False


class OrderStatusUpdate(BaseModel):
    order_status: Literal["Completed", "Returned", "Cancelled"]


class CsvImportRequest(BaseModel):
    target: Literal["customers", "products", "orders"]
    csv_text: str = Field(..., min_length=1)
    allow_unvalidated: bool = False


class SqlRunRequest(BaseModel):
    query: str = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Analytics & Audit Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/analytics")
def get_analytics(
    region: str | None = Query(default=None),
    category: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
) -> dict[str, Any]:
    conn = get_connection()
    try:
        return compute_analytics(
            conn,
            region=region,
            category=category,
            start_date=start_date,
            end_date=end_date,
        )
    finally:
        conn.close()


@app.get("/api/audit")
def get_audit() -> dict[str, Any]:
    conn = get_connection()
    try:
        return run_data_audit(conn)
    finally:
        conn.close()


@app.post("/api/audit/inject-sample-issues")
def inject_sample_issues() -> dict[str, Any]:
    """Insert 3 sample anomalous records so users can test Phase 1 audit checks."""
    conn = get_connection(enforce_fk=False)
    try:
        cur = conn.cursor()
        # 1. Order placed before customer signup_date
        cur.execute(
            "INSERT INTO orders (customer_id, order_date, order_status) VALUES (24, '2026-01-02', 'Completed')"
        )
        early_order_id = cur.lastrowid
        cur.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, discount_pct) VALUES (?, 1, 1, 0.10)",
            (early_order_id,),
        )

        # 2. Negative quantity & >100% discount on a recent order
        cur.execute(
            "INSERT INTO orders (customer_id, order_date, order_status) VALUES (1, '2026-12-10', 'Completed')"
        )
        bad_item_order_id = cur.lastrowid
        cur.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, discount_pct) VALUES (?, 2, -2, 0.15)",
            (bad_item_order_id,),
        )
        cur.execute(
            "INSERT INTO order_items (order_id, product_id, quantity, discount_pct) VALUES (?, 3, 1, 1.35)",
            (bad_item_order_id,),
        )
        conn.commit()
        return {"message": "Injected 3 sample data quality anomalies.", "audit": run_data_audit(conn)}
    finally:
        conn.close()


@app.delete("/api/audit/item/{item_id}")
def delete_audit_item(item_id: int) -> dict[str, Any]:
    conn = get_connection(enforce_fk=False)
    try:
        cur = conn.execute("DELETE FROM order_items WHERE item_id = ?", (item_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Order item not found.")
        conn.commit()
        return {"message": f"Deleted order_item #{item_id}.", "audit": run_data_audit(conn)}
    finally:
        conn.close()


@app.delete("/api/audit/order/{order_id}")
def delete_audit_order(order_id: int) -> dict[str, Any]:
    conn = get_connection(enforce_fk=False)
    try:
        conn.execute("DELETE FROM order_items WHERE order_id = ?", (order_id,))
        cur = conn.execute("DELETE FROM orders WHERE order_id = ?", (order_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Order not found.")
        conn.commit()
        return {"message": f"Deleted order #{order_id} and its items.", "audit": run_data_audit(conn)}
    finally:
        conn.close()


@app.post("/api/audit/auto-clean")
def auto_clean_anomalies() -> dict[str, Any]:
    """Remove all order_items and orders failing Phase 1 validation checks."""
    conn = get_connection(enforce_fk=False)
    try:
        conn.execute(
            """
            DELETE FROM order_items
            WHERE quantity <= 0
               OR discount_pct < 0
               OR discount_pct > 1.0
               OR order_id NOT IN (SELECT order_id FROM orders)
               OR product_id NOT IN (SELECT product_id FROM products);
            """
        )
        bad_order_ids = [
            row[0]
            for row in conn.execute(
                """
                SELECT o.order_id
                FROM orders o
                LEFT JOIN customers c ON o.customer_id = c.customer_id
                WHERE c.customer_id IS NULL
                   OR o.order_date < '2025-01-01'
                   OR o.order_date > MAX(DATE('now'), '2026-12-14')
                   OR o.order_date < c.signup_date;
                """
            ).fetchall()
        ]
        if bad_order_ids:
            placeholders = ",".join("?" for _ in bad_order_ids)
            conn.execute(f"DELETE FROM order_items WHERE order_id IN ({placeholders})", bad_order_ids)
            conn.execute(f"DELETE FROM orders WHERE order_id IN ({placeholders})", bad_order_ids)

        # Clean up orders left with zero items after bad item removal
        conn.execute(
            "DELETE FROM orders WHERE order_id NOT IN (SELECT DISTINCT order_id FROM order_items);"
        )
        conn.commit()
        return {"message": "Cleaned invalid records.", "audit": run_data_audit(conn)}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Data Management & Ingestion Endpoints
# ---------------------------------------------------------------------------
@app.get("/api/tables")
def get_tables() -> dict[str, Any]:
    conn = get_connection()
    try:
        customers = rows_to_dicts(
            conn.execute("SELECT * FROM customers ORDER BY customer_id DESC").fetchall()
        )
        products = rows_to_dicts(
            conn.execute("SELECT * FROM products ORDER BY category, product_name").fetchall()
        )
        orders = rows_to_dicts(
            conn.execute(
                """
                SELECT
                    o.order_id,
                    o.customer_id,
                    c.full_name AS customer_name,
                    c.region,
                    o.order_date,
                    o.order_status,
                    COUNT(oi.item_id) AS item_lines,
                    COALESCE(SUM(oi.quantity), 0) AS total_units,
                    ROUND(COALESCE(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)), 0), 2) AS net_total
                FROM orders o
                LEFT JOIN customers c    ON o.customer_id = c.customer_id
                LEFT JOIN order_items oi ON o.order_id = oi.order_id
                LEFT JOIN products p     ON oi.product_id = p.product_id
                GROUP BY o.order_id
                ORDER BY o.order_date DESC, o.order_id DESC
                LIMIT 100;
                """
            ).fetchall()
        )
        regions = [
            r[0]
            for r in conn.execute("SELECT DISTINCT region FROM customers ORDER BY region").fetchall()
        ]
        categories = [
            r[0]
            for r in conn.execute("SELECT DISTINCT category FROM products ORDER BY category").fetchall()
        ]
        return {
            "customers": customers,
            "products": products,
            "orders": orders,
            "regions": regions,
            "categories": categories,
        }
    finally:
        conn.close()


@app.post("/api/customers")
def create_customer(payload: CustomerCreate) -> dict[str, Any]:
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO customers (full_name, email, region, signup_date) VALUES (?, ?, ?, ?)",
            (payload.full_name.strip(), payload.email.strip(), payload.region.strip(), payload.signup_date),
        )
        conn.commit()
        return {"customer_id": cur.lastrowid, "message": "Customer added."}
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"Database integrity error: {exc}") from exc
    finally:
        conn.close()


@app.post("/api/products")
def create_product(payload: ProductCreate) -> dict[str, Any]:
    if payload.selling_price < payload.unit_cost:
        raise HTTPException(status_code=400, detail="Selling price must be >= unit cost.")
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO products (product_name, category, unit_cost, selling_price) VALUES (?, ?, ?, ?)",
            (payload.product_name.strip(), payload.category.strip(), payload.unit_cost, payload.selling_price),
        )
        conn.commit()
        return {"product_id": cur.lastrowid, "message": "Product added."}
    finally:
        conn.close()


@app.post("/api/orders")
def create_order(payload: OrderCreate) -> dict[str, Any]:
    conn = get_connection(enforce_fk=not payload.allow_unvalidated)
    try:
        if not payload.allow_unvalidated:
            cust = conn.execute(
                "SELECT signup_date FROM customers WHERE customer_id = ?",
                (payload.customer_id,),
            ).fetchone()
            if not cust:
                raise HTTPException(status_code=404, detail="Customer not found.")
            if payload.order_date < cust["signup_date"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Order date ({payload.order_date}) cannot be before customer signup ({cust['signup_date']}).",
                )
            for item in payload.items:
                if item.quantity <= 0:
                    raise HTTPException(status_code=400, detail="Quantity must be greater than 0.")
                if item.discount_pct < 0 or item.discount_pct > 1.0:
                    raise HTTPException(status_code=400, detail="Discount must be between 0% and 100%.")
                prod = conn.execute(
                    "SELECT 1 FROM products WHERE product_id = ?", (item.product_id,)
                ).fetchone()
                if not prod:
                    raise HTTPException(status_code=404, detail=f"Product #{item.product_id} not found.")

        cur = conn.execute(
            "INSERT INTO orders (customer_id, order_date, order_status) VALUES (?, ?, ?)",
            (payload.customer_id, payload.order_date, payload.order_status),
        )
        order_id = cur.lastrowid
        for item in payload.items:
            conn.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, discount_pct) VALUES (?, ?, ?, ?)",
                (order_id, item.product_id, item.quantity, item.discount_pct),
            )
        conn.commit()
        return {"order_id": order_id, "message": f"Order #{order_id} created with {len(payload.items)} item(s)."}
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=400, detail=f"Integrity error: {exc}") from exc
    finally:
        conn.close()


@app.patch("/api/orders/{order_id}/status")
def update_order_status(order_id: int, payload: OrderStatusUpdate) -> dict[str, Any]:
    conn = get_connection()
    try:
        cur = conn.execute(
            "UPDATE orders SET order_status = ? WHERE order_id = ?",
            (payload.order_status, order_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Order not found.")
        conn.commit()
        return {"message": f"Order #{order_id} updated to {payload.order_status}."}
    finally:
        conn.close()


@app.post("/api/import-csv")
def import_csv(payload: CsvImportRequest) -> dict[str, Any]:
    """Bulk import CSV rows into customers, products, or orders+items."""
    reader = csv.DictReader(io.StringIO(payload.csv_text.strip()))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV must include a header row.")

    rows = list(reader)
    if not rows:
        raise HTTPException(status_code=400, detail="CSV contains no data rows.")

    conn = get_connection(enforce_fk=not payload.allow_unvalidated)
    inserted = 0
    try:
        if payload.target == "customers":
            for r in rows:
                conn.execute(
                    "INSERT INTO customers (full_name, email, region, signup_date) VALUES (?, ?, ?, ?)",
                    (r["full_name"].strip(), r["email"].strip(), r["region"].strip(), r["signup_date"].strip()),
                )
                inserted += 1
        elif payload.target == "products":
            for r in rows:
                conn.execute(
                    "INSERT INTO products (product_name, category, unit_cost, selling_price) VALUES (?, ?, ?, ?)",
                    (
                        r["product_name"].strip(),
                        r["category"].strip(),
                        float(r["unit_cost"]),
                        float(r["selling_price"]),
                    ),
                )
                inserted += 1
        elif payload.target == "orders":
            # Expected columns: customer_id,order_date,order_status,product_id,quantity,discount_pct
            for r in rows:
                qty = int(r["quantity"])
                disc = float(r.get("discount_pct", 0) or 0)
                if not payload.allow_unvalidated and (qty <= 0 or disc < 0 or disc > 1.0):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid quantity ({qty}) or discount ({disc}) in CSV row.",
                    )
                cur = conn.execute(
                    "INSERT INTO orders (customer_id, order_date, order_status) VALUES (?, ?, ?)",
                    (int(r["customer_id"]), r["order_date"].strip(), r["order_status"].strip()),
                )
                conn.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, discount_pct) VALUES (?, ?, ?, ?)",
                    (cur.lastrowid, int(r["product_id"]), qty, disc),
                )
                inserted += 1
        conn.commit()
        return {"inserted": inserted, "message": f"Imported {inserted} {payload.target} row(s)."}
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=f"Missing required CSV column: {exc}") from exc
    except (ValueError, sqlite3.IntegrityError) as exc:
        raise HTTPException(status_code=400, detail=f"Import failed: {exc}") from exc
    finally:
        conn.close()


@app.post("/api/reset")
def reset_database() -> dict[str, Any]:
    init_database(force_reset=True)
    return {"message": "Database reset to initial seed state."}


# ---------------------------------------------------------------------------
# SQL Portfolio Files & Read-Only Query Playground
# ---------------------------------------------------------------------------
@app.get("/api/sql-files")
def get_sql_files() -> dict[str, str]:
    files = [
        "01_schema_and_seed.sql",
        "02_data_validation.sql",
        "03_kpi_and_revenue.sql",
        "04_customer_behavior.sql",
    ]
    return {name: (PROJECT_ROOT / name).read_text(encoding="utf-8") for name in files}


@app.post("/api/sql/run")
def run_readonly_sql(payload: SqlRunRequest) -> dict[str, Any]:
    sql = payload.query.strip().rstrip(";")
    upper = sql.lstrip("(").upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        raise HTTPException(
            status_code=400,
            detail="Only read-only SELECT or WITH (CTE) queries are permitted in the SQL playground.",
        )
    if ";" in sql:
        raise HTTPException(status_code=400, detail="Please run one SQL statement at a time.")

    uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql)
        rows = cur.fetchmany(200)
        columns = [desc[0] for desc in (cur.description or [])]
        return {
            "columns": columns,
            "rows": [dict(r) for r in rows],
            "row_count": len(rows),
        }
    except sqlite3.Error as exc:
        raise HTTPException(status_code=400, detail=f"SQL error: {exc}") from exc
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Frontend Static Assets
# ---------------------------------------------------------------------------
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
