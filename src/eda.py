"""Exploratory analysis and chart generation from the raw synthetic CSVs.
Run: python src/eda.py
Requires pandas, numpy, matplotlib.
"""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'data'/'raw'; OUT=ROOT/'outputs'/'charts'; OUT.mkdir(parents=True,exist_ok=True)
read=lambda name: pd.read_csv(RAW/f'{name}.csv')
customers,products,orders,items,payments,shipments,returns=map(read,['customers','products','orders','order_items','payments','shipments','returns'])

# Reproduce the documented cleaning rules in pandas for a runnable local EDA.
orders['order_date']=pd.to_datetime(orders.order_date,errors='coerce')
orders['order_status']=orders.order_status.astype(str).str.strip().str.lower()
orders['sales_channel']=orders.sales_channel.astype(str).str.strip().str.lower().replace({'mobile app':'mobile app'})
orders['discount_rate']=pd.to_numeric(orders.discount_rate,errors='coerce').fillna(0).clip(0,.50)
products['category']=products.category.astype(str).str.strip().str.title()
products['list_price']=pd.to_numeric(products.list_price,errors='coerce')
products.loc[products.list_price<=0,'list_price']=np.nan
products['list_price']=products.groupby('category').list_price.transform(lambda s:s.fillna(s.median()))
items['quantity']=pd.to_numeric(items.quantity,errors='coerce')
items['unit_price']=pd.to_numeric(items.unit_price,errors='coerce')
items['discount_amount']=pd.to_numeric(items.discount_amount,errors='coerce').fillna(0).clip(lower=0)
items['line_cost']=pd.to_numeric(items.line_cost,errors='coerce').fillna(0).clip(lower=0)
items=items[(items.quantity>0)&(items.unit_price>0)].copy()
returns['refund_amount']=pd.to_numeric(returns.refund_amount,errors='coerce').fillna(0).clip(lower=0)
returns['returned_quantity']=pd.to_numeric(returns.returned_quantity,errors='coerce').fillna(0).clip(lower=0)
rby=returns.groupby('order_item_id',as_index=False).agg(returned_quantity=('returned_quantity','sum'),refund_amount=('refund_amount','sum'))
items=items.merge(products[['product_id','category','brand']],on='product_id',how='inner').merge(orders[['order_id','customer_id','order_date','order_status','sales_channel']],on='order_id',how='inner').merge(rby,on='order_item_id',how='left')
items[['returned_quantity','refund_amount']]=items[['returned_quantity','refund_amount']].fillna(0)
items=items[~items.order_status.isin(['cancelled','unknown'])].copy()
items['discount_total']=items.discount_amount*items.quantity
items['gross_line_revenue']=(items.unit_price-items.discount_amount)*items.quantity
items['net_revenue']=items.gross_line_revenue-items.refund_amount
items['gross_profit']=items.net_revenue-items.line_cost
items['month']=items.order_date.dt.to_period('M').dt.to_timestamp()

# 1) Monthly net revenue + monthly orders
monthly=items.groupby('month').agg(net_revenue=('net_revenue','sum'),orders=('order_id','nunique'),gross_profit=('gross_profit','sum')).reset_index()
fig,ax=plt.subplots(figsize=(11,5)); ax.plot(monthly.month,monthly.net_revenue,marker='o',linewidth=2,label='Net revenue')
ax.set(title='Monthly Net Revenue',xlabel='Month',ylabel='CAD'); ax.grid(alpha=.25); ax.legend(); fig.tight_layout(); fig.savefig(OUT/'monthly_net_revenue.png',dpi=160); plt.close(fig)

# 2) Category revenue/profit
cat=items.groupby('category').agg(net_revenue=('net_revenue','sum'),gross_profit=('gross_profit','sum')).sort_values('net_revenue')
fig,ax=plt.subplots(figsize=(10,6)); cat[['net_revenue','gross_profit']].plot(kind='barh',ax=ax)
ax.set(title='Revenue and Gross Profit by Category',xlabel='CAD',ylabel='Category'); ax.grid(axis='x',alpha=.25); fig.tight_layout(); fig.savefig(OUT/'category_revenue_profit.png',dpi=160); plt.close(fig)

# 3) Returns by category (return item incidence)
return_items=items.groupby('category').agg(sold_items=('order_item_id','nunique'),returned_items=('returned_quantity',lambda s:(s>0).sum()))
return_items['return_rate']=return_items.returned_items/return_items.sold_items
return_items=return_items.sort_values('return_rate')
fig,ax=plt.subplots(figsize=(9,5)); ax.barh(return_items.index,return_items.return_rate*100)
ax.set(title='Item Return Rate by Category',xlabel='Returned order items (%)',ylabel='Category'); ax.grid(axis='x',alpha=.25); fig.tight_layout(); fig.savefig(OUT/'return_rate_category.png',dpi=160); plt.close(fig)

# 4) Cohort retention: registration month, first-order cohort month; active again in later month
customer_month=items.groupby(['customer_id','month']).order_id.nunique().reset_index()
first_month=customer_month.groupby('customer_id').month.min().rename('cohort_month')
cm=customer_month.join(first_month,on='customer_id')
cm['cohort_index']=(cm.month.dt.year-cm.cohort_month.dt.year)*12+(cm.month.dt.month-cm.cohort_month.dt.month)
cohort=cm.groupby(['cohort_month','cohort_index']).customer_id.nunique().unstack(fill_value=0)
cohort_pct=cohort.div(cohort.iloc[:,0],axis=0)*100
fig,ax=plt.subplots(figsize=(12,6)); im=ax.imshow(cohort_pct.to_numpy(),aspect='auto',vmin=0,vmax=100)
ax.set(title='Customer Repeat Activity by First-Purchase Cohort',xlabel='Months since first purchase',ylabel='First purchase month')
ax.set_xticks(range(len(cohort_pct.columns))); ax.set_xticklabels(cohort_pct.columns)
ax.set_yticks(range(len(cohort_pct.index))); ax.set_yticklabels([str(x.date()) for x in cohort_pct.index],fontsize=8)
fig.colorbar(im,ax=ax,label='Customers active (%)'); fig.tight_layout(); fig.savefig(OUT/'cohort_repeat_activity.png',dpi=160); plt.close(fig)

# 5) Delivery performance and delay distribution
shipments['promised_delivery_date']=pd.to_datetime(shipments.promised_delivery_date,errors='coerce')
shipments['actual_delivery_date']=pd.to_datetime(shipments.actual_delivery_date,errors='coerce')
shipments=shipments.merge(orders[['order_id','order_date']],left_on='shipment_id',right_on='order_id',how='left')
shipments['days_to_deliver']=(shipments.actual_delivery_date-shipments.order_date).dt.days
shipments['late_days']=(shipments.actual_delivery_date-shipments.promised_delivery_date).dt.days
valid=shipments.dropna(subset=['actual_delivery_date','promised_delivery_date'])
fig,ax=plt.subplots(figsize=(10,5)); ax.hist(valid.late_days.clip(-4,20),bins=25,edgecolor='white')
ax.axvline(0,linestyle='--',label='On-time boundary'); ax.set(title='Delivery: Days Early / Late vs Promise',xlabel='Days relative to promised date',ylabel='Shipments'); ax.grid(axis='y',alpha=.2); ax.legend(); fig.tight_layout(); fig.savefig(OUT/'delivery_delay_distribution.png',dpi=160); plt.close(fig)

# 6) Discount and profit margin relationship
order_level=items.groupby('order_id').agg(net_revenue=('net_revenue','sum'),gross_profit=('gross_profit','sum'),discount=('discount_total','sum'),units=('quantity','sum')).reset_index()
order_level['margin']=order_level.gross_profit/order_level.net_revenue.replace(0,np.nan)
fig,ax=plt.subplots(figsize=(9,5)); ax.scatter(order_level.discount,order_level.margin,alpha=.25,s=15)
ax.set(title='Order Discount Amount vs Gross Margin',xlabel='Discount amount (CAD)',ylabel='Gross margin'); ax.grid(alpha=.25); fig.tight_layout(); fig.savefig(OUT/'discount_vs_margin.png',dpi=160); plt.close(fig)

# Metrics computed from this exact dataset; README references these instead of fabricated claims.
completed=orders[~orders.order_status.isin(['cancelled','unknown'])]
order_item_revenue=items.groupby('order_id').net_revenue.sum()
monthly['mom_growth']=monthly.net_revenue.pct_change()
metrics={
  'orders_raw':int(len(orders)), 'customers_raw':int(len(customers)), 'products_raw':int(len(products)),
  'order_items_raw':int(len(read('order_items'))), 'returns_raw':int(len(returns)),
  'net_revenue_cad':round(float(items.net_revenue.sum()),2),
  'gross_profit_cad':round(float(items.gross_profit.sum()),2),
  'gross_margin_pct':round(float(items.gross_profit.sum()/items.net_revenue.sum()*100),2),
  'completed_order_count':int(completed.order_id.nunique()),
  'aov_cad':round(float(order_item_revenue.mean()),2),
  'repeat_customer_pct':round(float((customer_month.groupby('customer_id').month.nunique()>1).mean()*100),2),
  'item_return_rate_pct':round(float((items.returned_quantity>0).mean()*100),2),
  'on_time_shipments_pct':round(float((valid.actual_delivery_date<=valid.promised_delivery_date).mean()*100),2),
  'monthly_revenue_first_cad':round(float(monthly.net_revenue.iloc[0]),2),
  'monthly_revenue_last_cad':round(float(monthly.net_revenue.iloc[-1]),2),
  'monthly_revenue_peak_month':str(monthly.loc[monthly.net_revenue.idxmax(),'month'].date()),
  'top_category_by_revenue':str(cat.net_revenue.idxmax()),
  'top_category_by_profit':str(cat.gross_profit.idxmax()),
  'highest_return_category':str(return_items.return_rate.idxmax()),
  'monthly_revenue_growth_pct':round(float((monthly.net_revenue.iloc[-1]/monthly.net_revenue.iloc[0]-1)*100),2),
}
(ROOT/'outputs'/'eda_metrics.json').write_text(json.dumps(metrics,indent=2))
print(json.dumps(metrics,indent=2))
print(f"Charts saved to {OUT}")
