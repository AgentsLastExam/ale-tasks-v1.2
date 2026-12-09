#!/usr/bin/env python3
"""Build and validate the three ETL deliverables using only the standard library.

Run: python3 etl.py. All data paths are relative to this script's directory.

Interpretations of discretionary/under-specified details:
* Monthly files are processed in filename/month order, then physical row order.
  Keep the first ID even if it has missing measures; deduplication precedes drops.
* Corrections are complete replacement records, not field-level patches. Within
  their later batch, last physical occurrence wins. The staged correction_id and
  corrected_at sequences are also increasing, so all three orderings agree.
  Corrections can restore dropped monthly IDs. An invalid final correction would
  remove its transaction rather than expose a stale, earlier version.
* The contract's duplicate/drop counts describe monthly processing only, before
  corrections. Null-customer counts describe the final facts, after corrections.
* Empty CSV cells/JSON nulls are missing. Absent optional transaction columns (or
  blank optional cells) receive the documented defaults. Unexpected malformed
  numbers/timestamps/booleans or dangling references fail instead of disappearing.
* Slash dates with a four-digit trailing year are MM/DD/YYYY, consistent with the
  monthly filenames and days greater than 12. All timestamps are timezone-naive;
  preserve the source's calendar date rather than invent a timezone conversion.
* Compute line amounts with Decimal without cent rounding, store SQLite REALs,
  and round SQL SUM/AVG to cents (ROUND_HALF_UP) only in the summary.
* Retain all customers/products, including unreferenced and inactive records.
  Preserve ghost customers' missing personal fields. Use NULL for N/A suppliers
  and blank subcategories, and the explicit label 'Unknown' for blank categories.
  The country-code quality check permits XX, as the task explicitly requires,
  rather than interpreting its 'iso2' name as strict ISO country membership.
* Surrogate keys are deterministic sequential integers from 1 in natural-ID
  order (including customer_id 0). Dates use ISO midnight text and English names.
* Ignore source attributes not requested by the target schema, including the
  untrusted source total_amount; do not infer country from customer addresses.
"""

import csv
import hashlib
import json
import math
import sqlite3
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path


ROOT = Path(__file__).absolute().parent
INPUT = ROOT / "input"
OUTPUT = ROOT / "output"
SEGMENTS = {"premium", "standard", "basic", "unknown"}
DEFAULTS = {"discount_pct": "0.0", "channel": "unknown"}
START, END = date(2024, 1, 1), date(2024, 6, 30)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nullable_text(value):
    return None if value is None or str(value).strip() == "" else str(value).strip()


def number(value):
    require(nullable_text(value) is not None, "Missing numeric value")
    try:
        result = Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid number: {value!r}") from exc
    require(result.is_finite(), f"Non-finite number: {value!r}")
    return result


def integer(value):
    result = number(value)
    require(result == result.to_integral_value(), f"Not an integer: {value!r}")
    return int(result)


def timestamp(value):
    for fmt in ("%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M",
                "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except ValueError:
            pass
    raise ValueError(f"Unrecognized timestamp: {value!r}")


def read_csv(path, delimiter=","):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=delimiter)
        fields = reader.fieldnames
        require(fields is not None and len(fields) == len(set(fields)),
                f"Missing/duplicate header in {path.name}")
        rows = list(reader)
    for row in rows:
        require(None not in row and all(value is not None for value in row.values()),
                f"Wrong number of CSV fields in {path.name}: {row!r}")
    return fields, rows


def transaction_rows(path, drift):
    fields, rows = read_csv(path)
    required = {"transaction_id", "customer_id", "product_id", "quantity",
                "unit_price", "timestamp"}
    require(required <= set(fields), f"Missing required columns in {path.name}")
    drift.update(set(DEFAULTS) - set(fields))
    for row in rows:
        require(nullable_text(row["transaction_id"]) is not None,
                f"Missing transaction_id in {path.name}")
        for field, default in DEFAULTS.items():
            if nullable_text(row.get(field)) is None:
                row[field] = default
    return rows


def missing_measures(row):
    return any(nullable_text(row[field]) is None for field in ("quantity", "unit_price"))


def country(value):
    aliases = {
        "US": "US", "USA": "US", "UNITED STATES": "US",
        "GB": "GB", "UK": "GB", "UNITED KINGDOM": "GB",
        "CA": "CA", "CANADA": "CA", "DE": "DE", "GERMANY": "DE",
    }
    return aliases.get((nullable_text(value) or "").upper(), "XX")


def supplier(value):
    value = nullable_text(value)
    if value is None or value.casefold() == "n/a":
        return None
    compact = value.lower().replace("_", "").replace("-", "").replace(" ", "")
    require(compact in {f"supplier{x}" for x in "abcd"},
            f"Unrecognized supplier: {value!r}")
    return f"Supplier {compact[-1].upper()}"


def boolean(value):
    normalized = str(value).strip().lower()
    require(normalized in {"1", "0", "true", "false", "yes", "no"},
            f"Unrecognized boolean: {value!r}")
    return int(normalized in {"1", "true", "yes"})


def customer_dimension(raw):
    rows = [(1, 0, "Unknown Customer", None, None, "unknown", "XX")]
    seen = {0}
    for key, row in enumerate(sorted(raw, key=lambda r: integer(r["id"])), start=2):
        customer_id = integer(row["id"])
        require(customer_id not in seen, f"Duplicate customer ID: {customer_id}")
        seen.add(customer_id)
        segment = (nullable_text(row.get("segment")) or "unknown").lower()
        segment = segment if segment in SEGMENTS else "unknown"
        registration = nullable_text(row.get("registration_date"))
        if registration is not None:
            registration = date.fromisoformat(registration).isoformat()
        code = country(row.get("country"))
        if 501 <= customer_id <= 519:
            segment, code = "unknown", "XX"
        rows.append((key, customer_id, nullable_text(row.get("name")),
                     nullable_text(row.get("email")), registration, segment, code))
    require(set(range(501, 520)) <= seen, "Missing ghost customers in source")
    return rows


def product_dimension(raw):
    rows, seen = [], set()
    for key, row in enumerate(sorted(raw, key=lambda r: integer(r["product_id"])), start=1):
        product_id = integer(row["product_id"])
        require(product_id not in seen, f"Duplicate product ID: {product_id}")
        seen.add(product_id)
        rows.append((key, product_id, nullable_text(row["product_name"]),
                     nullable_text(row["category"]) or "Unknown",
                     nullable_text(row["subcategory"]), float(number(row["base_price"])),
                     float(number(row["cost_price"])), supplier(row["supplier"]),
                     boolean(row["is_active"])))
    return rows


def date_dimension():
    rows = []
    for offset in range((END - START).days + 1):
        day = START + timedelta(days=offset)
        rows.append((int(day.strftime("%Y%m%d")), day.isoformat() + "T00:00:00",
                     day.year, day.month, day.day, (day.month - 1) // 3 + 1,
                     WEEKDAYS[day.weekday()], int(day.weekday() >= 5)))
    return rows


def fact_rows(final, customers, products):
    customer_keys = {row[1]: row[0] for row in customers}
    product_keys = {row[1]: row[0] for row in products}
    rows = []
    for transaction_id, row in sorted(final.items()):
        # ISO normalization is explicit even though the target retains only date_key.
        normalized_timestamp = timestamp(row["timestamp"]).isoformat(timespec="seconds")
        day = datetime.fromisoformat(normalized_timestamp).date()
        require(START <= day <= END, f"Out-of-range transaction date: {transaction_id}")
        customer_id = 0 if nullable_text(row["customer_id"]) is None else integer(row["customer_id"])
        product_id = integer(row["product_id"])
        require(customer_id in customer_keys, f"Unresolved customer ID: {customer_id}")
        require(product_id in product_keys, f"Unresolved product ID: {product_id}")
        quantity = integer(row["quantity"])
        price, discount = number(row["unit_price"]), number(row["discount_pct"])
        total = quantity * price * (Decimal(1) - discount)
        require(all(math.isfinite(float(value)) for value in (price, discount, total)),
                f"Non-finite SQLite REAL: {transaction_id}")
        rows.append((transaction_id, customer_keys[customer_id], product_keys[product_id],
                     int(day.strftime("%Y%m%d")), quantity, float(price), float(discount),
                     float(total), row["channel"]))
    return rows


DDL = """
CREATE TABLE dim_customers (
    customer_key INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL UNIQUE,
    name TEXT, email TEXT, registration_date TEXT,
    segment TEXT NOT NULL CHECK (segment IN ('premium','standard','basic','unknown')),
    country_code TEXT NOT NULL CHECK (country_code IN ('US','GB','CA','DE','XX'))
);
CREATE TABLE dim_products (
    product_key INTEGER PRIMARY KEY, product_id INTEGER NOT NULL UNIQUE,
    product_name TEXT, category TEXT, subcategory TEXT,
    base_price REAL, cost_price REAL, supplier TEXT,
    is_active INTEGER NOT NULL CHECK (is_active IN (0,1))
);
CREATE TABLE dim_dates (
    date_key INTEGER PRIMARY KEY, full_date TIMESTAMP NOT NULL UNIQUE,
    year INTEGER NOT NULL, month INTEGER NOT NULL, day INTEGER NOT NULL,
    quarter INTEGER NOT NULL, day_of_week TEXT NOT NULL,
    is_weekend INTEGER NOT NULL CHECK (is_weekend IN (0,1))
);
CREATE TABLE fact_transactions (
    transaction_id TEXT PRIMARY KEY NOT NULL,
    customer_key INTEGER NOT NULL REFERENCES dim_customers(customer_key),
    product_key INTEGER NOT NULL REFERENCES dim_products(product_key),
    date_key INTEGER NOT NULL REFERENCES dim_dates(date_key),
    quantity INTEGER NOT NULL, unit_price REAL NOT NULL, discount_pct REAL NOT NULL,
    total_amount REAL NOT NULL, channel TEXT NOT NULL,
    CHECK (ABS(total_amount - quantity * unit_price * (1 - discount_pct)) <= 0.01)
);
CREATE INDEX fact_customer_idx ON fact_transactions(customer_key);
CREATE INDEX fact_product_idx ON fact_transactions(product_key);
CREATE INDEX fact_date_idx ON fact_transactions(date_key);
"""


def scalar(db, sql):
    return db.execute(sql).fetchone()[0]


def distribution(db, table, column):
    return {"<NULL>" if value is None else str(value): count
            for value, count in db.execute(
                f"SELECT {column}, COUNT(*) FROM {table} GROUP BY {column} ORDER BY {column}")}


def cents(value):
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def sidecars(db, extraction, transformations):
    violations = scalar(db, """
        SELECT COUNT(*) FROM fact_transactions f
        LEFT JOIN dim_customers c USING (customer_key)
        LEFT JOIN dim_products p USING (product_key)
        LEFT JOIN dim_dates d USING (date_key)
        WHERE c.customer_key IS NULL OR p.product_key IS NULL OR d.date_key IS NULL
    """)
    checks = {
        "no_duplicate_transaction_ids": scalar(db, """SELECT COUNT(*) FROM (
            SELECT transaction_id FROM fact_transactions GROUP BY transaction_id HAVING COUNT(*) > 1
        )""") == 0,
        "no_null_quantities": scalar(db, "SELECT COUNT(*) FROM fact_transactions WHERE quantity IS NULL") == 0,
        "no_null_unit_prices": scalar(db, "SELECT COUNT(*) FROM fact_transactions WHERE unit_price IS NULL") == 0,
        "total_amount_formula_correct": scalar(db, """SELECT COUNT(*) FROM fact_transactions
            WHERE total_amount IS NULL OR discount_pct IS NULL
            OR ABS(total_amount - quantity * unit_price * (1 - discount_pct)) > 0.01""") == 0,
        "all_foreign_keys_resolve": violations == 0,
        "all_segments_valid": scalar(db, """SELECT COUNT(*) FROM dim_customers
            WHERE segment IS NULL OR segment NOT IN ('premium','standard','basic','unknown')""") == 0,
        "all_country_codes_iso2": scalar(db, """SELECT COUNT(*) FROM dim_customers
            WHERE country_code IS NULL OR country_code NOT IN ('US','GB','CA','DE','XX')""") == 0,
    }
    transformations.update({
        "null_customer_ids_mapped": scalar(db, """SELECT COUNT(*) FROM fact_transactions f
            JOIN dim_customers c USING (customer_key) WHERE c.customer_id = 0"""),
        "timestamps_standardized": scalar(db, """SELECT COUNT(*) FROM fact_transactions f
            LEFT JOIN dim_dates d USING (date_key) WHERE d.date_key IS NULL""") == 0,
        "country_codes_standardized": checks["all_country_codes_iso2"],
        "supplier_names_standardized": scalar(db, """SELECT COUNT(*) FROM dim_products
            WHERE supplier IS NOT NULL AND supplier NOT IN ('Supplier A','Supplier B','Supplier C','Supplier D')""") == 0,
        "boolean_fields_normalized": scalar(db, """SELECT COUNT(*) FROM dim_products
            WHERE is_active IS NULL OR is_active NOT IN (0,1)""") == 0,
        "empty_categories_labeled": scalar(db, "SELECT COUNT(*) FROM dim_products WHERE category IS NULL") == 0,
    })
    counts = {table: scalar(db, f"SELECT COUNT(*) FROM {table}") for table in
              ("fact_transactions", "dim_customers", "dim_products", "dim_dates")}
    report = {
        "extraction": extraction,
        "transformations": transformations,
        "load": {**{table + "_rows": count for table, count in counts.items()},
                 "referential_integrity_violations_remaining": violations},
        "quality_checks": checks,
    }
    unique_transactions, unique_customers, unique_products, revenue, average, first, last = db.execute("""
        SELECT COUNT(DISTINCT transaction_id), COUNT(DISTINCT customer_key),
               COUNT(DISTINCT product_key), SUM(total_amount), AVG(total_amount),
               MIN(date_key), MAX(date_key) FROM fact_transactions
    """).fetchone()
    summary = {
        "fact_table": {
            "row_count": counts["fact_transactions"], "unique_transactions": unique_transactions,
            "unique_customers": unique_customers, "unique_products": unique_products,
            "total_revenue": cents(revenue), "avg_transaction_value": cents(average),
            "date_range": {"min": first, "max": last},
            "channel_distribution": distribution(db, "fact_transactions", "channel"),
        },
        "dim_customers": {
            "row_count": counts["dim_customers"],
            "segment_distribution": distribution(db, "dim_customers", "segment"),
            "country_distribution": distribution(db, "dim_customers", "country_code"),
        },
        "dim_products": {
            "row_count": counts["dim_products"],
            "category_distribution": distribution(db, "dim_products", "category"),
            "active_products": scalar(db, "SELECT COUNT(*) FROM dim_products WHERE is_active = 1"),
        },
    }
    return report, summary


def validate(db, spec, contract, report, summary, expected_facts, expected_dates):
    require(scalar(db, "PRAGMA integrity_check") == "ok", "SQLite integrity check failed")
    require(not db.execute("PRAGMA foreign_key_check").fetchall(), "SQLite FK check failed")
    tables = dict(spec["dimension_tables"])
    tables[spec["fact_table"]["name"]] = spec["fact_table"]
    for table, definition in tables.items():
        columns = {row[1]: row[2].lower() for row in db.execute(f"PRAGMA table_info({table})")}
        for column, data_type in definition["columns"].items():
            require(columns.get(column) == data_type, f"Schema mismatch: {table}.{column}")
    require(db.execute("SELECT * FROM fact_transactions ORDER BY transaction_id").fetchall()
            == expected_facts, "Loaded facts differ from corrected, normalized source")
    require(db.execute("SELECT * FROM dim_dates ORDER BY date_key").fetchall()
            == expected_dates, "Calendar coverage or attributes are incorrect")
    require(db.execute("""SELECT name, segment, country_code FROM dim_customers
            WHERE customer_id = 0""").fetchone() == ("Unknown Customer", "unknown", "XX"),
            "Incorrect synthetic customer")
    require(scalar(db, """SELECT COUNT(*) FROM dim_customers WHERE customer_id BETWEEN 501 AND 519
            AND segment = 'unknown' AND country_code = 'XX'""") == 19, "Incorrect ghost customers")
    require(all(report["quality_checks"].values()), "Final quality checks failed")
    require(all(report["transformations"][key] for key in (
        "timestamps_standardized", "country_codes_standardized", "supplier_names_standardized",
        "boolean_fields_normalized", "empty_categories_labeled")), "Normalization checks failed")

    for name, document in (("data_quality_report", report), ("warehouse_summary", summary)):
        rules = contract[name]
        require(set(rules["required_top_level_keys"]) <= set(document), f"Missing {name} sections")
        for section, keys in rules["required_nested_keys"].items():
            require(set(keys) <= set(document[section]), f"Missing {name}.{section} keys")
        for path, keys in rules.get("required_deep_keys", {}).items():
            obj = document
            for part in path.split("."):
                obj = obj[part]
            require(set(keys) <= set(obj), f"Missing {name}.{path} keys")
    for section in ("extraction", "load"):
        require(all(type(value) is int and value >= 0 for value in report[section].values()),
                f"Non-integer/negative counts in {section}")
    for key, value in report["transformations"].items():
        if key == "schema_drift_columns_filled":
            require(type(value) is list and all(type(v) is str for v in value), "Invalid drift list")
        elif key in {"duplicates_removed", "null_rows_dropped", "null_customer_ids_mapped"}:
            require(type(value) is int and value >= 0, f"Invalid transformation count: {key}")
        else:
            require(type(value) is bool, f"Invalid transformation flag: {key}")
    require(all(type(value) is bool for value in report["quality_checks"].values()), "Non-boolean checks")
    for section, obj in summary.items():
        for key, value in obj.items():
            if key.endswith("_distribution"):
                require(type(value) is dict and all(type(v) is int and v >= 0 for v in value.values())
                        and sum(value.values()) == obj["row_count"], f"Invalid distribution: {section}.{key}")
            elif key == "date_range":
                require(all(type(v) is int for v in value.values()), "Invalid date range types")
            elif key in {"total_revenue", "avg_transaction_value"}:
                require(type(value) in (int, float) and math.isfinite(value), "Invalid financial summary")
            else:
                require(type(value) is int and value >= 0, f"Invalid summary count: {section}.{key}")


def input_hashes():
    return {str(path.relative_to(INPUT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(INPUT.rglob("*")) if path.is_file()}


def main():
    original_hashes = input_hashes()  # Read every input file; verify none change.
    (INPUT / "task_prompt.md").read_text(encoding="utf-8")
    spec = json.loads((INPUT / "target_schema_spec.json").read_text(encoding="utf-8"))
    contract = json.loads((INPUT / "output_contract.json").read_text(encoding="utf-8"))
    files = sorted((INPUT / "raw_transactions").glob("*.csv"))
    require([path.name for path in files] == [f"transactions_2024_{month:02d}.csv" for month in range(1, 7)],
            "Expected exactly the six documented monthly files")
    drift, monthly = set(), []
    for path in files:
        monthly.extend(transaction_rows(path, drift))
    first = {}
    duplicates = 0
    for row in monthly:
        if row["transaction_id"] in first:
            duplicates += 1
        else:
            first[row["transaction_id"]] = row
    final = {key: row for key, row in first.items() if not missing_measures(row)}
    null_drops = len(first) - len(final)

    correction_drift = set()
    corrections = transaction_rows(INPUT / "raw_corrections/transaction_corrections.csv", correction_drift)
    latest = {}
    for row in corrections:
        latest[row["transaction_id"]] = row
    for key, row in latest.items():
        final.pop(key, None)
        if not missing_measures(row):
            final[key] = row
    drift.update(correction_drift)

    raw_customers = json.loads((INPUT / "raw_customers/customers.json").read_text(encoding="utf-8"))
    _, raw_products = read_csv(INPUT / "raw_products/product_catalog.tsv", delimiter="\t")
    customers, products, dates = customer_dimension(raw_customers), product_dimension(raw_products), date_dimension()
    facts = fact_rows(final, customers, products)
    extraction = {
        "raw_transaction_files": len(files), "raw_transaction_rows": len(monthly),
        "raw_correction_records": len(corrections), "raw_customer_records": len(raw_customers),
        "raw_product_records": len(raw_products),
    }
    transformations = {
        "duplicates_removed": duplicates, "null_rows_dropped": null_drops,
        "schema_drift_columns_filled": sorted(drift),
    }

    OUTPUT.mkdir(exist_ok=True)
    staged_db = OUTPUT / ".warehouse.db.tmp"
    staged_db.unlink(missing_ok=True)
    db = sqlite3.connect(staged_db)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA temp_store = MEMORY")
        db.executescript(DDL)
        with db:
            db.executemany("INSERT INTO dim_customers VALUES (?,?,?,?,?,?,?)", customers)
            db.executemany("INSERT INTO dim_products VALUES (?,?,?,?,?,?,?,?,?)", products)
            db.executemany("INSERT INTO dim_dates VALUES (?,?,?,?,?,?,?,?)", dates)
            db.executemany("INSERT INTO fact_transactions VALUES (?,?,?,?,?,?,?,?,?)", facts)
        report, summary = sidecars(db, extraction, transformations)
        validate(db, spec, contract, report, summary, facts, dates)
    finally:
        db.close()

    documents = {"data_quality_report.json": report, "warehouse_summary.json": summary}
    for name, document in documents.items():
        path = OUTPUT / ("." + name + ".tmp")
        path.write_text(json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        require(json.loads(path.read_text(encoding="utf-8")) == document, f"JSON round-trip failed: {name}")
    require(input_hashes() == original_hashes, "Inputs changed during ETL")
    staged_db.replace(OUTPUT / "warehouse.db")
    for name in documents:
        (OUTPUT / ("." + name + ".tmp")).replace(OUTPUT / name)
    require(set(contract["required_files"]) == {"warehouse.db", *documents}, "Unexpected deliverable contract")
    for name in contract["required_files"]:
        require((OUTPUT / name).is_file() and not (OUTPUT / name).is_symlink(), f"Not a regular file: {name}")
    print(json.dumps({"data_quality_report": report, "warehouse_summary": summary}, indent=2))
    print("Validation passed: schema, all contract keys/types, full calendar, source-to-fact equality, "
          "quality checks, SQLite integrity/FKs, and unchanged input hashes.")


if __name__ == "__main__":
    main()
