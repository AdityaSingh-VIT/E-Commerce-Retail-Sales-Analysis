# E-Commerce & Retail Sales Analysis

**Live Interactive Dashboard:** https://ecommerce-sql-analysis.onrender.com

An end-to-end **SQL Data Analytics & Interactive BI Dashboard** project built around a 4-table normalized e-commerce database. It combines clean, modular **PostgreSQL** scripts for data validation, KPI calculation, and customer behavior analysis with a **FastAPI + SQLite interactive web frontend** for adding new records, auditing data quality live, visualizing trends, and running custom SQL queries.

---

## Executive Summary

Across **96 seeded orders** spanning January–December 2026 (**81 Completed**, **11 Returned**, **4 Cancelled**):

| Metric | Value |
| --- | ---: |
| **Gross Revenue (Completed)** | \$27,213.75 |
| **Net Revenue (Completed)** | \$25,752.36 |
| **Gross Profit** | \$14,830.36 |
| **Gross Margin %** | 57.59% |
| **Average Order Value (AOV)** | \$317.93 |
| **Overall Return Rate** | 11.96% |
| **Repeat Buyer Share** | 59.09% of buyers drive **90.17%** of revenue |

---

## Database Schema (ERD)

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : included_in

    CUSTOMERS {
        int customer_id PK
        varchar full_name
        varchar email
        varchar region
        date signup_date
    }
    PRODUCTS {
        int product_id PK
        varchar product_name
        varchar category
        numeric unit_cost
        numeric selling_price
    }
    ORDERS {
        int order_id PK
        int customer_id FK
        date order_date
        varchar order_status
    }
    ORDER_ITEMS {
        int item_id PK
        int order_id FK
        int product_id FK
        int quantity
        numeric discount_pct
    }
```

---

## Project Structure

```text
ecommerce-sql-analysis/
├── README.md                  # Executive summary, ERD, insights & setup guide
├── 01_schema_and_seed.sql     # PostgreSQL DDL (CREATE TABLE) + 2026 seed dataset
├── 02_data_validation.sql     # Phase 1: Null, duplicate, orphan key, date & sanity checks
├── 03_kpi_and_revenue.sql     # Phase 2: Net revenue, gross margin, MoM growth & return rates
├── 04_customer_behavior.sql   # Phase 3: Regional AOV, repeat buyers & DENSE_RANK top products
├── run_app.py                 # Entry point for the interactive web dashboard
└── app/
    ├── db.py                  # SQLite initialization, live audit & analytics queries
    ├── main.py                # FastAPI REST API + read-only SQL playground
    └── static/                # Interactive HTML/CSS/JS dashboard (charts, forms, audit UI)
```

---

## Key Business Insights & Recommendations

1. **Curb Heavy Discounting & High Returns in Apparel**
   - **Finding:** Apparel records a **33.33% return rate** and **21.18% average discount** (the highest in both categories), leaving it with the lowest gross margin (**53.76%**) and only **\$1,241.80** in gross profit.
   - **Action:** Audit Apparel sizing guides and product descriptions to cut return volume, and replace blanket 20–35% markdowns with targeted promotions.

2. **Front-Load Inventory for Q4 Holiday Surge (Nov–Dec)**
   - **Finding:** Monthly revenue jumps **+172.86% MoM** in November (**\$4,554.95**) and another **+38.07% MoM** in December (**\$6,288.83**), generating **42.1%** of annual net revenue in just two months.
   - **Action:** Lock in supplier restocking 4–6 weeks before November for top-ranked Electronics and Home & Office SKUs (*Noise-Cancelling Headphones*, *Ergonomic Mesh Chair*, *Standing Desk Converter*).

3. **Convert One-Time Buyers into Repeat Purchasers**
   - **Finding:** Repeat buyers (**59.09%** of active customers) drive **90.17%** of total net revenue (**\$23,221.61**, average LTV **\$1,786.28**) compared to **\$281.19** average LTV for one-time buyers.
   - **Action:** Launch a 30-day post-purchase email workflow recommending high-margin **Accessories** (**66.13% gross margin**, **2.63% return rate**) to first-time buyers.

4. **Scale Electronics & High-AOV Regional Bundles**
   - **Finding:** Electronics leads gross profit (**\$6,733.71**) with only a **1.89% return rate**, while **North** leads total revenue (**\$7,377.82**, AOV **\$320.77**) and **South** achieves the highest AOV (**\$336.89**).
   - **Action:** Expand South-style multi-item bundle merchandising across East (**\$310.48** AOV) and West (**\$311.50** AOV) regions.

---

## How to Run

### Option A: Interactive Web Dashboard (FastAPI + SQLite)

Requires Python 3.10+ with `fastapi` and `uvicorn`:

```bash
cd ecommerce-sql-analysis
python run_app.py
```

Open **http://127.0.0.1:8000** in your browser to:
- **Overview & Trends:** Filter KPIs by region, category, and date range; view monthly MoM growth charts and live business recommendations.
- **Customers & Products:** Inspect Repeat vs. One-Time buyer share, regional AOV, and `DENSE_RANK()` top 3 products per category.
- **Populate Data:** Add new customers, products, or multi-line orders, upload/paste bulk CSV data, and toggle order statuses inline.
- **Data Quality Audit:** Run the 14 Phase 1 integrity checks, inject sample dirty rows to test detection, and auto-clean anomalies.
- **SQL Scripts & Playground:** Browse `01`–`04` SQL scripts and execute live read-only `SELECT` / `WITH` queries.

### Option B: Deploy on Render

Live deployment: https://ecommerce-sql-analysis.onrender.com

1. Push `ecommerce-sql-analysis/` to a GitHub repository.
2. In Render, choose **New + → Blueprint** (uses `render.yaml`) or **New + → Web Service**:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Note:** On Render's free tier, SQLite resets back to the `01_schema_and_seed.sql` seed data on redeploy/spin-down.

### Option C: Run Portfolio SQL Scripts in PostgreSQL

```bash
psql -d your_database -f 01_schema_and_seed.sql
psql -d your_database -f 02_data_validation.sql
psql -d your_database -f 03_kpi_and_revenue.sql
psql -d your_database -f 04_customer_behavior.sql
```
