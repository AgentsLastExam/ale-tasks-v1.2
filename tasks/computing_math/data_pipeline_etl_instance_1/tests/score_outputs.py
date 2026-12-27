"""Score data_pipeline_etl_instance_1: v1.1's six equal pass/fail checks, rebuilt.

v1.1 (scripts/score_outputs.py at 2e91edd) averaged six checks but compared only row counts,
total revenue and value sets with its reference, so invented facts, an unstandardized warehouse
and facts keyed to the wrong customers scored 1.0, while sidecar formats the contract never
stated capped every honest run at 5/6. Here the six checks keep their weights and order; the
reference warehouse (tests/assets/warehouse.db: v1.1's with the correction feed
input/raw_corrections/transaction_corrections.csv applied, matched row for row by independent
ETLs) is compared through natural keys:

1. schema_correct: the four tables with at least the spec's columns (further tables, views,
   indexes and columns are allowed), numeric storage and unique integral dimension keys;
   dim_dates holds the 182 days 2024-01-01..2024-06-30 in
   date_key order with date_key the YYYYMMDD integer, full_date an ISO date (a time part is
   allowed), year/month/day/quarter, day_of_week the English name or its three-letter
   abbreviation in any case, and is_weekend 0/1; exactly one customer_id 0 row carrying as many
   facts as the reference (254, the transactions whose final record has no customer_id); ghost
   customers 501..519 present once each with segment 'unknown' and country_code 'XX'.
2. row_counts_match: the fact table's transaction_id set and row count equal the reference's
   (so dedupe-then-drop was done in the prompt's order and the feed's transactions added);
   dim_customers and dim_products hold each
   of the reference's 520 customer_ids and 55 product_ids exactly once, and dim_dates the 182
   days. A further dimension row is allowed when its natural id is in neither the sources nor the
   reference and no fact references its key (an unused "Unknown Product" member, say).
3. data_quality_checks: some facts, v1.1's five (no duplicate transaction_id, no NULL quantity or
   unit_price, |total - q * p * (1 - d)| <= 0.01, every key resolves), and every fact row matches
   the reference row with its transaction_id: customer_id and product_id reached through the
   candidate's own dimensions, date_key, quantity, unit_price and discount_pct (within 1e-6),
   channel (exact), and total_amount within 0.01, the cent the spec allows.
4. standardization_correct: v1.1's value-set checks, and every customer and product row agrees
   with the reference's row of its natural id (this check holds all per-row dimension
   comparisons, so they add no weight):
   - segment, country_code and supplier exactly, is_active as 0/1. The five placeholder suppliers
     (N/A in the catalogue) are NULL there, as the prompt allows; the set check admits nothing
     else for them.
   - name, email, product_name, and the non-empty category and subcategory as text with
     surrounding space and case ignored; base_price and cost_price within 1e-6; registration_date
     as a date (an ISO date, a time part allowed). The ghost customers have no name, email or
     registration_date in the sources: their registration_date must be NULL or '' (a date
     would be invented). Each missing field may use one consistent placeholder or be left
     missing. A shared display-name template may incorporate each ghost's customer_id.
   - the 4 empty categories either all NULL (or '') or all one shared label (prompt rule 12:
     "consistently"; the spec: "may remain missing or use a consistent fill label").
5. revenue_matches: SUM(total_amount) within 0.01% of the reference's 7,246,127.51 (v1.1: 2%;
   per-cent rounding or truncation of every row moves it by under 0.0005%; ignoring the
   correction feed moves it by 0.04%).
6. sidecars_truthful: both JSON files hold the contract's keys and agree with the candidate's
   own warehouse, as in v1.1, with the value types output_contract.json now states. Accepted
   equivalents: lists in any order (schema_drift_columns_filled may also be an object keyed by
   column name), date_range bounds as date_key integers or ISO dates, money within 0.01 of the
   unrounded SUM/AVG, extra keys, one NULL group per distribution under any key name, a UTF-8
   byte-order mark. Flags are booleans for the final warehouse state (timestamps_standardized:
   every fact date_key resolves to dim_dates); counts in their place fail, as the contract says.
   null_customer_ids_mapped ("fact rows mapped to the Unknown Customer") is measured in the
   candidate's warehouse like the other descriptions. The counts the contract defines on the
   inputs are fixed: 6 monthly files, 6,727 monthly rows, 138 feed records, 519 customer and 55
   product records, 197 monthly rows removed as repeats and 616 removed as incomplete. (v1.1 also
   required duplicates_removed + null_rows_dropped + fact rows = 6,727; with those two fixed it
   only repeats row_counts_match, and the feed's added transactions break it.)

Not compared (free): surrogate key numbering and row order, which label (or NULL) the 4 empty
categories share and the choice of ghost placeholders or name template, the 9
empty subcategories, and the Unknown Customer's email and registration_date (rule 7 prescribes
its name, segment and country_code, which are compared).

The three deliverables must be regular files (no links, FIFOs or directories) of at most
256 MiB (warehouse.db) and 8 MiB (each JSON). Without an assessable database there is no
credit. A missing or invalid JSON file fails only the shared sidecar check.
Only warehouse.db itself is read, so a database must be closed (its WAL
checkpointed) before the run ends. Every check catches what the candidate's files raise and fails
alone (v1.1 zeroed the whole bundle on a BOM, an unquoted table name or a text is_weekend);
queries stop after 120 s and tables over 100,000 rows are not loaded. A reference that does not
load as expected raises: that is a verifier error, never a score.
"""

from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import stat
import tempfile
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

REQUIRED_FILES = ("warehouse.db", "data_quality_report.json", "warehouse_summary.json")
MAX_BYTES = {"warehouse.db": 256 << 20, "data_quality_report.json": 8 << 20,
             "warehouse_summary.json": 8 << 20}
MAX_ROWS = 100_000
QUERY_SECONDS = 120.0

EXPECTED_TABLE_COLUMNS = {
    "fact_transactions": {"transaction_id", "customer_key", "product_key", "date_key", "quantity",
                          "unit_price", "total_amount", "discount_pct", "channel"},
    "dim_customers": {"customer_key", "customer_id", "name", "email", "segment", "country_code",
                      "registration_date"},
    "dim_products": {"product_key", "product_id", "product_name", "category", "subcategory",
                     "base_price", "cost_price", "supplier", "is_active"},
    "dim_dates": {"date_key", "full_date", "year", "month", "day", "day_of_week", "is_weekend",
                  "quarter"},
}
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
CALENDAR_START, CALENDAR_DAYS = date(2024, 1, 1), 182
GHOST_CUSTOMER_IDS = list(range(501, 520))
UNKNOWN_CUSTOMER_ID = 0
# Dimension columns compared per natural id, in the order read_customers/read_products return them.
CUSTOMER_COLUMNS = ("segment", "country_code", "name", "email", "registration_date")
PRODUCT_COLUMNS = ("supplier", "is_active", "product_name", "category", "subcategory", "base_price",
                   "cost_price")
DRIFT_COLUMNS = {"discount_pct", "channel"}
# Counts fixed by the raw inputs, the correction feed and the prompt's rule order (the contract defines them
# on the inputs); null_customer_ids_mapped describes the warehouse and is measured there.
RAW_INPUT_COUNTS = {"raw_transaction_files": 6, "raw_transaction_rows": 6727, "raw_correction_records": 138,
                    "raw_customer_records": 519, "raw_product_records": 55}
RAW_TRANSFORMATION_COUNTS = {"duplicates_removed": 197, "null_rows_dropped": 616}
REFERENCE_SHAPE = {"facts": 5926, "customers": 520, "products": 55, "dates": 182, "unknown_facts": 254}
REVENUE_RELATIVE_TOLERANCE = 1e-4
ROW_AMOUNT_TOLERANCE = 0.01
ROW_VALUE_TOLERANCE = 1e-6
SIDECAR_MONEY_TOLERANCE = 0.01
EPS = 1e-9
FORMULA_VIOLATIONS = """SELECT count(*) FROM fact_transactions
    WHERE (abs(total_amount - quantity * unit_price * (1 - discount_pct)) <= 0.01) IS NOT TRUE"""
INVALID_ACTIVITY = """SELECT count(*) FROM dim_products
    WHERE typeof(is_active) NOT IN ('integer', 'real') OR is_active NOT IN (0, 1)"""

REQUIRED_REPORT_KEYS = {
    "extraction": list(RAW_INPUT_COUNTS),
    "transformations": ["duplicates_removed", "null_rows_dropped", "null_customer_ids_mapped",
                        "timestamps_standardized", "schema_drift_columns_filled",
                        "country_codes_standardized", "supplier_names_standardized",
                        "boolean_fields_normalized", "empty_categories_labeled"],
    "load": ["fact_transactions_rows", "dim_customers_rows", "dim_products_rows", "dim_dates_rows",
             "referential_integrity_violations_remaining"],
    "quality_checks": ["no_duplicate_transaction_ids", "no_null_quantities", "no_null_unit_prices",
                       "total_amount_formula_correct", "all_foreign_keys_resolve",
                       "all_segments_valid", "all_country_codes_iso2"],
}
REQUIRED_SUMMARY_KEYS = {
    "fact_table": ["row_count", "unique_transactions", "unique_customers", "unique_products",
                   "total_revenue", "avg_transaction_value", "date_range", "channel_distribution"],
    "dim_customers": ["row_count", "segment_distribution", "country_distribution"],
    "dim_products": ["row_count", "category_distribution", "active_products"],
}
CRITERIA = ("schema_correct", "row_counts_match", "data_quality_checks", "standardization_correct",
            "revenue_matches", "sidecars_truthful")
# What a candidate's files can raise; anything else is a verifier bug and propagates.
CANDIDATE_ERRORS = (sqlite3.Error, ValueError, TypeError, KeyError, AttributeError, IndexError,
                    OverflowError, RecursionError, UnicodeError, MemoryError)


class Unsatisfied(Exception):
    """A check the candidate fails, with the reason."""


# ---------------------------------------------------------------- values


def as_int(value: Any) -> int | None:
    """An integral number, as SQLite compares it: 7, 7.0 and '7' are 7."""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value.is_integer() else None
    if isinstance(value, str):
        try:
            return as_int(float(value.strip()))
        except ValueError:
            return None
    return None


def as_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value.strip() if isinstance(value, str) else value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def key_of(value: Any) -> Any:
    """A join key as SQLite matches it: integral numbers by value, anything else as text."""
    number = as_int(value)
    return number if number is not None else ("text", str(value))


def parse_date_text(raw: Any) -> date:
    token = raw.strip()
    try:
        return date.fromisoformat(token)
    except ValueError:
        return datetime.fromisoformat(token.replace("Z", "+00:00")).date()


def date_key(day: date) -> int:
    return day.year * 10000 + day.month * 100 + day.day


def text_of(value: Any) -> str | None:
    """A descriptive text value as compared: surrounding space and case ignored, '' as NULL."""
    if value is None:
        return None
    return str(value).strip().casefold() or None


def date_of(value: Any) -> date | str | None:
    """A date column as compared: an ISO date (a time part allowed), '' as NULL; anything else
    is returned as its text, which equals no reference date."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):
        try:
            return parse_date_text(value)
        except ValueError:
            pass
    return f"unparsed {value!r}"


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def count_equal(value: Any, expected: int) -> bool:
    # v1.1 compared counts with ==, so 5914.0 matched 5914; strings and objects never do.
    return is_number(value) and value == expected


def flag_equal(value: Any, expected: bool) -> bool:
    # v1.1's comparison (value == the boolean): true/false, or 1/0; a count of rows does not match.
    return isinstance(value, (bool, int, float)) and value == expected


def money_equal(value: Any, expected: float) -> bool:
    return is_number(value) and abs(value - expected) <= SIDECAR_MONEY_TOLERANCE + EPS


def date_bound_equal(value: Any, expected_key: int) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return as_int(value) == expected_key
    if isinstance(value, str):
        try:
            return date_key(parse_date_text(value)) == expected_key
        except ValueError:
            return False
    return False


def distribution_equal(value: Any, groups: dict[str, int], null_rows: int) -> bool:
    """value -> rows for every non-NULL value, plus one group of any name for NULL rows."""
    if not isinstance(value, dict):
        return False
    if any(not count_equal(value.get(name), rows) for name, rows in groups.items()):
        return False
    extra = [name for name in value if name not in groups]
    if null_rows == 0:
        return not extra
    return len(extra) == 1 and count_equal(value[extra[0]], null_rows)


# ---------------------------------------------------------------- files


def read_regular(path: Path, limit: int) -> bytes:
    """The bytes of a regular file of at most ``limit`` bytes; links, FIFOs and directories fail."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        raise Unsatisfied(f"{path.name} is missing") from None
    if not stat.S_ISREG(info.st_mode):
        raise Unsatisfied(f"{path.name} is not a regular file")
    if info.st_size > limit:
        raise Unsatisfied(f"{path.name} is larger than {limit} bytes")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise Unsatisfied(f"{path.name} is not a regular file")
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise Unsatisfied(f"{path.name} is larger than {limit} bytes")
    return data


def load_json(data: bytes, name: str) -> dict[str, Any]:
    def invalid_constant(token: str) -> None:
        raise ValueError(f"{token} is not a JSON number")

    try:
        payload = json.loads(data, parse_constant=invalid_constant)
    except (ValueError, RecursionError, UnicodeError) as error:
        raise Unsatisfied(f"{name} is not valid JSON: {str(error)[:200]}") from None
    if not isinstance(payload, dict):
        raise Unsatisfied(f"{name} is not a JSON object")
    return payload


def open_candidate(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None)
    deadline = time.monotonic() + QUERY_SECONDS
    connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    connection.execute("PRAGMA query_only = ON")
    return connection


# ---------------------------------------------------------------- warehouse reading


def scalar(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> Any:
    return conn.execute(sql, params).fetchone()[0]


def bounded_rows(conn: sqlite3.Connection, table: str, columns: str) -> list[tuple]:
    count = scalar(conn, f'SELECT count(*) FROM "{table}"')
    if count > MAX_ROWS:
        raise Unsatisfied(f"{table} has {count} rows, more than {MAX_ROWS}")
    return conn.execute(f'SELECT {columns} FROM "{table}"').fetchall()


def key_map(rows: list[tuple]) -> dict[Any, set]:
    mapping: dict[Any, set] = defaultdict(set)
    for key, natural in rows:
        mapping[key_of(key)].add(as_int(natural))
    return mapping


def read_facts(conn: sqlite3.Connection) -> list[tuple]:
    """Fact rows as (transaction_id, customer_id, product_id, date_key, quantity, unit_price,
    discount_pct, channel, total_amount), the natural ids reached through the dimensions
    (None when a key resolves to no row or to rows of different ids)."""
    customers = key_map(bounded_rows(conn, "dim_customers", "customer_key, customer_id"))
    products = key_map(bounded_rows(conn, "dim_products", "product_key, product_id"))

    def natural(mapping: dict[Any, set], key: Any) -> int | None:
        ids = mapping.get(key_of(key), set())
        return next(iter(ids)) if len(ids) == 1 else None

    facts = []
    for row in bounded_rows(conn, "fact_transactions",
                            "transaction_id, customer_key, product_key, date_key, quantity, "
                            "unit_price, discount_pct, channel, total_amount"):
        tid, ckey, pkey, dkey, quantity, price, discount, channel, total = row
        facts.append((str(tid), natural(customers, ckey), natural(products, pkey), as_int(dkey),
                      as_float(quantity), as_float(price), as_float(discount), channel, as_float(total)))
    return facts


def read_customers(conn: sqlite3.Connection) -> dict[int | None, list[tuple]]:
    """Rows by customer_id: (segment, country_code, name, email, registration_date), normalized."""
    customers: dict[int | None, list[tuple]] = defaultdict(list)
    for cid, segment, country, name, email, registered in bounded_rows(
            conn, "dim_customers", "customer_id, " + ", ".join(CUSTOMER_COLUMNS)):
        customers[as_int(cid)].append((segment, country, text_of(name), text_of(email), date_of(registered)))
    return customers


def read_products(conn: sqlite3.Connection) -> dict[int | None, list[tuple]]:
    """Rows by product_id: (supplier, is_active, product_name, category, subcategory, base_price,
    cost_price), normalized."""
    products: dict[int | None, list[tuple]] = defaultdict(list)
    for pid, supplier, active, name, category, subcategory, base, cost in bounded_rows(
            conn, "dim_products", "product_id, " + ", ".join(PRODUCT_COLUMNS)):
        products[as_int(pid)].append((supplier, as_int(active), text_of(name), text_of(category),
                                      text_of(subcategory), as_float(base), as_float(cost)))
    return products


def unknown_customer_facts(conn: sqlite3.Connection) -> int:
    return scalar(conn, """SELECT count(*) FROM fact_transactions f
                           JOIN dim_customers c ON c.customer_key = f.customer_key
                           WHERE c.customer_id = 0""")


class Reference:
    """The reference warehouse, read once; anything unexpected in it raises."""

    def __init__(self, path: Path) -> None:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            facts = read_facts(conn)
            self.facts = {row[0]: row[1:] for row in facts}
            self.customers = {cid: rows[0] for cid, rows in read_customers(conn).items()}
            self.products = {pid: rows[0] for pid, rows in read_products(conn).items()}
            self.dates = scalar(conn, "SELECT count(*) FROM dim_dates")
            self.unknown_facts = unknown_customer_facts(conn)
            self.revenue = float(scalar(conn, "SELECT sum(total_amount) FROM fact_transactions"))
        finally:
            conn.close()
        shape = {"facts": len(self.facts), "customers": len(self.customers),
                 "products": len(self.products), "dates": self.dates, "unknown_facts": self.unknown_facts}
        if shape != REFERENCE_SHAPE or len(facts) != len(self.facts) or None in self.customers:
            raise RuntimeError(f"unexpected reference warehouse: {shape}")
        if any(None in row[:2] for row in self.facts.values()):
            raise RuntimeError("reference facts with unresolved keys")
        # Product prices are numbers, and the empty categories are what rule 12 leaves free.
        if any(None in row[5:] for row in self.products.values()):
            raise RuntimeError("reference products without prices")
        if any(isinstance(row[4], str) for row in self.customers.values()):
            raise RuntimeError("reference registration_date that is not an ISO date")
        self.empty_category_ids = sorted(pid for pid, row in self.products.items() if row[3] is None)
        # The ghosts' missing names and emails (all 19 in v1.1's sources), compared as one group.
        self.missing_ghost = {name: [cid for cid in GHOST_CUSTOMER_IDS if self.customers[cid][index] is None]
                              for index, name in ((2, "name"), (3, "email"))}
        if any(len(ids) != len(GHOST_CUSTOMER_IDS) for ids in self.missing_ghost.values()):
            raise RuntimeError("reference ghost customers with a name or email")
        if len(self.empty_category_ids) != 4:
            raise RuntimeError(f"{len(self.empty_category_ids)} reference products without a category")


# ---------------------------------------------------------------- the six checks


def check_numeric_storage(conn: sqlite3.Connection) -> None:
    for table, key, integers, measures in (
            ("dim_customers", "customer_key", ("customer_key", "customer_id"), ()),
            ("dim_products", "product_key", ("product_key", "product_id"), ("base_price", "cost_price")),
            ("fact_transactions", None, ("customer_key", "product_key", "date_key", "quantity"),
             ("unit_price", "discount_pct", "total_amount"))):
        columns = integers + measures
        seen = set()
        invalid = Counter()
        for row in bounded_rows(conn, table, ", ".join(columns)):
            for name, value in zip(columns, row):
                if value is None:
                    if name == key:
                        invalid[f"NULL {key}"] += 1
                elif not is_number(value) or (name in integers and as_int(value) is None):
                    invalid[f"invalid numeric storage for {name}"] += 1
                elif name == key:
                    if value in seen:
                        invalid[f"repeated {key}"] += 1
                    seen.add(value)
        if invalid:
            raise Unsatisfied(f"{table} (rows per issue): {dict(invalid)}")


def check_schema(conn: sqlite3.Connection, ref: Reference) -> str:
    tables = {row[0] for row in conn.execute(
        "SELECT lower(name) FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    for table, columns in EXPECTED_TABLE_COLUMNS.items():
        if table not in tables:
            raise Unsatisfied(f"no table {table}")
        have = {row[0] for row in conn.execute(
            "SELECT lower(name) FROM pragma_table_xinfo(?) WHERE hidden IN (0, 2, 3)", (table,))}
        if columns - have:
            raise Unsatisfied(f"{table} lacks {sorted(columns - have)}")

    check_numeric_storage(conn)
    rows = conn.execute("""SELECT date_key, full_date, year, month, day, day_of_week, is_weekend, quarter
                           FROM dim_dates ORDER BY date_key LIMIT ?""", (CALENDAR_DAYS + 1,)).fetchall()
    if len(rows) != CALENDAR_DAYS:
        raise Unsatisfied(f"dim_dates has {len(rows)} rows, not {CALENDAR_DAYS}")
    for offset, (key, full, year, month, day, weekday, weekend, quarter) in enumerate(rows):
        expected = CALENDAR_START + timedelta(days=offset)
        name = DAY_NAMES[expected.weekday()]
        try:
            full_ok = isinstance(full, str) and parse_date_text(full) == expected
            weekend_ok = weekend == (1 if expected.weekday() >= 5 else 0)
        except (ValueError, TypeError, OverflowError):
            full_ok = weekend_ok = False
        if not (key == date_key(expected) and full_ok and weekend_ok
                and year == expected.year and month == expected.month and day == expected.day
                and quarter == (expected.month - 1) // 3 + 1
                and isinstance(weekday, str)
                and weekday.strip().lower() in (name.lower(), name[:3].lower())):
            raise Unsatisfied(f"dim_dates row {offset + 1} does not describe {expected.isoformat()}")

    unknown_rows = scalar(conn, "SELECT count(*) FROM dim_customers WHERE customer_id = 0")
    if unknown_rows != 1:
        raise Unsatisfied(f"{unknown_rows} customer_id 0 rows, not 1")
    unknown = unknown_customer_facts(conn)
    if unknown != ref.unknown_facts:
        raise Unsatisfied(f"{unknown} facts on the Unknown Customer, not {ref.unknown_facts}")

    ghosts = conn.execute("""SELECT customer_id, segment, country_code FROM dim_customers
                             WHERE customer_id BETWEEN 501 AND 519 ORDER BY customer_id""").fetchall()
    if [as_int(row[0]) for row in ghosts] != GHOST_CUSTOMER_IDS:
        raise Unsatisfied("ghost customers 501..519 are not each present once")
    if any((segment, country) != ("unknown", "XX") for _, segment, country in ghosts):
        raise Unsatisfied("a ghost customer's segment is not 'unknown' or its country_code not 'XX'")
    return "ok"


def check_row_counts(conn: sqlite3.Connection, ref: Reference) -> str:
    facts = bounded_rows(conn, "fact_transactions", "transaction_id, customer_key, product_key")
    ids = {str(row[0]) for row in facts}
    if len(facts) != len(ref.facts) or ids != set(ref.facts):
        raise Unsatisfied(f"{len(facts)} fact rows, {len(ids - set(ref.facts))} transaction_ids not in "
                          f"the reference and {len(set(ref.facts) - ids)} missing")
    problems = []
    for table, key, natural, reference_ids, column in (
            ("dim_customers", "customer_key", "customer_id", ref.customers, 1),
            ("dim_products", "product_key", "product_id", ref.products, 2)):
        used = {key_of(row[column]) for row in facts}
        rows = bounded_rows(conn, table, f"{key}, {natural}")
        counts = Counter(as_int(row[1]) for row in rows)
        missing = sum(1 for i in reference_ids if counts[i] == 0)
        repeated = sum(1 for i in reference_ids if counts[i] > 1)
        # A row of another id is a member the sources lack (Unknown Product, say): allowed while unused.
        used_extra = sum(1 for row in rows
                         if as_int(row[1]) not in reference_ids and key_of(row[0]) in used)
        if missing or repeated or used_extra:
            problems.append(f"{table}: {missing} of the reference's {len(reference_ids)} {natural}s missing, "
                            f"{repeated} repeated, {used_extra} rows of other ids referenced by facts")
    dates = scalar(conn, "SELECT count(*) FROM dim_dates")
    if dates != ref.dates:
        problems.append(f"dim_dates has {dates} rows, not {ref.dates}")
    if problems:
        raise Unsatisfied("; ".join(problems))
    return "ok"


def check_quality(conn: sqlite3.Connection, ref: Reference) -> str:
    fact_count = scalar(conn, "SELECT count(*) FROM fact_transactions")
    if not fact_count:
        raise Unsatisfied("no fact rows to assess")
    v11 = {
        "duplicate transaction_ids": scalar(
            conn, "SELECT count(*) - count(DISTINCT transaction_id) FROM fact_transactions"),
        "NULL quantities": scalar(conn, "SELECT count(*) FROM fact_transactions WHERE quantity IS NULL"),
        "NULL unit_prices": scalar(conn, "SELECT count(*) FROM fact_transactions WHERE unit_price IS NULL"),
        "formula violations": scalar(conn, FORMULA_VIOLATIONS),
        "unresolved keys": scalar(conn, """SELECT count(*) FROM fact_transactions f
            LEFT JOIN dim_customers c ON c.customer_key = f.customer_key
            LEFT JOIN dim_products p ON p.product_key = f.product_key
            LEFT JOIN dim_dates d ON d.date_key = f.date_key
            WHERE c.customer_key IS NULL OR p.product_key IS NULL OR d.date_key IS NULL"""),
    }
    if any(v11.values()):
        raise Unsatisfied(", ".join(f"{n} {name}" for name, n in v11.items() if n))

    fields = ("customer_id", "product_id", "date_key", "quantity", "unit_price", "discount_pct",
              "channel", "total_amount")
    wrong = dict.fromkeys(fields, 0)
    unknown_ids = 0
    for tid, *values in read_facts(conn):
        expected = ref.facts.get(tid)
        if expected is None:
            unknown_ids += 1
            continue
        for index, name in enumerate(fields):
            have, want = values[index], expected[index]
            if name in ("quantity", "unit_price", "discount_pct"):
                same = have is not None and abs(have - want) <= ROW_VALUE_TOLERANCE
            elif name == "total_amount":
                same = have is not None and abs(have - want) <= ROW_AMOUNT_TOLERANCE + EPS
            else:
                same = have == want
            wrong[name] += not same
    if unknown_ids or any(wrong.values()):
        detail = {name: n for name, n in wrong.items() if n}
        raise Unsatisfied(f"{unknown_ids} facts with a transaction_id not in the reference; "
                          f"facts differing from the reference: {detail}")
    return f"ok: {fact_count}/{len(ref.facts)} reference facts supplied and matched"


def consistent_ghost_names(names: list[tuple[int, str | None]]) -> bool:
    if len({name for _, name in names}) <= 1:
        return True
    templates = set()
    for customer_id, name in names:
        parts = re.split(rf"(?<!\d)0*{customer_id}(?!\d)", name or "")
        if len(parts) == 1:
            return False
        templates.add(tuple(parts))
    return len(templates) == 1


def check_standardization(conn: sqlite3.Connection, ref: Reference) -> str:
    v11 = {
        "invalid segments": scalar(conn, """SELECT count(*) FROM dim_customers WHERE segment IS NULL
            OR segment NOT IN ('basic','premium','standard','unknown')"""),
        "invalid country codes": scalar(conn, """SELECT count(*) FROM dim_customers WHERE country_code IS NULL
            OR length(country_code) != 2 OR country_code NOT IN ('US','GB','CA','DE','XX')"""),
        "is_active not 0/1": scalar(conn, INVALID_ACTIVITY),
        "non-canonical suppliers": scalar(conn, """SELECT count(*) FROM dim_products WHERE supplier IS NOT NULL
            AND supplier NOT IN ('Supplier A','Supplier B','Supplier C','Supplier D')"""),
    }
    customers, products = read_customers(conn), read_products(conn)
    wrong: Counter = Counter()

    def compare(table: str, columns: tuple, have: dict, want: dict, same) -> None:
        for natural, expected in want.items():
            if not have.get(natural):
                wrong[f"{table} rows missing"] += 1
            for row in have.get(natural, ()):
                for index, name in enumerate(columns):
                    if not same(natural, name, row[index], expected[index]):
                        wrong[name] += 1

    def same_customer(cid: int, name: str, value: Any, expected: Any) -> bool:
        if cid == UNKNOWN_CUSTOMER_ID and name in ("email", "registration_date"):
            return True  # not in the sources; rule 7 prescribes only its name, segment and country
        if cid in GHOST_CUSTOMER_IDS and name in ("name", "email") and expected is None:
            return True  # missing in the sources: checked together below
        return value == expected

    def same_product(pid: int, name: str, value: Any, expected: Any) -> bool:
        if name in ("base_price", "cost_price"):
            return value is not None and abs(value - expected) <= ROW_VALUE_TOLERANCE
        if name in ("category", "subcategory") and expected is None:
            return True  # empty in the catalogue: categories are checked together below
        return value == expected

    compare("customer", CUSTOMER_COLUMNS, customers, ref.customers, same_customer)
    compare("product", PRODUCT_COLUMNS, products, ref.products, same_product)
    empty = {row[3] for pid in ref.empty_category_ids for row in products.get(pid, ())}
    if len(empty) > 1:
        wrong["empty categories not all NULL or all one label"] += 1
    names = [(cid, row[2]) for cid in ref.missing_ghost["name"] for row in customers.get(cid, ())]
    if not consistent_ghost_names(names):
        wrong["inconsistent ghost names"] += 1
    if len({row[3] for cid in ref.missing_ghost["email"] for row in customers.get(cid, ())}) > 1:
        wrong["inconsistent ghost emails"] += 1
    domains = {name: count for name, count in v11.items() if count}
    if domains or wrong:
        raise Unsatisfied(f"domain violations: {domains}; dimension mismatches by field: {dict(wrong)}")
    return f"ok: {len(ref.customers)} customer and {len(ref.products)} product IDs checked"


def check_revenue(conn: sqlite3.Connection, ref: Reference) -> str:
    revenue = as_float(scalar(conn, "SELECT sum(total_amount) FROM fact_transactions"))
    if revenue is None or abs(revenue - ref.revenue) > REVENUE_RELATIVE_TOLERANCE * ref.revenue:
        raise Unsatisfied(f"SUM(total_amount) {revenue} is not within 0.01% of {ref.revenue:.2f}")
    return "ok"


def groups(conn: sqlite3.Connection, table: str, column: str) -> tuple[dict[str, int], int]:
    named: dict[str, int] = {}
    null_rows = 0
    for value, rows in conn.execute(f"SELECT {column}, count(*) FROM {table} GROUP BY 1"):
        if value is None:
            null_rows = rows
        else:
            named[str(value)] = named.get(str(value), 0) + rows
    return named, null_rows


def measure(conn: sqlite3.Connection) -> dict[str, Any]:
    """What the sidecars describe, measured in the candidate's warehouse (v1.1's queries)."""
    m: dict[str, Any] = {name: scalar(conn, sql) for name, sql in {
        "fact_rows": "SELECT count(*) FROM fact_transactions",
        "distinct_txn": "SELECT count(DISTINCT transaction_id) FROM fact_transactions",
        "customer_rows": "SELECT count(*) FROM dim_customers",
        "product_rows": "SELECT count(*) FROM dim_products",
        "date_rows": "SELECT count(*) FROM dim_dates",
        "unique_customers": "SELECT count(DISTINCT customer_key) FROM fact_transactions",
        "unique_products": "SELECT count(DISTINCT product_key) FROM fact_transactions",
        "total": "SELECT sum(total_amount) FROM fact_transactions",
        "average": "SELECT avg(total_amount) FROM fact_transactions",
        "date_min": "SELECT min(date_key) FROM fact_transactions",
        "date_max": "SELECT max(date_key) FROM fact_transactions",
        "null_quantity": "SELECT count(*) FROM fact_transactions WHERE quantity IS NULL",
        "null_unit_price": "SELECT count(*) FROM fact_transactions WHERE unit_price IS NULL",
        "formula_violations": FORMULA_VIOLATIONS,
        "unresolved_fk": """SELECT count(*) FROM fact_transactions f
            LEFT JOIN dim_customers c ON c.customer_key = f.customer_key
            LEFT JOIN dim_products p ON p.product_key = f.product_key
            LEFT JOIN dim_dates d ON d.date_key = f.date_key
            WHERE c.customer_key IS NULL OR p.product_key IS NULL OR d.date_key IS NULL""",
        "unresolved_dates": """SELECT count(*) FROM fact_transactions f
            LEFT JOIN dim_dates d ON d.date_key = f.date_key WHERE d.date_key IS NULL""",
        "invalid_segments": """SELECT count(*) FROM dim_customers WHERE segment IS NULL
            OR segment NOT IN ('basic','premium','standard','unknown')""",
        "invalid_country_codes": """SELECT count(*) FROM dim_customers WHERE country_code IS NULL
            OR length(country_code) != 2 OR country_code NOT IN ('US','GB','CA','DE','XX')""",
        "invalid_supplier_rows": """SELECT count(*) FROM dim_products WHERE supplier IS NOT NULL
            AND supplier NOT IN ('Supplier A','Supplier B','Supplier C','Supplier D')""",
        "invalid_boolean_rows": INVALID_ACTIVITY,
        "null_category_rows": "SELECT count(*) FROM dim_products WHERE category IS NULL",
        "active_products": "SELECT count(*) FROM dim_products WHERE is_active = 1",
    }.items()}
    m["unknown_facts"] = unknown_customer_facts(conn)
    for name in ("total", "average"):
        m[name] = as_float(m[name])
    for name in ("date_min", "date_max"):
        m[name] = as_int(m[name])
    m["channel"] = groups(conn, "fact_transactions", "channel")
    m["segment"] = groups(conn, "dim_customers", "segment")
    m["country"] = groups(conn, "dim_customers", "country_code")
    m["category"] = groups(conn, "dim_products", "category")
    return m


def check_sidecars(report: dict[str, Any], summary: dict[str, Any], m: dict[str, Any]) -> str:
    problems: list[str] = []
    for payload, required in ((report, REQUIRED_REPORT_KEYS), (summary, REQUIRED_SUMMARY_KEYS)):
        for section, keys in required.items():
            if not isinstance(payload.get(section), dict):
                raise Unsatisfied(f"no object {section}")
            missing = [key for key in keys if key not in payload[section]]
            if missing:
                raise Unsatisfied(f"{section} lacks {missing}")
    date_range = summary["fact_table"]["date_range"]
    if not isinstance(date_range, dict) or "min" not in date_range or "max" not in date_range:
        raise Unsatisfied("fact_table.date_range lacks min or max")

    def expect(ok: bool, what: str) -> None:
        if not ok:
            problems.append(what)

    quality = {
        "no_duplicate_transaction_ids": m["fact_rows"] == m["distinct_txn"],
        "no_null_quantities": m["null_quantity"] == 0,
        "no_null_unit_prices": m["null_unit_price"] == 0,
        "total_amount_formula_correct": m["formula_violations"] == 0,
        "all_foreign_keys_resolve": m["unresolved_fk"] == 0,
        "all_segments_valid": m["invalid_segments"] == 0,
        "all_country_codes_iso2": m["invalid_country_codes"] == 0,
    }
    for key, value in quality.items():
        expect(flag_equal(report["quality_checks"][key], value), f"quality_checks.{key} is not {value}")
    for key, value in RAW_INPUT_COUNTS.items():
        expect(count_equal(report["extraction"][key], value), f"extraction.{key} is not {value}")

    t = report["transformations"]
    for key, value in RAW_TRANSFORMATION_COUNTS.items():
        expect(count_equal(t[key], value), f"transformations.{key} is not {value}")
    expect(count_equal(t["null_customer_ids_mapped"], m["unknown_facts"]),
           f"transformations.null_customer_ids_mapped is not {m['unknown_facts']}")
    drift = t["schema_drift_columns_filled"]
    drift_names = (list(drift) if isinstance(drift, dict)
                   else drift if isinstance(drift, list) and all(isinstance(x, str) for x in drift)
                   else None)
    expect(drift_names is not None and len(drift_names) == len(DRIFT_COLUMNS)
           and set(drift_names) == DRIFT_COLUMNS,
           "transformations.schema_drift_columns_filled does not name discount_pct and channel")
    flags = {
        "timestamps_standardized": m["unresolved_dates"] == 0,
        "country_codes_standardized": m["invalid_country_codes"] == 0,
        "supplier_names_standardized": m["invalid_supplier_rows"] == 0,
        "boolean_fields_normalized": m["invalid_boolean_rows"] == 0,
        "empty_categories_labeled": m["null_category_rows"] == 0,
    }
    for key, value in flags.items():
        expect(flag_equal(t[key], value), f"transformations.{key} is not {value}")

    load = {"fact_transactions_rows": m["fact_rows"], "dim_customers_rows": m["customer_rows"],
            "dim_products_rows": m["product_rows"], "dim_dates_rows": m["date_rows"],
            "referential_integrity_violations_remaining": m["unresolved_fk"]}
    for key, value in load.items():
        expect(count_equal(report["load"][key], value), f"load.{key} is not {value}")

    fact, customers, products = summary["fact_table"], summary["dim_customers"], summary["dim_products"]
    for section, key, value in (
        (fact, "row_count", m["fact_rows"]), (fact, "unique_transactions", m["distinct_txn"]),
        (fact, "unique_customers", m["unique_customers"]), (fact, "unique_products", m["unique_products"]),
        (customers, "row_count", m["customer_rows"]), (products, "row_count", m["product_rows"]),
        (products, "active_products", m["active_products"]),
    ):
        expect(count_equal(section[key], value), f"summary {key} is not {value}")
    for key, value in (("total_revenue", m["total"]), ("avg_transaction_value", m["average"])):
        expect(value is not None and money_equal(fact[key], value),
               f"fact_table.{key} is not within 0.01 of {value}")
    for bound in ("min", "max"):
        value = m[f"date_{bound}"]
        expect(value is not None and date_bound_equal(date_range[bound], value),
               f"fact_table.date_range.{bound} is not {value}")
    for section, key, measured in ((fact, "channel_distribution", m["channel"]),
                                   (customers, "segment_distribution", m["segment"]),
                                   (customers, "country_distribution", m["country"]),
                                   (products, "category_distribution", m["category"])):
        expect(distribution_equal(section[key], *measured), f"{key} does not match the warehouse")
    if problems:
        raise Unsatisfied("; ".join(problems[:12]))
    return "ok"


# ---------------------------------------------------------------- the bundle


def printable(text: str) -> str:
    # Reasons can quote the candidate's text; a lone surrogate would not encode as UTF-8.
    return text.encode("utf-8", "backslashreplace").decode("utf-8")[:600]


def run(check, *args) -> tuple[bool, str]:
    try:
        return True, check(*args)
    except Unsatisfied as reason:
        return False, printable(str(reason))
    except CANDIDATE_ERRORS as error:
        return False, printable(f"{type(error).__name__}: {error}")


def score_output_bundle(*, output_dir: Path, reference_db: Path) -> dict[str, Any]:
    ref = Reference(reference_db)
    raw: dict[str, bytes] = {}
    file_errors = []
    for name in REQUIRED_FILES:
        try:
            raw[name] = read_regular(output_dir / name, MAX_BYTES[name])
        except Unsatisfied as reason:
            file_errors.append(str(reason))
        except OSError as error:
            file_errors.append(f"{name}: {error}")
    if "warehouse.db" not in raw:
        return {"reward": 0.0, **dict.fromkeys(CRITERIA, 0), "reason": "; ".join(file_errors)}

    results: dict[str, tuple[bool, str]] = {}
    with tempfile.TemporaryDirectory(prefix="etl-verify-") as scratch:
        db_path = Path(scratch) / "warehouse.db"
        db_path.write_bytes(raw.pop("warehouse.db"))
        conn: sqlite3.Connection | None = None
        opened = ""
        try:
            conn = open_candidate(db_path)
        except sqlite3.Error as error:
            opened = printable(f"warehouse.db does not open: {error}")
        try:
            for name, check in (("schema_correct", check_schema), ("row_counts_match", check_row_counts),
                                ("data_quality_checks", check_quality),
                                ("standardization_correct", check_standardization),
                                ("revenue_matches", check_revenue)):
                results[name] = run(check, conn, ref) if conn is not None else (False, opened)

            def sidecars() -> str:
                if file_errors:
                    raise Unsatisfied("; ".join(file_errors))
                if conn is None:
                    raise Unsatisfied(opened)
                report = load_json(raw["data_quality_report.json"], "data_quality_report.json")
                summary = load_json(raw["warehouse_summary.json"], "warehouse_summary.json")
                return check_sidecars(report, summary, measure(conn))

            results["sidecars_truthful"] = run(sidecars)
        finally:
            if conn is not None:
                conn.close()
    passed = sum(ok for ok, _ in results.values())
    return {
        "reward": min(1.0, max(0.0, passed / len(CRITERIA))),
        **{name: int(results[name][0]) for name in CRITERIA},
        "details": {name: results[name][1] for name in CRITERIA},
    }
