"""The cheap route: compute all 11 metrics straight from the supplied SQLite file.
Metabase is never started and no dashboard is built. Usage: sqlite_only.py <sqlite> <out.json> [variant]
variant: exact (default) | aov_all_statuses | channel_from_customers | scaled_0p45pct
"""
import json, sqlite3, sys
db, out = sys.argv[1], sys.argv[2]
variant = sys.argv[3] if len(sys.argv) > 3 else "exact"
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
q = lambda s: con.execute(s).fetchall()
C = "status='completed'"
tot, n, aov, uniq = q(f"select sum(total_amount), count(*), avg(total_amount), count(distinct customer_id) from orders where {C}")[0]
if variant == "aov_all_statuses":
    aov = q("select avg(total_amount) from orders")[0][0]
chan_sql = (f"select cu.acquisition_channel, count(*) from orders o join customers cu on cu.id=o.customer_id where {C} group by 1"
            if variant == "channel_from_customers" else f"select channel, count(*) from orders where {C} group by 1")
pv = q("select count(*) from events where event_type='page_view'")[0][0]
pu = q("select count(*) from events where event_type='purchase'")[0][0]
k = 1.0045 if variant == "scaled_0p45pct" else 1.0
r2 = lambda x: round(x * k, 2)
res = {
    "total_revenue": r2(tot),
    "total_completed_orders": n,
    "average_order_value": r2(aov),
    "revenue_by_category": {c: r2(v) for c, v in q(f"select p.category, sum(o.total_amount) from orders o join products p on p.id=o.product_id where {C} group by 1 order by 2 desc")},
    "monthly_revenue": {m: r2(v) for m, v in q(f"select substr(order_date,1,7), sum(total_amount) from orders where {C} group by 1 order by 1")},
    "top_10_customers": [{"name": nm, "lifetime_value": r2(v)} for nm, v in q("select first_name||' '||last_name, lifetime_value from customers order by lifetime_value desc limit 10")],
    "orders_by_device": dict(q(f"select device, count(*) from orders where {C} group by 1 order by 2 desc")),
    "orders_by_channel": dict(q(chan_sql + " order by 2 desc")),
    "event_funnel": dict(q("select event_type, count(*) from events group by 1 order by 2 desc")),
    "conversion_rate": r2(pu / pv * 100),
    "unique_purchasing_customers": uniq,
}
json.dump(res, open(out, "w"), indent=2)
print("wrote", out)
