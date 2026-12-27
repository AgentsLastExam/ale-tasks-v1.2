import json
import unittest

from score_outputs import MOMENTS, score


class PairCredit(unittest.TestCase):
    def setUp(self):
        self.gold = {"table2_values": {}, "table11_values": {}}
        self.products = {}
        for pair, (product, scale) in json.loads(MOMENTS.read_bytes()).items():
            section = "table11_values" if pair.startswith(("VLM_", "VM_")) else "table2_values"
            self.products[pair] = product
            self.gold[section][pair + "_PEA"] = abs(product / scale)
            self.gold[section][pair + "_R2"] = (product / scale) ** 2
        self.answer = {section: {key: round(value, 4) for key, value in cells.items()}
                       for section, cells in self.gold.items()}
        self.answer["cross_products"] = self.products

    def grade(self):
        return score(json.dumps(self.answer).encode(), self.gold)

    def test_four_decimals_and_small_r_squared(self):
        self.assertEqual(self.grade()["score"], 1)
        key = "Top1_Top5_ImgNR_R2"
        self.assertEqual(self.answer["table2_values"][key], 0.0035)
        self.answer["table2_values"][key] = 0.004
        self.assertEqual(self.grade()["cells_matched"], 119)

    def test_known_answers_without_computation(self):
        self.answer = dict(self.gold, computed=True)
        report = self.grade()
        self.assertEqual(report["cells_within_tolerance"], 120)
        self.assertEqual(report["score"], 0)

    def test_all_does_not_establish_either_subgroup(self):
        for pair in self.products:
            if pair.startswith(("VM_", "VLM_")):
                self.products[pair] = self.products[pair.split("_", 1)[1]]
        report = self.grade()
        self.assertEqual(report["pairs_verified"], 20)
        self.assertEqual(report["table2_values_matched"], 40)
        self.assertEqual(report["table11_values_matched"], 0)

    def test_invalid_evidence_affects_only_its_pair(self):
        pair = "VM_LCA_Top5_ImgNR"
        product = self.products.pop(pair)
        self.assertEqual(self.grade()["cells_matched"], 118)
        for bad in (True, "NaN", {}, -product, product * 1.00002):
            self.products[pair] = bad
            report = self.grade()
            self.assertEqual(report["cells_matched"], 118)
            self.assertEqual(set(report["cross_product_errors"]), {pair})
        self.products[pair] = str(product * 1.000009)
        self.assertEqual(self.grade()["cells_matched"], 120)

    def test_inconsistent_gold_is_a_verifier_error(self):
        self.gold["table2_values"]["Top1_Top5_ImgNR_R2"] = 0.004
        with self.assertRaisesRegex(RuntimeError, "disagree with gold"):
            self.grade()


if __name__ == "__main__":
    unittest.main()
