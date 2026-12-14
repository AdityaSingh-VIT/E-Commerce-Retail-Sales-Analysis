-- ============================================================================
-- 01_schema_and_seed.sql
-- E-Commerce & Retail Sales Analysis (PostgreSQL Syntax)
-- 4-Table Normalized Schema + Realistic Multi-Month Seed Dataset
-- ============================================================================

DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

-- 1. Customers
CREATE TABLE customers (
    customer_id SERIAL PRIMARY KEY,
    full_name   VARCHAR(120) NOT NULL,
    email       VARCHAR(160) NOT NULL UNIQUE,
    region      VARCHAR(50)  NOT NULL,
    signup_date DATE         NOT NULL
);

-- 2. Products
CREATE TABLE products (
    product_id    SERIAL PRIMARY KEY,
    product_name  VARCHAR(150)   NOT NULL,
    category      VARCHAR(80)    NOT NULL,
    unit_cost     NUMERIC(10, 2) NOT NULL,
    selling_price NUMERIC(10, 2) NOT NULL
);

-- 3. Orders
CREATE TABLE orders (
    order_id     SERIAL PRIMARY KEY,
    customer_id  INTEGER     NOT NULL REFERENCES customers(customer_id),
    order_date   DATE        NOT NULL,
    order_status VARCHAR(20) NOT NULL CHECK (order_status IN ('Completed', 'Returned', 'Cancelled'))
);

-- 4. Order Items
CREATE TABLE order_items (
    item_id      SERIAL PRIMARY KEY,
    order_id     INTEGER       NOT NULL REFERENCES orders(order_id),
    product_id   INTEGER       NOT NULL REFERENCES products(product_id),
    quantity     INTEGER       NOT NULL,
    discount_pct NUMERIC(5, 4) NOT NULL DEFAULT 0.0000 -- stored as decimal e.g. 0.15 = 15%
);

-- Helpful indexes for analytical joins & filtering
CREATE INDEX idx_orders_customer_id ON orders(customer_id);
CREATE INDEX idx_orders_order_date  ON orders(order_date);
CREATE INDEX idx_orders_status      ON orders(order_status);
CREATE INDEX idx_order_items_order  ON order_items(order_id);
CREATE INDEX idx_order_items_prod   ON order_items(product_id);

-- ============================================================================
-- Seed Data: Customers (24 customers across 4 regions)
-- ============================================================================
INSERT INTO customers (customer_id, full_name, email, region, signup_date) VALUES
(1,  'Aarav Sharma',      'aarav.sharma@example.com',      'North', '2025-11-12'),
(2,  'Maya Lin',          'maya.lin@example.com',          'West',  '2025-11-20'),
(3,  'Liam O''Connor',    'liam.oconnor@example.com',      'East',  '2025-12-03'),
(4,  'Sofia Rodriguez',   'sofia.rodriguez@example.com',   'South', '2025-12-15'),
(5,  'Noah Patel',        'noah.patel@example.com',        'North', '2026-01-05'),
(6,  'Chloe Bennett',     'chloe.bennett@example.com',     'West',  '2026-01-11'),
(7,  'Ethan Kim',         'ethan.kim@example.com',         'East',  '2026-01-19'),
(8,  'Zara Ahmed',        'zara.ahmed@example.com',        'South', '2026-01-27'),
(9,  'Lucas Vance',       'lucas.vance@example.com',       'North', '2026-02-04'),
(10, 'Aria Chen',         'aria.chen@example.com',         'West',  '2026-02-14'),
(11, 'Mateo Silva',       'mateo.silva@example.com',       'South', '2026-02-22'),
(12, 'Hannah Brooks',     'hannah.brooks@example.com',     'East',  '2026-03-02'),
(13, 'Oliver Wright',     'oliver.wright@example.com',     'North', '2026-03-15'),
(14, 'Priya Nair',        'priya.nair@example.com',        'South', '2026-03-28'),
(15, 'Daniel Foster',     'daniel.foster@example.com',     'West',  '2026-04-06'),
(16, 'Nadia Kowalski',    'nadia.kowalski@example.com',    'East',  '2026-04-18'),
(17, 'Caleb Turner',      'caleb.turner@example.com',      'North', '2026-05-03'),
(18, 'Elena Petrov',      'elena.petrov@example.com',      'West',  '2026-05-19'),
(19, 'Samir Gupta',       'samir.gupta@example.com',       'South', '2026-06-08'),
(20, 'Grace Morales',     'grace.morales@example.com',     'East',  '2026-06-21'),
(21, 'Julian Ross',       'julian.ross@example.com',       'North', '2026-07-10'),
(22, 'Tessa Gallagher',   'tessa.gallagher@example.com',   'West',  '2026-08-04'),
(23, 'Owen Ramirez',      'owen.ramirez@example.com',      'South', '2026-09-12'),
(24, 'Isla MacLeod',      'isla.macleod@example.com',      'East',  '2026-10-05');

-- ============================================================================
-- Seed Data: Products (16 products across 4 categories)
-- ============================================================================
INSERT INTO products (product_id, product_name, category, unit_cost, selling_price) VALUES
(1,  'Noise-Cancelling Headphones', 'Electronics',    85.00,  199.99),
(2,  '4K USB-C Docking Station',    'Electronics',    62.00,  149.00),
(3,  'Mechanical Wireless Keyboard','Electronics',    48.00,  119.00),
(4,  'Smart Fitness Watch',         'Electronics',    72.00,  169.00),
(5,  'Ergonomic Mesh Chair',        'Home & Office', 110.00,  269.00),
(6,  'Standing Desk Converter',     'Home & Office',  78.00,  189.00),
(7,  'LED Architect Desk Lamp',     'Home & Office',  22.00,   59.00),
(8,  'Bamboo Monitor Riser',        'Home & Office',  18.00,   49.00),
(9,  'Merino Travel Hoodie',        'Apparel',        34.00,   88.00),
(10, 'Waterproof Trail Jacket',     'Apparel',        52.00,  129.00),
(11, 'Stretch Chino Trousers',      'Apparel',        28.00,   74.00),
(12, 'Performance Running Tee',     'Apparel',        14.00,   39.00),
(13, 'Insulated Titanium Bottle',   'Accessories',    11.00,   34.00),
(14, 'RFID Leather Cardholder',     'Accessories',    13.00,   42.00),
(15, 'Modular Tech Organizer',      'Accessories',    15.00,   45.00),
(16, 'Canvas Weekender Tote',       'Accessories',    24.00,   68.00);

-- ============================================================================
-- Seed Data: Orders (96 orders across Jan–Dec 2026)
-- ============================================================================
INSERT INTO orders (order_id, customer_id, order_date, order_status) VALUES
(1,  1,  '2026-01-08', 'Completed'),
(2,  2,  '2026-01-12', 'Completed'),
(3,  3,  '2026-01-17', 'Completed'),
(4,  4,  '2026-01-22', 'Returned'),
(5,  5,  '2026-01-25', 'Completed'),
(6,  6,  '2026-01-29', 'Cancelled'),
(7,  1,  '2026-02-04', 'Completed'),
(8,  7,  '2026-02-09', 'Completed'),
(9,  8,  '2026-02-14', 'Completed'),
(10, 9,  '2026-02-18', 'Returned'),
(11, 2,  '2026-02-23', 'Completed'),
(12, 10, '2026-02-27', 'Completed'),
(13, 3,  '2026-03-03', 'Completed'),
(14, 11, '2026-03-08', 'Completed'),
(15, 12, '2026-03-14', 'Returned'),
(16, 5,  '2026-03-19', 'Completed'),
(17, 6,  '2026-03-24', 'Completed'),
(18, 13, '2026-03-29', 'Completed'),
(19, 1,  '2026-04-04', 'Completed'),
(20, 7,  '2026-04-09', 'Completed'),
(21, 14, '2026-04-14', 'Cancelled'),
(22, 15, '2026-04-19', 'Completed'),
(23, 4,  '2026-04-23', 'Returned'),
(24, 10, '2026-04-28', 'Completed'),
(25, 2,  '2026-05-03', 'Completed'),
(26, 16, '2026-05-07', 'Completed'),
(27, 8,  '2026-05-12', 'Completed'),
(28, 17, '2026-05-17', 'Completed'),
(29, 12, '2026-05-22', 'Completed'),
(30, 5,  '2026-05-27', 'Completed'),
(31, 18, '2026-05-30', 'Completed'),
(32, 1,  '2026-06-04', 'Completed'),
(33, 3,  '2026-06-08', 'Completed'),
(34, 19, '2026-06-13', 'Completed'),
(35, 11, '2026-06-18', 'Returned'),
(36, 7,  '2026-06-21', 'Completed'),
(37, 20, '2026-06-25', 'Completed'),
(38, 13, '2026-06-29', 'Completed'),
(39, 2,  '2026-07-03', 'Completed'),
(40, 6,  '2026-07-08', 'Completed'),
(41, 15, '2026-07-12', 'Returned'),
(42, 21, '2026-07-16', 'Completed'),
(43, 10, '2026-07-21', 'Completed'),
(44, 16, '2026-07-25', 'Completed'),
(45, 5,  '2026-07-29', 'Cancelled'),
(46, 8,  '2026-08-03', 'Completed'),
(47, 1,  '2026-08-08', 'Completed'),
(48, 22, '2026-08-12', 'Completed'),
(49, 14, '2026-08-17', 'Completed'),
(50, 12, '2026-08-21', 'Returned'),
(51, 3,  '2026-08-26', 'Completed'),
(52, 7,  '2026-08-30', 'Completed'),
(53, 19, '2026-09-04', 'Completed'),
(54, 2,  '2026-09-09', 'Completed'),
(55, 12, '2026-09-14', 'Completed'),
(56, 4,  '2026-09-18', 'Returned'),
(57, 10, '2026-09-22', 'Completed'),
(58, 13, '2026-09-26', 'Completed'),
(59, 6,  '2026-09-29', 'Completed'),
(60, 1,  '2026-10-03', 'Completed'),
(61, 5,  '2026-10-07', 'Completed'),
(62, 24, '2026-10-11', 'Completed'),
(63, 16, '2026-10-15', 'Returned'),
(64, 8,  '2026-10-19', 'Completed'),
(65, 3,  '2026-10-23', 'Completed'),
(66, 3,  '2026-10-26', 'Completed'),
(67, 17, '2026-10-29', 'Cancelled'),
(68, 2,  '2026-11-02', 'Completed'),
(69, 7,  '2026-11-05', 'Completed'),
(70, 10, '2026-11-09', 'Completed'),
(71, 15, '2026-11-12', 'Completed'),
(72, 9,  '2026-11-15', 'Returned'),
(73, 1,  '2026-11-18', 'Completed'),
(74, 15, '2026-11-21', 'Completed'),
(75, 19, '2026-11-24', 'Completed'),
(76, 5,  '2026-11-26', 'Completed'),
(77, 13, '2026-11-27', 'Completed'),
(78, 6,  '2026-11-28', 'Completed'),
(79, 8,  '2026-11-29', 'Completed'),
(80, 3,  '2026-11-30', 'Completed'),
(81, 6,  '2026-12-01', 'Completed'),
(82, 8,  '2026-12-03', 'Completed'),
(83, 12, '2026-12-04', 'Completed'),
(84, 16, '2026-12-05', 'Returned'),
(85, 2,  '2026-12-06', 'Completed'),
(86, 1,  '2026-12-07', 'Completed'),
(87, 10, '2026-12-08', 'Completed'),
(88, 7,  '2026-12-09', 'Completed'),
(89, 7,  '2026-12-10', 'Completed'),
(90, 5,  '2026-12-11', 'Completed'),
(91, 5,  '2026-12-11', 'Completed'),
(92, 19, '2026-12-12', 'Completed'),
(93, 23, '2026-12-12', 'Completed'),
(94, 13, '2026-12-13', 'Completed'),
(95, 1,  '2026-12-13', 'Completed'),
(96, 3,  '2026-12-14', 'Completed');

-- ============================================================================
-- Seed Data: Order Items (170+ line items)
-- ============================================================================
INSERT INTO order_items (order_id, product_id, quantity, discount_pct) VALUES
(1,  1, 1, 0.05), (1,  13, 2, 0.00),
(2,  5, 1, 0.00), (2,  7,  1, 0.00),
(3,  3, 1, 0.05), (3,  15, 1, 0.00),
(4,  10, 1, 0.25), (4,  11, 1, 0.20),
(5,  2, 1, 0.00), (5,  8,  1, 0.00),
(6,  9, 2, 0.20),
(7,  4, 1, 0.05), (7,  14, 1, 0.00),
(8,  6, 1, 0.00), (8,  7,  2, 0.05),
(9,  1, 1, 0.00), (9,  16, 1, 0.00),
(10, 9, 2, 0.30), (10, 12, 2, 0.25),
(11, 3, 1, 0.00), (11, 8,  1, 0.00),
(12, 13, 3, 0.05), (12, 15, 1, 0.00),
(13, 5, 1, 0.05), (13, 14, 1, 0.00),
(14, 2, 1, 0.00), (14, 3,  1, 0.05),
(15, 10, 1, 0.30), (15, 11, 2, 0.25),
(16, 1, 1, 0.00), (16, 15, 1, 0.00),
(17, 6, 1, 0.05), (17, 9,  2, 0.15),
(18, 4, 1, 0.00), (18, 16, 1, 0.00),
(19, 5, 1, 0.00), (19, 7,  1, 0.00),
(20, 2, 2, 0.05), (20, 8,  1, 0.00),
(21, 11, 1, 0.20),
(22, 1, 1, 0.00), (22, 3,  1, 0.05),
(23, 9, 2, 0.25), (23, 12, 3, 0.25),
(24, 6, 1, 0.00), (24, 14, 2, 0.05),
(25, 4, 1, 0.05), (25, 10, 1, 0.15),
(26, 3, 1, 0.00), (26, 7,  1, 0.00),
(27, 5, 1, 0.00), (27, 15, 2, 0.05),
(28, 10, 2, 0.20), (28, 12, 2, 0.15),
(29, 1, 1, 0.00), (29, 16, 1, 0.00),
(30, 2, 1, 0.00), (30, 6,  1, 0.05),
(31, 8, 2, 0.00), (31, 11, 2, 0.15),
(32, 3, 1, 0.00), (32, 14, 1, 0.00),
(33, 1, 2, 0.05), (33, 7,  1, 0.00),
(34, 5, 1, 0.00), (34, 15, 1, 0.00),
(35, 3, 1, 0.05), (35, 4,  1, 0.05),
(36, 4, 1, 0.00), (36, 16, 1, 0.05),
(37, 2, 1, 0.00), (37, 9,  2, 0.15),
(38, 6, 1, 0.05), (38, 13, 2, 0.00),
(39, 1, 1, 0.00), (39, 4,  1, 0.05),
(40, 3, 2, 0.05), (40, 14, 1, 0.00),
(41, 10, 1, 0.25), (41, 12, 2, 0.30),
(42, 5, 1, 0.00), (42, 11, 2, 0.15),
(43, 2, 1, 0.00), (43, 15, 1, 0.00),
(44, 16, 2, 0.05), (44, 13, 2, 0.00),
(45, 9, 1, 0.20),
(46, 1, 1, 0.00), (46, 6,  1, 0.00),
(47, 3, 1, 0.00), (47, 8,  1, 0.00),
(48, 4, 1, 0.05), (48, 12, 3, 0.15),
(49, 5, 1, 0.00), (49, 13, 3, 0.05),
(50, 10, 1, 0.30), (50, 11, 1, 0.25),
(51, 2, 1, 0.00), (51, 7,  2, 0.00),
(52, 1, 1, 0.05), (52, 15, 1, 0.00),
(53, 6, 1, 0.00), (53, 9,  2, 0.15),
(54, 3, 1, 0.00), (54, 4,  1, 0.05),
(55, 5, 1, 0.00), (55, 8,  2, 0.05),
(56, 6, 1, 0.05), (56, 7,  2, 0.05),
(57, 1, 1, 0.00), (57, 14, 2, 0.00),
(58, 2, 2, 0.05), (58, 13, 2, 0.00),
(59, 6, 1, 0.00), (59, 10, 1, 0.15),
(60, 1, 1, 0.00), (60, 3,  1, 0.00), (60, 15, 1, 0.00),
(61, 5, 1, 0.05), (61, 8,  1, 0.00),
(62, 4, 1, 0.00), (62, 16, 1, 0.00),
(63, 10, 2, 0.30), (63, 11, 1, 0.25),
(64, 2, 1, 0.00), (64, 11, 2, 0.15),
(65, 1, 1, 0.05), (65, 13, 2, 0.00),
(66, 6, 1, 0.00), (66, 14, 1, 0.00),
(67, 12, 2, 0.20),
(68, 1, 2, 0.10), (68, 3,  1, 0.10), (68, 15, 2, 0.05),
(69, 5, 2, 0.10), (69, 7,  2, 0.05),
(70, 2, 2, 0.10), (70, 4,  1, 0.05),
(71, 6, 1, 0.05), (71, 9,  2, 0.20),
(72, 15, 2, 0.05), (72, 16, 1, 0.05),
(73, 1, 2, 0.10), (73, 16, 2, 0.05),
(74, 3, 2, 0.10), (74, 13, 3, 0.05),
(75, 5, 1, 0.05), (75, 14, 2, 0.05),
(76, 4, 2, 0.10), (76, 15, 1, 0.00),
(77, 2, 1, 0.05), (77, 6,  1, 0.05),
(78, 1, 1, 0.10), (78, 12, 3, 0.20),
(79, 5, 1, 0.10), (79, 8,  2, 0.05),
(80, 3, 1, 0.05), (80, 16, 2, 0.05),
(81, 1, 2, 0.10), (81, 4,  1, 0.10),
(82, 5, 2, 0.10), (82, 6,  1, 0.05),
(83, 2, 2, 0.10), (83, 15, 2, 0.05),
(84, 10, 2, 0.35), (84, 11, 2, 0.30),
(85, 3, 2, 0.05), (85, 7,  3, 0.05),
(86, 1, 2, 0.05), (86, 13, 4, 0.05),
(87, 4, 2, 0.10), (87, 14, 2, 0.05),
(88, 5, 1, 0.05), (88, 10, 2, 0.20),
(89, 2, 1, 0.05), (89, 8,  2, 0.00),
(90, 6, 2, 0.10), (90, 11, 2, 0.15),
(91, 1, 1, 0.05), (91, 3,  2, 0.05),
(92, 4, 1, 0.05), (92, 13, 3, 0.00),
(93, 9, 2, 0.15), (93, 12, 2, 0.15),
(94, 5, 1, 0.05), (94, 7,  2, 0.00),
(95, 2, 2, 0.05), (95, 10, 1, 0.15),
(96, 1, 2, 0.05), (96, 6,  1, 0.05), (96, 14, 2, 0.00);

-- Reset PostgreSQL sequences to max ID
SELECT setval(pg_get_serial_sequence('customers',   'customer_id'), (SELECT MAX(customer_id) FROM customers));
SELECT setval(pg_get_serial_sequence('products',    'product_id'),  (SELECT MAX(product_id)  FROM products));
SELECT setval(pg_get_serial_sequence('orders',      'order_id'),    (SELECT MAX(order_id)    FROM orders));
SELECT setval(pg_get_serial_sequence('order_items', 'item_id'),     (SELECT MAX(item_id)     FROM order_items));
