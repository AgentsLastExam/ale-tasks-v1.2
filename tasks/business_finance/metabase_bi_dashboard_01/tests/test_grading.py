"""Offline regression checks; no Metabase server, H2 files or submitted queries."""

import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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
            self.assertTrue(dashboard.chart_result(2, rows, display, {key: "revenue"}, expected, cols)[0])
            self.assertFalse(dashboard.chart_result(2, rows, display, {key: "orders"}, expected, cols)[0])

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
