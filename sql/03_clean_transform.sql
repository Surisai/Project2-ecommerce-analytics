-- Refresh table statistics after loading; without this the views below can run for minutes.
ANALYZE raw.customers, raw.products, raw.orders, raw.order_items,
        raw.payments, raw.shipments, raw.returns;

-- Clean typed staging views. No raw source data is overwritten.
CREATE OR REPLACE VIEW staging.customers AS
SELECT customer_id::bigint,
       NULLIF(TRIM(registration_date),'')::date AS registration_date,
       INITCAP(NULLIF(TRIM(city),'')) AS city,
       CASE UPPER(TRIM(province)) WHEN 'ONT' THEN 'ON' ELSE UPPER(TRIM(province)) END AS province,
       COALESCE(NULLIF(INITCAP(TRIM(acquisition_channel)),''),'Unknown') AS acquisition_channel,
       COALESCE(NULLIF(INITCAP(TRIM(customer_segment)),''),'Standard') AS customer_segment
FROM raw.customers
WHERE customer_id ~ '^[0-9]+$';

CREATE OR REPLACE VIEW staging.products AS
WITH typed AS (
  SELECT product_id::bigint, NULLIF(TRIM(sku),'') AS sku,
         INITCAP(TRIM(category)) AS category, INITCAP(TRIM(brand)) AS brand,
         CASE WHEN list_price ~ '^[0-9]+([.][0-9]+)?$' AND list_price::numeric > 0
              THEN list_price::numeric END AS list_price,
         CASE WHEN unit_cost ~ '^[0-9]+([.][0-9]+)?$' AND unit_cost::numeric >= 0
              THEN unit_cost::numeric END AS unit_cost,
         NULLIF(TRIM(launch_date),'')::date AS launch_date,
         LOWER(TRIM(is_seasonal)) IN ('true','t','1','yes') AS is_seasonal
  FROM raw.products WHERE product_id ~ '^[0-9]+$'
), category_medians AS (
  SELECT category, PERCENTILE_CONT(.5) WITHIN GROUP (ORDER BY list_price) AS median_price
  FROM typed WHERE list_price IS NOT NULL GROUP BY category
)
SELECT t.product_id, t.sku, t.category, t.brand,
       COALESCE(t.list_price, m.median_price) AS list_price,
       t.unit_cost, t.launch_date, t.is_seasonal
FROM typed t LEFT JOIN category_medians m USING (category);

CREATE OR REPLACE VIEW staging.orders AS
SELECT order_id::bigint, customer_id::bigint,
       NULLIF(TRIM(order_date),'')::date AS order_date,
       CASE LOWER(TRIM(order_status))
         WHEN 'delivered' THEN 'delivered' WHEN 'cancelled' THEN 'cancelled'
         WHEN 'processing' THEN 'processing' WHEN 'returned' THEN 'returned'
         WHEN 'partially_returned' THEN 'partially_returned' ELSE 'unknown' END AS order_status,
       CASE LOWER(TRIM(sales_channel))
         WHEN 'website' THEN 'Website' WHEN 'mobile app' THEN 'Mobile App'
         WHEN 'marketplace' THEN 'Marketplace' ELSE 'Unknown' END AS sales_channel,
       LEAST(.50, GREATEST(0, COALESCE(NULLIF(discount_rate,'')::numeric,0))) AS discount_rate,
       GREATEST(0, COALESCE(NULLIF(shipping_fee,'')::numeric,0)) AS shipping_fee,
       GREATEST(0, COALESCE(NULLIF(tax_amount,'')::numeric,0)) AS tax_amount,
       GREATEST(0, COALESCE(NULLIF(order_total,'')::numeric,0)) AS order_total
FROM raw.orders
WHERE order_id ~ '^[0-9]+$' AND customer_id ~ '^[0-9]+$';

CREATE OR REPLACE VIEW staging.order_items AS
SELECT order_item_id::bigint, order_id::bigint, product_id::bigint,
       quantity::int, unit_price::numeric,
       GREATEST(0, COALESCE(NULLIF(discount_amount,'')::numeric,0)) AS discount_per_unit,
       GREATEST(0, COALESCE(NULLIF(line_cost,'')::numeric,0)) AS line_cost
FROM raw.order_items
WHERE order_item_id ~ '^[0-9]+$' AND order_id ~ '^[0-9]+$' AND product_id ~ '^[0-9]+$'
  AND quantity ~ '^[0-9]+$' AND quantity::int > 0
  AND unit_price ~ '^[0-9]+([.][0-9]+)?$' AND unit_price::numeric > 0;

CREATE OR REPLACE VIEW staging.payments AS
SELECT payment_id::bigint, INITCAP(TRIM(payment_method)) AS payment_method,
       LOWER(TRIM(payment_status)) AS payment_status,
       GREATEST(0, COALESCE(NULLIF(transaction_amount,'')::numeric,0)) AS transaction_amount,
       NULLIF(TRIM(transaction_reference),'') AS transaction_reference
FROM raw.payments WHERE payment_id ~ '^[0-9]+$';

CREATE OR REPLACE VIEW staging.shipments AS
SELECT shipment_id::bigint,
       INITCAP(TRIM(shipping_method)) AS shipping_method,
       GREATEST(0, COALESCE(NULLIF(shipping_cost,'')::numeric,0)) AS shipping_cost,
       CASE WHEN promised_delivery_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            THEN promised_delivery_date::date END AS promised_delivery_date,
       CASE WHEN actual_delivery_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            THEN actual_delivery_date::date END AS actual_delivery_date
FROM raw.shipments WHERE shipment_id ~ '^[0-9]+$';

CREATE OR REPLACE VIEW staging.returns AS
SELECT return_id::bigint, order_id::bigint, order_item_id::bigint,
       GREATEST(0, COALESCE(NULLIF(returned_quantity,'')::int,0)) AS returned_quantity,
       INITCAP(TRIM(return_reason)) AS return_reason,
       CASE WHEN return_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' THEN return_date::date END AS return_date,
       GREATEST(0, COALESCE(NULLIF(refund_amount,'')::numeric,0)) AS refund_amount
FROM raw.returns WHERE return_id ~ '^[0-9]+$';

-- Item-level analytical fact: revenue is recalculated from unit price, per-unit
-- discount and valid quantity; return amounts are aggregated before joining to
-- avoid multiplying item rows when multiple return records exist.
CREATE OR REPLACE VIEW analytics.order_item_summary AS
WITH return_by_item AS (
  SELECT order_item_id, SUM(returned_quantity) AS returned_quantity,
         SUM(refund_amount) AS refund_amount
  FROM staging.returns GROUP BY order_item_id
)
SELECT oi.order_item_id, o.order_id, o.order_date, o.customer_id,
       o.order_status, o.sales_channel, p.product_id, p.sku,
       p.category AS product_category, p.brand,
       oi.quantity, oi.unit_price, oi.discount_per_unit,
       ROUND((oi.unit_price-oi.discount_per_unit)*oi.quantity,2) AS gross_line_revenue,
       COALESCE(r.returned_quantity,0) AS returned_quantity,
       COALESCE(r.refund_amount,0) AS refund_amount,
       ROUND((oi.unit_price-oi.discount_per_unit)*oi.quantity-COALESCE(r.refund_amount,0),2) AS net_revenue,
       oi.line_cost,
       ROUND((oi.unit_price-oi.discount_per_unit)*oi.quantity-COALESCE(r.refund_amount,0)-oi.line_cost,2) AS gross_profit
FROM staging.order_items oi
JOIN staging.orders o ON o.order_id=oi.order_id
JOIN staging.products p ON p.product_id=oi.product_id
LEFT JOIN return_by_item r ON r.order_item_id=oi.order_item_id
WHERE o.order_status NOT IN ('cancelled','unknown');

CREATE OR REPLACE VIEW analytics.monthly_sales AS
SELECT DATE_TRUNC('month',order_date)::date AS month,
       COUNT(DISTINCT order_id) AS orders,
       COUNT(DISTINCT customer_id) AS customers,
       ROUND(SUM(gross_line_revenue),2) AS gross_revenue,
       ROUND(SUM(refund_amount),2) AS refunds,
       ROUND(SUM(net_revenue),2) AS net_revenue,
       ROUND(SUM(gross_profit),2) AS gross_profit,
       ROUND(SUM(gross_profit)/NULLIF(SUM(net_revenue),0),4) AS gross_margin
FROM analytics.order_item_summary GROUP BY 1;

CREATE OR REPLACE VIEW analytics.customer_summary AS
SELECT customer_id, COUNT(DISTINCT order_id) AS completed_orders,
       MIN(order_date) AS first_order_date, MAX(order_date) AS last_order_date,
       ROUND(SUM(net_revenue),2) AS net_revenue,
       ROUND(SUM(gross_profit),2) AS gross_profit,
       ROUND(SUM(net_revenue)/NULLIF(COUNT(DISTINCT order_id),0),2) AS customer_aov
FROM analytics.order_item_summary GROUP BY customer_id;

CREATE OR REPLACE VIEW analytics.delivery_summary AS
SELECT s.shipment_id, o.order_id, o.order_date, c.province,
       s.shipping_method, s.shipping_cost, s.promised_delivery_date,
       s.actual_delivery_date,
       s.actual_delivery_date-o.order_date AS days_to_deliver,
       CASE WHEN s.actual_delivery_date IS NULL OR s.promised_delivery_date IS NULL THEN NULL
            WHEN s.actual_delivery_date <= s.promised_delivery_date THEN TRUE ELSE FALSE END AS on_time
FROM staging.shipments s
JOIN staging.orders o ON o.order_id=s.shipment_id
JOIN staging.customers c ON c.customer_id=o.customer_id;
