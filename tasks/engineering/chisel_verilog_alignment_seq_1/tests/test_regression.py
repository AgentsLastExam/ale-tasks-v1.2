"""Offline verifier boundary tests; synthetic tool responses, no HDL tools or task assets."""

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import evidence
import verify


SUCCESS = "Induction step proven: SUCCESS!"
REFUTED = "SAT temporal induction proof finished - model found for base case: FAIL!"


class VerifierTests(unittest.TestCase):
    def setUp(self):
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture = work / "input.fir"
        fixture.write_bytes(b"test fixture")
        self.enterContext(patch.object(evidence, "FIR", fixture))
        self.enterContext(patch.object(evidence, "FIR_SHA256", hashlib.sha256(fixture.read_bytes()).hexdigest()))
        self.enterContext(patch.object(verify, "OUTPUT", work / "answer.json"))
        self.enterContext(patch.object(subprocess, "run", side_effect=self.respond))
        self.expected = {"Fifo.scala:1:1", "Fifo.scala:3:2"}
        self.answer = {
            "target_signal": verify.TARGET_SIGNAL,
            "target_location_in_optimized_sv": verify.TARGET_LOCATION,
            "chisel_sources": sorted(self.expected),
            "evidence": [{"firtool_options": ["--disable-opt"], "module": "DoubleBuffer", "wire": "match"}],
        }
        self.emission = ("module DoubleBuffer(input [1:0] stateReg);\n"
                         "  wire match;\n  assign match = 2'h2 == stateReg; // @[Fifo.scala:1:1, :3:2]\n"
                         "endmodule\n")
        self.log = SUCCESS
        self.failure = None
        self.timeout_tool = None

    def respond(self, args, **kwargs):
        tool = args[0]
        if tool == self.timeout_tool:
            raise subprocess.TimeoutExpired(args, kwargs["timeout"])
        if tool == evidence.FIRTOOL:
            if self.emission is not None:
                Path(args[-1]).write_text(self.emission)
        elif tool == evidence.YOSYS:
            if self.log is not None:
                log_path = args[-1].split("tee -o ", 1)[1].split(" sat ", 1)[0]
                Path(log_path).write_text(self.log)
        else:
            self.fail("unexpected tool")
        if self.failure and tool == self.failure[0]:
            return subprocess.CompletedProcess(args, self.failure[1], "", self.failure[2])
        return subprocess.CompletedProcess(args, 0, "", "")

    def score(self):
        return verify.score(json.dumps(self.answer).encode(), self.expected)

    def test_json_constants(self):
        self.answer["extra"] = ["NaN", "Infinity", "-Infinity", 1.5]
        self.assertEqual(self.score()[0], 1)
        for container in (self.answer, self.answer["evidence"][0]):
            for value in (float("nan"), float("inf"), float("-inf")):
                container["extra"] = [value]
                reward, details = self.score()
                self.assertEqual(reward, 0)
                self.assertIn("not a JSON number", details["reason"])
            del container["extra"]

    def test_byte_limit(self):
        data = json.dumps(self.answer).encode("utf-8-sig").ljust(1_048_576)
        verify.OUTPUT.write_bytes(data)
        self.assertEqual(verify.score(verify.read_deliverable()[0], self.expected)[0], 1)
        verify.OUTPUT.write_bytes(data + b" ")
        self.assertIsNone(verify.read_deliverable()[0])

    def test_reference_discrepancy_requires_full_proof_and_coverage(self):
        self.answer["chisel_sources"].append("Fifo.scala:8:9")
        self.assertEqual(self.score()[0], 0)
        self.emission = self.emission.replace(":3:2]", ":3:2, :8:9]")
        with self.assertRaisesRegex(RuntimeError, "outside the reference"):
            self.score()
        self.log = REFUTED
        self.assertEqual(self.score()[0], 0)
        self.answer["chisel_sources"].pop(0)
        self.assertEqual(self.score()[1]["missing"], ["Fifo.scala:1:1"])

    def test_proof_outcomes(self):
        self.assertEqual(self.score()[0], 1)
        self.log = REFUTED
        reward, details = self.score()
        self.assertEqual(reward, 0)
        self.assertIn("counterexample", details["reason"])
        for self.log in (None, "", "Reached maximum number of time steps -> proof failed.", SUCCESS + REFUTED):
            with self.assertRaisesRegex(RuntimeError, "no conclusive result"):
                self.score()
        self.failure = evidence.YOSYS, 1, "tool failure"
        self.log = SUCCESS
        with self.assertRaisesRegex(RuntimeError, "Yosys exited"):
            self.score()

    def test_emission_outcomes(self):
        for self.emission in (None, ""):
            with self.assertRaisesRegex(RuntimeError, "did not produce"):
                self.score()
        for code, message in ((-9, ""), (1, "disk full"), (1, "for the -o option: failure")):
            self.failure = evidence.FIRTOOL, code, message
            with self.assertRaisesRegex(RuntimeError, "firtool exited"):
                self.score()
        self.failure = evidence.FIRTOOL, 1, "firtool: for the --disable-opt option: invalid combination"
        self.assertEqual(self.score()[0], 0)

    def test_timeouts(self):
        for self.timeout_tool in (evidence.FIRTOOL, evidence.YOSYS):
            with self.assertRaisesRegex(RuntimeError, "timed out"):
                self.score()

    def test_invalid_witness(self):
        entry = self.answer["evidence"][0]
        entry["wire"] = "absent"
        self.assertEqual(self.score()[0], 0)
        entry["firtool_options"] = ["--preserve-values=all"]
        self.assertIn("must contain --disable-opt", self.score()[1]["reason"])


if __name__ == "__main__":
    unittest.main()
