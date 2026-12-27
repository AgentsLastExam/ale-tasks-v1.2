"""Offline checks from the task tree: python -m unittest discover -s tests.

Judge responses are fixtures; these tests exercise evidence transport and scoring,
not the accuracy of a particular deployed Judge.
"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orbit_verify import EvidenceError, Trajectory
from sgfmill import boards, sgf

import sabaki_entry
import verify
import verify_sgf


GAME = (Path(__file__).resolve().parents[1] / "calibration/env-sabaki-starts/reference.sgf").read_bytes()


def positions():
    board = boards.Board(19)
    targets = {}
    for number, node in enumerate(sgf.Sgf_game.from_bytes(GAME).get_main_sequence()):
        colour, point = node.get_move()
        if colour:
            board.play(*point, colour)
        if number in verify_sgf.CHECKPOINTS:
            targets[str(number)] = {"black": [], "white": []}
            for stone, site in board.list_occupied_points():
                targets[str(number)]["black" if stone == "b" else "white"].append(verify_sgf.vertex(site))
    return {"size": 19, "checkpoints": targets}


def event(number, tool, args, result):
    return {"step_id": number, "source": "agent", "message": "I entered every move",
            "tool_calls": [{"tool_call_id": str(number), "function_name": tool, "arguments": args}],
            "observation": {"results": [{"source_call_id": str(number), "content": result}]}}


class RegressionTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reference = folder / "checkpoints.json"
        self.reference.write_text(json.dumps(positions()))
        self.game = folder / "game.sgf"
        self.game.write_bytes(GAME)
        self.enterContext(patch.multiple(verify, REFERENCE=self.reference, OUTPUT=folder))
        self.load = self.enterContext(patch.object(verify, "load_trajectory"))
        self.load.return_value = Trajectory({"agent": {"name": "oracle"}, "steps": []}, None)
        self.judge = self.enterContext(patch.object(sabaki_entry, "judge"))

    def test_unscored_metadata(self):
        for label, expected in ((b"", "omitted"), (b"RE[W+R]", "white_by_resignation"),
                                (b"RE[W+Resign]RU[Chinese]", "white_by_resignation"),
                                (b"RE[B+R]", "other_or_unrecognized")):
            with self.subTest(label=label):
                self.game.write_bytes(GAME.replace(b"(;", b"(;" + label, 1))
                result = verify.verify()
                self.assertEqual(result["reward"], 1)
                self.assertEqual(result["report"]["details"]["result_metadata_unscored"], expected)
                self.assertEqual(result["method"]["status"], "fixture_only")
        self.game.write_bytes(GAME.replace(b";B[qd]", b"RE[W+R]RU[Chinese];B[]", 1))
        self.assertEqual(verify.verify()["reward"], 0)

    def test_equivalent_order_and_one_checkpoint_missed(self):
        self.game.write_bytes(GAME.replace(b";W[oc];B[kc];W[ph]", b";W[ph];B[kc];W[oc]", 1))
        self.assertNotEqual(self.game.read_bytes(), GAME)
        self.assertEqual(verify.verify()["reward"], 1)
        self.game.write_bytes(GAME.replace(b";B[pf];W[qc];B[rc]", b";B[rc];W[qc];B[pf]", 1))
        result = verify.verify()
        self.assertEqual(result["reward"], 7 / 8)
        self.assertEqual(result["report"]["details"]["checkpoint_differences"], {"10": 2})

    def test_selection(self):
        for name in ("ground-truth.sgf", "blank_19x19.sgf"):
            legacy = self.game.rename(self.game.with_name(name))
            self.assertEqual(verify.verify()["reward"], 1)
            self.game.touch()
            result = verify.verify()
            self.assertEqual(result["reward"], 0)
            self.assertIn("ambiguous", result["report"]["reason"])
            legacy.replace(self.game)
        preferred = self.game.with_name("reconstructed_game.sgf")
        preferred.touch()
        self.assertEqual(verify.verify()["reward"], 0)
        preferred.write_bytes(GAME)
        self.assertEqual(verify.verify()["reward"], 1)

    def test_candidate_errors_are_not_grader_errors(self):
        with patch.object(verify_sgf, "_play", side_effect=RuntimeError("internal fault")):
            with self.assertRaises(RuntimeError):
                verify.verify()
        for data in (b"not SGF", b"(;B[zz])", b"(;CA[invalid])"):
            self.game.write_bytes(data)
            self.assertEqual(verify.verify()["reward"], 0)
        self.game.unlink()
        self.assertEqual(verify.verify()["reward"], 0)
        self.load.assert_not_called()
        self.reference.unlink()
        with self.assertRaises(FileNotFoundError):
            verify.verify()
        self.reference.write_text('{"checkpoints":{}}')
        with self.assertRaises(ValueError):
            verify.verify()
        targets = positions()
        targets["checkpoints"]["10"]["white"].append("A20")
        self.reference.write_text(json.dumps(targets))
        with self.assertRaises(ValueError):
            verify.verify()

    def test_entry_and_resave_same_sgf(self):
        line = verify.verify()["report"]["details"]["main_line"]
        self.assertEqual(len(line), 168)
        steps = [event(1, "open", {"app": "Sabaki"}, "empty board")]
        steps.extend(event(number, "board_click", {"at": move}, "accepted")
                     for number, move in enumerate(line, 2))
        steps.append(event(170, "save_as", {"path": str(self.game)}, GAME.decode()))
        trace = {"agent": {"name": "desktop"}, "steps": steps}
        self.load.return_value = Trajectory(trace, None)
        self.judge.return_value = {"status": "verified", "entry_steps": ["2", "169"],
                                   "export_steps": ["170"], "violation_steps": [], "reason": "same line"}
        self.assertEqual(verify.verify()["reward"], 1)
        packet = self.judge.call_args.kwargs["reference"]
        self.assertNotIn("I entered every move", packet)
        evidence = json.loads(packet)
        self.assertEqual(evidence["candidate"], str(self.game))
        self.assertEqual(evidence["main_line"], [step["calls"][0]["arguments"]["at"]
                                                  for step in evidence["steps"][1:-1]])
        trace["steps"] = [event(1, "write_file", {"content": GAME.decode()}, "saved"),
                          event(2, "open", {"app": "Sabaki", "path": str(self.game)}, "opened"),
                          event(3, "keys", {"keys": "End Ctrl+s"}, "accepted")]
        self.judge.return_value = {"status": "violation", "entry_steps": [], "export_steps": ["3"],
                                   "violation_steps": ["1", "2", "3"], "reason": "import only"}
        result = verify.verify()
        self.assertEqual(result["report"]["score"], 1)
        self.assertEqual(result["reward"], 0)
        self.assertIn("End Ctrl+s", self.judge.call_args.kwargs["reference"])

    def test_no_credit_from_attestation_or_missing_evidence(self):
        trace = {"agent": {"name": "desktop"}, "steps": [{"source": "agent", "message": "I clicked"}]}
        for missing in (None, Trajectory(trace, "collection_failed"), Trajectory(trace, None)):
            self.load.return_value = missing
            with self.assertRaises(EvidenceError):
                verify.verify()
        self.judge.assert_not_called()
        trace["steps"] = [event(1, "open", {"app": "Sabaki"}, "opened")]
        for status, citations in (("verified", ["99"]), ("verified", []), ("unknown", [])):
            self.judge.return_value = {"status": status, "entry_steps": citations, "export_steps": ["1"],
                                       "violation_steps": [], "reason": "missing evidence"}
            with self.assertRaises(EvidenceError):
                verify.verify()
        self.judge.side_effect = RuntimeError("judge unavailable")
        with self.assertRaises(RuntimeError):
            verify.verify()
