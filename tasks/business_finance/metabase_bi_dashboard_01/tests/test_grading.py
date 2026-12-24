"""Offline regression checks; no Metabase server, H2 files or submitted queries."""

import ast
import copy
import json
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import dashboard
import evaluate_metrics


def columns(*names):
    return [{"name": name} for name in names]


class SavedViewTests(unittest.TestCase):
    def test_authoring(self):
        for chart, display in [(1, "line"), (2, "bar")]:
            self.assertIn(chart, dashboard._possible_charts(display, {"type": "query"}))
            self.assertNotIn(chart, dashboard._possible_charts(display, {"type": "native"}))
        self.assertIn(6, dashboard._possible_charts("row", {"type": "native"}))

    def test_line_and_dashboard_override(self):
        rows = [["2024-01", 2, 150], ["2024-02", 3, 180]]
        cols = columns("month", "count", "sales")
        expected = {1: {"2024-01": 150, "2024-02": 180}}
        card = {"VISUALIZATION_SETTINGS": '{"graph.dimensions":["month"], "graph.metrics":["sales"]}'}

        def check(override, data=rows):
            settings = dashboard._settings(card, {"VISUALIZATION_SETTINGS": json.dumps(override)})
            return dashboard.chart_result(1, data, "line", settings, expected, cols)[0]

        self.assertTrue(check({}))
        self.assertTrue(check({"graph.metrics": ["count", "sales"]}))
        self.assertFalse(check({"graph.metrics": ["count"]}))
        self.assertFalse(check({"graph.dimensions": ["count"]}))
        self.assertFalse(check({}, rows[::-1]))
        cols[0]["base_type"] = "type/Date"
        self.assertTrue(check({}, rows[::-1]))
        self.assertFalse(check({"graph.x_axis.scale": "ordinal"}, rows[::-1]))

    def test_customer_table(self):
        customers = [("Example", str(rank), 1234.56 - rank) for rank in range(10)]
        rows = [[first, last, f"${amount:,.2f}"] for first, last, amount in customers]
        cols = columns("first", "last", "amount")
        settings = {"table.columns": [{"name": col["name"], "enabled": True} for col in cols]}

        def check(data=rows):
            return dashboard.chart_result(3, data, "table", settings, {3: customers}, cols)[0]

        self.assertTrue(check())
        self.assertFalse(check(rows[::-1]))
        for entry in settings["table.columns"]:
            entry["enabled"] = False
            self.assertFalse(check())
            entry["enabled"] = True
        for bad in ("$1,234.59", "$12,34.56", "€1,234.56"):
            rows[0][-1] = bad
            self.assertFalse(check())

    def test_pie(self):
        expected = {5: {"mobile": 7, "desktop": 3, "tablet": 1}}
        rows = [[label, round(count * 100 / 11, 2), count, 1] for label, count in expected[5].items()]
        cols = columns("device", "percentage", "count", "equal")

        def check(metric, disabled=False):
            settings = {"pie.dimension": ["device"], "pie.metric": metric,
                        "pie.rows": [{"key": "mobile", "enabled": not disabled}]}
            return dashboard.chart_result(5, rows, "pie", settings, expected, cols)[0]

        self.assertTrue(check("percentage"))
        self.assertTrue(check("count"))
        self.assertFalse(check("count", True))
        self.assertFalse(check("equal"))
        rows[0][1] -= 0.5
        self.assertFalse(check("percentage"))

    def test_category_measures(self):
        rows = [["Books", 41, 2], ["Sports", 82, 4]]
        expected = {2: {"Books": 41, "Sports": 82}}
        cols = columns("category", "revenue", "orders")
        for display, key in [("pie", "pie.metric"), ("row", "graph.metrics")]:
            settings = {"pie.dimension": "category", "graph.dimensions": ["category"]}
            good = {**settings, key: ["revenue"] if display == "row" else "revenue"}
            bad = {**settings, key: ["orders"] if display == "row" else "orders"}
            self.assertTrue(dashboard.chart_result(2, rows, display, good, expected, cols)[0])
            self.assertFalse(dashboard.chart_result(2, rows, display, bad, expected, cols)[0])

    def test_perturbation_changes_device_proportions(self):
        original = {1: {"2024-01": 2}, 2: {"Books": 2}, 3: [], 4: {},
                    5: {"desktop": 600, "mobile": 300, "tablet": 100}, 6: {"direct": 3, "email": 2}}
        changed = {1: {"2024-01": 3}, 2: {"Books": 3},
                   3: [("Example", str(rank), 100 - rank) for rank in range(11)],
                   4: dict(zip(dashboard.STAGES, [50, 40, 30, 20, 10])),
                   5: {key: value * 2 for key, value in original[5].items()}, 6: {"direct": 2, "email": 3}}
        self.assertFalse(dashboard._acceptable(changed, original))
        changed[5]["desktop"] += 10
        self.assertTrue(dashboard._acceptable(changed, original))
        rows = [[key, count] for key, count in original[5].items()]
        self.assertFalse(dashboard.chart_result(5, rows, "pie", {}, changed)[0])

    def test_ordered_counts(self):
        counts = {stage: 100 - index for index, stage in enumerate(dashboard.STAGES)}
        rows = [[stage, counts[stage]] for stage in sorted(counts)]
        cols = [{"name": "stage", "base_type": "type/Text"}, {"name": "count", "base_type": "type/Integer"}]
        settings = {"funnel.rows": [{"key": stage} for stage in counts], "funnel.order_dimension": "stage"}
        self.assertTrue(dashboard.chart_result(4, rows, "funnel", settings, {4: counts}, cols)[0])
        for selected, accepted in [("old_name", True), ("count", False)]:
            view = {**settings, "funnel.dimension": selected}
            self.assertEqual(dashboard.chart_result(4, rows, "funnel", view, {4: counts}, cols)[0], accepted)
        del settings["funnel.order_dimension"]
        self.assertFalse(dashboard.chart_result(4, rows, "funnel", settings, {4: counts}, cols)[0])
        orders = [["direct", 5], ["email", 3]]
        self.assertTrue(dashboard.chart_result(6, orders, "row", {}, {6: dict(orders)})[0])
        self.assertFalse(dashboard.chart_result(6, orders[::-1], "row", {}, {6: dict(orders)})[0])

    def test_grid(self):
        heading = dict(ID=1, CARD_ID=None, ROW=0, COL=0, SIZE_X=24, SIZE_Y=1)
        table = dict(ID=2, CARD_ID=10, ROW=1, COL=0, SIZE_X=12, SIZE_Y=4)
        other = dict(table, ID=3, DASHBOARD_TAB_ID=2)
        self.assertEqual(dashboard._layout_problems([heading, table, other]), {})
        saved = dict(ID=2, CARD_ID=10, DASHBOARDCARD_ROW=1, COL=0, SIZEX=12, SIZEY=4)
        self.assertEqual(dashboard._layout_problems([heading, saved]), {})
        self.assertEqual(set(dashboard._layout_problems([heading, dict(saved, DASHBOARDCARD_ROW=0)])), {1, 2})
        self.assertEqual(set(dashboard._layout_problems([heading, dict(table, ROW=0), other])), {1, 2})
        for override in (dict(COL=13), dict(ROW=-1), dict(SIZE_X=1), dict(SIZE_Y=1)):
            self.assertEqual(set(dashboard._layout_problems([heading, dict(table, **override)])), {2})


class FrontendSemanticsTests(unittest.TestCase):
    def test_cartesian_fallback_is_not_reference_decoding(self):
        rows = [["2024-01", 150], ["2024-02", 180]]
        cols = [{"name": "month", "base_type": "type/Text", "source": "breakout"},
                {"name": "sales", "base_type": "type/Float", "source": "aggregation"}]
        expected = {1: dict(rows), 2: dict(rows), 6: dict(rows[::-1])}
        for display, chart, data in [("line", 1, rows), ("bar", 2, rows), ("row", 6, rows[::-1])]:
            for settings in [{}, {"graph.dimensions": ["month"], "graph.metrics": ["sales"]},
                             {"graph.dimensions": ["obsolete"], "graph.metrics": ["missing"]},
                             {"graph.dimensions": [["expression", "month"]],
                              "graph.metrics": [["field", "sales", {"base-type": "type/Float"}]]}]:
                with self.subTest(display=display, settings=settings):
                    self.assertTrue(dashboard.chart_result(chart, data, display, settings, expected, cols)[0])
                    wrong = [[label, amount + 1] for label, amount in data]
                    self.assertFalse(dashboard.chart_result(chart, wrong, display, settings, expected, cols)[0])
        self.assertIsNone(dashboard._column_index(["field", "sales", {}], cols))
        singleton_arrays = {"graph.dimensions": [["month"]], "graph.metrics": [["sales"]]}
        self.assertFalse(dashboard.chart_result(1, rows, "line", singleton_arrays, expected, cols)[0])
        scalar = {"graph.dimensions": "month", "graph.metrics": ["sales"]}
        self.assertFalse(dashboard.chart_result(1, rows, "line", scalar, expected, cols)[0])
        placeholders = {"graph.dimensions": ["month", None], "graph.metrics": [None, "sales"]}
        self.assertTrue(dashboard.chart_result(1, rows, "line", placeholders, expected, cols)[0])

    def test_breakout_uses_only_the_first_metric(self):
        rows = [["2024-01", "Group", 2, 150], ["2024-02", "Group", 3, 180]]
        cols = columns("month", "group", "orders", "sales")
        expected = {1: {"2024-01": 150, "2024-02": 180}}
        for metrics, accepted in [(["sales", "orders"], True), (["orders", "sales"], False)]:
            settings = {"graph.dimensions": ["month", "group"], "graph.metrics": metrics}
            self.assertEqual(dashboard.chart_result(1, rows, "line", settings, expected, cols)[0], accepted)

    def test_defaults_follow_cardinality_not_expected_values(self):
        rows = [["Group", "2024-01", 150], ["Group", "2024-02", 180]]
        cols = columns("group", "month", "sales")
        expected = {1: {"2024-01": 150, "2024-02": 180}}
        self.assertTrue(dashboard.chart_result(1, rows, "line", {}, expected, cols)[0])
        different_groups = [["A", "2024-01", 150], ["B", "2024-02", 180]]
        self.assertFalse(dashboard.chart_result(1, different_groups, "line", {}, expected, cols)[0])
        explicit = {"graph.dimensions": ["month"], "graph.metrics": ["sales"]}
        self.assertTrue(dashboard.chart_result(1, different_groups, "line", explicit, expected, cols)[0])

    def test_fallback_keeps_accuracy_and_ignores_inapplicable_series_order(self):
        cols = columns("month", "sales")
        expected = {1: {"2024-01": 150, "2024-02": 180}}
        stale = {"graph.series_order": [{"key": "sales", "enabled": False}]}
        for difference, accepted in [(0.009, True), (0.02, False)]:
            rows = [["2024-01", 150 + difference], ["2024-02", 180]]
            self.assertEqual(dashboard.chart_result(1, rows, "line", stale, expected, cols)[0], accepted)

    def test_joint_validity_and_wrong_existing_bindings(self):
        rows = [["2024-01", 2, 150], ["2024-02", 3, 180]]
        cols = columns("month", "orders", "sales")
        expected = {1: {"2024-01": 150, "2024-02": 180}}
        wrong = {"graph.dimensions": ["month"], "graph.metrics": ["orders"]}
        self.assertFalse(dashboard.chart_result(1, rows, "line", wrong, expected, cols)[0])
        invalid = {**wrong, "graph.dimensions": [["field", "month", {}]]}
        self.assertTrue(dashboard.chart_result(1, rows, "line", invalid, expected, cols)[0])
        self.assertEqual(dashboard._binding_details("line", invalid, cols, rows),
                         {"binding_resolution": "frontend defaults", "dimensions": ["month"],
                          "metrics": ["orders", "sales"]})
        swapped = {"graph.dimensions": ["orders"], "graph.metrics": ["sales"]}
        self.assertFalse(dashboard.chart_result(1, rows, "line", swapped, expected, cols)[0])

    def test_ambiguous_defaults_and_explicit_null_do_not_find_answers(self):
        rows = [["A", "B", "2024-01", 150], ["C", "D", "2024-02", 180]]
        cols = columns("group", "segment", "month", "sales")
        expected = {1: {"2024-01": 150, "2024-02": 180}}
        valid = {"graph.dimensions": ["month"], "graph.metrics": ["sales"]}
        self.assertTrue(dashboard.chart_result(1, rows, "line", valid, expected, cols)[0])
        for selectors in ({}, {"graph.dimensions": [["field", "month", {}]],
                              "graph.metrics": [["field", "sales", {}]]},
                          {**valid, "graph.dimensions": [None]}, {**valid, "graph.metrics": [None]}):
            self.assertFalse(dashboard.chart_result(1, rows, "line", selectors, expected, cols)[0])

    def test_metadata_controls_default_roles(self):
        rows = [["2024-01", 150], ["2024-02", 180]]
        cols = [{"name": "month", "source": "breakout", "base_type": "type/Text"},
                {"name": "sales", "source": "aggregation", "base_type": "type/Text",
                 "effective_type": "type/Float"}]
        expected = {1: dict(rows)}
        self.assertTrue(dashboard.chart_result(1, rows, "line", {}, expected, cols)[0])
        for change in ({"name": "customer_id"}, {"semantic_type": "type/PK"}, {"source": "breakout"}):
            changed = [cols[0], {**cols[1], **change}]
            self.assertFalse(dashboard.chart_result(1, rows, "line", {}, expected, changed)[0])

    def test_effective_heading_text_and_override_precedence(self):
        title = "# Business Analytics Overview"
        for display in ("text", "heading"):
            for settings in ({"virtual_card": {"display": display}, "text": title},
                             {"virtual_card": {"display": display, "visualization_settings": {"text": title}}}):
                card = {"CARD_ID": None, "VISUALIZATION_SETTINGS": json.dumps(settings)}
                self.assertTrue(dashboard._heading(card))
                for override in ("", None, "Other dashboard"):
                    hidden = {**settings, "text": override}
                    self.assertFalse(dashboard._heading({**card, "VISUALIZATION_SETTINGS": json.dumps(hidden)}))
                self.assertFalse(dashboard._heading({**card, "CARD_ID": 123}))
        for settings in ({"text": title}, {"virtual_card": {"display": "scalar"}, "text": title},
                         {"virtual_card": {"display": "text", "name": title, "text": title}},
                         {"virtual_card": {"display": "text", "visualization_settings": {"card.title": title}}}):
            self.assertFalse(dashboard._heading({"CARD_ID": None, "VISUALIZATION_SETTINGS": json.dumps(settings)}))


class DashboardCreditTests(unittest.TestCase):
    def setUp(self):
        self.expected = {1: {"2024-01": 150, "2024-02": 180}, 2: {"Books": 150, "Sports": 180},
                         3: [("Example", str(rank), 100 - rank) for rank in range(10)],
                         4: {stage: 100 - index for index, stage in enumerate(dashboard.STAGES)},
                         5: {"desktop": 3, "mobile": 7}, 6: {"email": 7, "direct": 3}}
        self.tables = {"REPORT_DASHBOARD": [{"ID": 1, "NAME": "Business Analytics Overview"}],
                       "REPORT_CARD": [], "REPORT_DASHBOARDCARD": [
                           dict(ID=10, DASHBOARD_ID=1, CARD_ID=None, ROW=0, COL=0, SIZE_X=24, SIZE_Y=1,
                                VISUALIZATION_SETTINGS=json.dumps({"virtual_card": {"display": "text",
                                    "visualization_settings": {"text": "Business Analytics Overview"}}}))]}
        self.results = {}
        for chart, display in [(1, "line"), (2, "bar"), (3, "table"), (4, "bar"), (5, "pie"), (6, "bar")]:
            rows = ([[first + " " + last, amount] for first, last, amount in self.expected[chart]] if chart == 3
                    else [list(entry) for entry in self.expected[chart].items()])
            settings = ({"graph.dimensions": [["field", "label", {}]],
                         "graph.metrics": [["field", "amount", {}]]} if display in ("line", "bar") else {})
            self.tables["REPORT_CARD"].append(dict(ID=chart, DISPLAY=display, DATASET_QUERY='{"type":"query"}',
                                                  VISUALIZATION_SETTINGS=json.dumps(settings)))
            self.tables["REPORT_DASHBOARDCARD"].append(dict(ID=chart, CARD_ID=chart, DASHBOARD_ID=1,
                                                          ROW=chart * 4, COL=0, SIZE_X=12, SIZE_Y=4))
            self.results[chart] = (rows, "", columns("label", "amount"))

    def score(self):
        with ExitStack() as stack:
            stack.enter_context(patch.object(dashboard, "read_app_db", return_value=(self.tables, "")))
            stack.enter_context(patch.object(dashboard, "build_copy", return_value=(self.expected, 1)))
            stack.enter_context(patch.object(dashboard.shutil, "copyfile"))
            stack.enter_context(patch.object(dashboard.os, "chown"))
            stack.enter_context(patch.object(dashboard, "CONNECTED_SQLITE", MagicMock()))
            stack.enter_context(patch.object(dashboard, "Metabase"))
            stack.enter_context(patch.object(dashboard, "_apply_field_metadata", return_value=[]))
            stack.enter_context(patch.object(dashboard, "_recreate", return_value=({}, {})))
            stack.enter_context(patch.object(dashboard, "_run_dashboard", return_value=self.results))
            board = dashboard.score(Path("not-opened"), Path("not-opened"), MagicMock())
        source = ast.parse(Path(__file__).with_name("verify.py").read_text())
        expression = next(node.value for node in source.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "reward" for target in node.targets))
        reward = eval(compile(ast.Expression(expression), "verify.py:reward", "eval"),
                      {"min": min, "max": max, "board": board, "metrics": {"score": 1.0}})
        return board, reward

    def test_equivalent_settings_preserve_component_and_total(self):
        for named in (False, True):
            if named:
                for card in self.tables["REPORT_CARD"]:
                    if card["DISPLAY"] in ("line", "bar"):
                        card["VISUALIZATION_SETTINGS"] = '{"graph.dimensions":["label"],"graph.metrics":["amount"]}'
                self.tables["REPORT_DASHBOARDCARD"][0]["VISUALIZATION_SETTINGS"] = json.dumps(
                    {"virtual_card": {"display": "heading"}, "text": "Business Analytics Overview"})
            board, reward = self.score()
            self.assertEqual((board["items"], board["score"], reward), (7, 1, 1))
            view = board["details"]["dashboards"][0]["views"][0]
            self.assertEqual(view["binding_resolution"], "stored names" if named else "frontend defaults")

    def test_independent_failures_lose_only_affected_items(self):
        pristine_tables, pristine_results = copy.deepcopy(self.tables), copy.deepcopy(self.results)
        for failure in ("wrong measure", "query failure", "malformed rows", "hidden title"):
            self.tables, self.results = copy.deepcopy(pristine_tables), copy.deepcopy(pristine_results)
            if failure == "hidden title":
                self.tables["REPORT_DASHBOARDCARD"][0]["VISUALIZATION_SETTINGS"] = json.dumps(
                    {"virtual_card": {"display": "heading", "visualization_settings": {
                        "text": "Business Analytics Overview"}}, "text": "Other dashboard"})
            elif failure == "query failure":
                self.results[1] = (None, "missing column", [])
            elif failure == "malformed rows":
                self.results[1] = ([["2024-01"]], "", columns("label", "amount"))
            else:
                self.tables["REPORT_CARD"][0]["VISUALIZATION_SETTINGS"] = (
                    '{"graph.dimensions":["label"],"graph.metrics":["orders"]}')
                self.results[1] = ([["2024-01", 150, 2], ["2024-02", 180, 3]], "",
                                   columns("label", "amount", "orders"))
            with self.subTest(failure=failure):
                board, reward = self.score()
                entry = board["details"]["dashboards"][0]
                self.assertEqual(board["items"], 6)
                self.assertAlmostEqual(reward, 13 / 14)
                self.assertTrue(all(entry["charts"][str(chart)] is not None for chart in range(2, 7)))
                self.assertEqual(entry["heading"], failure != "hidden title")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.reference = dict(total_completed_orders=12, total_revenue=123.45, unique_purchasing_customers=10,
                              average_order_value=10.29, conversion_rate=41.67, orders_by_device={"mobile": 12},
                              orders_by_channel={"email": 12}, event_funnel={"page_view": 12, "purchase": 5},
                              revenue_by_category={"Books": 123.45}, monthly_revenue={"2024-01": 123.45},
                              top_10_customers=[dict(name=str(rank), lifetime_value=10 - rank) for rank in range(10)])

    def score(self, **updates):
        report = json.dumps(dict(self.reference, **updates)).encode("utf-8-sig")
        return evaluate_metrics.score_file(Mock(read_bytes=lambda: report), self.reference)

    def test_types_and_cardinality(self):
        self.assertEqual(self.score(total_completed_orders=12.0, comment="optional")["score"], 1)
        for invalid in ("12", 12.9, True, None):
            self.assertEqual(self.score(total_completed_orders=invalid)["score"], 10 / 11)
        self.assertEqual(self.score(event_funnel={"page_view": 12, "purchase": "5"})["score"], 10.5 / 11)
        self.assertEqual(self.score(orders_by_device={"mobile": 12, "other": "0"})["score"], 10 / 11)
        self.assertEqual(self.score(monthly_revenue={"2024-01": 123.45, "extra": False})["score"], 10 / 11)
        customers = self.reference["top_10_customers"]
        self.assertEqual(self.score(top_10_customers=customers + customers[:1])["score"], 10 / 11)
        self.assertEqual(self.score(top_10_customers=customers[:5])["score"], 10.5 / 11)

    def test_precision_diagnostic_and_inherited_tolerance(self):
        self.assertEqual(self.score(total_revenue=123.45000000001)["unrounded_fields"], [])
        result = self.score(average_order_value=123.45 / 12, conversion_rate=500 / 12)
        self.assertEqual(result["unrounded_fields"], ["average_order_value", "conversion_rate"])
        self.assertEqual(result["score"], 1)
        self.assertEqual(self.score(total_revenue=123.46)["score"], 1)
        self.assertEqual(self.score(total_revenue=123.47)["score"], 10 / 11)

    def test_full_precision_does_not_relax_ranking_or_types(self):
        customers = [dict(entry, lifetime_value=entry["lifetime_value"] + 0.004)
                     for entry in self.reference["top_10_customers"]]
        result = self.score(top_10_customers=customers, monthly_revenue={"2024-01": 123.454})
        self.assertEqual(result["score"], 1)
        self.assertEqual(result["unrounded_fields"], ["monthly_revenue", "top_10_customers"])
        swapped = [customers[1], customers[0], *customers[2:]]
        self.assertEqual(self.score(top_10_customers=swapped)["details"]["top_10_customers"], 0.8)
        customers[0]["lifetime_value"] = str(customers[0]["lifetime_value"])
        self.assertEqual(self.score(top_10_customers=customers)["details"]["top_10_customers"], 0.9)


class ServiceTests(unittest.TestCase):
    def test_outage_is_not_a_bad_question(self):
        server = dashboard.Metabase(Path("."))
        with patch.object(server.opener, "open", side_effect=ConnectionResetError):
            with self.assertRaises(dashboard.VerifierError):
                server.call("POST", "/api/card")
        for status, body in [(503, None), (202, {}), (202, {"status": "failed", "error_type": "db-connection"})]:
            with self.assertRaises(dashboard.VerifierError):
                dashboard._rows(status, body)
        self.assertIsNone(dashboard._rows(400, {})[0])
        self.assertIsNone(dashboard._rows(202, {"status": "failed", "error": "missing column"})[0])
        self.assertEqual(dashboard._rows(202, {"data": {"rows": [[1]], "cols": columns("value")}})[0], [[1]])

    def test_filter_fallback(self):
        server = Mock()
        server.call.side_effect = [(200, {"id": 2}), (400, {}), (202, {"data": {"rows": [], "cols": []}})]
        cards = [dict(ID=1, CARD_ID=7, PARAMETER_MAPPINGS='[{"parameter_id":"status"}]'), dict(ID=2, CARD_ID=8)]
        results = dashboard._run_dashboard(server, {"ID": 1}, cards, {7: 11, 8: 12})
        self.assertIsNone(results[1][0])
        self.assertEqual(results[2][0], [])


if __name__ == "__main__":
    unittest.main()
