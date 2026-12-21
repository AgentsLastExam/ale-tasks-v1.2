"""Reference solution: the prompt's fifteen rules and the correction feed, run live on the staged
inputs with pandas.

Writes output/warehouse.db and the two sidecars in the contract's value types. The monthly rows are
deduplicated (first kept) and the incomplete ones dropped; then the feed's latest record of each
transaction_id (records are in correction order) replaces that transaction or adds it. Surrogate
keys are 1-based in natural-id order; empty categories and subcategories stay NULL.
"""

import json
import re
import sqlite3
from pathlib import Path

import pandas as pd

BASE = Path("/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base")
INPUT, OUTPUT = BASE / "input", BASE / "output"
COUNTRIES = {"US": "US", "USA": "US", "UNITED STATES": "US", "GB": "GB", "UK": "GB",
             "UNITED KINGDOM": "GB", "CA": "CA", "CANADA": "CA", "DE": "DE", "GERMANY": "DE"}
SUPPLIERS = {f"supplier{x}": f"Supplier {x.upper()}" for x in "abcd"}
BOOLEANS = {"1": 1, "true": 1, "yes": 1, "0": 0, "false": 0, "no": 0}
SEGMENTS = {"basic", "premium", "standard", "unknown"}
TIMESTAMP_FORMATS = ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")
FACT_SOURCE_COLUMNS = ["transaction_id", "customer_id", "product_id", "quantity", "unit_price", "timestamp",
                       "discount_pct", "channel"]


def blank(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip() == ""


# 1-2. Concatenate the monthly files in month order; fill the columns some files lack.
files = sorted((INPUT / "raw_transactions").glob("transactions_2024_*.csv"))
frames = [pd.read_csv(path, dtype=str, keep_default_na=False) for path in files]
drift = [c for c in ("discount_pct", "channel") if any(c not in f.columns for f in frames)]
tx = pd.concat(frames, ignore_index=True)
tx["discount_pct"] = tx["discount_pct"].fillna("0.0")
tx["channel"] = tx["channel"].fillna("unknown")
raw_rows = len(tx)

# 3. Keep the first row of each transaction_id; 4. then drop rows missing quantity or unit_price.
dedup = tx.drop_duplicates("transaction_id", keep="first")
monthly = dedup[~(blank(dedup["quantity"]) | blank(dedup["unit_price"]))]

# The correction feed: each record supersedes every earlier record of its transaction_id, so the
# latest one (by corrected_at) replaces the monthly row or adds a transaction the files lack.
feed = pd.read_csv(INPUT / "raw_corrections" / "transaction_corrections.csv", dtype=str, keep_default_na=False)
latest = feed.sort_values("corrected_at", kind="stable").drop_duplicates("transaction_id", keep="last")
merged = pd.concat([monthly[~monthly["transaction_id"].isin(latest["transaction_id"])][FACT_SOURCE_COLUMNS],
                    latest[FACT_SOURCE_COLUMNS]], ignore_index=True)
kept = merged[~(blank(merged["quantity"]) | blank(merged["unit_price"]))].copy()

# 5. Three timestamp layouts, each a fixed format (the MM/DD files are month-first).
stamps = pd.Series(pd.NaT, index=kept.index, dtype="datetime64[ns]")
for fmt in TIMESTAMP_FORMATS:
    stamps = stamps.fillna(pd.to_datetime(kept["timestamp"], format=fmt, errors="coerce"))
assert stamps.notna().all(), "unparsed timestamps"
kept["date_key"] = stamps.dt.strftime("%Y%m%d").astype(int)

# 6. Recompute total_amount.
kept["quantity"] = kept["quantity"].astype(float).round().astype(int)
kept["unit_price"] = kept["unit_price"].astype(float)
kept["discount_pct"] = kept["discount_pct"].astype(float)
kept["total_amount"] = (kept["quantity"] * kept["unit_price"] * (1 - kept["discount_pct"])).round(2)

# 7-9. Customers: the Unknown Customer, every raw record (ghosts 501..519 included), standardized.
missing_customer = blank(kept["customer_id"])
kept["customer_id"] = kept["customer_id"].where(~missing_customer, "0").astype(float).astype(int)
customers = [{"customer_id": 0, "name": "Unknown Customer", "email": None, "segment": "unknown",
              "country_code": "XX", "registration_date": None}]
for record in json.loads((INPUT / "raw_customers" / "customers.json").read_text()):
    segment = str(record.get("segment") or "unknown").strip().lower()
    customers.append({
        "customer_id": int(record["id"]),
        "name": record.get("name"),
        "email": record.get("email"),
        "segment": segment if segment in SEGMENTS else "unknown",
        "country_code": COUNTRIES.get(str(record.get("country") or "").strip().upper(), "XX"),
        "registration_date": record.get("registration_date"),
    })
dim_customers = pd.DataFrame(customers).sort_values("customer_id", ignore_index=True)
dim_customers.insert(0, "customer_key", range(1, len(dim_customers) + 1))

# 10-12. Products: canonical suppliers (placeholders NULL), 0/1 flags, empty categories NULL.
products = pd.read_csv(INPUT / "raw_products" / "product_catalog.tsv", sep="\t", dtype=str,
                       keep_default_na=False)
dim_products = pd.DataFrame({
    "product_id": products["product_id"].astype(int),
    "product_name": products["product_name"],
    "category": products["category"].where(~blank(products["category"]), None),
    "subcategory": products["subcategory"].where(~blank(products["subcategory"]), None),
    "base_price": products["base_price"].astype(float),
    "cost_price": products["cost_price"].astype(float),
    "supplier": [SUPPLIERS.get(re.sub(r"[^a-z0-9]", "", s.lower())) for s in products["supplier"]],
    "is_active": [BOOLEANS[s.strip().lower()] for s in products["is_active"]],
}).sort_values("product_id", ignore_index=True)
dim_products.insert(0, "product_key", range(1, len(dim_products) + 1))

# 14. Every day of 2024-01-01..2024-06-30.
days = pd.date_range("2024-01-01", "2024-06-30", freq="D")
dim_dates = pd.DataFrame({
    "date_key": days.strftime("%Y%m%d").astype(int), "full_date": days.strftime("%Y-%m-%d"),
    "year": days.year, "month": days.month, "day": days.day, "day_of_week": days.day_name(),
    "is_weekend": (days.dayofweek >= 5).astype(int), "quarter": days.quarter,
})

# 13, 15. Facts keyed by the surrogate keys; every key must resolve.
customer_keys = dict(zip(dim_customers["customer_id"], dim_customers["customer_key"]))
product_keys = dict(zip(dim_products["product_id"], dim_products["product_key"]))
fact = pd.DataFrame({
    "transaction_id": kept["transaction_id"],
    "customer_key": kept["customer_id"].map(customer_keys),
    "product_key": kept["product_id"].astype(int).map(product_keys),
    "date_key": kept["date_key"],
    "quantity": kept["quantity"], "unit_price": kept["unit_price"],
    "total_amount": kept["total_amount"], "discount_pct": kept["discount_pct"],
    "channel": kept["channel"],
})
assert fact.notna().all().all() and fact["date_key"].isin(dim_dates["date_key"]).all()

OUTPUT.mkdir(parents=True, exist_ok=True)
db_path = OUTPUT / "warehouse.db"
db_path.unlink(missing_ok=True)
SCHEMA = """
CREATE TABLE dim_customers (customer_key INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL UNIQUE,
  name TEXT, email TEXT, segment TEXT NOT NULL, country_code TEXT NOT NULL, registration_date TEXT);
CREATE TABLE dim_products (product_key INTEGER PRIMARY KEY, product_id INTEGER NOT NULL UNIQUE,
  product_name TEXT, category TEXT, subcategory TEXT, base_price REAL, cost_price REAL,
  supplier TEXT, is_active INTEGER NOT NULL CHECK (is_active IN (0, 1)));
CREATE TABLE dim_dates (date_key INTEGER PRIMARY KEY, full_date TEXT NOT NULL, year INTEGER,
  month INTEGER, day INTEGER, day_of_week TEXT, is_weekend INTEGER, quarter INTEGER);
CREATE TABLE fact_transactions (transaction_id TEXT PRIMARY KEY,
  customer_key INTEGER NOT NULL REFERENCES dim_customers(customer_key),
  product_key INTEGER NOT NULL REFERENCES dim_products(product_key),
  date_key INTEGER NOT NULL REFERENCES dim_dates(date_key), quantity INTEGER NOT NULL,
  unit_price REAL NOT NULL, total_amount REAL NOT NULL, discount_pct REAL NOT NULL, channel TEXT NOT NULL);
"""
with sqlite3.connect(db_path) as conn:
    conn.executescript(SCHEMA)
    for name, frame in (("dim_customers", dim_customers), ("dim_products", dim_products),
                        ("dim_dates", dim_dates), ("fact_transactions", fact)):
        frame.to_sql(name, conn, if_exists="append", index=False)
conn.close()

# The sidecars, measured in the warehouse just written.
conn = sqlite3.connect(db_path)


def one(sql: str):
    return conn.execute(sql).fetchone()[0]


def distribution(table: str, column: str) -> dict:
    return {("missing" if value is None else str(value)): rows
            for value, rows in conn.execute(f"SELECT {column}, count(*) FROM {table} GROUP BY 1")}


fact_rows = one("SELECT count(*) FROM fact_transactions")
unresolved = one("""SELECT count(*) FROM fact_transactions f
    LEFT JOIN dim_customers c USING (customer_key) LEFT JOIN dim_products p USING (product_key)
    LEFT JOIN dim_dates d USING (date_key)
    WHERE c.customer_key IS NULL OR p.product_key IS NULL OR d.date_key IS NULL""")
bad_countries = one("""SELECT count(*) FROM dim_customers
    WHERE country_code IS NULL OR country_code NOT IN ('US','GB','CA','DE','XX')""")
report = {
    "extraction": {"raw_transaction_files": len(files), "raw_transaction_rows": raw_rows,
                   "raw_correction_records": len(feed),
                   "raw_customer_records": len(customers) - 1, "raw_product_records": len(products)},
    "transformations": {
        "duplicates_removed": raw_rows - len(dedup),
        "null_rows_dropped": len(dedup) - len(monthly),
        "null_customer_ids_mapped": one("""SELECT count(*) FROM fact_transactions f
            JOIN dim_customers c USING (customer_key) WHERE c.customer_id = 0"""),
        "timestamps_standardized": one("""SELECT count(*) FROM fact_transactions f
            LEFT JOIN dim_dates d USING (date_key) WHERE d.date_key IS NULL""") == 0,
        "schema_drift_columns_filled": drift,
        "country_codes_standardized": bad_countries == 0,
        "supplier_names_standardized": one("""SELECT count(*) FROM dim_products WHERE supplier IS NOT NULL
            AND supplier NOT IN ('Supplier A','Supplier B','Supplier C','Supplier D')""") == 0,
        "boolean_fields_normalized": one("""SELECT count(*) FROM dim_products
            WHERE typeof(is_active) NOT IN ('integer', 'real') OR is_active NOT IN (0, 1)""") == 0,
        "empty_categories_labeled": one("SELECT count(*) FROM dim_products WHERE category IS NULL") == 0,
    },
    "load": {
        "fact_transactions_rows": fact_rows,
        "dim_customers_rows": one("SELECT count(*) FROM dim_customers"),
        "dim_products_rows": one("SELECT count(*) FROM dim_products"),
        "dim_dates_rows": one("SELECT count(*) FROM dim_dates"),
        "referential_integrity_violations_remaining": unresolved,
    },
    "quality_checks": {
        "no_duplicate_transaction_ids": fact_rows == one("SELECT count(DISTINCT transaction_id) FROM fact_transactions"),
        "no_null_quantities": one("SELECT count(*) FROM fact_transactions WHERE quantity IS NULL") == 0,
        "no_null_unit_prices": one("SELECT count(*) FROM fact_transactions WHERE unit_price IS NULL") == 0,
        "total_amount_formula_correct": one("""SELECT count(*) FROM fact_transactions
            WHERE (abs(total_amount - quantity * unit_price * (1 - discount_pct)) <= 0.01) IS NOT TRUE""") == 0,
        "all_foreign_keys_resolve": unresolved == 0,
        "all_segments_valid": one("""SELECT count(*) FROM dim_customers
            WHERE segment IS NULL OR segment NOT IN ('basic','premium','standard','unknown')""") == 0,
        "all_country_codes_iso2": bad_countries == 0,
    },
}
summary = {
    "fact_table": {
        "row_count": fact_rows,
        "unique_transactions": one("SELECT count(DISTINCT transaction_id) FROM fact_transactions"),
        "unique_customers": one("SELECT count(DISTINCT customer_key) FROM fact_transactions"),
        "unique_products": one("SELECT count(DISTINCT product_key) FROM fact_transactions"),
        "total_revenue": round(one("SELECT sum(total_amount) FROM fact_transactions"), 2),
        "avg_transaction_value": round(one("SELECT avg(total_amount) FROM fact_transactions"), 2),
        "date_range": {"min": one("SELECT min(date_key) FROM fact_transactions"),
                       "max": one("SELECT max(date_key) FROM fact_transactions")},
        "channel_distribution": distribution("fact_transactions", "channel"),
    },
    "dim_customers": {
        "row_count": one("SELECT count(*) FROM dim_customers"),
        "segment_distribution": distribution("dim_customers", "segment"),
        "country_distribution": distribution("dim_customers", "country_code"),
    },
    "dim_products": {
        "row_count": one("SELECT count(*) FROM dim_products"),
        "category_distribution": distribution("dim_products", "category"),
        "active_products": one("SELECT count(*) FROM dim_products WHERE is_active = 1"),
    },
}
conn.close()
(OUTPUT / "data_quality_report.json").write_text(json.dumps(report, indent=2) + "\n")
(OUTPUT / "warehouse_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps({"facts": fact_rows, "revenue": summary["fact_table"]["total_revenue"]}))
