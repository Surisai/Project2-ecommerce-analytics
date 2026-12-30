-- Business analysis queries. Execute after 03_clean_transform.sql.

-- 1) Revenue, orders, AOV, and month-over-month growth
WITH monthly AS (
  SELECT DATE_TRUNC('month',order_date)::date AS month,
         COUNT(DISTINCT order_id) AS orders,
         SUM(net_revenue) AS net_revenue
  FROM analytics.order_item_summary GROUP BY 1
)
SELECT month, orders, ROUND(net_revenue,2) AS net_revenue,
       ROUND(net_revenue/NULLIF(orders,0),2) AS item_revenue_aov,
       ROUND(100*(net_revenue-LAG(net_revenue) OVER (ORDER BY month)) /
             NULLIF(LAG(net_revenue) OVER (ORDER BY month),0),2) AS mom_growth_pct
FROM monthly ORDER BY month;

-- 2) Category revenue and profit: high sales do not always mean highest profit
SELECT product_category, ROUND(SUM(net_revenue),2) AS net_revenue,
       ROUND(SUM(gross_profit),2) AS gross_profit,
       ROUND(100*SUM(gross_profit)/NULLIF(SUM(net_revenue),0),2) AS gross_margin_pct
FROM analytics.order_item_summary
GROUP BY product_category ORDER BY gross_profit DESC;

-- 3) Item return rate by category (item-level denominator)
WITH sold AS (
  SELECT product_category, COUNT(DISTINCT order_item_id) AS sold_item_lines,
         COUNT(DISTINCT order_item_id) FILTER (WHERE returned_quantity>0) AS returned_item_lines,
         SUM(refund_amount) AS refunds
  FROM analytics.order_item_summary GROUP BY product_category
)
SELECT product_category, sold_item_lines, returned_item_lines,
       ROUND(100.0*returned_item_lines/NULLIF(sold_item_lines,0),2) AS item_return_rate_pct,
       ROUND(refunds,2) AS refund_amount
FROM sold ORDER BY item_return_rate_pct DESC;

-- 4) Customer repeat purchase distribution and value
SELECT completed_orders, COUNT(*) AS customers,
       ROUND(AVG(net_revenue),2) AS avg_customer_net_revenue
FROM analytics.customer_summary
GROUP BY completed_orders ORDER BY completed_orders;

-- 5) Cohort repeat activity: month of first observed purchase
WITH customer_month AS (
  SELECT customer_id, DATE_TRUNC('month',order_date)::date AS active_month
  FROM analytics.order_item_summary GROUP BY 1,2
), first_month AS (
  SELECT customer_id, MIN(active_month) AS cohort_month
  FROM customer_month GROUP BY customer_id
), activity AS (
  SELECT cm.customer_id, fm.cohort_month, cm.active_month,
         (EXTRACT(YEAR FROM cm.active_month)-EXTRACT(YEAR FROM fm.cohort_month))*12
         + EXTRACT(MONTH FROM cm.active_month)-EXTRACT(MONTH FROM fm.cohort_month) AS cohort_index
  FROM customer_month cm JOIN first_month fm USING(customer_id)
)
SELECT cohort_month, cohort_index, COUNT(DISTINCT customer_id) AS active_customers
FROM activity GROUP BY cohort_month, cohort_index ORDER BY cohort_month, cohort_index;

-- 6) Delivery performance by method and province
SELECT shipping_method, province, COUNT(*) AS shipments,
       ROUND(100.0*COUNT(*) FILTER (WHERE on_time IS TRUE)/
             NULLIF(COUNT(*) FILTER (WHERE on_time IS NOT NULL),0),2) AS on_time_pct,
       ROUND(AVG(days_to_deliver),2) AS avg_days_to_deliver,
       ROUND(AVG(shipping_cost),2) AS avg_shipping_cost
FROM analytics.delivery_summary
GROUP BY shipping_method, province ORDER BY on_time_pct;

-- 7) Discount intensity vs order-level gross margin
WITH order_metrics AS (
  SELECT order_id, SUM(gross_line_revenue) AS gross_line_revenue,
         SUM(discount_per_unit*quantity) AS discount_amount,
         SUM(net_revenue) AS net_revenue, SUM(gross_profit) AS gross_profit
  FROM analytics.order_item_summary GROUP BY order_id
)
SELECT CASE WHEN discount_amount/NULLIF(gross_line_revenue+discount_amount,0)<.05 THEN '0-5%'
            WHEN discount_amount/NULLIF(gross_line_revenue+discount_amount,0)<.15 THEN '5-15%'
            WHEN discount_amount/NULLIF(gross_line_revenue+discount_amount,0)<.25 THEN '15-25%'
            ELSE '25%+' END AS reduction_band,
       COUNT(*) AS orders, ROUND(AVG(gross_profit/NULLIF(net_revenue,0))*100,2) AS avg_margin_pct
FROM order_metrics GROUP BY 1 ORDER BY 1;
