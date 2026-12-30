-- PostgreSQL 15+ | Run from the project root after creating a database.
-- Raw staging tables deliberately use TEXT so malformed values can be profiled
-- before casting. Preserve raw CSVs unchanged.
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;

DROP TABLE IF EXISTS raw.returns, raw.shipments, raw.payments, raw.order_items,
                     raw.orders, raw.products, raw.customers CASCADE;

CREATE TABLE raw.customers (
  customer_id TEXT, registration_date TEXT, city TEXT, province TEXT,
  acquisition_channel TEXT, customer_segment TEXT
);
CREATE TABLE raw.products (
  product_id TEXT, sku TEXT, category TEXT, brand TEXT, list_price TEXT,
  unit_cost TEXT, launch_date TEXT, is_seasonal TEXT
);
CREATE TABLE raw.orders (
  order_id TEXT, customer_id TEXT, order_date TEXT, order_status TEXT,
  sales_channel TEXT, discount_rate TEXT, shipping_fee TEXT,
  tax_amount TEXT, order_total TEXT
);
CREATE TABLE raw.order_items (
  order_item_id TEXT, order_id TEXT, product_id TEXT, quantity TEXT,
  unit_price TEXT, discount_amount TEXT, line_revenue TEXT, line_cost TEXT
);
CREATE TABLE raw.payments (
  payment_id TEXT, payment_method TEXT, payment_status TEXT,
  transaction_amount TEXT, transaction_reference TEXT
);
CREATE TABLE raw.shipments (
  shipment_id TEXT, shipping_method TEXT, shipping_cost TEXT,
  promised_delivery_date TEXT, actual_delivery_date TEXT
);
CREATE TABLE raw.returns (
  return_id TEXT, order_id TEXT, order_item_id TEXT, returned_quantity TEXT,
  return_reason TEXT, return_date TEXT, refund_amount TEXT
);

-- psql commands (run in psql; paths are relative to repository root):
-- \copy raw.customers FROM 'data/raw/customers.csv' CSV HEADER
-- \copy raw.products FROM 'data/raw/products.csv' CSV HEADER
-- \copy raw.orders FROM 'data/raw/orders.csv' CSV HEADER
-- \copy raw.order_items FROM 'data/raw/order_items.csv' CSV HEADER
-- \copy raw.payments FROM 'data/raw/payments.csv' CSV HEADER
-- \copy raw.shipments FROM 'data/raw/shipments.csv' CSV HEADER
-- \copy raw.returns FROM 'data/raw/returns.csv' CSV HEADER
