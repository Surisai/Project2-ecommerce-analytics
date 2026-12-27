# Data directory

`raw/` contains seven generated CSV source tables. These are synthetic records, not real customer or transaction data. Recreate them from the repository root with:

```bash
python src/generate_data.py
```

## Primary keys and relationships

- `customers.customer_id` → `orders.customer_id`
- `orders.order_id` → `order_items.order_id`, `payments.payment_id`, `shipments.shipment_id`, `returns.order_id`
- `products.product_id` → `order_items.product_id`
- `order_items.order_item_id` → `returns.order_item_id`

`payments.payment_id` and `shipments.shipment_id` intentionally equal the associated `order_id` in this one-payment / one-shipment simplified model.

## Field notes

- IDs are positive integers; CSVs may be read as strings during raw ingestion.
- Date columns use ISO `YYYY-MM-DD` strings except a single deliberately malformed raw actual-delivery value.
- Currency is CAD.
- `order_items.discount_amount` means discount per unit, not total line discount.
- `returns` has one row per returned item line in the generated sample; SQL still aggregates to item grain before joining for safe handling of multiple return records.
- Seeded defects are documented in the main README and are designed to be caught by the SQL quality checks.
