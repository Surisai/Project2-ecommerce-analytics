"""Build the two CSVs used by the Tableau dashboard, with the same cleaning
rules as sql/03_clean_transform.sql.

Usage: python build_tableau_data.py <raw_csv_folder> <output_folder>
"""
import sys
from pathlib import Path

import pandas as pd

raw, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
load = lambda name: pd.read_csv(raw / f"{name}.csv")

PROVINCES = {
    "ON": "Ontario", "QC": "Quebec", "BC": "British Columbia", "AB": "Alberta",
    "MB": "Manitoba", "SK": "Saskatchewan", "NS": "Nova Scotia",
    "NB": "New Brunswick", "NL": "Newfoundland and Labrador",
    "PE": "Prince Edward Island",
}

customers = load("customers")
customers["province"] = (customers["province"].str.strip().str.upper()
                         .replace("ONT", "ON").map(PROVINCES))
customers["country"] = "Canada"

products = load("products")
products["category"] = products["category"].str.strip().str.title()

orders = load("orders")
orders["order_status"] = orders["order_status"].str.strip().str.lower()
orders["sales_channel"] = orders["sales_channel"].str.strip().str.title()
orders = orders[orders["order_status"] != "cancelled"]

items = load("order_items")
items = items[(items["quantity"] > 0) & (items["unit_price"] > 0)]

# One row per order line, so joining returns cannot duplicate sales.
returns = load("returns").groupby("order_item_id", as_index=False).agg(
    refund_amount=("refund_amount", "sum"), return_reason=("return_reason", "first"))

lines = (items
         .merge(orders[["order_id", "customer_id", "order_date", "sales_channel"]], on="order_id")
         .merge(products[["product_id", "sku", "category", "brand"]], on="product_id")
         .merge(customers[["customer_id", "country", "province", "customer_segment"]], on="customer_id")
         .merge(returns, on="order_item_id", how="left"))

discount_unit = lines["discount_amount"].clip(lower=0)
lines["list_revenue"] = lines["unit_price"] * lines["quantity"]
lines["discount"] = discount_unit * lines["quantity"]
lines["refund"] = lines["refund_amount"].fillna(0)
lines["net_revenue"] = lines["list_revenue"] - lines["discount"] - lines["refund"]
lines["product_cost"] = lines["line_cost"].clip(lower=0)
lines["gross_profit"] = lines["net_revenue"] - lines["product_cost"]
lines["is_returned"] = lines["refund_amount"].notna().astype(int)
lines["return_reason"] = lines["return_reason"].fillna("Not returned")

pct = (discount_unit / lines["unit_price"] * 100).round()
lines["discount_band"] = pd.cut(
    pct, [-1, 0, 5, 10, 15, 20, 25, 100],
    labels=["0%", "05%", "10%", "15%", "20%", "25%", "30% or more"])

money = ["list_revenue", "discount", "refund", "net_revenue", "product_cost", "gross_profit"]
lines[money] = lines[money].round(2)
lines[["order_item_id", "order_id", "order_date", "customer_id", "customer_segment",
       "sales_channel", "country", "province", "sku", "category", "brand", "quantity", "discount_band",
       *money, "is_returned", "return_reason"]].to_csv(out / "sales_lines.csv", index=False)

# Deliveries: one row per order that has a valid delivery date.
ship = load("shipments").rename(columns={"shipment_id": "order_id"})
for col in ["promised_delivery_date", "actual_delivery_date"]:
    ship[col] = pd.to_datetime(ship[col], format="%Y-%m-%d", errors="coerce")
ship = ship.dropna(subset=["promised_delivery_date", "actual_delivery_date"])
ship = (ship.merge(orders[["order_id", "customer_id", "order_date"]], on="order_id")
        .merge(customers[["customer_id", "country", "province"]], on="customer_id"))
ship["days_late"] = (ship["actual_delivery_date"] - ship["promised_delivery_date"]).dt.days
ship["is_on_time"] = (ship["days_late"] <= 0).astype(int)
ship[["order_id", "order_date", "country", "province", "shipping_method",
      "promised_delivery_date", "actual_delivery_date", "days_late",
      "is_on_time"]].to_csv(out / "deliveries.csv", index=False)

print(f"sales_lines: {len(lines):,} rows | net revenue {lines.net_revenue.sum():,.0f} "
      f"| gross profit {lines.gross_profit.sum():,.0f}")
print(f"deliveries: {len(ship):,} rows | on time {ship.is_on_time.mean():.1%}")
