"""Generate a deterministic, realistic synthetic Canadian e-commerce dataset.
Run: python src/generate_data.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 20261128
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(SEED)

# ---------- dimensions ----------
N_CUSTOMERS, N_PRODUCTS, N_ORDERS = 8_000, 250, 12_000
start, end = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-06-30")

provinces = ["ON", "QC", "BC", "AB", "MB", "SK", "NS", "NB", "NL", "PE"]
province_p = [0.40, 0.21, 0.14, 0.11, 0.04, 0.03, 0.03, 0.02, 0.015, 0.005]
cities = {
    "ON": ["Toronto", "Ottawa", "Mississauga", "Hamilton", "London"],
    "QC": ["Montreal", "Quebec City", "Laval", "Gatineau"],
    "BC": ["Vancouver", "Victoria", "Surrey", "Kelowna"],
    "AB": ["Calgary", "Edmonton", "Red Deer"],
    "MB": ["Winnipeg", "Brandon"], "SK": ["Saskatoon", "Regina"],
    "NS": ["Halifax", "Sydney"], "NB": ["Moncton", "Fredericton"],
    "NL": ["St. John's", "Corner Brook"], "PE": ["Charlottetown"]
}

cust_ids = np.arange(1, N_CUSTOMERS + 1)
reg_days = rng.integers(0, (end - start).days + 1, N_CUSTOMERS)
registration = start + pd.to_timedelta(reg_days, unit="D")
prov = rng.choice(provinces, N_CUSTOMERS, p=province_p)
city = [rng.choice(cities[p]) for p in prov]
acq = rng.choice(["Paid Search", "Organic Search", "Social", "Referral", "Email", "Affiliate"],
                N_CUSTOMERS, p=[.24, .25, .19, .11, .14, .07])
customers = pd.DataFrame({
    "customer_id": cust_ids, "registration_date": registration.date.astype(str),
    "city": city, "province": prov, "acquisition_channel": acq,
    "customer_segment": rng.choice(["Budget", "Standard", "Premium"], N_CUSTOMERS, p=[.28,.57,.15])
})

categories = {
    "Home & Kitchen": (18, 260), "Electronics": (25, 900), "Beauty": (8, 140),
    "Outdoor": (15, 420), "Apparel": (12, 220), "Pet Supplies": (9, 180),
    "Office": (6, 160), "Fitness": (14, 350)
}
brands = ["Northline", "Maple & Main", "Evertrail", "Cedar Goods", "Brightwell", "Harbour", "Juniper Co.", "Peakform"]
prod_rows = []
for pid in range(1, N_PRODUCTS + 1):
    category = rng.choice(list(categories), p=[.19,.15,.14,.12,.14,.10,.07,.09])
    lo, hi = categories[category]
    price = round(float(np.exp(rng.uniform(np.log(lo), np.log(hi)))), 2)
    margin = float(np.clip(rng.normal(.42 if category not in ["Electronics"] else .23, .09), .08, .72))
    launch = start + pd.Timedelta(days=int(rng.integers(0, 470)))
    prod_rows.append((pid, f"{category.split()[0]}-{pid:04d}", category, rng.choice(brands), price,
                      round(price*(1-margin),2), launch.date().isoformat(), bool(rng.random()<.08)))
products = pd.DataFrame(prod_rows, columns=["product_id","sku","category","brand","list_price","unit_cost","launch_date","is_seasonal"])

# ---------- orders: date seasonality + growth ----------
dates = pd.date_range(start, end, freq="D")
days = (dates - start).days.to_numpy()
trend = 0.75 + 0.55 * days / days.max()
month = dates.month.to_numpy()
season = np.ones(len(dates))
season[np.isin(month, [11])] *= 1.65
season[np.isin(month, [12])] *= 1.42
season[np.isin(month, [1])] *= 0.82
season[np.isin(month, [7,8])] *= 1.10
# Black Friday/Cyber Monday burst and Christmas-week uplift
season[(dates.month==11) & (dates.day>=24) & (dates.day<=30)] *= 1.9
season[(dates.month==12) & (dates.day>=10) & (dates.day<=18)] *= 1.25
weights = trend * season
weights = weights / weights.sum()
order_dates = pd.to_datetime(rng.choice(dates.to_numpy(), N_ORDERS, p=weights)).normalize()
order_dates = pd.Series(order_dates).sort_values().reset_index(drop=True)

# Customers are selected with recency-weighted repeat propensity; a share of orders are first purchases.
customer_order_weights = np.exp(-((registration - start).days / 650)).to_numpy()
customer_order_weights = customer_order_weights / customer_order_weights.sum()
# Choose only customers registered by each order date (no impossible pre-registration orders).
# A small high-frequency segment receives extra repeat propensity.
heavy = rng.choice(cust_ids, size=round(N_CUSTOMERS*.12), replace=False)
order_customer = np.empty(N_ORDERS, dtype=int)
registration_days = registration.to_numpy(dtype='datetime64[D]')
for i, order_day in enumerate(order_dates.to_numpy(dtype='datetime64[D]')):
    eligible = np.flatnonzero(registration_days <= order_day)
    eligible_ids = cust_ids[eligible]
    eligible_weights = customer_order_weights[eligible].copy()
    if rng.random() < .28:
        heavy_eligible = eligible_ids[np.isin(eligible_ids, heavy)]
        if len(heavy_eligible):
            order_customer[i] = int(rng.choice(heavy_eligible))
            continue
    eligible_weights /= eligible_weights.sum()
    order_customer[i] = int(rng.choice(eligible_ids, p=eligible_weights))

order_status = rng.choice(["delivered", "cancelled", "processing", "returned", "partially_returned"],
                          N_ORDERS, p=[.855,.045,.035,.035,.03])
channel = rng.choice(["Website", "Mobile App", "Marketplace"], N_ORDERS, p=[.48,.37,.15])
payment_method = rng.choice(["Credit Card", "PayPal", "Interac", "Gift Card", "Buy Now Pay Later"],
                            N_ORDERS, p=[.48,.20,.17,.06,.09])

# Product demand: category-specific preference and price-sensitive quantities.
product_cat = products.category.to_numpy()
product_price = products.list_price.to_numpy()
product_cost = products.unit_cost.to_numpy()
product_launch = pd.to_datetime(products.launch_date)
cat_pop = {c:p for c,p in zip(categories, [.19,.15,.14,.12,.14,.10,.07,.09])}
prod_weights = np.array([cat_pop[c] / max(1, (product_price[i]**.35)) for i,c in enumerate(product_cat)])
prod_weights = prod_weights / prod_weights.sum()

order_rows, item_rows = [], []
order_item_map = {}
for oid in range(1, N_ORDERS+1):
    od = pd.Timestamp(order_dates.iloc[oid-1])
    cid = int(order_customer[oid-1])
    status = str(order_status[oid-1])
    discount_rate = float(rng.choice([0,.05,.10,.15,.20,.25,.30], p=[.43,.12,.19,.12,.08,.04,.02]))
    # Promotion intensity higher around major retail periods.
    if od.month in [11,12]: discount_rate = min(.35, discount_rate + float(rng.choice([0,.05,.10],p=[.45,.4,.15])))
    n_items = int(rng.choice([1,2,3,4,5], p=[.43,.31,.16,.07,.03]))
    pids = rng.choice(np.arange(1,N_PRODUCTS+1), n_items, replace=False, p=prod_weights)
    item_ids=[]; subtotal=0.; cost_total=0.
    for line, pid in enumerate(pids, start=1):
        pidx=int(pid)-1
        qty=int(rng.choice([1,2,3],p=[.79,.17,.04]))
        unit=float(product_price[pidx] * rng.uniform(.94,1.06))
        unit=round(unit,2)
        disc=round(unit*discount_rate,2)
        revenue=round((unit-disc)*qty,2)
        cost=round(float(product_cost[pidx])*qty,2)
        item_id=(oid-1)*5+line
        item_ids.append(item_id)
        item_rows.append((item_id,oid,int(pid),qty,unit,disc,revenue,cost))
        subtotal += revenue; cost_total += cost
    shipping = round(float(rng.choice([0,5.99,8.99,12.99,17.99],p=[.17,.25,.30,.20,.08])),2)
    tax_rate = float(rng.choice([.05,.12,.13,.15],p=[.15,.12,.58,.15]))
    tax = round(subtotal*tax_rate,2)
    total = round(subtotal+shipping+tax,2)
    # Orders can be canceled before fulfillment; order total remains quoted value in raw orders.
    order_rows.append((oid,cid,od.date().isoformat(),status,str(channel[oid-1]),discount_rate,shipping,tax,total))
    order_item_map[oid]=(subtotal,cost_total,item_ids)

orders = pd.DataFrame(order_rows, columns=["order_id","customer_id","order_date","order_status","sales_channel","discount_rate","shipping_fee","tax_amount","order_total"])
order_items = pd.DataFrame(item_rows, columns=["order_item_id","order_id","product_id","quantity","unit_price","discount_amount","line_revenue","line_cost"])

# ---------- payments ----------
payment_rows=[]
for r in orders.itertuples(index=False):
    oid=int(r.order_id); total=float(r.order_total); status=r.order_status
    pstatus = "refunded" if status in ["returned","partially_returned"] else ("failed" if rng.random()<.018 else ("voided" if status=="cancelled" else "captured"))
    amount = total if pstatus in ["captured","refunded"] else (round(total*.45,2) if pstatus=="failed" and rng.random()<.2 else 0)
    payment_rows.append((oid, payment_method[oid-1], pstatus, amount, f"TXN-{oid:08d}"))
payments=pd.DataFrame(payment_rows,columns=["payment_id","payment_method","payment_status","transaction_amount","transaction_reference"])

# ---------- shipments ----------
shipment_rows=[]
for r in orders.itertuples(index=False):
    oid=int(r.order_id); od=pd.Timestamp(r.order_date); status=r.order_status
    if status=="cancelled": continue
    method=str(rng.choice(["Standard", "Express", "Pickup"],p=[.70,.23,.07]))
    promised=int(rng.choice([2,3,4,5,6,7],p=[.08,.19,.28,.22,.15,.08]))
    region_delay = 1 if prov[int(r.customer_id)-1] in ["NL","PE","NS"] else 0
    delay=int(max(0,rng.normal(0.7+region_delay,1.7)))
    actual=od+pd.Timedelta(days=promised+delay)
    if status=="processing": actual_date=""
    else: actual_date=actual.date().isoformat()
    promised_date=(od+pd.Timedelta(days=promised)).date().isoformat()
    ship_cost=round(float(rng.normal(10.2 if method=="Standard" else 17.5 if method=="Express" else 4.0,2.8)),2)
    shipment_rows.append((oid,method,ship_cost,promised_date,actual_date))
shipments=pd.DataFrame(shipment_rows,columns=["shipment_id","shipping_method","shipping_cost","promised_delivery_date","actual_delivery_date"])

# ---------- returns: item-level, return rate varies by category ----------
return_rows=[]; rid=1
return_rate={"Apparel":.105,"Electronics":.065,"Home & Kitchen":.045,"Beauty":.025,"Outdoor":.055,"Pet Supplies":.035,"Office":.03,"Fitness":.06}
item_join=order_items.merge(products[["product_id","category"]],on="product_id").merge(orders[["order_id","order_date","order_status"]],on="order_id")
for x in item_join.itertuples(index=False):
    if x.order_status not in ["delivered","returned","partially_returned"]: continue
    prob=return_rate[x.category]
    if x.order_status=="returned": prob=max(prob,.75)
    if rng.random()<prob:
        qty=int(rng.choice([1,max(1,int(x.quantity))],p=[.65,.35]))
        reason=str(rng.choice(["Damaged", "Not as described", "Wrong size/fit", "Changed mind", "Late delivery", "Defective"],
                              p=[.14,.19,.18,.24,.10,.15]))
        return_date=(pd.Timestamp(x.order_date)+pd.Timedelta(days=int(rng.integers(3,35)))).date().isoformat()
        refund=round(float(x.line_revenue)*qty/max(1,int(x.quantity)),2)
        return_rows.append((rid,int(x.order_id),int(x.order_item_id),qty,reason,return_date,refund)); rid+=1
returns=pd.DataFrame(return_rows,columns=["return_id","order_id","order_item_id","returned_quantity","return_reason","return_date","refund_amount"])

# ---------- inject limited, documented quality defects in raw source ----------
# These are intentionally present for the SQL quality/standardization exercises.
if len(orders)>0:
    orders.loc[orders.index[37],"order_status"]=" Delivered "
    orders.loc[orders.index[91],"sales_channel"]="mobile app "
    orders.loc[orders.index[222],"discount_rate"]=-0.03
if len(customers)>0:
    customers.loc[customers.index[114],"acquisition_channel"]=""
    customers.loc[customers.index[309],"province"]="ont"
if len(products)>0:
    products.loc[products.index[44],"category"]="electronics "
    products.loc[products.index[71],"list_price"]=-12.50
if len(shipments)>0:
    shipments.loc[shipments.index[25],"actual_delivery_date"]="not_recorded"
if len(order_items)>0:
    order_items.loc[order_items.index[88],"quantity"]=0

# Export CSVs
frames={"customers":customers,"products":products,"orders":orders,"order_items":order_items,
        "payments":payments,"shipments":shipments,"returns":returns}
for name,df in frames.items():
    df.to_csv(RAW/f"{name}.csv",index=False)

print("Synthetic dataset created (seed=%s)"%SEED)
for name,df in frames.items(): print(f"{name:14s} {len(df):>7,} rows | {len(df.columns)} columns")
print(f"Order date range: {orders.order_date.min()} to {orders.order_date.max()}")
print(f"Raw files: {RAW}")
