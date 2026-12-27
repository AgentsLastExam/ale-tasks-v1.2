"""Dashboard half of the score (half of the reward): the dashboard in the agent's Metabase.

Seven items of equal weight: the dashboard with its heading card, and the six charts of
requirements.md.

Reading the dashboard. Nothing in the agent's H2 application database is ever evaluated:
H2 runs what a database defines when it is queried (a view whose WHERE clause calls
FILE_WRITE wrote a file of the agent's choosing from a plain SELECT, even read-only).
org.h2.tools.Recover copies the stored pages of a copy of the collected
software/app_db/metabase-app.mv.db into an SQL script without evaluating it, and h2dump.py
parses that script in this process, by section (Recover prints the store's metadata into
comments without escaping newlines; see h2dump.py). A copy taken while the agent's Metabase
still runs holds everything saved a second or more before.

Untrusted processes. Recover parses the agent's file (H2 instantiates classes its metadata
names and can deserialize Java objects), so it runs as its own unprivileged account
(`mbrecover`) and the verifier's Metabase as another (`mbcheck`). Recover starts through
isolation.py's launcher: no_new_privs and a seccomp filter that refuses every socket (its output
is byte-identical under it). Before either account runs, verify.py stops the container's
desktop (isolation.quiet_container): through its X server (Xvnc :1 without -auth) a process
could type a command into the desktop and start a process of the desktop user with network
access that outlives the account's cleanup. After Recover and after the verifier's Metabase, once
that account's processes are dead, every process that is not root's is killed and recorded
(isolation.sweep); verify.py then scores 0. Root never touches by path anything such an account
could have replaced: after Recover exits, every process of its account is killed (kill(-1) as
that account, then /proc shows no thread of it) before root opens the script, through a
descriptor of the directory with O_NOFOLLOW|O_NONBLOCK, and only if it is a regular file of that
account within the size cap; root builds the verifier Metabase's whole directory tree and seed
copy before giving it to `mbcheck`, and kills that account's processes when it stops Metabase.

The dashboard. A non-archived row of REPORT_DASHBOARD named "Business Analytics Overview"
(surrounding and repeated whitespace and case ignored). Each such dashboard is scored and the
best counts. Item 1: one of its dashcards is a heading or text card (a virtual card) whose
text contains the title, Markdown and punctuation ignored. All items need usable,
non-overlapping positions on the original dashboard, checked separately on each tab.

The charts. A chart is satisfied by any dashcard of that dashboard whose saved question
- is not archived, and it and every question it builds on query the Business Analytics
  database (database id 2); no other card is ever run;
- has a display in the chart's set: 1 line; 2 pie, bar or row; 3 table, bar or row;
  4 bar, row or funnel; 5 pie; 6 bar or row;
- for charts 1 and 2 (the visual query builder), is an MBQL query (dataset_query type "query");
- returns, re-run as described below, the chart's series from the verifier's copy:
  1. one row per month of 2024 with the revenue of its completed orders;
  2. one row per product category with the revenue of its completed orders;
  3. exactly 10 rows, the customers with the highest lifetime_value in descending order, each
     row naming the customer (one "first last" cell, or first and last name cells) beside its
     lifetime value;
  4. one row per event type with its event count, shown in the order page_view,
     product_view, add_to_cart, checkout_start, purchase: the order Metabase 0.54.3 displays,
     that is the rows' order, or for a funnel whose funnel.rows setting Metabase uses the
     order of its enabled stages. Metabase uses stored funnel.rows only when every entry has
     a key and funnel.order_dimension equals the funnel's dimension (the stored
     funnel.dimension when it names a result column, else the result's one dimension column);
     the settings panel writes both, while funnel.rows without funnel.order_dimension leave
     the funnel in query order;
  5. one row per device with weights proportional to completed orders;
  6. one row per orders.channel value with its count of completed orders, the counts in
     descending order down the rows.
  Compare the selected dimension and measure(s), or visible table columns, using question
  settings with dashboard overrides. Labels compare without case,
  punctuation, spacing or a leading "1." numbering; months may read 2024-01, 2024-01-01,
  2024-01-01T00:00:00Z, Jan 2024, January 2024 or month number 1-12; money matches within
  0.01, counts exactly; a chart with extra or missing rows does not match.

Re-running. The questions are recreated, with the questions, metrics, segments and snippets
they reference, in the verifier's own Metabase 0.54.3: a fresh copy of the Task's seed
application database (/opt/metabase/seed, the image's), started as `mbcheck`, whose
Sample Database is deleted first. The agent's field metadata changes on the business tables
(coercion strategy, semantic type, foreign-key target) are applied to it, so a month grouping
built on a cast works as in the agent's Metabase. The dashboard is recreated with its filters
and the questions run as its dashcards with the filters' defaults, as the dashboard shows
them. The Business Analytics connection reads the verifier's own perturbed, read-only copy
of sample_business.sqlite, and the expected series are computed by this process from the
same copy, so a question that holds its numbers instead of computing them does not match.

Perturbation (a new random seed each verification, recorded in the result). The copy keeps
every table, row key, label, date and month; only values change:
- each product's price is scaled by a factor in [0.6, 1.4] (cents, at least 1.00), and each
  order's unit_price becomes its product's price and total_amount quantity x unit_price, so
  that total_amount, quantity x unit_price and quantity x products.price stay equal as they
  are in the shipped data;
- each order's status, device and channel is redrawn among the existing values with
  probability 0.15 each;
- customers.lifetime_value is recomputed as the customer's completed revenue, its meaning;
- 3-15% of each event type's rows are deleted.
A draw is kept only if the funnel counts still fall from page_view to purchase (so a funnel
sorted by count shows the stage order, as on the shipped data), the 11 highest lifetime values
are distinct, every chart's series differs from the shipped data's, and the channels in their
shipped order by count are no longer in descending order (so a channel chart ordered by a
fixed list, the shipped ranking typed in, does not show counts in descending order).

The record says why an item is not counted: per chart, a native question where the visual query
builder is required, no question with an allowed display, or a result unlike the series; for
the heading, a text card without virtual_card, another kind of virtual card or one without the
title; and the dashboard's questions that count for no chart.

A collected database that is missing, Recover cannot read or this module cannot parse, and a
question Metabase rejects or fails to run, score 0 for what they affect. A verifier Metabase
that does not start or becomes unavailable is a verifier error.
"""

from __future__ import annotations

import http.client
import json
import math
import os
import pwd
import random
import re
import secrets
import shutil
import signal
import socket
import stat
import sqlite3
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import h2dump
import isolation

BASE = Path("/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base")
APP_DB = BASE / "software/app_db/metabase-app.mv.db"
JAR = BASE / "software/metabase.jar"
# The seed's Business Analytics connection reads this path; in the verifier it holds the copy.
CONNECTED_SQLITE = BASE / "software/sample_business.sqlite"
SEED = Path("/opt/metabase/seed/metabase-app.mv.db")
JAVA = "/opt/java/jre-21/bin/java"
ACCOUNT = "mbcheck"  # the verifier's Metabase
RECOVER_ACCOUNT = "mbrecover"  # H2 Recover, which parses the agent's file
MAX_SCRIPT = 8 << 30  # Recover's script for an application database of at most MAX_APP_DB
EMAIL, PASSWORD = "admin@benchmark.local", "Benchmark2024!"
PORT = 3000
BUSINESS_DB = 2
TITLE = "business analytics overview"
STAGES = ("page_view", "product_view", "add_to_cart", "checkout_start", "purchase")
DISPLAYS = {
    1: {"line"},
    2: {"pie", "bar", "row"},
    3: {"table", "bar", "row"},
    4: {"bar", "row", "funnel"},
    5: {"pie"},
    6: {"bar", "row"},
}
MBQL_ONLY = {1, 2}
MONEY = 0.01 + 1e-6
SHARE = 0.0001
# Draws of the perturbed copy before giving up (a verifier error); about one draw in 12 is kept.
DRAWS = 1000
MAX_APP_DB = 4 << 30
TABLES = {"REPORT_DASHBOARD", "REPORT_DASHBOARDCARD", "REPORT_CARD", "METABASE_FIELD",
          "METABASE_TABLE", "SEGMENT", "NATIVE_QUERY_SNIPPET"}
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _id(value):
    """A row id from the collected database, safe to report."""
    return value if isinstance(value, int) and not isinstance(value, bool) else str(value)[:40]


class VerifierError(RuntimeError):
    """The verifier's own machinery failed; never the agent's score."""


# ---------------------------------------------------------------- perturbed copy

def _series(con: sqlite3.Connection) -> dict:
    q = lambda sql: con.execute(sql).fetchall()
    done = "status = 'completed'"
    return {
        1: dict(q(f"SELECT substr(order_date, 1, 7), sum(total_amount) FROM orders WHERE {done} GROUP BY 1")),
        2: dict(q("SELECT p.category, sum(o.total_amount) FROM orders o JOIN products p ON p.id = o.product_id "
                  f"WHERE o.{done} GROUP BY 1")),
        3: q("SELECT first_name, last_name, lifetime_value FROM customers ORDER BY lifetime_value DESC, id LIMIT 11"),
        4: dict(q("SELECT event_type, count(*) FROM events GROUP BY 1")),
        5: dict(q(f"SELECT device, count(*) FROM orders WHERE {done} GROUP BY 1")),
        6: dict(q(f"SELECT channel, count(*) FROM orders WHERE {done} GROUP BY 1")),
    }


def _perturb(con: sqlite3.Connection, rng: random.Random) -> None:
    for pid, price in con.execute("SELECT id, price FROM products ORDER BY id").fetchall():
        con.execute("UPDATE products SET price = ? WHERE id = ?", (max(1.0, round(price * rng.uniform(0.6, 1.4), 2)), pid))
    values = {c: [r[0] for r in con.execute(f"SELECT DISTINCT {c} FROM orders ORDER BY 1")]
              for c in ("status", "device", "channel")}
    rows = con.execute("SELECT o.id, o.quantity, p.price, o.status, o.device, o.channel FROM orders o "
                       "JOIN products p ON p.id = o.product_id ORDER BY o.id").fetchall()
    for oid, quantity, price, status, device, channel in rows:
        status = rng.choice(values["status"]) if rng.random() < 0.15 else status
        device = rng.choice(values["device"]) if rng.random() < 0.15 else device
        channel = rng.choice(values["channel"]) if rng.random() < 0.15 else channel
        con.execute("UPDATE orders SET unit_price = ?, total_amount = ?, status = ?, device = ?, channel = ? WHERE id = ?",
                    (price, round(quantity * price, 2), status, device, channel, oid))
    con.execute("UPDATE customers SET lifetime_value = round(coalesce((SELECT sum(total_amount) FROM orders o "
                "WHERE o.customer_id = customers.id AND o.status = 'completed'), 0), 2)")
    for stage in STAGES:
        ids = [r[0] for r in con.execute("SELECT id FROM events WHERE event_type = ? ORDER BY id", (stage,))]
        drop = rng.sample(ids, int(len(ids) * rng.uniform(0.03, 0.15)))
        con.executemany("DELETE FROM events WHERE id = ?", [(i,) for i in drop])


def _acceptable(series: dict, shipped: dict) -> bool:
    funnel = [series[4].get(s, 0) for s in STAGES]
    top = [r[2] for r in series[3]]
    names = {(r[0], r[1]) for r in series[3][:10]}
    # The shipped channel ranking must not still be in descending order on the copy, so a
    # chart 6 ordered by a fixed list of channels (the shipped ranking typed in) does not pass.
    ranking = sorted(shipped[6], key=lambda channel: (-shipped[6][channel], channel))
    counts = [series[6].get(channel, 0) for channel in ranking]
    return (all(a > b for a, b in zip(funnel, funnel[1:])) and len(set(top)) == 11 and len(names) == 10
            and all(series[k] != shipped[k] for k in series)
            and [len(series[k]) for k in (1, 2, 5, 6)] == [len(shipped[k]) for k in (1, 2, 5, 6)]
            and not _same_shares(shipped[5], series[5], 2 * SHARE)
            and not all(a >= b for a, b in zip(counts, counts[1:])))


def build_copy(source: Path, target: Path, seed: int) -> tuple[dict, int]:
    """Write the perturbed copy and return (expected series, draws used)."""
    shipped_con = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    shipped = _series(shipped_con)
    shipped_con.close()
    for draw in range(1, DRAWS + 1):
        shutil.copyfile(source, target)
        con = sqlite3.connect(target)
        _perturb(con, random.Random(f"{seed}/{draw}"))
        con.commit()
        series = _series(con)
        con.close()
        if _acceptable(series, shipped):
            return series, draw
    raise VerifierError(f"no acceptable perturbation in {DRAWS} draws")


# ---------------------------------------------------------------- matching

def _label(value) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).casefold()
    text = re.sub(r"^\s*\d+\s*[.):\-]\s*", "", text)
    return re.sub(r"[^0-9a-z]+", "", text) or None


def _month(value) -> str | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return f"2024-{int(value):02d}" if float(value).is_integer() and 1 <= value <= 12 else None
    text = str(value).strip().casefold()
    m = re.match(r"^(\d{4})[-/.](\d{1,2})(?![0-9])", text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}" if 1 <= int(m.group(2)) <= 12 else None
    m = re.match(r"^(\d{1,2})$", text) or re.match(r"^(\d{1,2})[-/.](\d{4})$", text)
    if m:
        year = m.group(2) if m.lastindex == 2 else "2024"
        return f"{year}-{int(m.group(1)):02d}" if 1 <= int(m.group(1)) <= 12 else None
    m = re.match(r"^([a-z]{3})[a-z]*\.?,?\s+(\d{4})$", text) or re.match(r"^(\d{4})[-\s]+([a-z]{3})[a-z]*$", text)
    if m:
        word, year = (m.group(1), m.group(2)) if m.group(1).isalpha() else (m.group(2), m.group(1))
        return f"{year}-{MONTHS[word]:02d}" if word in MONTHS else None
    return None


def _number(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    try:
        number = float(str(value).replace(",", "").strip())
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _same_shares(actual: dict, expected: dict, tolerance: float = SHARE) -> bool:
    if actual.keys() != expected.keys() or any(weight <= 0 for weight in actual.values()):
        return False
    total, reference = sum(actual.values()), sum(expected.values())
    return total > 0 and reference > 0 and all(
        abs(actual[key] / total - expected[key] / reference) <= tolerance for key in expected)


def _table_amount(cell):
    if isinstance(cell, str):
        match = re.fullmatch(r"(?:\$|USD\s+)?\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(?:\s+USD)?",
                             cell.strip(), re.IGNORECASE)
        if not match:
            return None
        cell = match[1] + (match[2] or "")
    return _number(cell)


def _squash(text: str) -> str:
    return " ".join(re.sub(r"[^0-9a-z]+", " ", text.casefold()).split())


def _top10(rows: list, expected: list, table: bool) -> bool:
    if len(rows) != 10:
        return False
    for row, (first, last, value) in zip(rows, expected):
        names = row if table else row[:1]
        texts = {" ".join(cell.split()).casefold() for cell in names if isinstance(cell, str)}
        full = " ".join(f"{first} {last}".split()).casefold()
        named = full in texts or (first.strip().casefold() in texts and last.strip().casefold() in texts)
        if not named:
            return False
    parse = _table_amount if table else _number
    measures = range(len(rows[0])) if table else [1]
    return any(all((amount := parse(row[index])) is not None and abs(amount - customer[2]) <= MONEY
                   for row, customer in zip(rows, expected)) for index in measures)


_NUMERIC = {"type/Integer", "type/BigInteger", "type/Float", "type/Decimal", "type/Number"}


def _column_index(selector, columns):
    if isinstance(selector, dict):
        ref = selector.get("fieldRef", selector.get("field_ref"))
        if ref is not None:
            for index, column in enumerate(columns):
                if ref == column.get("field_ref"):
                    return index
        selector = selector.get("name")
    if isinstance(selector, str):
        for index, column in enumerate(columns):
            if selector == column.get("name"):
                return index
    return None


def _visible_columns(settings, columns):
    stored = settings.get("table.columns")
    if not isinstance(stored, list) or not stored:
        return list(range(len(columns)))
    return [index for entry in stored if isinstance(entry, dict) and entry.get("enabled", True)
            and (index := _column_index(entry, columns)) is not None]


def _axes(display, settings, columns, rows):
    """Resolve field roles before comparing values, never by searching for a correct answer."""
    if display in ("line", "bar", "row"):
        dimensions, metrics, _ = _graph_axes(settings, columns, rows)
        return (dimensions[0] if dimensions else None), metrics
    numeric = [index for index, col in enumerate(columns)
               if col.get("base_type") in _NUMERIC or (not col.get("base_type") and
                   all(type(row[index]) in (int, float) for row in rows))]
    dimensions = [index for index, col in enumerate(columns) if col.get("source") == "breakout"]
    if not dimensions:
        dimensions = [index for index in range(len(columns)) if index not in numeric] or [0]
    if display in ("pie", "funnel"):
        axis = _funnel_dimension(settings, columns) if display == "funnel" else settings.get("pie.dimension")
        measures = settings.get(f"{display}.metric")
    else:
        axis = settings.get("graph.dimensions")
        measures = settings.get("graph.metrics")
    if isinstance(axis, list):
        axis = axis[0] if axis else None
    dimension = dimensions[0] if axis is None else _column_index(axis, columns)
    if dimension is None:
        return None, []
    if measures is None:
        metrics = [index for index in numeric if index != dimension and columns[index].get("source") != "breakout"]
        if display in ("pie", "funnel", "row"):
            metrics = metrics[:1]
    else:
        selectors = measures if isinstance(measures, list) else [measures]
        metrics = [_column_index(name, columns) for name in selectors]
    disabled = [entry.get("key") for entry in settings.get("graph.series_order") or []
                if isinstance(entry, dict) and entry.get("enabled") is False]
    return dimension, [index for index in metrics if index in numeric and index != dimension
                       and columns[index].get("name") not in disabled]


def _graph_axes(settings, columns, rows):
    """Metabase 0.54.3 graph.js validation and cartesian-chart.ts defaults.

    Invalid bindings trigger defaults for both roles, not field-reference decoding.
    Valid names remain authoritative even when they select the wrong business measure.
    """
    numeric = [index for index, column in enumerate(columns)
               if (column.get("effective_type") or column.get("base_type")) in _NUMERIC
               or (not column.get("effective_type") and not column.get("base_type")
                   and all(type(row[index]) in (int, float) for row in rows))]
    dimensions = [index for index, column in enumerate(columns) if column.get("source") != "aggregation"]
    excluded = {"type/PK", "type/FK", "type/Name", "type/Address", "type/City", "type/State",
                "type/Country", "type/ZipCode", "type/Date", "type/DateTime", "type/Time"}
    metrics = [index for index in numeric if columns[index].get("source") != "breakout"
               and columns[index].get("semantic_type") not in excluded
               and str(columns[index].get("name", "")).lower() != "id"
               and not str(columns[index].get("name", "")).lower().endswith(("_id", "-id"))]
    default_dimensions = [index for index in dimensions if index not in metrics]
    default_metrics = metrics[:]
    if not ((len(default_dimensions) <= 2 and len(metrics) == 1) or len(default_dimensions) == 1):
        default_dimensions, default_metrics = [], []
    if len(default_dimensions) == 2:
        first, second = default_dimensions
        temporal = lambda index: str(columns[index].get("effective_type") or
                                     columns[index].get("base_type", "")).startswith("type/Date")
        cardinality = lambda index: len({json.dumps(row[index], sort_keys=True) for row in rows})
        if (temporal(second) and not temporal(first)) or cardinality(first) < cardinality(second):
            default_dimensions.reverse()
        if cardinality(default_dimensions[1]) > 100:
            default_dimensions.pop()

    def resolve(value):
        if not isinstance(value, list):
            return None
        return [_column_index(name, columns) if isinstance(name, str) else None for name in value if name is not None]

    def valid(value, allowed):
        values = [value] if isinstance(value, str) else value
        return isinstance(values, list) and all(name is None or _column_index(property_key(name), columns) in allowed
                                                for name in values)

    def property_key(value):
        """columnsAreValid uses JS object keys; rendering still requires name strings."""
        if isinstance(value, list):
            return ",".join("" if part is None else property_key(part) for part in value)
        if isinstance(value, dict):
            return "[object Object]"
        return str(value).lower() if type(value) is bool else str(value)

    stored_dimensions, stored_metrics = settings.get("graph.dimensions"), settings.get("graph.metrics")
    selected_dimensions, selected_metrics = resolve(stored_dimensions), resolve(stored_metrics)
    valid_pair = valid(stored_dimensions, dimensions) and valid(stored_metrics, metrics)
    if not valid_pair:
        if default_dimensions:
            previous = selected_dimensions or []
            added = [index for index in default_dimensions if index not in previous]
            ordered = []
            for index in previous:
                if index in default_dimensions:
                    ordered.append(index)
                elif added:
                    ordered.append(added.pop(0))
            selected_dimensions = ordered + added
        elif not selected_dimensions:
            selected_dimensions = [None]
        selected_metrics = default_metrics or selected_metrics or []
    else:
        if selected_dimensions is None or selected_metrics is None:
            return [], [], "unrenderable stored bindings"
        selected_dimensions = selected_dimensions if stored_dimensions else default_dimensions
        selected_metrics = selected_metrics if stored_metrics else default_metrics
    if any(index not in metrics for index in selected_metrics):
        selected_metrics = []
    if len(selected_dimensions) > 1:
        selected_metrics = selected_metrics[:1]
    return selected_dimensions, selected_metrics, "stored names" if valid_pair else "frontend defaults"


def _binding_details(display, settings, columns, rows):
    if display not in ("line", "bar", "row"):
        return {}
    if (not all(isinstance(column, dict) for column in columns) or
            any(not isinstance(row, list) or len(row) != len(columns) for row in rows)):
        return {"binding_resolution": "unreadable result shape"}
    dimensions, metrics, resolution = _graph_axes(settings, columns, rows)
    return {"binding_resolution": resolution,
            "dimensions": [columns[index].get("name") if index is not None else None for index in dimensions],
            "metrics": [columns[index].get("name") for index in metrics]}


def _funnel_dimension(settings: dict, columns: list) -> str | None:
    """The funnel's dimension as Metabase 0.54.3 settles it: the stored funnel.dimension when it
    names a result column, else its default, the result's one dimension column beside at most
    one metric column (a numeric column that is not a breakout)."""
    names = [c.get("name") for c in columns if isinstance(c, dict)]
    stored = settings.get("funnel.dimension")
    if isinstance(stored, str) and stored in names:
        return stored
    metric = lambda c: c.get("base_type") in _NUMERIC and c.get("source") != "breakout"
    metrics = [c for c in columns if isinstance(c, dict) and metric(c)]
    dimensions = [c for c in columns if isinstance(c, dict) and not metric(c) and c.get("source") != "aggregation"]
    if (len(dimensions) <= 1 and len(metrics) == 1) or (len(dimensions) == 1 and len(metrics) <= 1):
        return dimensions[0].get("name") if dimensions else None
    return None


def _funnel_order(settings: dict, columns: list) -> tuple[list | None, str]:
    """The stage order a funnel's stored funnel.rows give, when Metabase 0.54.3 uses them: every
    entry has a key and funnel.order_dimension equals the funnel's dimension; else (None, why),
    and the funnel shows its rows in query order."""
    funnel_rows = settings.get("funnel.rows")
    if not (isinstance(funnel_rows, list) and funnel_rows):
        return None, ""
    if not all(isinstance(r, dict) and "key" in r for r in funnel_rows):
        return None, "funnel.rows ignored (an entry without a key), query order shown"
    dimension = _funnel_dimension(settings, columns)
    if settings.get("funnel.order_dimension") is None or settings.get("funnel.order_dimension") != dimension:
        return None, (f"funnel.rows ignored (funnel.order_dimension {settings.get('funnel.order_dimension')!r} "
                      f"is not the funnel's dimension {dimension!r}), query order shown")
    return [_label(r.get("key")) for r in funnel_rows if r.get("enabled", True)], ""


def chart_result(chart: int, rows: list, display: str, settings: dict, expected: dict,
                 columns: list | None = None) -> tuple[bool, str]:
    """Check the series in the saved view of the live query."""
    if not rows or display not in DISPLAYS[chart]:
        return False, "empty result or wrong display"
    columns = columns or [{} for _ in rows[0]]
    if any(not isinstance(row, list) or len(row) != len(columns) for row in rows):
        return False, "result shape"
    series = expected[chart]
    if display == "table":
        visible = _visible_columns(settings, columns)
        projected = [[row[index] for index in visible] for row in rows]
        return _top10(projected, series[:10], True), "visible customer names, amounts or ranking"
    dimension, metrics = _axes(display, settings, columns, rows)
    if dimension is None or not metrics:
        return False, "no matching dimension and visible numeric measure"
    if settings.get("stackable.stack_type") == "normalized" and display in ("bar", "line"):
        return False, "normalized axis instead of amounts or counts"
    if chart == 3:
        return (any(_top10([[row[dimension], row[index]] for row in rows], series[:10], False)
                    for index in metrics), "plotted customers, amounts or ranking")
    labeler = _month if chart == 1 else _label
    want = {labeler(key): value for key, value in series.items()}
    labels = [labeler(row[dimension]) for row in rows]
    if len(labels) != len(want) or set(labels) != set(want):
        return False, "displayed dimension or groups"
    if display == "pie":
        for slice_row in settings.get("pie.rows") or []:
            if isinstance(slice_row, dict) and _label(slice_row.get("key")) in want and (
                    slice_row.get("enabled") is False or slice_row.get("hidden") is True):
                return False, "hidden pie slice"
    for index in metrics:
        actual = {label: _number(row[index]) for label, row in zip(labels, rows)}
        if None in actual.values():
            continue
        if chart == 5:
            matches = _same_shares(actual, want)
        else:
            tolerance = MONEY if chart in (1, 2) else 1e-9
            matches = all(abs(actual[key] - want[key]) <= tolerance for key in want)
        if matches:
            break
    else:
        return False, "displayed device shares" if chart == 5 else "plotted measure"
    if chart == 1:
        scale = settings.get("graph.x_axis.scale")
        temporal = str(columns[dimension].get("base_type")).startswith("type/Date")
        if temporal and scale in (None, "timeseries"):
            return True, "time axis"
        if scale in (None, "linear") and all(type(row[dimension]) in (int, float) for row in rows):
            return True, "numeric month axis"
        return labels == sorted(want), "month order"
    if chart in (2, 5):
        return True, "displayed groups and values"
    if chart == 4:
        order, why = labels, ""
        if display == "funnel":
            stored, why = _funnel_order(settings, columns or [])
            if stored is not None:
                order = [k for k in stored if k in set(labels)]
        return (order == [_label(s) for s in STAGES], "funnel stage order" + (f"; {why}" if why else ""))
    values = [want[label] for label in labels]
    return (all(a >= b for a, b in zip(values, values[1:])), "channel sort order")


# ---------------------------------------------------------------- the agent's dashboard

def _json(text):
    if not isinstance(text, str):
        return None
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _heading(dashcard: dict) -> bool:
    return _heading_problem(dashcard) is None


def _heading_problem(dashcard: dict) -> str | None:
    """Why a dashcard is not the heading card (None when it is). Metabase 0.54.3 shows a
    dashcard as a text or heading card only when its settings hold a virtual_card."""
    if dashcard.get("CARD_ID") is not None:
        return "a question, not a text or heading card"
    settings = _json(dashcard.get("VISUALIZATION_SETTINGS"))
    if not isinstance(settings, dict):
        return "a card without settings"
    virtual = settings.get("virtual_card")
    if not isinstance(virtual, dict):
        return "text card without virtual_card, which Metabase does not show as a text or heading card"
    if virtual.get("display") not in ("heading", "text"):
        return f"a {str(virtual.get('display'))[:40]} card, not a text or heading card"
    inherited = virtual.get("visualization_settings")
    effective = {**(inherited if isinstance(inherited, dict) else {}), **settings}
    text = effective.get("text")
    if not (isinstance(text, str) and TITLE in _squash(text)):
        return "a text or heading card without the title in effective text (dashcard text overrides virtual-card text)"
    return None


def _settings(card, dashcard):
    settings = {}
    for record in (card, dashcard):
        saved = _json(record.get("VISUALIZATION_SETTINGS"))
        if isinstance(saved, dict):
            settings.update(saved)
    return settings


def _possible_charts(display, query):
    return [chart for chart, allowed in DISPLAYS.items() if display in allowed
            and (chart not in MBQL_ONLY or query.get("type") == "query")]


def _layout_problems(dashcards):
    """Check saved grid rectangles, not the temporary layout used for querying."""
    problems, tabs = {}, {}
    for card in dashcards:
        identity = card["ID"]
        fields = {key.upper().replace("_", ""): value for key, value in card.items()}
        col = fields.get("COL", fields.get("CARDCOL", fields.get("DASHBOARDCARDCOL")))
        row = fields.get("ROW", fields.get("CARDROW", fields.get("DASHBOARDCARDROW")))
        width, height = fields.get("SIZEX"), fields.get("SIZEY")
        if (not all(type(value) is int for value in (col, row, width, height)) or row < 0 or col < 0
                or width <= 0 or height <= 0 or col + width > 24):
            problems[identity] = "invalid or out-of-grid card position or size"
            continue
        if width < 4 or (card.get("CARD_ID") is not None and height < 3):
            problems[identity] = f"card too small ({width} by {height})"
        neighbors = tabs.setdefault(card.get("DASHBOARD_TAB_ID"), [])
        for other, left, top, right, bottom in neighbors:
            if col < right and col + width > left and row < bottom and row + height > top:
                problems.setdefault(identity, f"overlaps dashcard {other}")
                problems.setdefault(other, f"overlaps dashcard {identity}")
        neighbors.append((identity, col, row, col + width, row + height))
    return problems


def _references(query) -> dict[str, set[int]]:
    found = {"card": set(), "segment": set(), "snippet": set()}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "source-table" and isinstance(value, str) and re.fullmatch(r"card__\d+", value):
                    found["card"].add(int(value[6:]))
                elif key == "card-id" and isinstance(value, int):
                    found["card"].add(value)
                elif key == "snippet-id" and isinstance(value, int):
                    found["snippet"].add(value)
                walk(value)
        elif isinstance(node, list):
            if len(node) == 2 and node[0] in ("metric", "segment") and isinstance(node[1], int):
                found["card" if node[0] == "metric" else "segment"].add(node[1])
            for item in node:
                walk(item)

    walk(query)
    return found


def _remap(node, maps: dict):
    if isinstance(node, dict):
        out = {}
        for key, value in node.items():
            if key == "source-table" and isinstance(value, str) and re.fullmatch(r"card__\d+", value):
                out[key] = f"card__{maps['card'][int(value[6:])]}"
            elif key == "card-id" and isinstance(value, int):
                out[key] = maps["card"][value]
            elif key == "snippet-id" and isinstance(value, int):
                out[key] = maps["snippet"][value]
            else:
                out[key] = _remap(value, maps)
        return out
    if isinstance(node, list):
        if len(node) == 2 and node[0] in ("metric", "segment") and isinstance(node[1], int):
            return [node[0], maps["card" if node[0] == "metric" else "segment"][node[1]]]
        return [_remap(item, maps) for item in node]
    return node


def _rename_card_tags(query: dict, maps: dict) -> dict:
    """A native question names a referenced question in its text ({{#42-name}}): renumber it."""
    native = query.get("native") if isinstance(query, dict) else None
    tags = native.get("template-tags") if isinstance(native, dict) else None
    if not isinstance(tags, dict) or not isinstance(native.get("query"), str):
        return query
    text, renamed = native["query"], {}
    for name, tag in tags.items():
        if isinstance(tag, dict) and tag.get("type") == "card" and isinstance(tag.get("card-id"), int):
            new = re.sub(r"^#\d+", f"#{tag['card-id']}", name)
            text = re.sub(r"\{\{\s*" + re.escape(name) + r"\s*\}\}", "{{" + new + "}}", text)
            renamed[new] = dict(tag, name=new)
        else:
            renamed[name] = tag
    return dict(query, native=dict(native, query=text, **{"template-tags": renamed}))


_REFERENCES = ("CARD_ID", "DASHBOARD_ID", "TABLE_ID", "DB_ID", "DATABASE_ID")


def _clean(tables: dict) -> dict:
    """Rows with an integer ID, their reference columns integers or None: a hand-edited
    database can hold anything, and anything else is not a Metabase row."""
    integer = lambda v: isinstance(v, int) and not isinstance(v, bool)
    clean = {}
    for name, rows in tables.items():
        kept = []
        for row in rows:
            if integer(row.get("ID")):
                kept.append({k: (v if integer(v) else None) if k in _REFERENCES else v for k, v in row.items()})
        clean[name] = kept
    return clean


def read_app_db(app_db: Path, work: Path) -> tuple[dict | None, str]:
    """Tables of the collected application database, through Recover; (None, why) if unreadable."""
    if not app_db.is_file() or app_db.is_symlink():
        return None, "software/app_db/metabase-app.mv.db was not collected"
    if app_db.stat().st_size > MAX_APP_DB:
        return None, "application database larger than 4 GiB"
    # root builds the directory and the copy, and hands them over before Recover starts
    quiesce(RECOVER_ACCOUNT)
    folder = work / "recover"
    folder.mkdir(mode=0o700)
    shutil.copyfile(app_db, folder / "metabase-app.mv.db")
    _hand_over([folder / "metabase-app.mv.db", folder], RECOVER_ACCOUNT)
    try:
        result = _run_unprivileged([JAVA, "-Xmx1g", "-Djava.io.tmpdir=" + str(folder), "-cp", str(JAR),
                                    "org.h2.tools.Recover", "-dir", str(folder), "-db", "metabase-app"],
                                   cwd=folder, timeout=900, account=RECOVER_ACCOUNT, filtered=True)
        failure = None if result.returncode == 0 else result.stdout[-300:]
    except subprocess.TimeoutExpired:
        failure = "did not finish in 900 s"
    finally:
        quiesce(RECOVER_ACCOUNT)  # nothing of that account runs while root reads its output
        isolation.sweep("Recover")
    try:
        script = _open_script(folder, "metabase-app.h2.sql", RECOVER_ACCOUNT)
    except OSError as exc:
        return None, f"Recover failed: {failure or exc}"
    try:
        with script:
            return _clean(h2dump.read_tables(script, TABLES, max_bytes=MAX_SCRIPT)), ""
    except Exception as exc:  # noqa: BLE001 - whatever the agent's file holds, it scores 0
        return None, f"Recover script unreadable: {type(exc).__name__}: {str(exc)[:200]}"


def _open_script(folder: Path, name: str, account: str):
    """The account's output file `name` in `folder` (a directory root created under its own
    directory), opened without following links or blocking, if it is a regular file of that
    account within MAX_SCRIPT; else OSError. Called only once no process of the account runs."""
    uid = pwd.getpwnam(account).pw_uid
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY, dir_fd=directory)
    finally:
        os.close(directory)
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != uid or info.st_size > MAX_SCRIPT:
        os.close(fd)
        raise OSError(f"{name} is not a regular file of {account} within {MAX_SCRIPT} bytes")
    return os.fdopen(fd, "r", encoding="utf-8", errors="replace")


def quiesce(account: str) -> None:
    """Kill every process of `account` and return once none is left: kill(-1) run as the
    account signals all of them in one pass, so a forking process cannot slip through."""
    entry = pwd.getpwnam(account)
    for _ in range(50):
        if not _processes_of(entry.pw_uid):
            return
        subprocess.run(["/bin/sh", "-c", "kill -9 -1"], user=entry.pw_uid, group=entry.pw_gid,
                       extra_groups=[], env={"PATH": "/usr/bin:/bin"}, cwd="/", stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        time.sleep(0.2)
    raise VerifierError(f"processes of {account} survive SIGKILL: {_processes_of(entry.pw_uid)[:10]}")


def _processes_of(uid: int) -> list[int]:
    """Thread groups with a live thread whose real, effective, saved or file-system uid is `uid`
    (a leader that exited is a zombie while its sibling threads run)."""
    return [pid for pid, uids, _name in isolation.processes() if uid in uids]


def _account(account: str = ACCOUNT):
    entry = pwd.getpwnam(account)
    return entry.pw_uid, entry.pw_gid


def _hand_over(paths: list[Path], account: str) -> None:
    """Give root-built paths to the account, contents before their directories, so every path
    is changed while its parent is still root's (and before any process of the account runs)."""
    uid, gid = _account(account)
    for path in paths:
        os.chown(path, uid, gid, follow_symlinks=False)


def _run_unprivileged(argv: list[str], cwd: Path, timeout: float, account: str = ACCOUNT,
                      filtered: bool = False) -> subprocess.CompletedProcess:
    """Run argv as the account; with `filtered`, through isolation.py's launcher (no_new_privs,
    no sockets). A launcher that cannot set that up is a verifier error."""
    uid, gid = _account(account)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(cwd), "LANG": "C.UTF-8"}
    if not filtered:
        return subprocess.run(argv, cwd=cwd, env=env, user=uid, group=gid, extra_groups=[], timeout=timeout,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors="replace", start_new_session=True)
    status_read, status_write = os.pipe()
    try:
        proc = subprocess.Popen(isolation.launcher(uid, gid, status_write, argv), cwd=cwd, env=env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace", pass_fds=(status_write,), start_new_session=True)
    finally:
        os.close(status_write)
    with os.fdopen(status_read, "rb") as status:
        failure = status.read()  # empty once the program is executing: the pipe is close-on-exec
    try:
        output, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        raise
    if failure:
        raise VerifierError(f"launcher for {account}: {failure.decode('utf-8', 'replace')}")
    return subprocess.CompletedProcess(proc.args, proc.returncode, output)


class Metabase:
    """The verifier's own Metabase, run as the unprivileged account on a fresh seed copy."""

    def __init__(self, work: Path):
        self.work = work
        self.proc = None
        self.token = None
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def start(self) -> None:
        # root builds the whole tree and the seed copy, then hands it over, before Metabase runs
        quiesce(ACCOUNT)
        root = self.work / "metabase"
        root.mkdir(mode=0o700)
        for sub in ("app", "plugins", "tmp"):
            (root / sub).mkdir(mode=0o700)
        shutil.copyfile(SEED, root / "app/metabase-app.mv.db")
        _hand_over([root / "app/metabase-app.mv.db", root / "app", root / "plugins", root / "tmp", root], ACCOUNT)
        hosts = self.work / "hosts"
        hosts.write_text(f"127.0.0.1 localhost {socket.gethostname()}\n::1 localhost\n")
        hosts.chmod(0o644)
        uid, gid = _account()
        env = {"PATH": "/usr/bin:/bin", "HOME": str(root), "LANG": "C.UTF-8", "MB_DB_TYPE": "h2",
               "MB_DB_FILE": str(root / "app/metabase-app"), "MB_PLUGINS_DIR": str(root / "plugins"),
               "MB_JETTY_HOST": "127.0.0.1", "MB_JETTY_PORT": str(PORT), "MB_ANON_TRACKING_ENABLED": "false",
               "MB_CHECK_FOR_UPDATES": "false"}
        self.log = open(self.work / "metabase.log", "wb")
        self.proc = subprocess.Popen(
            [JAVA, "-Xmx2g", f"-Djava.io.tmpdir={root / 'tmp'}", f"-Djdk.net.hosts.file={hosts}", "-jar", str(JAR)],
            cwd=root, env=env, user=uid, group=gid, extra_groups=[], stdin=subprocess.DEVNULL,
            stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + 480
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise VerifierError(f"verifier Metabase exited: {self._log_tail()}")
            try:
                status, body = self.call("GET", "/api/health", timeout=5)
            except VerifierError:
                status, body = None, None
            if status == 200 and isinstance(body, dict) and body.get("status") == "ok":
                break
            time.sleep(2)
        else:
            raise VerifierError(f"verifier Metabase did not start in 480 s: {self._log_tail()}")
        status, body = self.call("POST", "/api/session", {"username": EMAIL, "password": PASSWORD})
        if status != 200 or not isinstance(body, dict) or "id" not in body:
            raise VerifierError(f"verifier Metabase login failed: {status} {str(body)[:200]}")
        self.token = body["id"]
        status, body = self.call("GET", "/api/user/current")
        if status != 200:
            raise VerifierError(f"verifier Metabase user lookup failed: {status} {str(body)[:200]}")
        # No other database is ever queried: drop the H2 Sample Database before anything runs.
        status, body = self.call("DELETE", "/api/database/1")
        if status not in (200, 204):
            raise VerifierError(f"could not remove the Sample Database: {status} {str(body)[:200]}")

    def _log_tail(self) -> str:
        try:
            return (self.work / "metabase.log").read_bytes()[-600:].decode(errors="replace")
        except OSError:
            return ""

    def call(self, method: str, path: str, body=None, timeout: float = 180):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=data, method=method)
        request.add_header("Content-Type", "application/json")
        if self.token:
            request.add_header("X-Metabase-Session", self.token)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read()
                status = response.status
        except urllib.error.HTTPError as exc:
            raw, status = exc.read(), exc.code
        except (OSError, http.client.HTTPException) as exc:
            raise VerifierError(f"verifier Metabase transport failure: {method} {path}") from exc
        _check_service(status)
        text = raw.decode("utf-8", errors="replace")
        try:
            return status, json.loads(text) if text else None
        except ValueError as exc:
            if status in (200, 202):
                raise VerifierError(f"invalid Metabase response: {method} {path}") from exc
            return status, text

    def stop(self) -> None:
        if self.proc is None:
            return
        try:
            os.killpg(self.proc.pid, signal.SIGTERM)
            self.proc.wait(timeout=30)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.proc.wait(timeout=30)
        quiesce(ACCOUNT)
        isolation.sweep("the verifier's Metabase")
        self.log.close()


def _apply_field_metadata(mb: Metabase, tables: dict) -> list[str]:
    business = {t.get("ID") for t in tables.get("METABASE_TABLE", []) if t.get("DB_ID") == BUSINESS_DB}
    applied = []
    for field in tables.get("METABASE_FIELD", []):
        if field.get("TABLE_ID") not in business or not isinstance(field.get("ID"), int):
            continue
        status, ours = mb.call("GET", f"/api/field/{field['ID']}")
        if status != 200 or not isinstance(ours, dict) or ours.get("table_id") != field.get("TABLE_ID"):
            continue
        change = {}
        for column, key in (("COERCION_STRATEGY", "coercion_strategy"), ("SEMANTIC_TYPE", "semantic_type"),
                            ("FK_TARGET_FIELD_ID", "fk_target_field_id")):
            value = field.get(column)
            if (value is None or isinstance(value, (str, int))) and value != ours.get(key):
                change[key] = value
        if change:
            status, _ = mb.call("PUT", f"/api/field/{field['ID']}", change)
            applied.append(f"{field.get('NAME')} {change} -> {status}")
    return applied


def _recreate(mb: Metabase, tables: dict, wanted: set[int]) -> tuple[dict[int, int], dict[int, str]]:
    """Recreate the wanted questions and what they reference; {old id: new id}, {old id: why not}."""
    cards = {c.get("ID"): c for c in tables.get("REPORT_CARD", [])}
    segments = {s.get("ID"): s for s in tables.get("SEGMENT", [])}
    snippets = {s.get("ID"): s for s in tables.get("NATIVE_QUERY_SNIPPET", [])}
    maps = {"card": {}, "segment": {}, "snippet": {}}
    failed: dict[int, str] = {}

    def ensure(kind: str, old: int, depth: int) -> bool:
        if old in maps[kind]:
            return True
        if kind == "card" and old in failed:
            return False
        if depth > 8:
            return False
        if kind == "segment":
            row = segments.get(old)
            definition = _json(row.get("DEFINITION")) if row else None
            if not row or not isinstance(definition, dict) or row.get("ARCHIVED") is True:
                return False
            try:
                definition = _remap(definition, maps)
            except KeyError:
                return False
            status, body = mb.call("POST", "/api/segment", {"name": str(row.get("NAME")), "table_id": row.get("TABLE_ID"),
                                                           "definition": definition, "description": None})
        elif kind == "snippet":
            row = snippets.get(old)
            if not row or not isinstance(row.get("CONTENT"), str):
                return False
            status, body = mb.call("POST", "/api/native-query-snippet", {"name": str(row.get("NAME")),
                                                                         "content": row["CONTENT"]})
        else:
            card = cards.get(old)
            query = _json(card.get("DATASET_QUERY")) if card else None
            if not card or not isinstance(query, dict):
                failed[old] = "question not found"
                return False
            if card.get("DATABASE_ID") != BUSINESS_DB or query.get("database") != BUSINESS_DB:
                failed[old] = "does not query the Business Analytics database"
                return False
            for ref_kind, ids in _references(query).items():
                for ref in ids:
                    if not ensure(ref_kind, ref, depth + 1):
                        failed[old] = f"references {ref_kind} {ref}, which cannot be recreated"
                        return False
            try:
                query = _rename_card_tags(_remap(query, maps), maps)
            except KeyError:
                failed[old] = "unresolved reference"
                return False
            settings = _json(card.get("VISUALIZATION_SETTINGS"))
            status, body = mb.call("POST", "/api/card", {
                "name": f"question {old}", "type": card.get("TYPE") if card.get("TYPE") in ("question", "model", "metric") else "question",
                "display": str(card.get("DISPLAY") or "table"), "dataset_query": query,
                "visualization_settings": settings if isinstance(settings, dict) else {}})
            if status != 200 or not isinstance(body, dict) or not isinstance(body.get("id"), int):
                failed[old] = f"Metabase refused it: {status} {str(body)[:200]}"
                return False
        if status != 200 or not isinstance(body, dict) or not isinstance(body.get("id"), int):
            return False
        maps[kind][old] = body["id"]
        return True

    for old in sorted(wanted):
        ensure("card", old, 0)
    return maps["card"], failed


def _run_dashboard(mb: Metabase, dashboard: dict, dashcards: list[dict], card_map: dict[int, int]) -> dict[int, tuple]:
    """Run each chart dashcard as the recreated dashboard shows it: {dashcard id: (rows, error, columns)}."""
    parameters = _json(dashboard.get("PARAMETERS"))
    parameters = ([p for p in parameters if isinstance(p, dict) and isinstance(p.get("id"), str)]
                  if isinstance(parameters, list) else [])
    runnable = [dc for dc in dashcards if card_map.get(dc.get("CARD_ID"))]
    results = {}
    status, created = mb.call("POST", "/api/dashboard", {"name": f"check {dashboard.get('ID')}"})
    layout = []
    for i, dc in enumerate(runnable):
        mappings = _json(dc.get("PARAMETER_MAPPINGS"))
        own = card_map[dc["CARD_ID"]]
        mappings = [dict(m, card_id=card_map.get(m["card_id"], own) if isinstance(m.get("card_id"), int) else own)
                    for m in mappings if isinstance(m, dict)] if isinstance(mappings, list) else []
        layout.append({"id": -(i + 1), "card_id": card_map[dc["CARD_ID"]], "row": i * 4, "col": 0, "size_x": 6,
                       "size_y": 4, "parameter_mappings": mappings, "visualization_settings": {}, "series": []})
    by_row = {i * 4: dc for i, dc in enumerate(runnable)}
    shown, defaults = None, {}
    if status == 200 and isinstance(created, dict) and isinstance(created.get("id"), int):
        dash_id = created["id"]
        status, _ = mb.call("PUT", f"/api/dashboard/{dash_id}", {"parameters": parameters, "dashcards": layout})
        if status == 200:
            status, shown = mb.call("GET", f"/api/dashboard/{dash_id}")
            if status != 200 or not isinstance(shown, dict) or not isinstance(shown.get("dashcards"), list):
                raise VerifierError("could not read back verifier dashboard")
            defaults = {p["id"]: p for p in parameters if p.get("default") is not None}
    else:
        raise VerifierError("could not create verifier dashboard")
    if isinstance(shown, dict) and isinstance(shown.get("dashcards"), list):
        for new in shown["dashcards"]:
            original = by_row.get(new.get("row")) if isinstance(new, dict) else None
            if original is None or not new.get("card_id"):
                continue
            values = [{"id": m.get("parameter_id"), "type": defaults[m.get("parameter_id")].get("type"),
                       "value": defaults[m.get("parameter_id")]["default"], "target": m.get("target")}
                      for m in new.get("parameter_mappings") or []
                      if isinstance(m, dict) and isinstance(m.get("parameter_id"), str) and m["parameter_id"] in defaults]
            status, body = mb.call("POST", f"/api/dashboard/{shown['id']}/dashcard/{new['id']}/card/{new['card_id']}/query",
                                   {"parameters": values})
            results[original["ID"]] = _rows(status, body)
    for dc in runnable:
        if dc["ID"] not in results:
            if _json(dc.get("PARAMETER_MAPPINGS")):
                results[dc["ID"]] = (None, "cannot reproduce dashboard filter mappings", [])
                continue
            status, body = mb.call("POST", f"/api/card/{card_map[dc['CARD_ID']]}/query", {})
            results[dc["ID"]] = _rows(status, body)
    return results


def _check_service(status):
    if status is None or status >= 500 or status in (401, 429):
        raise VerifierError(f"verifier Metabase unavailable: HTTP {status}")


def _rows(status, body) -> tuple:
    """(rows, error, result columns) of a question run."""
    _check_service(status)
    if status not in (200, 202):
        return None, f"query failed: {status} {str(body)[:200]}", []
    if not isinstance(body, dict):
        raise VerifierError("invalid Metabase query response")
    data = body.get("data")
    if body.get("status") not in (None, "completed") or body.get("error"):
        if body.get("error_type") in ("db-connection", "connection", "internal"):
            raise VerifierError("verifier Metabase backend failure")
        return None, f"query failed: {str(body.get('error'))[:200]}", []
    if (not isinstance(data, dict) or not isinstance(data.get("rows"), list)
            or not isinstance(data.get("cols"), list) or not all(isinstance(col, dict) for col in data["cols"])):
        raise VerifierError("Metabase query response lacks result rows or column metadata")
    return data["rows"], "", data["cols"]


# ---------------------------------------------------------------- score

def score(app_db: Path, shipped_sqlite: Path, work: Path) -> dict:
    """{'score': items / 7, 'items': n, 'details': ...}."""
    tables, why = read_app_db(app_db, work)
    if tables is None:
        return {"score": 0.0, "items": 0, "details": {"error": why}}
    cards = {c.get("ID"): c for c in tables.get("REPORT_CARD", [])}
    dashboards = [d for d in tables.get("REPORT_DASHBOARD", [])
                  if isinstance(d.get("NAME"), str) and " ".join(d["NAME"].split()).casefold() == TITLE
                  and d.get("ARCHIVED") is not True]
    if not dashboards:
        return {"score": 0.0, "items": 0, "details": {"error": "no dashboard named Business Analytics Overview"}}
    plans = []
    for dashboard in dashboards:
        dashcards = [dc for dc in tables.get("REPORT_DASHBOARDCARD", []) if dc.get("DASHBOARD_ID") == dashboard.get("ID")]
        candidates = {}
        # Why a question on the dashboard is not counted for a chart, or for any chart.
        excluded: dict[int, list[str]] = {}
        uncounted = []
        problems = _layout_problems(dashcards)
        for dc in dashcards:
            if dc.get("CARD_ID") is None:
                continue
            card = cards.get(dc.get("CARD_ID"))
            query = _json(card.get("DATASET_QUERY")) if card else None
            if not card or card.get("ARCHIVED") is True or not isinstance(query, dict):
                why = "not found" if not card else "archived" if card.get("ARCHIVED") is True else "no readable query"
                uncounted.append(f"question {_id(dc.get('CARD_ID'))}: {why}")
                continue
            display = card.get("DISPLAY") if isinstance(card.get("DISPLAY"), str) else ""
            charts = _possible_charts(display, query)
            for k in MBQL_ONLY:
                if display in DISPLAYS[k] and query.get("type") != "query":
                    excluded.setdefault(k, []).append(
                        f"question {_id(card['ID'])}: chart {k} needs a builder-editable non-native question")
            if not any(display in shown for shown in DISPLAYS.values()):
                uncounted.append(f"question {_id(card['ID'])}: display {display[:40]!r} is not allowed for any chart")
            if charts:
                if dc["ID"] in problems:
                    for chart in charts:
                        excluded.setdefault(chart, []).append(f"dashcard {dc['ID']}: {problems[dc['ID']]}")
                    continue
                candidates[dc["ID"]] = (dc, card, charts, _settings(card, dc))
        plans.append((dashboard, dashcards, candidates, excluded, uncounted, problems))
    details: dict = {"dashboards": []}
    mb = None
    expected = None
    try:
        if any(plan[2] for plan in plans):
            seed = secrets.randbits(48)
            data_dir = work / "data"
            data_dir.mkdir(mode=0o755)
            expected, draws = build_copy(shipped_sqlite, data_dir / "sample_business.sqlite", seed)
            shutil.copyfile(data_dir / "sample_business.sqlite", CONNECTED_SQLITE)
            os.chown(CONNECTED_SQLITE, 0, 0)
            CONNECTED_SQLITE.chmod(0o444)
            details["perturbation"] = {"seed": seed, "draws": draws}
            mb = Metabase(work)
            mb.start()
            details["field_metadata"] = _apply_field_metadata(mb, tables)
        best = None
        for dashboard, dashcards, candidates, excluded, uncounted, problems in plans:
            heading = any(_heading(dc) and dc["ID"] not in problems for dc in dashcards)
            charts = {k: None for k in DISPLAYS}
            notes = {k: list(v) for k, v in excluded.items()}
            views = []
            if candidates:
                card_map, failed = _recreate(mb, tables, {card["ID"] for _, card, _, _ in candidates.values()})
                results = _run_dashboard(mb, dashboard, [dc for dc, _, _, _ in candidates.values()], card_map)
                for dc_id, (dc, card, possible, settings) in candidates.items():
                    rows, error, columns = results.get(dc_id, (None, failed.get(card["ID"], "not recreated"), []))
                    if rows and columns:
                        view = {"dashcard": _id(dc_id), "question": _id(card["ID"])}
                        try:
                            view.update(_binding_details(str(card.get("DISPLAY")), settings, columns, rows))
                        except (AttributeError, TypeError, ValueError, IndexError):
                            view["binding_resolution"] = "unreadable binding metadata"
                        views.append(view)
                    for k in possible:
                        if rows is None:
                            notes.setdefault(k, []).append(f"question {_id(card['ID'])}: {error}")
                            continue
                        try:
                            ok, what = chart_result(k, rows, str(card.get("DISPLAY")), settings, expected, columns)
                        except Exception as exc:  # noqa: BLE001 - an odd result is a mismatch
                            ok, what = False, f"result unreadable ({type(exc).__name__})"
                        if ok and charts[k] is None:
                            charts[k] = _id(card["ID"])
                        elif not ok:
                            notes.setdefault(k, []).append(f"question {_id(card['ID'])}: {what} not as expected")
            for k in DISPLAYS:
                if charts[k] is None and not notes.get(k):
                    notes[k] = [f"no question on the dashboard shown as {' or '.join(sorted(DISPLAYS[k]))}"]
            items = int(heading) + sum(v is not None for v in charts.values())
            entry = {"id": _id(dashboard.get("ID")), "heading": heading,
                     "charts": {str(k): v for k, v in charts.items()},
                     "notes": {str(k): v[:6] for k, v in notes.items() if charts[k] is None}, "items": items,
                     "views": views}
            if not heading:
                reasons = sorted({_heading_problem(dc) or problems[dc["ID"]] for dc in dashcards
                                  if dc.get("CARD_ID") is None})
                entry["heading_notes"] = reasons[:6] or ["no text or heading card"]
            if uncounted:
                entry["not_counted"] = uncounted[:12]
            details["dashboards"].append(entry)
            if best is None or items > best["items"]:
                best = entry
    finally:
        if mb is not None:
            mb.stop()
    return {"score": best["items"] / 7, "items": best["items"], "details": details}
