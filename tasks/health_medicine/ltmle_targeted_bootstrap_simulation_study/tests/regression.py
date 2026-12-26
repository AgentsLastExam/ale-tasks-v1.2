"""Offline regressions. Run with python3 -B tests/regression.py; base R is required."""

import csv
import io
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import report_judge
import score_outputs as scoring

with patch.dict("sys.modules", {"orbit_verify": Mock()}):
    import verify


PROBE = Path(__file__).with_name("describe_groups.R").resolve()


def fixture_command(root, command, home, tmp, timeout, env=None):
    result = subprocess.run(shlex.split(command), cwd=root, timeout=timeout, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=os.environ | {"TMPDIR": str(tmp)} | (env or {}))
    return verify.isolation.RunResult(result.returncode, 0, False, 0, result.stdout, result.stdout)


def csv_bytes(columns, rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, columns)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


class RerunTests(unittest.TestCase):
    def test_truth_seed(self):
        plan = [dict(scenario=label, n=size, tau=3, treatment_effect="moderate", positivity_violation="moderate",
                     replications=2, base_seed=31, bootstrap_B=4, folds=2, learners_outcome="SL.glm",
                     learners_trt="SL.glm", tau_true_seed=1) for label, size in (("z", 40), ("q", 80))]
        raw = []
        for scenario in plan:
            meta = {key: value for key, value in scenario.items() if key in scoring.RAW_COLUMNS}
            for rep, estimate in enumerate((0.03, 0.06), 1):
                for method in scoring.METHODS:
                    raw.append(dict(meta, method=method, replicate_id=rep, seed=30+rep, bootstrap_seed=5030+rep,
                                    reference_policy="never_treat", target_policy="always_treat", estimate=estimate,
                                    std_error=0.01, conf_low=estimate-scoring.Z975*0.01,
                                    conf_high=estimate+scoring.Z975*0.01, tau_true=0.03))
        summary = scoring.derive_summary(raw, plan)
        refs = dict(hidden_plan=plan, hidden_raw=raw, hidden_summary=summary)
        stub = '''compute_true_effect_mc <- function(n_mc, tau, beta_psi, beta_p) {
          stopifnot(n_mc == 100000, tau == 3, beta_psi == .5, beta_p == -1)
          if (runif(1) > .2) .03 else -.1
        }'''
        with tempfile.TemporaryDirectory() as scratch, patch.object(verify, "RSCRIPT", "Rscript"), \
                patch.object(verify.isolation, "run", fixture_command):
            root = Path(scratch)
            source = root / "stub.R"
            source.write_text(stub)
            env = {"LTMLE_HIDDEN_SMOKE_DGP_SOURCE": str(source)}
            updated, expected, derived = verify._rerun_reference(refs, root, root, root, env)
            self.assertEqual(scoring.load_plan((root / "fixture_smoke_plan.csv").read_bytes()), updated)
            self.assertEqual(updated, [plan[0], plan[1] | {"tau_true_seed": 2}])
            self.assertEqual(scoring.compare_raw(expected, raw)["mismatches"], 0)
            self.assertEqual({(row["scenario"], float(row["bias"]), float(row["coverage"])) for row in derived},
                             {("z", .015, .5), ("q", .145, 0)})
            for rows, cells, error in ((expected, derived, None), (raw, summary, "tau_true"),
                                       (expected, summary, "bias")):
                failure, _ = verify._check_outputs(csv_bytes(scoring.RAW_COLUMNS, rows),
                                                   csv_bytes(scoring.SUMMARY_COLUMNS, cells), updated,
                                                   expected, derived, "rerun")
                if error:
                    self.assertIn(error, failure)
                else:
                    self.assertIsNone(failure)
            source.write_text("compute_true_effect_mc <- function(...) .03")
            with self.assertRaisesRegex(RuntimeError, "distinguish seeds"):
                verify._rerun_reference(refs, root, root, root, env)

    def test_regeneration(self):
        with tempfile.TemporaryDirectory() as scratch, patch.object(verify.isolation, "run", fixture_command):
            root = Path(scratch)
            (root / "output").mkdir()
            (root / "output/report.pdf").write_text("Not a PDF")
            self.assertEqual(verify._rerun_pages(root, root, root), 0)
            subprocess.run(["Rscript", "--vanilla", "-e",
                            "pdf('output/report.pdf'); plot.new(); text(.5,.5,'Fixture'); invisible(dev.off())"],
                           cwd=root, check=True)
            self.assertEqual(verify._rerun_pages(root, root, root), 1)


class GroupTests(unittest.TestCase):
    def test_membership(self):
        plan = [{"scenario": name, "n": size} for name, size in (("z", 240), ("a", 480), ("c", 240))]
        summary = [row | {"method": method, "bias": bias, "coverage": 0.93}
                   for row, bias in zip(plan, (0.02, 0.08, 0.06)) for method in scoring.METHODS]
        variants = {
            "shuffled": (True, "rows[nrow(rows):1,]"),
            "labels": (True, "split(subset(rows, select=-n), paste0('n=', rows$n))"),
            "attributes": (True, "unname(lapply(split(rows, rows$n), function(block) "
                                 "structure(subset(block, select=-n), n=block$n[1])))"),
            "aggregate": (True, "aggregate(list(mean_bias=rows$bias), "
                                "list(sample_size=rows$n, method=rows$method), mean)"),
            "reversed": (False, "transform(rows, n=720-n)"),
            "conflicting_labels": (False, "setNames(split(rows, rows$n), c('480', '240'))"),
            "empty": (False, "list('240'=rows[FALSE,], '480'=NULL)"),
            "labels_only": (False, "rows[c('n','method','scenario')]"),
            "missing_cell": (False, "rows[-2,]"),
            "duplicate": (False, "rbind(rows, rows[1,])"),
            "bad_metric": (False, "transform(rows, coverage=0.95)"),
            "bad_mean": (False, "aggregate(bias ~ n + method, rows, max)"),
            "swapped_means": (False, "transform(aggregate(bias ~ n + method, rows, mean), n=720-n)"),
        }
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            with (root / "rows.csv").open("w") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
                writer.writeheader()
                writer.writerows(summary)
            for name, (expected, expression) in variants.items():
                with self.subTest(name=name):
                    create = f"rows <- read.csv('rows.csv'); saveRDS({expression}, 'fixture.rds')"
                    for command in (["-e", create], [str(PROBE), "fixture.rds", "groups.tsv"]):
                        subprocess.run(["Rscript", "--vanilla", *command], cwd=root, check=True,
                                       env=dict(os.environ, TMPDIR=scratch))
                    failure = scoring.check_groups((root / "groups.tsv").read_bytes(), plan, summary)
                    self.assertEqual(failure is None, expected, failure)


PLAN = [dict(scenario=f"s{size}", n=size, tau=3, tau_true=-0.15297, replications=100, bootstrap_B=499,
             treatment_effect="moderate", positivity_violation="moderate", folds=5,
             learners_outcome="SL.glm", learners_trt="SL.glm") for size in (200, 1000)]
SUMMARY = [dict(method=scoring.METHODS[-1], scenario=f"s{size}", bias=bias, empirical_se=empirical,
                coverage=coverage) for size, bias, empirical, coverage in
           ((200, 0.025769, 0.194310, 0.80), (1000, 0.040482, 0.078797, 0.84))]
CORRECT = ("Bias relative to its Monte Carlo SE stands out at n=1000. The fitted models "
           "do not change the policy estimand. The outcome logit includes W1 squared.")
REVERSED = ("Bias relative to its Monte Carlo SE stands out especially at n=200. "
            "Misspecification is part of the estimand. The treatment logit includes W1 squared.")
EVENTS = ("Both arms: no full-data boundaries, 230 bootstrap endpoint steps in 95 draws, "
          "no zero-total steps. Fitted probabilities numerically 0 or 1 in nuisance fits.")


class ReportTests(unittest.TestCase):
    def test_reference(self):
        facts = report_judge.facts(PLAN, SUMMARY)
        smaller, larger = facts["monte_carlo_precision"]
        self.assertEqual((smaller["bias_over_mcse"], larger["bias_over_mcse"]), (1.326, 5.138))
        self.assertEqual(smaller["coverage_mcse"], 0.04)
        first, second = facts["diagnostic_reference"]["both_arms"]
        self.assertEqual(first["bootstrap_lower_steps"], 230)
        self.assertEqual(first["bootstrap_affected_replications"], 24)
        self.assertEqual(first["bootstrap_affected_draws"], 95)
        self.assertEqual(second["bootstrap_lower_steps"], 0)
        self.assertEqual(first["full_steps"] + second["full_steps"], 1200)
        self.assertEqual(first["bootstrap_steps"] + second["bootstrap_steps"], 598800)

    def test_extracted_counts(self):
        reference = report_judge.diagnostic_reference(PLAN)
        for endpoints, zeros, warnings, expected in ((230, 0, True, True), (0, 0, True, False),
                                                      (95, 0, True, False), (-1, 0, True, False),
                                                      (230, 1, True, False), (230, 0, False, False)):
            record = dict(passed=True, reason="extracted", endpoint_steps=endpoints,
                          zero_total_steps=zeros, fit_warnings_recorded=warnings)
            report_judge.reconcile_diagnostics(record, reference)
            self.assertEqual(record["passed"], expected)
        record = dict(passed=False, reason="Wrong denominator for full-data steps", endpoint_steps=230,
                      zero_total_steps=0, fit_warnings_recorded=True)
        report_judge.reconcile_diagnostics(record, reference)
        self.assertFalse(record["passed"])

    def test_review_wiring(self):
        for conclusion, diagnostics, votes, endpoints, failed in (
                (CORRECT, EVENTS, [True, True], 230, None),
                (REVERSED, EVENTS, [False, True, False], 230, "consistency"),
                (CORRECT, "No endpoints or zero-weight steps. GLM warnings.",
                 [True, True], 0, "diagnostics")):
            decisions = iter(votes)

            def mock_judge(*args, prompt, output_schema, files):
                for text in (conclusion, diagnostics, '"bias_over_mcse": 5.138',
                             '"bootstrap_lower_steps": 230', 'no quadratic baseline term'):
                    self.assertIn(text, prompt)
                self.assertEqual(files, ["page.png"])
                verdict = {point: dict(passed=True, reason="fixture", evidence="fixture")
                           for point in output_schema["required"]}
                verdict["topics"] = dict(passed=True, missing=[], reason="fixture")
                verdict["consistency"].update(passed=next(decisions), evidence=conclusion,
                                              reason="Bias/MCSE is 1.326 versus 5.138.")
                verdict["diagnostics"].update(endpoint_steps=endpoints, zero_total_steps=0,
                                               fit_warnings_recorded=True, evidence=diagnostics)
                return verdict

            with tempfile.TemporaryDirectory() as scratch:
                rendered = (None, [conclusion + " " + diagnostics], ["page.png"], Path(scratch))
                with patch.object(report_judge, "_render", return_value=rendered):
                    result = report_judge.review(b"", PLAN, SUMMARY, None, mock_judge)
            self.assertEqual(result["passed"], failed is None)
            self.assertEqual(result["numbers"]["judge_calls"], len(votes))
            if failed:
                self.assertIn(failed, result["reason"])
                self.assertLessEqual(result["numbers"][f"judge_{failed}_passes"], 1)


if __name__ == "__main__":
    unittest.main()
