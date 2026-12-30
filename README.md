# Where Does the Profit Go? E-commerce Profit Dashboard

**A Canadian online store sells $2.05M at full price but keeps only $449K in gross profit. This project shows where the rest goes.**

*Portfolio project · Synthetic data · Tableau, PostgreSQL and Python*

**[Open the interactive Tableau dashboard](https://public.tableau.com/views/WhereDoestheProfitGo/Dashboard)**

[![Tableau dashboard preview](https://public.tableau.com/thumb/views/WhereDoestheProfitGo/Dashboard)](https://public.tableau.com/views/WhereDoestheProfitGo/Dashboard)

## Key findings

| Finding | Evidence |
|---|---|
| **Big discounts lose money** | Margin falls from 32.1% with no discount to -2.6% at 30% off or more |
| **The top seller is the least profitable per dollar** | Electronics leads net revenue ($528K) with only an 11.2% margin. Home & Kitchen earns more than twice the profit |
| **Late deliveries are worst in three Atlantic provinces** | 38% arrive on time in NS, NL and PEI, compared with 57% elsewhere |
| **Refunds are a real cost** | Refunds take $135K, and Apparel has the highest return rate (12.8% of item lines) |

## Business problem

The retailer is growing, but leadership needs to understand whether growth is profitable and sustainable. The analysis focuses on:

- How revenue and order volume change over time, including seasonal peaks.
- Which categories generate revenue versus gross profit.
- How customer repeat purchasing varies across the observed customer base.
- Which product categories experience more item returns.
- How often shipments arrive by the promised date.
- How discounts and refunds relate to order-level margin.

## Dataset

All records are **synthetic** and generated locally. They do not represent real customers or transactions. The data is designed to resemble a mid-sized Canadian e-commerce business and is reproducible with random seed `20261128`.

### Raw tables

| File / table | Grain | Rows (generated) | Description |
|---|---|---:|---|
| `customers.csv` | One row per customer | 8,000 | Registration date, city, province, acquisition channel, segment |
| `products.csv` | One row per product | 250 | SKU, category, brand, list price, unit cost, launch date |
| `orders.csv` | One row per order | 12,000 | Date, customer, status, channel, discount, shipping, tax, total |
| `order_items.csv` | One row per order line | 23,406 | Product, quantity, unit price, discount per unit, line cost |
| `payments.csv` | One payment record per order | 12,000 | Payment method, payment status, amount, transaction reference |
| `shipments.csv` | One shipment per non-cancelled order | 11,436 | Method, shipping cost, promised and actual delivery dates |
| `returns.csv` | One return record per returned line | 1,736 | Returned quantity, reason, date, refund |

Counts can vary if you change the seed or generation parameters. The current row counts above reflect the committed seed and generation rules.

### Data dictionary highlights

- `orders.order_status`: delivered, cancelled, processing, returned, partially_returned (with a small seeded formatting defect).
- `order_items.discount_amount`: discount **per unit**; line revenue is recalculated as `(unit_price - discount_amount) * quantity`.
- `returns.refund_amount`: refund amount at return-record grain; aggregate returns by `order_item_id` before joining to item facts to avoid duplicated sales.
- `shipments.promised_delivery_date` and `actual_delivery_date`: used to derive delivery duration and on-time status.
- Money values are CAD. The tax rate is a synthetic blended assumption and should not be interpreted as province-specific tax compliance.

## Repository structure

```text
Project2-ecommerce-analytics/
├── data/raw/                  # generated source CSVs
├── sql/
│   ├── 01_create_raw_tables.sql
│   ├── 02_data_quality_checks.sql
│   ├── 03_clean_transform.sql
│   └── 04_business_analysis.sql
├── src/
│   ├── generate_data.py       # deterministic data generation
│   └── eda.py                 # cleaning, metrics, and charts
├── outputs/
│   ├── charts/                # generated EDA visuals
│   └── eda_metrics.json        # metrics from this run
├── tableau/
│   ├── build_tableau_data.py  # builds the dashboard CSVs
│   ├── sales_lines.csv        # one row per order line
│   └── deliveries.csv         # one row per delivered order
└── requirements.txt
```

## Tools

- Tableau Public — interactive dashboard.
- PostgreSQL 15+ — relational modeling, data quality checks, transformations, analytical views, and business queries.
- Python — pandas and NumPy for data preparation; Matplotlib for exploratory charts.
- Git / GitHub — version control and project documentation.

## How to run

### 1. Set up Python

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Regenerate raw CSVs and charts

```bash
python src/generate_data.py
python src/eda.py
```

The generator uses a fixed seed. The EDA script writes PNG charts to `outputs/charts/` and computed summary metrics to `outputs/eda_metrics.json`.

To rebuild the dashboard files:

```bash
python tableau/build_tableau_data.py data/raw tableau
```

### 3. Load the data into PostgreSQL

Create a database, connect with `psql`, then run the schema script:

```bash
createdb ecommerce_analytics
psql ecommerce_analytics -f sql/01_create_raw_tables.sql
```

Run the seven `\copy` statements shown at the bottom of `sql/01_create_raw_tables.sql` from the repository root in `psql`, then execute:

```bash
psql ecommerce_analytics -f sql/02_data_quality_checks.sql
psql ecommerce_analytics -f sql/03_clean_transform.sql
psql ecommerce_analytics -f sql/04_business_analysis.sql
```

`raw` preserves source values, `staging` exposes typed and standardized records, and `analytics` contains business-facing views.

## Data quality and transformation approach

The raw data includes a small, deliberate set of issues for demonstration: inconsistent casing/whitespace, a blank acquisition channel, an invalid province abbreviation, an invalid product price, a negative discount, a zero item quantity, and an unparseable delivery date.

The SQL pipeline:

1. Loads CSVs into raw text tables so malformed values can be profiled before casting.
2. Standardizes status, channel, category, city, and province labels.
3. Converts numeric and date fields using explicit validity checks.
4. Replaces invalid product list prices with the median valid price in the same category.
5. Clips negative discounts and costs to zero and caps discount rates at 50%.
6. Excludes invalid order lines with non-positive quantity or price from the item-level fact.
7. Aggregates return rows to order-item grain before joining, preventing join fan-out.
8. Recalculates line revenue from quantity, unit price, and per-unit discount rather than trusting the raw calculated field.

The EDA Python script applies equivalent documented cleaning rules so charts can be regenerated without requiring a running database. PostgreSQL views remain the authoritative SQL transformation implementation.

## Exploratory analysis

The EDA script generates these charts:

1. `monthly_net_revenue.png` — monthly revenue trend and seasonal movement.
2. `category_revenue_profit.png` — revenue compared with gross profit by category.
3. `return_rate_category.png` — returned order-item lines as a share of sold lines.
4. `cohort_repeat_activity.png` — monthly active repeat behavior by first-purchase cohort.
5. `delivery_delay_distribution.png` — shipment days early or late relative to promise.
6. `discount_vs_margin.png` — discount/refund amount versus order gross margin.

![Monthly net revenue](outputs/charts/monthly_net_revenue.png)

![Revenue and gross profit by category](outputs/charts/category_revenue_profit.png)

![Item return rate by category](outputs/charts/return_rate_category.png)

![Repeat activity cohorts](outputs/charts/cohort_repeat_activity.png)

![Delivery delay distribution](outputs/charts/delivery_delay_distribution.png)

![Discount and margin](outputs/charts/discount_vs_margin.png)

## Findings from the generated dataset

The following are computed directly from the generated records in `outputs/eda_metrics.json` (rounded for readability):

- **Net revenue:** CAD $1.75M across the observation window.
- **Gross profit:** CAD $449.4K, for a blended gross margin of approximately **25.7%**.
- **Average order value:** approximately **CAD $153** in net item revenue per completed order.
- **Repeat activity:** approximately **55.8%** of customers with an observed purchase were active in more than one purchase month. This is an observed-period measure, not a mature lifetime retention estimate.
- **Item return rate:** approximately **7.8%** of item lines had a return record.
- **On-time shipment rate:** approximately **55.8%** of shipments with valid promised and actual dates arrived on or before the promise date.
- **Seasonality:** November 2025 is the highest-revenue month in this generated sample, consistent with the seeded holiday promotion pattern.
- **Category trade-off:** Electronics leads net revenue, while Home & Kitchen leads gross profit. Revenue leadership and profit leadership are not the same.
- **Return opportunity:** Apparel has the highest item return rate in this generated sample and warrants a closer review of fit, descriptions, and return reasons.

These are descriptive results from synthetic data, not claims about the real Canadian retail market. The synthetic business rules intentionally create plausible patterns; analysis should report what the generated data actually shows and avoid treating seeded relationships as causal evidence.

## Business recommendations

1. **Limit discounts of 30% or more.** They run at a -2.6% margin. Require approval for them, and test smaller offers first.
2. **Review Electronics pricing and supplier costs.** It brings in the most revenue but keeps only 11.2% as gross profit, so small improvements matter.
3. **Investigate Apparel returns.** It has the highest return rate (12.8% of item lines). Review size guidance, product descriptions and return reasons.
4. **Fix delivery promises for NS, NL and PEI.** Only 38% of deliveries arrive on time. Set longer promise dates or review the carriers there. PEI has only 58 deliveries, so treat its figure with caution.
5. **Track repeat customers over a longer period.** 18 months is too short to measure long-term retention.

## Limitations

- Synthetic, not observed real-world data; values and trends reflect documented generation assumptions.
- The date range is 18 months, which limits mature retention and lifetime value analysis.
- Tax is a simplified synthetic blended rate, not an accurate province-by-province tax engine.
- A customer-level acquisition channel is not a complete marketing attribution model.
- Gross profit uses item cost and refunds but excludes overhead, payment fees, warehouse labor, and other operating expenses.
- The generated dataset includes deliberate defects for training; the README documents their intended treatment.

## Future improvements

- Add a dbt project with tests and documented models.
- Add customer-level RFM segmentation and more robust cohort retention.
- Estimate shipping contribution after shipping revenue and fulfillment costs.
- Add inventory stockouts and product availability to investigate lost sales.
- Add unit tests for generator constraints and SQL data quality assertions.

## Author

Data analytics portfolio project by **Preeya Surisai**.
