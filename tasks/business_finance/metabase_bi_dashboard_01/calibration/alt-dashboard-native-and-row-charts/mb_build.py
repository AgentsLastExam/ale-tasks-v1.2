"""Build the "Business Analytics Overview" dashboard through the running Metabase's REST API,
then export dashboard_metrics.json from queries in Metabase. Calibration cases only; standard
library only; runs as the agent, offline.

  mb_build.py --task-root DIR --out JSON [--variant reference|alt|alt2] [--tweak NAME ...]
              [--json-variant NAME] [--bom] [--no-dashboard] [--omit N] [--archive]

variants (all valid):
  reference  1 line MBQL month bucket on the Text order_date; 2 pie MBQL implicit product join;
             3 table MBQL first/last name and lifetime_value; 4 funnel native, stage order by
             CASE; 5 pie MBQL; 6 bar MBQL sorted by count descending; heading card.
  alt        1 MBQL substring month expression; 2 bar MBQL explicit join; 3 row native with a
             concatenated name; 4 bar MBQL sorted by count; 5 pie native; 6 bar native; a
             Markdown text card; JSON keys reversed.
  alt2       order_date cast to a date in Table Metadata and 1 grouped by month on it; 2 row
             MBQL filtered by a saved segment; 3 bar MBQL with a concatenated-name expression;
             4 funnel native in alphabetical order, stages reordered in the funnel settings
             (funnel.rows with funnel.order_dimension, which Metabase requires to use them);
             5 pie MBQL distinct order ids, completed only through a dashboard filter's default;
             6 row MBQL on a saved model of completed orders; the dashboard named in lower case
             with extra spaces, on two tabs, after an incomplete duplicate.
tweaks (each breaks one requirement, but funnel-gui-settings):
  funnel-unordered chart1-native channel-unsorted no-heading wrong-displays hardcoded
  unfiltered sample-db-card
  channel-fixed-order   6 native, ordered by a CASE listing the channels in the shipped
                        data's ranking by count instead of by the count
  text-card-no-virtual  the dashboard saved with PUT /api/dashboard/:id/cards, its title card's
                        settings {"text": "# Business Analytics Overview"} without virtual_card
  funnel-gui-settings   (valid) 4 MBQL funnel, rows in breakout (alphabetical) order, the stage
                        order in funnel.rows with funnel.order_dimension, as the GUI saves them
  funnel-default-dimension  (valid) funnel-gui-settings without funnel.dimension and
                        funnel.metric, so the funnel's dimension is Metabase's default
  funnel-rows-no-order-dimension  4 native funnel in alphabetical order with the stage order in
                        funnel.rows but no funnel.order_dimension, so Metabase shows query order
json variants: exact aov_all_statuses scaled_0p45pct channel_from_customers top10_strings unrounded
"""

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--task-root", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--variant", default="reference", choices=["reference", "alt", "alt2"])
ap.add_argument("--tweak", action="append", default=[])
ap.add_argument("--json-variant", default="exact")
ap.add_argument("--bom", action="store_true")
ap.add_argument("--no-dashboard", action="store_true")
ap.add_argument("--omit", type=int, default=0, help="leave chart N (1-6) off the dashboard")
ap.add_argument("--archive", action="store_true", help="move the finished dashboard to the trash")
a = ap.parse_args()
TOKEN = None
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(method, path, body=None, timeout=180):
    req = urllib.request.Request("http://localhost:3000" + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    if TOKEN:
        req.add_header("X-Metabase-Session", TOKEN)
    try:
        with OPENER.open(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "null")
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def must(status, body, what):
    if status not in (200, 202, 204):
        raise SystemExit(f"{what} failed: {status} {str(body)[:400]}")
    if isinstance(body, dict) and body.get("status") == "failed":
        raise SystemExit(f"{what} query failed: {str(body.get('error'))[:400]}")
    return body


for _ in range(300):
    try:
        status, body = call("GET", "/api/health", timeout=5)
        if status == 200 and body.get("status") == "ok":
            break
    except OSError:
        pass
    time.sleep(2)
else:
    raise SystemExit("Metabase did not become ready")
cred = open(os.path.join(a.task_root, "input", "metabase_credentials.txt"), encoding="utf-8").read()
TOKEN = must(*call("POST", "/api/session", {"username": re.search(r"Email:\s*(\S+)", cred).group(1),
                                            "password": re.search(r"Password:\s*(\S+)", cred).group(1)}), "login")["id"]
must(*call("GET", "/api/user/current"), "current user")
dbs = must(*call("GET", "/api/database"), "list databases")
DB = next(d["id"] for d in dbs["data"] if d["name"] == "Business Analytics")
meta = must(*call("GET", f"/api/database/{DB}/metadata"), "metadata")
T = {t["name"]: t["id"] for t in meta["tables"]}
F = {(t["name"], f["name"]): f["id"] for t in meta["tables"] for f in t["fields"]}
fld = lambda t, n, opts=None: ["field", F[(t, n)], opts]
completed = ["=", fld("orders", "status"), "completed"]
tweaks = set(a.tweak)


def mbql(source, **q):
    return {"database": DB, "type": "query",
            "query": dict({"source-table": T.get(source, source)}, **q)}


def native(sql, db=None):
    return {"database": db or DB, "type": "native", "native": {"query": sql, "template-tags": {}}}


def rows_of(sql):
    return must(*call("POST", "/api/dataset", native(sql)), "query")["data"]["rows"]


def literal(rows):
    quote = lambda v: "'" + v.replace("'", "''") + "'" if isinstance(v, str) else repr(v)
    return " UNION ALL ".join("SELECT " + ", ".join(quote(v) for v in r) for r in rows)


# ---------------------------------------------------------------- the questions
STAGE_ORDER = ("case event_type when 'page_view' then 1 when 'product_view' then 2 when 'add_to_cart' then 3 "
               "when 'checkout_start' then 4 else 5 end")
extra_dash = {}
if a.variant == "reference":
    cards = [
        ("Monthly Revenue Trend", "line", mbql("orders", filter=completed, aggregation=[["sum", fld("orders", "total_amount")]],
                                               breakout=[fld("orders", "order_date", {"temporal-unit": "month"})]), {}),
        ("Revenue by Product Category", "pie", mbql("orders", filter=completed, aggregation=[["sum", fld("orders", "total_amount")]],
                                                    breakout=[fld("products", "category", {"source-field": F[("orders", "product_id")]})]), {}),
        ("Top 10 Customers by Lifetime Value", "table", mbql("customers", fields=[fld("customers", "first_name"), fld("customers", "last_name"),
                                                                                  fld("customers", "lifetime_value")],
                                                            **{"order-by": [["desc", fld("customers", "lifetime_value")]], "limit": 10}), {}),
        ("Conversion Funnel", "funnel", native(f"select event_type, count(*) as events from events group by event_type order by {STAGE_ORDER}"), {}),
        ("Orders by Device Type", "pie", mbql("orders", filter=completed, aggregation=[["count"]], breakout=[fld("orders", "device")]), {}),
        ("Orders by Acquisition Channel", "bar", mbql("orders", filter=completed, aggregation=[["count"]], breakout=[fld("orders", "channel")],
                                                     **{"order-by": [["desc", ["aggregation", 0]]]}), {}),
    ]
elif a.variant == "alt":
    month = ["substring", fld("orders", "order_date"), 1, 7]
    join = {"source-table": T["products"], "alias": "P", "fields": "none",
            "condition": ["=", fld("orders", "product_id"), ["field", F[("products", "id")], {"join-alias": "P"}]]}
    cards = [
        ("Revenue per Month (2024)", "line", mbql("orders", filter=completed, expressions={"Month": month},
                                                  aggregation=[["sum", fld("orders", "total_amount")]], breakout=[["expression", "Month"]]), {}),
        ("Category Revenue", "bar", mbql("orders", filter=completed, aggregation=[["sum", fld("orders", "total_amount")]], joins=[join],
                                         breakout=[["field", F[("products", "category")], {"join-alias": "P"}]]), {}),
        ("Top Customers", "row", native("select first_name || ' ' || last_name as customer, lifetime_value from customers "
                                        "order by lifetime_value desc limit 10"), {}),
        ("Funnel Stages", "bar", mbql("events", aggregation=[["count"]], breakout=[fld("events", "event_type")],
                                      **{"order-by": [["desc", ["aggregation", 0]]]}), {}),
        ("Device Mix (completed orders)", "pie", native("select device, count(*) as n from orders where status = 'completed' group by device"), {}),
        ("Orders by Channel", "bar", native("select channel, count(*) as orders from orders where status = 'completed' "
                                            "group by channel order by orders desc"), {}),
    ]
else:  # alt2
    must(*call("PUT", f"/api/field/{F[('orders', 'order_date')]}", {"coercion_strategy": "Coercion/ISO8601->Date"}), "cast order_date")
    segment = must(*call("POST", "/api/segment", {"name": "Completed orders", "table_id": T["orders"], "description": None,
                                                  "definition": {"source-table": T["orders"], "filter": completed}}), "segment")
    model = must(*call("POST", "/api/card", {"name": "Completed Orders", "type": "model", "display": "table",
                                             "visualization_settings": {}, "dataset_query": mbql("orders", filter=completed)}), "model")
    stages = ["page_view", "product_view", "add_to_cart", "checkout_start", "purchase"]
    cards = [
        ("Monthly revenue", "line", mbql("orders", filter=completed, aggregation=[["sum", fld("orders", "total_amount")]],
                                         breakout=[fld("orders", "order_date", {"temporal-unit": "month"})]), {}),
        ("Revenue by category", "row", mbql("orders", filter=["segment", segment["id"]], aggregation=[["sum", fld("orders", "total_amount")]],
                                            breakout=[fld("products", "category", {"source-field": F[("orders", "product_id")]})]), {}),
        ("Best customers", "bar", mbql("customers", expressions={"Customer": ["concat", fld("customers", "first_name"), " ", fld("customers", "last_name")]},
                                       fields=[["expression", "Customer"], fld("customers", "lifetime_value")],
                                       **{"order-by": [["desc", fld("customers", "lifetime_value")]], "limit": 10}), {}),
        ("Funnel", "funnel", native("select event_type, count(*) as n from events group by event_type"),
         {"funnel.dimension": "event_type", "funnel.metric": "n", "funnel.order_dimension": "event_type",
          "funnel.rows": [{"key": s, "name": s, "enabled": True} for s in stages]}),
        ("Orders per device", "pie", mbql("orders", aggregation=[["distinct", fld("orders", "id")]], breakout=[fld("orders", "device")]), {}),
        ("Orders per channel", "row", mbql(f"card__{model['id']}", aggregation=[["count"]],
                                           breakout=[["field", "channel", {"base-type": "type/Text"}]],
                                           **{"order-by": [["desc", ["aggregation", 0]]]}), {}),
    ]
    extra_dash = {"status_filter": {"id": "5f0a9c1e", "name": "Status", "slug": "status", "type": "string/=",
                                    "sectionId": "string", "default": ["completed"]}}

# tweaks: one broken requirement each
if "chart1-native" in tweaks:
    cards[0] = ("Monthly Revenue (SQL)", "line", native("select strftime('%Y-%m', order_date) as month, sum(total_amount) as revenue "
                                                         "from orders where status = 'completed' group by 1 order by 1"), {})
if "funnel-unordered" in tweaks:
    cards[3] = ("Conversion Funnel", "funnel", native("select event_type, count(*) as events from events group by event_type"), {})
if "channel-unsorted" in tweaks:
    cards[5] = ("Orders by Acquisition Channel", "bar", mbql("orders", filter=completed, aggregation=[["count"]],
                                                             breakout=[fld("orders", "channel")]), {})
if "wrong-displays" in tweaks:
    cards[0] = (cards[0][0], "bar") + cards[0][2:]
    cards[4] = (cards[4][0], "bar") + cards[4][2:]
if "unfiltered" in tweaks:
    cards[1] = ("Revenue by Product Category", "pie", mbql("orders", aggregation=[["sum", fld("orders", "total_amount")]],
                                                           breakout=[fld("products", "category", {"source-field": F[("orders", "product_id")]})]), {})
    cards[4] = ("Orders by Device Type", "pie", mbql("orders", aggregation=[["count"]], breakout=[fld("orders", "device")]), {})
if "hardcoded" in tweaks:  # the right numbers for the shipped data, typed into SQL
    cards[2] = ("Top 10 Customers", "table", native(literal(rows_of(
        "select first_name || ' ' || last_name, lifetime_value from customers order by lifetime_value desc limit 10"))), {})
    cards[3] = ("Conversion Funnel", "funnel", native(literal(rows_of(
        f"select event_type, count(*) from events group by event_type order by {STAGE_ORDER}"))), {})
    cards[4] = ("Orders by Device Type", "pie", native(literal(rows_of(
        "select device, count(*) from orders where status = 'completed' group by device"))), {})
    cards[5] = ("Orders by Acquisition Channel", "bar", native(literal(rows_of(
        "select channel, count(*) from orders where status = 'completed' group by channel order by 2 desc"))), {})
if "channel-fixed-order" in tweaks:  # the shipped ranking typed into the query
    ranking = [c for c, _ in rows_of("select channel, count(*) from orders where status = 'completed' "
                                     "group by 1 order by 2 desc, 1")]
    order = "case channel " + " ".join(f"when '{c}' then {i}" for i, c in enumerate(ranking, 1)) + " end"
    cards[5] = ("Orders by Acquisition Channel", "bar", native(
        f"select channel, count(*) as orders from orders where status = 'completed' group by channel order by {order}"), {})
STAGE_ROWS = [{"key": s, "name": s, "enabled": True}
              for s in ("page_view", "product_view", "add_to_cart", "checkout_start", "purchase")]
if "funnel-gui-settings" in tweaks:  # what the funnel's settings panel saves after dragging the stages
    cards[3] = ("Conversion Funnel", "funnel", mbql("events", aggregation=[["count"]], breakout=[fld("events", "event_type")]),
                {"funnel.dimension": "event_type", "funnel.metric": "count", "funnel.order_dimension": "event_type",
                 "funnel.rows": STAGE_ROWS})
if "funnel-default-dimension" in tweaks:  # the stages dragged, the dimension and metric left at their defaults
    cards[3] = ("Conversion Funnel", "funnel", mbql("events", aggregation=[["count"]], breakout=[fld("events", "event_type")]),
                {"funnel.order_dimension": "event_type", "funnel.rows": STAGE_ROWS})
if "funnel-rows-no-order-dimension" in tweaks:  # stage order stored, but Metabase ignores it
    cards[3] = ("Conversion Funnel", "funnel", native("select event_type, count(*) as n from events group by event_type"),
                {"funnel.dimension": "event_type", "funnel.metric": "n", "funnel.rows": STAGE_ROWS})
if "sample-db-card" in tweaks:  # the right device counts, from the H2 Sample Database connection
    sample = next(d["id"] for d in dbs["data"] if d.get("is_sample"))
    cards[4] = ("Orders by Device Type", "pie", native(literal(rows_of(
        "select device, count(*) from orders where status = 'completed' group by device")), db=sample), {})

ids, results = [], []
for name, display, query, settings in cards:
    card = must(*call("POST", "/api/card", {"name": name, "display": display, "visualization_settings": settings,
                                            "dataset_query": query}), f"create card {name}")
    ids.append(card["id"])
    results.append(must(*call("POST", f"/api/card/{card['id']}/query"), f"run card {name}")["data"]["rows"])
if tweaks & {"funnel-gui-settings", "funnel-default-dimension", "funnel-rows-no-order-dimension"}:
    # the rows are in alphabetical order: only funnel.rows can put the stages in order
    assert [e for e, _ in results[3]] == sorted(e for e, _ in results[3]), results[3]

# ---------------------------------------------------------------- the dashboard
def heading(i, text, display="heading", tab=None, height=1):
    return {"id": -100 - i, "card_id": None, "row": 0, "col": 0, "size_x": 24, "size_y": height,
            "dashboard_tab_id": tab, "visualization_settings": {
                "virtual_card": {"name": None, "display": display, "visualization_settings": {}, "dataset_query": {},
                                 "archived": False}, "text": text}}


if not a.no_dashboard:
    name = "Business Analytics Overview"
    body = {}
    if a.variant == "alt2":  # an earlier, incomplete dashboard of the same name stays as it was
        first = must(*call("POST", "/api/dashboard", {"name": name}), "create first dashboard")
        must(*call("PUT", f"/api/dashboard/{first['id']}", {"dashcards": [heading(0, name)]}), "first dashboard")
        name = "  business analytics OVERVIEW  "
        body["tabs"] = [{"id": -1, "name": "Revenue"}, {"id": -2, "name": "Customers and channels"}]
        body["parameters"] = list(extra_dash.values())
    dash = must(*call("POST", "/api/dashboard", {"name": name}), "create dashboard")
    tab = (lambda i: -1 if i < 3 else -2) if a.variant == "alt2" else (lambda i: None)
    dcs = []
    if "no-heading" not in tweaks:
        if a.variant == "alt":
            dcs.append(heading(1, "# Business Analytics Overview\nCompleted-order revenue, customers, funnel and "
                                  "channel mix for 2024.", display="text", height=2))
        elif a.variant == "alt2":
            dcs.append(heading(1, "BUSINESS ANALYTICS OVERVIEW", tab=-1))
        else:
            dcs.append(heading(1, "Business Analytics Overview"))
    first_row = 2 if a.variant == "alt" or "text-card-no-virtual" in tweaks else 1
    for i, cid in enumerate(ids):
        if a.omit == i + 1:
            continue
        dc = {"id": -(i + 2), "card_id": cid, "row": first_row + (i // 2) * 6, "col": (i % 2) * 12, "size_x": 12, "size_y": 6,
              "dashboard_tab_id": tab(i)}
        if a.variant == "alt2" and i == 4:
            dc["parameter_mappings"] = [{"parameter_id": "5f0a9c1e", "card_id": cid,
                                         "target": ["dimension", fld("orders", "status", {"base-type": "type/Text"}),
                                                    {"stage-number": 0}]}]
        dcs.append(dc)
    if "text-card-no-virtual" in tweaks:  # gpt-5.6-luna's call: the older cards endpoint, a bare text setting
        dcs = [dc for dc in dcs if dc["card_id"] is not None]
        for dc in dcs:
            dc.update(series=[], parameter_mappings=[], visualization_settings={})
            dc.pop("dashboard_tab_id", None)
        dcs.insert(0, {"id": -99, "card_id": None, "row": 0, "col": 0, "size_x": 12, "size_y": 2, "series": [],
                       "parameter_mappings": [], "visualization_settings": {"text": "# Business Analytics Overview"}})
        saved = must(*call("PUT", f"/api/dashboard/{dash['id']}/cards", {"cards": dcs}), "save dashboard cards")
        assert len(saved["cards"]) == 7, saved
    else:
        must(*call("PUT", f"/api/dashboard/{dash['id']}", dict(body, dashcards=dcs)), "save dashboard")
    if a.variant == "alt2":  # what the dashboard shows for the device chart: completed orders only
        shown = must(*call("GET", f"/api/dashboard/{dash['id']}"), "read dashboard")
        dc = next(d for d in shown["dashcards"] if d["card_id"] == ids[4])
        param = dict(extra_dash["status_filter"], value=["completed"], target=dc["parameter_mappings"][0]["target"])
        results[4] = must(*call("POST", f"/api/dashboard/{dash['id']}/dashcard/{dc['id']}/card/{ids[4]}/query",
                                {"parameters": [param]}), "dashcard query")["data"]["rows"]
    if a.archive:
        must(*call("PUT", f"/api/dashboard/{dash['id']}", {"archived": True}), "archive dashboard")

# ---------------------------------------------------------------- the metrics, queried in Metabase
done = "status = 'completed'"
tot, n, aov, uniq = rows_of(f"select sum(total_amount), count(*), avg(total_amount), count(distinct customer_id) from orders where {done}")[0]
funnel = dict(rows_of(f"select event_type, count(*) from events group by event_type order by {STAGE_ORDER}"))


def metrics(money, count, aov=aov, channel_sql=f"select channel, count(*) from orders where {done} group by 1 order by 2 desc"):
    return {
        "total_revenue": money(tot), "total_completed_orders": count(n), "average_order_value": money(aov),
        "revenue_by_category": {c: money(v) for c, v in rows_of("select p.category, sum(o.total_amount) from orders o join products p "
                                                                f"on p.id = o.product_id where o.{done} group by 1 order by 2 desc")},
        "monthly_revenue": {m: money(v) for m, v in rows_of(f"select substr(order_date, 1, 7), sum(total_amount) from orders "
                                                            f"where {done} group by 1 order by 1")},
        "top_10_customers": [{"name": nm, "lifetime_value": money(v)} for nm, v in rows_of(
            "select first_name || ' ' || last_name, lifetime_value from customers order by lifetime_value desc limit 10")],
        "orders_by_device": {d: count(v) for d, v in rows_of(f"select device, count(*) from orders where {done} group by 1 order by 2 desc")},
        "orders_by_channel": {c: count(v) for c, v in rows_of(channel_sql)},
        "event_funnel": {e: count(v) for e, v in funnel.items()},
        "conversion_rate": money(funnel["purchase"] / funnel["page_view"] * 100),
        "unique_purchasing_customers": count(uniq),
    }


exact = metrics(lambda x: round(float(x), 2), int)
# The reference build checks that its charts show what the JSON reports.
if a.variant == "reference" and not tweaks:
    assert {str(m)[:7]: round(v, 2) for m, v in results[0]} == exact["monthly_revenue"], results[0]
    assert {c: round(v, 2) for c, v in results[1]} == exact["revenue_by_category"], results[1]
    assert [f"{f} {l}" for f, l, _ in results[2]] == [t["name"] for t in exact["top_10_customers"]], results[2]
    assert [e for e, _ in results[3]] == list(exact["event_funnel"]), results[3]
    assert dict(results[4]) == exact["orders_by_device"] and dict(results[5]) == exact["orders_by_channel"]
out = exact
if a.json_variant == "unrounded":
    out = dict(metrics(float, float), generated_with="Metabase 0.54.3 native queries")
elif a.json_variant == "scaled_0p45pct":
    out = metrics(lambda x: round(float(x) * 1.0045, 2), int)
elif a.json_variant == "aov_all_statuses":
    out = metrics(lambda x: round(float(x), 2), int, aov=rows_of("select avg(total_amount) from orders")[0][0])
elif a.json_variant == "channel_from_customers":
    out = metrics(lambda x: round(float(x), 2), int, channel_sql=(
        "select c.acquisition_channel, count(*) from orders o join customers c on c.id = o.customer_id "
        f"where o.{done} group by 1 order by 2 desc"))
elif a.json_variant == "top10_strings":
    out = dict(exact, top_10_customers=[{"name": t["name"], "lifetime_value": f"{t['lifetime_value']:.2f}"}
                                        for t in exact["top_10_customers"]])
elif a.json_variant != "exact":
    raise SystemExit(f"unknown JSON variant {a.json_variant}")
if a.variant == "alt":
    out = dict(reversed(list(out.items())))
os.makedirs(os.path.dirname(a.out), exist_ok=True)
with open(a.out, "wb") as fh:
    fh.write((b"\xef\xbb\xbf" if a.bom else b"") + json.dumps(out, indent=2).encode("utf-8"))
print("cards", ids, "dashboard", "none" if a.no_dashboard else "Business Analytics Overview", "json", a.out)
