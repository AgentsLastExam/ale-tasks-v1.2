"""Offline verifier integration tests. No R, isolation, model or asset access."""

import io
import json
import random
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

import score_outputs as scorer
import verify


def figure(altered=False, variant="correct"):
    image = Image.new("RGB", (480, 320), "white")
    draw = ImageDraw.Draw(image)
    if variant != "no_axes":
        draw.line([(60, 50), (60, 250), (420, 250)], "black", 2)
        for point, text in [((15, 20), "Overall survival"), ((205, 288), "Time (days)"),
                            ((55, 255), "0"), ((229, 255), "365"), ((410, 255), "730"),
                            ((37, 245), "0"), ((29, 145), "0.5"), ((37, 45), "1")]:
            draw.text(point, text, "black")
    if variant == "pooled":
        draw.line([(60, 50), (240, 50), (240, 100), (420, 100)], "purple", 3)
    else:
        for label, color, level, position in [("low", "blue", 150 if altered else 50, 200),
                                               ("high", "red", 50 if altered else 150, 310)]:
            key = ({"red": "blue", "blue": "red"}[color] if variant == "swapped" else color)
            draw.line([(position, 22), (position + 18, 22)], key, 3)
            draw.text((position + 24, 15), "KRAS " + label, "black")
            draw.line([(60, 50), (240, 50), (240, level), (420, level)], color, 3)
    if variant == "noise":
        image = Image.frombytes("RGB", image.size, random.Random(7).randbytes(480 * 320 * 3))
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def fixture_judge(kind, name, *, files, prompt, output_schema):
    """Read swatches and plateaus in this fixture only; not a test of live judge accuracy."""
    assert kind == "llm" and name in ("km_submitted", "km_regenerated")
    assert output_schema == verify.PLOT_SCHEMA
    expected = json.loads(prompt.split("Reference pairs by KRAS group: ")[1])
    with Image.open(files[0]) as image:
        keys = {group: image.getpixel((position, 22)) for group, position in [("low", 210), ("high", 320)]}
        checks = {"axes": image.getpixel((60, 180)) == (0, 0, 0), "strata": keys["low"] != keys["high"]}
        for group, color in keys.items():
            level = round(250 - 200 * expected[group][0][1])
            checks[group + "_match"] = color != (255, 255, 255) and color == image.getpixel((360, level))
    return {key: {"passes": value, "evidence": f"fixture {key}: {value}"} for key, value in checks.items()}


def cohort(altered):
    rows = [','.join(scorer.REQUIRED_COLUMNS)]
    for group in ("high", "low"):
        for day in (365, 730):
            event = int(day == 365 and group == ("low" if altered else "high"))
            rows.append(f"{group}{day},TCGA-00-1111-01A,selected,2,{group},{day},{event},60,I,early")
    return "\n".join(rows).encode()


class Verification(unittest.TestCase):
    def exercise(self, initial="correct", regenerated="correct", parse_code=0, exit_code=0,
                 missing=None, assess=fixture_judge):
        submitted = {"analysis.R": b"placeholder", "cohort.csv": cohort(False),
                     "cox_results.json": b"{}", "km_plot.png": figure(False, initial)}
        altered = {"cohort.csv": cohort(True), "cox_results.json": b"{}",
                   "km_plot.png": figure(regenerated != "stale", regenerated)}
        if missing:
            altered.pop(missing)
        reads = [(files[name], None) if name in files else (None, "missing")
                 for files, names in [(submitted, verify.FILES), (altered, verify.FILES[:3])] for name in names]
        self.write = Mock()
        self.assess = Mock(side_effect=assess)
        self.run_script = Mock(side_effect=[SimpleNamespace(exit_code=parse_code, timed_out=False, log_tail=""),
                                            SimpleNamespace(exit_code=exit_code, timed_out=exit_code is None)])
        references = [(scorer.parse_cohort(cohort(altered)), None) for altered in (False, True)]
        with patch.multiple(verify, _check_verifier_paths=Mock(), _reference=Mock(side_effect=references),
                            _prepare_rerun=Mock(), _alter_snapshot=Mock(return_value={}),
                            isolation=SimpleNamespace(account=Mock(), evidence=lambda: {}),
                            _summary=lambda run, prefix: {"rerun_exit_code": run.exit_code},
                            _run=self.run_script, _read=Mock(side_effect=reads), write=self.write, judge=self.assess), \
                patch.object(scorer, "check_results", return_value=scorer.ResultsCheck()):
            verify.main()
        return self.write.call_args.args[0]

    def test_initial_gate(self):
        for variant in ("pooled", "swapped", "no_axes", "noise"):
            with self.subTest(variant=variant):
                result = self.exercise(initial=variant)
                self.assertEqual(result["reward"], 0)
                self.assertEqual(result["submitted"]["plot_passed"], 0)
                self.run_script.assert_not_called()
                self.assertEqual(self.assess.call_count, int(variant != "noise"))

    def test_regeneration(self):
        result = self.exercise()
        self.assertEqual(result["raw_reward"], 1)
        self.assertEqual(result["rerun_clean_and_gates_passed"], 1)
        self.assertEqual([call.args[1] for call in self.assess.call_args_list], ["km_submitted", "km_regenerated"])
        for variant in ("stale", "swapped", "pooled", "noise"):
            with self.subTest(variant=variant):
                result = self.exercise(regenerated=variant)
                self.assertEqual(result["raw_reward"], 0.9625)
                self.assertEqual(result["rerun_plot_valid"], 0)
        for missing in verify.FILES[:3]:
            self.assertEqual(self.exercise(missing=missing)["raw_reward"], 0.9625)

    def test_failed_rerun(self):
        for code in (3, None):
            result = self.exercise(exit_code=code)
            self.assertEqual(result["raw_reward"], 0.925)
            self.assertEqual(result["rerun_clean_and_gates_passed"], 0)
            self.assertEqual(self.assess.call_count, 1)
        self.assertEqual(self.exercise(parse_code=2)["raw_reward"], 0.875)

    def test_infrastructure_failure_does_not_write(self):
        for options in ({"assess": RuntimeError("judge unavailable")}, {"parse_code": 127},
                        {"assess": lambda *args, **kwargs: {}}):
            with self.assertRaises((RuntimeError, KeyError)):
                self.exercise(**options)
            self.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
