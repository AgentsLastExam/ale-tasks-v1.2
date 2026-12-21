"""Offline grading regressions. No task assets, external tools or Orbit required."""

import gzip
import json
import unittest
from unittest.mock import patch

import verify
import wgs_scoring as scoring


HEADER = "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tsample\n"
SUMMARY = "Type,Precision,Sensitivity,F_measure\nSNP,NA,NA,NA\nINDEL,NA,NA,NA\n"


def record(ref, alt, pos=1, chrom="chr17", status="PASS", gt="0/1"):
    return f"{chrom}\t{pos}\t.\t{ref}\t{alt}\t.\t{status}\t.\tGT\t{gt}\n"


class Reports(unittest.TestCase):
    def setUp(self):
        self.rows = dict.fromkeys(verify.FLAGSTAT_ROWS.values(), (0, 0))
        self.rows.update(total=(100, 2), mapped=(95, 1), duplicates=(3, 1))
        self.rows["primary duplicates"] = (2, 1)

    def flagstat(self, raw):
        with patch.object(verify, "read", return_value=raw.encode()):
            return verify.flagstat_check({"flagstat": self.rows})

    def text_rows(self, rows):
        return "\n".join(f"{passed} + {failed} {name}" for name, (passed, failed) in rows.items())

    def test_native_flagstats(self):
        self.assertEqual(len(self.rows), 16)
        self.flagstat("[warning]\n" + self.text_rows(self.rows).replace(" total", " in total"))
        self.flagstat("\n".join(f"{passed}\t{failed}\t{name}" for name, (passed, failed) in self.rows.items()))
        self.flagstat(json.dumps({"QC-passed reads": {name: pair[0] for name, pair in self.rows.items()},
                                  "QC-failed reads": {name: pair[1] for name, pair in self.rows.items()}}))

    def test_stale_missing_and_removed(self):
        removed = {**self.rows, "duplicates": (0, 0), "primary duplicates": (0, 0)}
        for rows in [removed, {**self.rows, "primary duplicates": (2, 0)},
                     {name: self.rows[name] for name in ("total", "mapped")},
                     {name: pair for name, pair in self.rows.items() if name != "read2"}]:
            with self.assertRaises(verify.Failed):
                self.flagstat(self.text_rows(rows))
        self.rows = removed
        self.flagstat(self.text_rows(removed))

    def test_bam_header_requires_values_not_producer_or_tag_order(self):
        header = f"@HD\tVN:1.6\tSO:coordinate\n@SQ\tSN:chr17\tLN:{verify.CONTIG_LENGTH}\n"
        verify.check_bam_header(header)
        alternative = (f"@HD\tSO:coordinate\tVN:1.6\n@SQ\tLN:{verify.CONTIG_LENGTH}\tAS:GRCh38\tSN:chr17\n"
                       "@PG\tID:alternative\n")
        verify.check_bam_header(alternative)
        for invalid in (alternative.replace("coordinate", "unsorted"), alternative.replace("chr17", "other"),
                        alternative.replace(str(verify.CONTIG_LENGTH), "100")):
            with self.assertRaises(verify.Failed):
                verify.check_bam_header(invalid)

    def test_duplicate_reports_check_each_library_and_pooled_bam_counts(self):
        columns = ("LIBRARY UNPAIRED_READS_EXAMINED READ_PAIRS_EXAMINED UNPAIRED_READ_DUPLICATES "
                   "READ_PAIR_DUPLICATES PERCENT_DUPLICATION\n")
        single = columns + "one 0 100 0 10 0.10\n"
        multiple = columns + "one 0 20 0 6 0.30\ntwo 0 80 0 4 0.05\n"
        native = "EXAMINED: 200\nDUPLICATE PAIR: 20\nDUPLICATE SINGLE: 0\n"
        marked = {"primary_mapped": 200, "primary_mapped_duplicates": 20, "primary_duplicates": 20}
        removed = {"primary_mapped": 180, "primary_mapped_duplicates": 0, "primary_duplicates": 0,
                   "primary_records": 180}
        with patch.object(verify, "INPUT_PAIRS", 100):
            for report in (single, multiple, native):
                with patch.object(verify, "read", return_value=report.encode()):
                    verify.duplication_check(marked)
                    verify.duplication_check(removed)
                    with self.assertRaises(verify.Failed):
                        verify.duplication_check({**removed, "primary_records": 200})
        for invalid in (multiple.replace("0.05", "0.30"), multiple.replace("0.30", "0.05"),
                        single.replace("0.10", "10"), single.replace("0 10 ", "0 10.1 "), columns):
            with patch.object(verify, "read", return_value=invalid.encode()), self.assertRaises(verify.Failed):
                verify.duplication_check(marked)

    def test_multiqc_scaled_and_raw_totals(self):
        names = {"R1": "left", "R2": "right"}
        facts = dict.fromkeys(names, {"total": 139991, "gc": 48})
        page = '<title>MultiQC</title><table id="general_stats_table">'
        page += '<th class="mqc-generalstats-fastqc-total_sequences">M Seqs</th>'
        for name in names.values():
            page += (f'<tr><th data-original-sn="{name}"></th>'
                     '<td class="mqc-generalstats-fastqc-total_sequences">0.1</td>'
                     '<td class="mqc-generalstats-fastqc-percent_gc">48%</td></tr>')
        page += '</table>'
        with patch.object(verify, "input_facts", return_value=facts):
            verify.multiqc(page, names)
            verify.multiqc(page.replace("0.1", "0.140"), names)
            verify.multiqc(page.replace("M Seqs", "Sequences").replace("0.1", "139,991"), names)
            for invalid in ("0.2", "0.100", "unknown", "", "139991"):
                with self.subTest(invalid=invalid), self.assertRaises(verify.Failed):
                    verify.multiqc(page.replace("0.1", invalid, 1), names)

    def test_csv(self):
        verify.summary_check(SUMMARY)
        numeric = SUMMARY.replace("NA,NA,NA", '"1",0.91,0.95').replace("\n", "\r\n")
        verify.summary_check(verify.text(numeric.encode("utf-8-sig")))
        for row in ("SNP", "SNP,NA,NA", "SNP,,,", "SNP,NA,NA,NA,NA", "SNP,NA,inf,NA",
                    "SNP,abc,NA,NA", "INDEL,NA,NA,NA"):
            with self.subTest(row=row), self.assertRaises(verify.Failed):
                verify.summary_check(SUMMARY.replace("SNP,NA,NA,NA", row))


class AlleleGrading(unittest.TestCase):
    split = HEADER + record("A", "C") + record("AN", "A")
    joined = HEADER + record("AN", "CN,A", gt="1/2")

    def truth(self, text):
        variants, _ = scoring._parse_variant_sets(text, None, contig="chr17", reference="ANN",
                                                  intervals=[(0, 2)], query=False)
        return scoring.Truth("chr17", "ANN", [(0, 2)], [0], variants)

    def test_padding_is_per_allele_and_symmetric(self):
        for expected, delivered in [(self.split, self.joined), (self.joined, self.split)]:
            truth = self.truth(expected)
            verify.reference_check(delivered, truth)
            snp, indel, _ = scoring.score_vcf_text(delivered, truth)
            for metric in (snp, indel):
                self.assertEqual((metric.true_positive, metric.false_positive, metric.false_negative), (1, 0, 0))
        wrong = self.joined.replace("CN,A", "GN,A")
        snp, indel, _ = scoring.score_vcf_text(wrong, self.truth(self.split))
        self.assertEqual((snp.false_positive, snp.false_negative, indel.true_positive), (1, 1, 1))
        self.assertEqual(scoring._variant_type("NA", "NC"), "snp")
        self.assertEqual(scoring._variant_type("AN", "CA"), "indel")

    def test_gt_filters_and_full_span(self):
        text = (HEADER + record("an", "cn,a", gt="1/1", status=".") + record("AN", "A", status="low")
                + record("AN", "A", gt="0/0") + record("ANN", "AN"))
        truth = self.truth(self.split)
        self.assertEqual(verify.reference_check(text, truth), 4)
        snp, indel, counts = scoring.score_vcf_text(text, truth)
        self.assertEqual((snp.true_positive, indel.true_positive, counts["ungenotyped_alts"]), (1, 0, 1))

    def test_selected_calls_not_producer_claims_determine_credit(self):
        truth = self.truth(self.split)
        hard = self.split.replace("PASS", ".")
        soft = "##source=alternative\n" + self.split + record("A", "G", status="low")
        for delivered, expected in [(hard, 6), (soft, 6), (soft.replace("low", "PASS"), 4)]:
            verify.reference_check(delivered, truth)
            snp, indel, _ = scoring.score_vcf_text(delivered, truth)
            gates = verify.accuracy_checks({"snp": vars(snp), "indel": vars(indel)}, None)
            self.assertEqual(sum(item["passed"] for item in gates), expected)

    def test_bundle_reference_check_includes_ignored_records(self):
        truth = self.truth(self.split)
        self.assertEqual(verify.reference_check(self.split + record("n", "A", pos=3, status="low"), truth), 3)
        for extra in [record("A", "C", pos=3), record("C", "A", status="low"), record("C", "A", gt="./."),
                      record("A", "C", chrom="other"), record("N", "A", pos=0), record("N", "A", pos=4),
                      record("NN", "A", pos=3), record("", "C"), record("A", "C", pos=".")]:
            with self.subTest(extra=extra), self.assertRaises(verify.Failed):
                verify.reference_check(self.split + extra, truth)

    def test_ref_error_is_also_independently_scored(self):
        truth = self.truth(self.split)
        wrong = HEADER + record("G", "C") + record("AN", "A")
        with self.assertRaises(verify.Failed):
            verify.reference_check(wrong, truth)
        snp, indel, counts = scoring.score_vcf_text(wrong, truth)
        self.assertEqual((snp.false_positive, snp.false_negative, counts["ref_mismatch_records"]), (1, 1, 1))
        self.assertEqual(indel.f1, 1)

    def test_bundle_failure_preserves_eligible_accuracy(self):
        truth = self.truth(self.split)
        files = {"variants.filtered.vcf.gz.tbi": gzip.compress(b"TBI\x01")}
        with (patch.object(verify, "read", side_effect=lambda name, limit: files[name]),
              patch.object(verify, "bgzf_problem", return_value=None),
              patch.object(verify, "stage_dir"), patch.object(verify, "stage"),
              patch.object(verify, "tool", return_value="one\ntwo\nthree")):
            for ref, summary, passed in [("n", SUMMARY, True), ("A", SUMMARY, False),
                                         ("n", SUMMARY.replace("SNP,NA,NA,NA", "SNP"), False)]:
                files["rtg_summary.csv"] = summary.encode()
                delivered = self.split + record(ref, "C", pos=3, status="low")
                checks = []
                verify.check(checks, "vcf_index_summary", 0.1, lambda: verify.bundle_check(
                    gzip.compress(delivered.encode()), None, delivered, verify.OUT, truth))
                self.assertEqual(checks[0]["passed"], passed)
                snp, indel, _ = scoring.score_vcf_text(delivered, truth)
                gates = verify.accuracy_checks({"snp": vars(snp), "indel": vars(indel)}, None)
                self.assertEqual(sum(item["passed"] for item in gates), 6)

    def test_margins_do_not_change_cutoffs(self):
        accuracy = {"snp": {"precision": 0.99, "recall": 0.9899999, "f1": 0.99},
                    "indel": {"precision": 0.97, "recall": 0.91, "f1": 0.96410}}
        first = {item["check"]: item for item in verify.accuracy_checks(accuracy, None)}
        self.assertEqual([name for name, item in first.items() if not item["passed"]], ["snp_recall"])
        self.assertLess(first["snp_recall"]["margin"], 0)
        accuracy["indel"]["f1"] = 0.96923
        second = {item["check"]: item for item in verify.accuracy_checks(accuracy, None)}
        self.assertTrue(second["indel_f1"]["passed"])
        self.assertGreater(second["indel_f1"]["margin"], first["indel_f1"]["margin"])
        self.assertFalse(any(item["passed"] for item in verify.accuracy_checks({}, "unreadable")))


if __name__ == "__main__":
    unittest.main()
