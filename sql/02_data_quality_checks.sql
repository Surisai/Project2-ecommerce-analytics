-- Run after loading raw.*. These checks intentionally reveal seeded defects.
SELECT 'customers' AS source, COUNT(*) AS rows,
       COUNT(*) FILTER (WHERE NULLIF(TRIM(acquisition_channel),'') IS NULL) AS blank_acquisition
FROM raw.customers
UNION ALL
SELECT 'products', COUNT(*), COUNT(*) FILTER (WHERE list_price !~ '^-?[0-9]+([.][0-9]+)?$' OR list_price::numeric <= 0)
FROM raw.products
UNION ALL
SELECT 'orders', COUNT(*), COUNT(*) FILTER (WHERE discount_rate !~ '^-?[0-9]+([.][0-9]+)?$' OR discount_rate::numeric < 0 OR discount_rate::numeric > .5)
FROM raw.orders
UNION ALL
SELECT 'order_items', COUNT(*), COUNT(*) FILTER (WHERE quantity !~ '^[0-9]+$' OR quantity::int <= 0)
FROM raw.order_items;

-- Duplicate natural/primary keys
SELECT 'customers' AS table_name, customer_id AS key_value, COUNT(*) AS occurrences
FROM raw.customers GROUP BY customer_id HAVING COUNT(*) > 1
UNION ALL
SELECT 'orders', order_id, COUNT(*) FROM raw.orders GROUP BY order_id HAVING COUNT(*) > 1;

-- Inconsistent category/status/channel labels
SELECT LOWER(TRIM(order_status)) AS normalized_candidate, COUNT(*)
FROM raw.orders GROUP BY LOWER(TRIM(order_status)) ORDER BY 1;
SELECT LOWER(TRIM(category)) AS normalized_candidate, COUNT(*)
FROM raw.products GROUP BY LOWER(TRIM(category)) ORDER BY 1;

-- Invalid or missing actual delivery date strings
SELECT COUNT(*) AS invalid_actual_delivery_dates
FROM raw.shipments
WHERE NULLIF(TRIM(actual_delivery_date),'') IS NOT NULL
  AND actual_delivery_date !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$';
