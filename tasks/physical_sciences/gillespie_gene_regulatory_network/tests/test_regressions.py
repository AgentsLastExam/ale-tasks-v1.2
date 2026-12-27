"""Data-only grader regressions. Run locally with the imported calibration assets."""

import io
import json
import random
from contextlib import nullcontext
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import replay
import replay_worker
import score_outputs as grader


ROOT = Path(__file__).resolve().parents[1]


def artifact(case, name):
    return next((ROOT / "calibration" / case / "assets").rglob(name))


def read(name, case="reference-output"):
    return json.loads(artifact(case, name + ".json").read_text())


def end_segment(trace):
    segment = []
    for idx in range(-64, 0):
        before = trace["state"][idx - 1]
        change = [end - start for end, start in zip(trace["state"][idx], before)]
        channels = [max(delta, 0) for delta in change] + [max(-delta, 0) for delta in change]
        segment.append(dict(state=before, firings=channels, tau=trace["time"][idx] - trace["time"][idx - 1]))
    return segment


class GradingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = json.loads((ROOT / "tests/assets/expectations.json").read_text())

    def test_ks_includes_unobserved_integers(self):
        self.assertAlmostEqual(grader.discrete_distance([102] * 180), list(grader.poisson_cdf())[101])
        distance = 0.06748355533786476
        self.assertTrue(grader.tail_matches({"ks_pvalue": 0.373641876}, distance))
        self.assertTrue(grader.tail_matches({"ks_pvalue": 0.259568564}, distance))
        self.assertTrue(grader.tail_matches(dict(ks_pvalue=0.2585, ks_trials=20000, ks_exceedances=5170), distance))
        self.assertFalse(grader.tail_matches({"ks_pvalue": 0.059764846}, distance))
        self.assertFalse(grader.tail_matches({"ks_pvalue": 1e-5}, distance))

    def test_full_path_statistics(self):
        trace = read("tier1_trace")
        moments = list(grader.tier1_moments([1, 2], [1, 4]))
        self.assertEqual(moments[0], (1.5, 0.5))
        self.assertAlmostEqual(moments[1][0], 0.75)
        result = grader.Score()
        grader.check_tier1(result, read("tier1_results"), trace)
        self.assertTrue(result.passed["t1_trace"])
        self.assertFalse(result.parts["t1_mean"])
        self.assertFalse(result.parts["t1_ks_statistic"])

    def test_source(self):
        for case, valid in (("reference-output", True), ("solver-comment-only", False),
                            ("solver-imports-uncollected-module", False), ("solver-split-modules", False)):
            result = grader.Score()
            self.assertFalse(grader.check_source(result, artifact(case, "gillespie_solver.py")))
            self.assertTrue(result.passed["source_parses"])
            self.assertEqual(result.passed["source_candidate"], valid)
            self.assertEqual(result.parts['source'], 0)

    def test_source_failure_preserves_outputs(self):
        directory = artifact('reference-output', 'tier1_trace.json').parent
        original = grader.read_bytes
        for source in (None, b'def not_python(', b'import scipy'):
            def submitted(path):
                if path.suffix == '.py':
                    return source, 'missing' if source is None else None
                return original(path)
            with patch.object(grader, 'read_bytes', side_effect=submitted):
                result = grader.score(directory, self.tables)
            self.assertEqual(result['ok_source'], 0)
            self.assertEqual(result['reward'], 0 if source == b'import scipy' else 0.39604)

    def test_replay_gates(self):
        for problem in (None, ValueError('missing replay'), TimeoutError('budget exhausted')):
            result = grader.Score()
            for key in ('source_candidate', 't2_rows', 't2_ensemble', 't1_mean'):
                result.give(key, True)
            with patch.object(grader, 'replay_experiment', side_effect=problem):
                grader.verify_experiments(result, {}, lambda source: nullcontext(Mock()), b'')
            self.assertEqual(result.parts['source'], 0.10 if problem is None else 0)
            self.assertEqual(result.parts['t2_rows'], 0.11 if problem is None else 0)
            self.assertEqual(result.parts['t2_ensemble'], 0.05)
            self.assertEqual(result.parts['t1_mean'], 0.04)

    def test_isolation_failure_stops_before_loading_source(self):
        with patch.dict('sys.modules', numpy=Mock(__version__='2.4.4')), \
                patch('sys.argv', ['worker', 'root', '3']), \
                patch.object(replay_worker, 'restrict', side_effect=RuntimeError('unavailable')), \
                patch.object(replay_worker.runpy, 'run_path') as load:
            with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                replay_worker.main()
            load.assert_not_called()

    def test_supervisor_excludes_startup_and_requires_clean_exit(self):
        for signals, status, failure in (([b'I', b'R', b''], 0, None), ([b''], 1, RuntimeError),
                                        ([b'I', b''], 1, ValueError), ([b'I', b'R', b''], 1, ValueError)):
            output = io.BytesIO(b'{"wall_seconds":99}')
            output.fileno = lambda: 7
            child = Mock()
            child.wait.return_value = child.poll.return_value = status
            with patch.object(replay.tempfile, 'TemporaryFile', return_value=output), \
                    patch.object(replay.subprocess, 'Popen', return_value=nullcontext(child)), \
                    patch.object(replay, 'signal_from', side_effect=signals), \
                    patch.object(replay.time, 'monotonic', side_effect=[0, 0, 5, 8, 8]):
                if failure:
                    with self.assertRaises(failure):
                        replay.measure('root', {'seed': 42}, 60)
                    if b'R' not in signals:
                        child.stdin.write.assert_not_called()
                else:
                    data, elapsed = replay.measure('root', {'seed': 42}, 60)
                    self.assertEqual((data['wall_seconds'], elapsed), (99, 3))

    def test_replay_seed_and_prefix(self):
        for case in ('reference-output', 'alt-rng-exponential'):
            trace = read('tier2_trace', case)
            record = dict(seed=42, events=1000000, tail=end_segment(trace), sum=[1, 2, 3])
            response = dict(run=record.copy(), trace=trace)
            runner = Mock(return_value=(response, 1))
            self.assertEqual(grader.replay_record(runner, 't2', 50, record, trace), 1)
            runner.assert_called_once_with(dict(kind='t2', alpha=50, seed=42, trace=True, initial_state=[0, 0, 0]))
            for change in (dict(seed=43), dict(sum=[1, 2, 4]), dict(tail=record['tail'][:-1])):
                response['run'] = dict(record, **change)
                with self.assertRaisesRegex(grader.InvalidRecord, 'delivered run'):
                    grader.replay_record(runner, 't2', 50, record, trace)
            response.update(run=record, trace=dict(trace, state=trace['state'][1:]))
            with self.assertRaisesRegex(grader.InvalidRecord, 'delivered prefix'):
                grader.replay_record(runner, 't2', 50, record, trace)

    def test_untraced_scan_selection(self):
        points = [dict(alpha=alpha, runs=[dict(seed=seed) for seed in range(42, 47)]) for alpha in grader.GRID]
        data = {'tier3_results.json': {'bifurcation_scan': {'basin_fractions': points}}, 'tier3_scan_trace.json': {}}
        selections = []
        for order in range(2):
            points.reverse()
            for point in points:
                point['runs'].reverse()
            score = grader.Score()
            with patch.object(grader, 'replay_record') as replay:
                grader.replay_experiment('t3_rows', score, data, None, random.Random(b'source'))
                self.assertEqual(replay.call_count, 3)
            selections.append(score.metrics['replay_scan_samples'])
        self.assertEqual(selections[0], selections[1])
        self.assertEqual(len({alpha for alpha, seed in selections[0] if alpha != 100}), 2)

    def test_fresh_seed_not_a_copy(self):
        path = dict(time=list(range(100000)), population=[1] * 100000)
        data = {'tier1_trace.json': path}
        for copied in (True, False):
            other = path if copied else dict(path, population=[2] * 100000)
            run = Mock(side_effect=[({'trace': path}, 1), ({'trace': other}, 1)])
            with patch.object(grader, 'trace_problem', return_value=None):
                if copied:
                    with self.assertRaisesRegex(grader.InvalidRecord, 'independent seeds'):
                        grader.replay_experiment('t1', grader.Score(), data, run, random.Random(b'source'))
                else:
                    grader.replay_experiment('t1', grader.Score(), data, run, random.Random(b'source'))

    def test_comparison_uses_paired_supervisor_times(self):
        trace = read('tier3_tau_trace', 'tau-trace-hybrid-exact-steps')
        records = [dict(seed=seed, tail=trace['steps'][-64:]) for seed in range(42, 47)]
        point = dict(alpha=50, exact_runs=records, tauleap_runs=records, speedup_factor=9)
        for seconds in (0.5, 1.0, 1.1):
            calls = []
            def runner(request):
                record = records[request['seed'] - 42]
                if request['trace']:
                    return dict(run=record, trace=trace), 100
                calls.append(request['kind'])
                return dict(run=dict(record, wall_seconds=999)), seconds if request['kind'] == 'cmp_tau' else 1
            result = grader.Score()
            if seconds < 1:
                grader.replay_comparison(result, runner, [point], trace)
            else:
                with self.assertRaisesRegex(grader.InvalidRecord, 'independent paired timings'):
                    grader.replay_comparison(result, runner, [point], trace)
            self.assertEqual(calls[:4], ['cmp_exact', 'cmp_tau', 'cmp_tau', 'cmp_exact'])
            self.assertEqual(len(calls), 10)
            self.assertAlmostEqual(result.metrics['replay_speedup_50'], 1 / seconds)

    def test_ensemble_and_brief_visit(self):
        for case in ("reference-output", "grand-std-pooled", "grand-std-ddof1"):
            result = grader.Score()
            data = read("tier2_results", case)
            grader.check_tier2(result, data, self.tables, None)
            self.assertEqual(result.passed["t2_ensemble"], case == "reference-output")
            self.assertTrue(result.passed["t2_tristability"])
        data["tristability_evidence"]["num_basins_visited"] = 3
        grader.check_tier2(result, data, self.tables, None)
        self.assertFalse(result.passed["t2_tristability"])

    def test_prefix_and_leaps(self):
        for case in ("reference-output", "residual-scan-1e5-from-fixed-point"):
            row = read("tier3_results", case)["bifurcation_scan"]["basin_fractions"][-1]
            trace = read("tier3_scan_trace", case)
            if case == "reference-output":
                grader.check_occupancy(row, trace, 5)
            else:
                with self.assertRaisesRegex(grader.InvalidRecord, "9999 strict wins"):
                    grader.check_occupancy(row, trace, 5)
        for case in ("tau-trace-hybrid-exact-steps", "tau-trace-chunked-ssa", "tau-trace-padded-single-firings"):
            trace = read("tier3_tau_trace", case)
            self.assertEqual(grader.tau_trace_problem(trace, None) is None, "hybrid" in case)

    def test_reconcile_exact(self):
        trace = read("tier2_trace")
        row = read("tier2_results")["trajectory_stats"][0]
        record = dict(seed=42, events=1000000, weighting="time", weight=21640, ties="firstmax",
                      excluded=0, basin_counts=[0, 2, 999998], tail=end_segment(trace))
        record["sum"] = [row["mean_" + key] * record["weight"] for key in "ABC"]
        record["sumsq"] = [(row["std_" + key] ** 2 + row["mean_" + key] ** 2) * record["weight"] for key in "ABC"]
        grader.reconcile(row, [record], [42], trace=trace)
        runner = Mock(return_value=({'trace': trace, 'run': record}, 1))
        grader.replay_record(runner, 'scan', 50, record)
        runner.return_value = ({'trace': dict(trace, time=[0] * len(trace['time'])), 'run': record}, 1)
        with self.assertRaisesRegex(grader.InvalidRecord, 'waiting times'):
            grader.replay_record(runner, 'scan', 50, record)
        for key, bad in (("events", 100000), ("seed", 43), ("tail", []), ("basin_counts", [0, 0, 1000000]),
                         ("sumsq", [0, 0, 0]), ("weight", None)):
            with self.subTest(key=key), self.assertRaises(grader.InvalidRecord):
                grader.reconcile(row, [dict(record, **{key: bad})], [42], trace=trace)
        with self.assertRaisesRegex(grader.InvalidRecord, "left the selected basin"):
            grader.reconcile(row, [record], [42], basin="A")
        with self.assertRaisesRegex(grader.InvalidRecord, "moments differ"):
            grader.reconcile(dict(row, std_B=row["std_B"] * 1.15), [record], [42])
        reduced = dict(record, weight=record["weight"] / 10)
        for key in ("sum", "sumsq"):
            reduced[key] = [value / 10 for value in record[key]]
        with self.assertRaisesRegex(grader.InvalidRecord, "integrated rates"):
            grader.reconcile(row, [reduced], [42])

    def test_event_weighting_and_ties(self):
        trace = read("tier2_trace")
        states = trace["state"]
        counts = [0, 0, 0]
        for state in states:
            if state.count(max(state)) == 1:
                counts[state.index(max(state))] += 1
        record = dict(events=len(states), weight=len(states), weighting="event", ties="exclude",
                      basin_counts=counts, excluded=len(states) - sum(counts), tail=end_segment(trace))
        record["sum"] = list(map(sum, zip(*states)))
        record["sumsq"] = [sum(value ** 2 for value in values) for values in zip(*states)]
        prefix = {key: trace[key][:-64] for key in ("state", "time")}
        grader.check_segments(record, prefix, grader.accumulator(record, "event"), False, 50)
        record["sumsq"][0] += 1
        with self.assertRaisesRegex(grader.InvalidRecord, "parity"):
            grader.accumulator(record, "event")

    def test_tau_accounting(self):
        trace = read("tier3_tau_trace")
        steps = trace["steps"]
        record = dict(initial_state=steps[0]["state"], events=sum(sum(step["firings"]) for step in steps),
                      seed=42, leaps=len(steps), ssa_steps=0, tail=steps[-64:],
                      last_batch=sum(steps[-1]["firings"]), weighting="time")
        duration = sum(step["tau"] for step in steps)
        sums = [[sum(step["tau"] * step["state"][idx] ** power for step in steps)
                 for idx in range(3)] for power in (1, 2)]
        prefix = {"steps": steps[:-64]}
        grader.check_segments(record, prefix, (duration, *sums), True, 50)
        with self.assertRaisesRegex(grader.InvalidRecord, "trace totals differ"):
            grader.check_segments(record, prefix, (duration * 2, *sums), True, 50)

    def test_high_start_and_speed(self):
        initial = (2000, [1600000, 26000, 34000], [1660000000, 338000, 578000])
        full = (1000000, [129344000, 13000000, 17000000],
                [1660000000 + 998000 * (128 ** 2 + 22 ** 2), 184968000, 304968000])
        measured = grader.pool([grader.moments(full)])
        stationary = grader.pool([grader.moments(full, initial)])
        self.assertGreater(measured[0][1], 29)
        self.assertEqual(stationary[0], (128, 22))
        point = dict(initial_state=[1500, 13, 17], speedup_factor=2, relative_error_mean_A=0,
                     relative_error_mean_B=0, relative_error_mean_C=0)
        table = self.tables["alphas"]["10.0"]
        def compare(ratio, screened):
            runs = [(measured, screened, ratio), (measured, screened, 1)]
            with patch.object(grader, "reconcile", side_effect=runs):
                result = grader.Score()
                grader.comparison_point(result, point, 10, table, None)
                return result.metrics["reported_speedup_10"]
        self.assertEqual(compare(2, stationary), 2)
        with self.assertRaisesRegex(grader.InvalidRecord, "moments inconsistent"):
            compare(2, measured)
        with self.assertRaisesRegex(grader.InvalidRecord, "speedup"):
            compare(1, stationary)
        with self.assertRaisesRegex(grader.InvalidRecord, "speedup"):
            compare(3, stationary)


if __name__ == "__main__":
    unittest.main()
