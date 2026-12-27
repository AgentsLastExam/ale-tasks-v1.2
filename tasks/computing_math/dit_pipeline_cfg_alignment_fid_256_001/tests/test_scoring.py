"""Offline record-level calibration. Run with python -B test_scoring.py; needs only NumPy."""

import unittest

import numpy as np

import verify


def fixture(run, variant="v11", layout="single"):
    batch = len(run["labels"])
    values = np.arange(1, batch + 1, dtype=np.float32)
    if variant == "full" and run["scheduler"] == "euler":
        values += 5
    images = np.broadcast_to(values[:, None, None, None] / 11, (batch, 8, 8, 3)).copy()
    if layout == "first":
        values = np.concatenate([values, -values])
    elif layout == "last":
        values = np.concatenate([-values, values])
    elif layout in ("even", "odd"):
        pairs = [values, -values] if layout == "even" else [-values, values]
        values = np.column_stack(pairs).ravel()
    latent = np.broadcast_to(values[:, None, None, None], (len(values), 4, 8, 8)).copy()
    arrays = dict(error=np.array(""), n_steps=run["steps"], n_decodes=1, decode0_ok=True,
                  decode0=latent, images=images)
    for index in range(run["steps"]):
        output = latent + index
        if run["scheduler"].startswith("ddpm_learned"):
            output = np.concatenate([output, output / 10], axis=1)
        arrays[f"step{index}_ok"] = True
        arrays[f"step{index}_t"] = 10 - index
        arrays[f"step{index}_sample"] = latent - index
        arrays[f"step{index}_model_output"] = output
    return arrays


class ScoringTest(unittest.TestCase):
    def setUp(self):
        self.runs = {name: dict(name=name, scheduler=kind, labels=[1, 7, 3], steps=3)
                     for name, (kind, _, _) in verify.SUBRUNS.items()}
        self.expected = {(name, variant): verify.reference_trace(fixture(run, variant, "first"), run, variant)
                         for name, run in self.runs.items() for variant in verify.REFERENCES}

    def grade(self, change=None, variant="v11", layout="single"):
        outcomes = {}
        for name, run in self.runs.items():
            arrays = fixture(run, variant, layout)
            if change:
                change(name, arrays)
            outcomes[name] = verify.records(arrays, len(run["labels"]))
        return verify.score(self.runs, outcomes, self.expected)

    def test_equivalent_batches_and_byte_images(self):
        def convert(name, arrays):
            arrays["images"] = (255 * arrays["images"]).astype(np.uint8)
        for variant in verify.REFERENCES:
            for layout in ("single", "first", "last", "even", "odd"):
                with self.subTest(variant=variant, layout=layout):
                    self.assertEqual(self.grade(convert, variant, layout)["reward"], 1)

    def test_two_labels_and_separate_decodes(self):
        run = dict(self.runs["three_ddpm_learned_range"], labels=[4, 2])
        reference = verify.reference_trace(fixture(run), run, "v11")
        arrays = fixture(run, layout="odd")
        arrays.update(n_decodes=2, decode0=arrays["decode0"][1:2],
                      decode1_ok=True, decode1=arrays["decode0"][3:4])
        trace, error = verify.records(arrays, 2)
        self.assertIsNone(error)
        self.assertIsNone(verify.compare(trace, reference, 2)[0])

    def test_bad_caller_images_despite_correct_doubled_decode(self):
        for transform in (lambda pixels: None, lambda pixels: np.repeat(pixels, 2, axis=0),
                          lambda pixels: pixels[::-1], lambda pixels: pixels[:, :-1],
                          lambda pixels: pixels * np.nan, lambda pixels: pixels + 2 / 255,
                          lambda pixels: np.ones_like(pixels)):
            def change(name, arrays):
                arrays["images"] = transform(arrays["images"])
            result = self.grade(change, layout="even")
            self.assertEqual(result["reward"], 0)
            self.assertIn("images", result["items"]["cfg_3_channels"]["runs"]["three_ddpm_learned_range"])

    def test_bad_internal_order_despite_correct_images(self):
        def switch(name, arrays):
            arrays["step1_sample"] = np.roll(arrays["step1_sample"], 1, axis=0)

        def reverse(name, arrays):
            arrays["decode0"] = arrays["decode0"][::-1]
        for change in (switch, reverse):
            self.assertEqual(self.grade(change, layout="odd")["reward"], 0)

    def test_unguided_variance_only(self):
        name = "off_ddpm_learned_range"
        runs, _ = verify.draw_runs()
        self.assertEqual((runs[name]["scheduler"], runs[name]["guidance"]), ("ddpm_learned_range", 1.0))

        def drop_variance(scenario, arrays):
            if scenario == name:
                arrays["step0_model_output"] = arrays["step0_model_output"][:, :4]
        for variant in verify.REFERENCES:
            result = self.grade(drop_variance, variant)
            self.assertEqual(result["reward"], 0.8)
            self.assertIn("model_output shape", result["items"]["variance_routing"]["runs"][name])
            arrays = fixture(self.runs[name], variant)
            drop_variance(name, arrays)
            with self.assertRaises(RuntimeError):
                verify.reference_trace(arrays, self.runs[name], variant)

    def test_failed_joint_scenarios(self):
        def bad_state(name, arrays):
            if name.endswith("_euler"):
                arrays["step0_sample"] *= 0.25

        def mix_labels(name, arrays):
            if name.startswith("off_"):
                arrays["step0_model_output"] = arrays["step0_model_output"][::-1]
        result = self.grade(bad_state)
        self.assertEqual(result["reward"], 0.6)
        joint = result["items"]["cfg_all_channels_and_guidance_off"]
        self.assertEqual((joint["scenarios_passed"], joint["scenarios_total"]), (2, 4))
        self.assertIn("sample differs", joint["runs"]["all_euler"])
        self.assertEqual(self.grade(mix_labels)["reward"], 0.6)

    def test_no_cross_reference_image_match(self):
        def change(name, arrays):
            if name == "three_euler":
                arrays["images"] = fixture(self.runs[name], "full")["images"]
        self.assertEqual(self.grade(change)["reward"], 0.8)

    def test_default_pair_compares_selected_records_and_images(self):
        def rearrange(name, arrays):
            if name == "default_omitted":
                arrays.update(fixture(self.runs[name], layout="odd"))

        def disagree(name, arrays):
            if name.startswith("default_"):
                arrays["images"] += 0.003 if name == "default_omitted" else -0.003
        self.assertEqual(self.grade(rearrange)["reward"], 1)
        result = self.grade(disagree)
        self.assertEqual(result["reward"], 0.8)
        self.assertEqual(result["items"]["default_flag_false"]["scenarios_passed"], 2)

    def test_matching_wrong_defaults_still_fail(self):
        def wrong_fourth_channel(name, arrays):
            if name.startswith("default_"):
                arrays["step0_model_output"][:, 3] += 1

        result = self.grade(wrong_fourth_channel)
        self.assertEqual(result["reward"], 0.8)
        self.assertEqual(result["items"]["default_flag_false"]["scenarios_passed"], 0)


if __name__ == "__main__":
    unittest.main()
