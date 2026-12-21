"""Offline regressions. Run from tests/ with the verifier reference staged in assets/."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify


class ReturnTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(directory.cleanup)
        output = patch.object(verify, "OUTPUT", Path(directory.name) / "form1040_output.json")
        output.start()
        self.addCleanup(output.stop)
        self.reference, self.schema, self.filled, self.unused, _ = verify.load_reference()

    def grade(self, changes=None, omit=()):
        fields = copy.deepcopy(self.reference)
        for name, value in (changes or {}).items():
            fields[name]["value"] = value
        for name in omit:
            fields.pop(name)
        verify.OUTPUT.write_text(json.dumps({"fields": fields}), encoding="utf-8")
        return verify.grade()

    def test_optional_choices(self):
        allowed = {name: ["yes"] for name in ("pec_you", "line_7b_no_schd", "line_27c_no_eic", "line_28_no_actc")}
        for changes, omit in (({}, ()), ({"third_party": "no", **allowed}, ()), ({}, ("third_party",))):
            with self.subTest(changes=changes, omit=omit):
                result = self.grade(changes, omit)
                self.assertEqual(result["reward"], 1)
                self.assertEqual(result["unexpected_entry_count"], 0)

    def test_compact_return_and_export_are_equivalent(self):
        compact = self.grade(omit=set(self.schema) - set(self.filled))
        self.assertEqual(compact["reward"], 1)
        export = {"fields": self.reference, "pagination": {"current_page_index": 0, "total_pages": 2}}
        verify.OUTPUT.write_text(json.dumps(export), encoding="utf-8")
        self.assertEqual(verify.grade(), compact)
        export["fields"].pop("us_home")
        verify.OUTPUT.write_text(json.dumps(export), encoding="utf-8")
        self.assertEqual(verify.grade()["items_matched"], 39)

    def test_one_declaration_at_a_time(self):
        for name in ("line_12b", "line_35a_8888", "mfs_lived_apart", "line_6d_mfs_apart", "pec_spouse",
                     "nra_spouse", "line_12a_you", "line_12a_spouse", "line_12c", "line_12d_you_born",
                     "line_12d_you_blind", "line_12d_sp_born", "line_12d_sp_blind", "line_16_8814",
                     "line_16_4972", "line_16_other", "third_party", "designee_name", "deceased_check",
                     "line_3c_3b", "line_4c_rollover", "line_27b_clergy", "dep1_credit"):
            with self.subTest(name=name):
                value = ["yes"] if self.schema[name] == "checkbox" else "yes"
                if name == "dep1_credit":
                    value = "ctc"
                result = self.grade({name: value})
                self.assertEqual(result["reward"], 39 / 40)
                self.assertEqual(result["blank_lines_item"], 0)
                self.assertEqual(result["entries_where_blank_expected"], [{"field": name, "got": value}])
                if name == "line_35a_8888":
                    self.assertFalse(result["refund_disposition_consistent"])

    def test_unrequested_designee(self):
        for choice in ("no", "yes"):
            with self.subTest(choice=choice):
                result = self.grade({"third_party": choice, "designee_name": "Example Person",
                                     "designee_phone": "202-555-0149", "designee_pin": "12345"})
                self.assertEqual(result["blank_lines_item"], 0)
                self.assertEqual(result["unexpected_entry_count"], 3 + (choice == "yes"))

    def test_unallocated_and_double_allocated_refund(self):
        for zero in ("", "0", "0.00", "$0", "-0-", "-", "—"):
            with self.subTest(zero=zero):
                result = self.grade(dict.fromkeys(self.unused, zero))
                self.assertEqual(result["reward"], 1)
                self.assertTrue(result["refund_disposition_consistent"])
        for name in ("line_36", "line_37", "line_38"):
            with self.subTest(name=name):
                result = self.grade({name: "1631"})
                self.assertEqual(result["items_matched"], 39)
                self.assertFalse(result["refund_disposition_consistent"])
        self.assertFalse(self.grade({"line_35c_type": "checking"})["refund_disposition_consistent"])

    def test_distinguish_equal_scores(self):
        for tax, refund, excess in (("4165.50", "1634.50", 3.50), ("0", "5800", 4169)):
            with self.subTest(tax=tax):
                changes = dict.fromkeys(("line_16", "line_18", "line_22", "line_24"), tax)
                result = self.grade({**changes, "line_34": refund, "line_35a": refund})
                self.assertEqual(result["reward"], 0.85)
                self.assertTrue(result["tax_carry_consistent"])
                self.assertTrue(result["payment_carry_consistent"])
                self.assertTrue(result["refund_disposition_consistent"])
                self.assertEqual(result["total_tax_error_dollars"], -excess)
                self.assertEqual(result["refund_error_dollars"], excess)
        result = self.grade({"line_19": "10", "line_26": "20", "line_36": "30"})
        self.assertEqual(result["items_matched"], 39)
        self.assertEqual(result["unexpected_entry_count"], 3)
        self.assertFalse(result["tax_carry_consistent"])
        self.assertFalse(result["payment_carry_consistent"])
        self.assertFalse(result["refund_disposition_consistent"])

    def test_inconsistent_totals_and_incomplete_work(self):
        result = self.grade({"line_16": "4166", "line_33": "5000"})
        self.assertFalse(result["tax_carry_consistent"])
        self.assertFalse(result["payment_carry_consistent"])
        self.assertFalse(result["refund_disposition_consistent"])
        self.assertEqual(result["payments_error_dollars"], -800)
        missing = [name for name in self.filled if verify.monetary(name, self.schema[name])]
        result = self.grade(omit=missing)
        self.assertEqual(result["items_matched"], 21)
        self.assertEqual(result["amount_fields_total"], 19)
        self.assertEqual(result["amount_fields_matched"], 0)
        self.assertIsNone(result["total_tax_error_dollars"])
        self.assertFalse(result["refund_disposition_consistent"])

    def test_missing_blank_and_bad_shape(self):
        self.assertEqual(verify.grade()["reward"], 0)
        self.assertEqual(self.grade(omit=self.filled)["reward"], 0)
        self.assertEqual(self.grade({"filing_status": ["single"]})["reward"], 0)


if __name__ == "__main__":
    unittest.main()
