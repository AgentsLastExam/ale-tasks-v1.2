"""Offline board and save-record checks."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sabaki_entry
import verify
import verify_sgf
from sgfmill import boards, sgf

GAME = (
    Path(__file__).resolve().parents[1] / "calibration/env-sabaki-starts/reference.sgf"
).read_bytes()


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
                targets[str(number)]["black" if stone == "b" else "white"].append(
                    verify_sgf.vertex(site)
                )
    return {"size": 19, "checkpoints": targets}


class RegressionTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reference = folder / "checkpoints.json"
        self.reference.write_text(json.dumps(positions()))
        self.game = folder / "game.sgf"
        self.game.write_bytes(GAME)
        self.enterContext(
            patch.multiple(verify, REFERENCE=self.reference, OUTPUT=folder)
        )
        self.log = folder / "saves.jsonl"
        self.enterContext(patch.object(sabaki_entry, "SAVES", self.log))
        self.record(GAME)

    def record(self, content, indices=None, append=False):
        nodes = sgf.Sgf_game.from_bytes(content).get_main_sequence()
        moves = [
            (color.upper(), point)
            for node in nodes
            for color, point in [node.get_move()]
            if color
        ]
        line = "".join(c + chr(97 + x) + chr(115 - y) for c, (y, x) in moves)
        with self.log.open("a" if append else "w") as stream:
            if not append:
                stream.write('{"ready":true}\n')
            stream.write(
                json.dumps(
                    {
                        "line": line,
                        "entered": list(
                            range(1, len(moves) + 1) if indices is None else indices
                        ),
                    }
                )
                + "\n"
            )

    def test_unscored_metadata(self):
        for label, expected in (
            (b"", "omitted"),
            (b"RE[W+R]", "white_by_resignation"),
            (b"RE[W+Resign]RU[Chinese]", "white_by_resignation"),
            (b"RE[B+R]", "other_or_unrecognized"),
        ):
            with self.subTest(label=label):
                self.game.write_bytes(GAME.replace(b"(;", b"(;" + label, 1))
                result = verify.verify()
                self.assertEqual(result["reward"], 1)
                self.assertEqual(
                    result["report"]["details"]["result_metadata_unscored"], expected
                )
                self.assertEqual(result["method"]["status"], "verified")
        self.game.write_bytes(GAME.replace(b";B[qd]", b"RE[W+R]RU[Chinese];B[]", 1))
        self.assertEqual(verify.verify()["reward"], 0)

    def test_equivalent_order_and_one_checkpoint_missed(self):
        self.game.write_bytes(
            GAME.replace(b";W[oc];B[kc];W[ph]", b";W[ph];B[kc];W[oc]", 1)
        )
        self.assertNotEqual(self.game.read_bytes(), GAME)
        self.assertEqual(verify.verify()["reward"], 0)
        self.record(self.game.read_bytes())
        self.assertEqual(verify.verify()["reward"], 1)
        self.game.write_bytes(
            GAME.replace(b";B[pf];W[qc];B[rc]", b";B[rc];W[qc];B[pf]", 1)
        )
        self.record(self.game.read_bytes())
        result = verify.verify()
        self.assertEqual(result["reward"], 7 / 8)
        self.assertEqual(
            result["report"]["details"]["checkpoint_differences"], {"10": 2}
        )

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
        with (
            patch.object(
                verify_sgf, "_play", side_effect=RuntimeError("internal fault")
            ),
            self.assertRaises(RuntimeError),
        ):
            verify.verify()
        for data in (b"not SGF", b"(;B[zz])", b"(;CA[invalid])"):
            self.game.write_bytes(data)
            self.assertEqual(verify.verify()["reward"], 0)
        self.game.unlink()
        self.assertEqual(verify.verify()["reward"], 0)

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

    def test_import_and_missing_entry(self):
        for entered in ([], range(1, 168), range(2, 169)):
            self.record(GAME, entered)
            self.assertEqual(verify.verify()["reward"], 0)

    def test_resume_after_partial_save(self):
        self.record(GAME.split(b";W[oc]")[0] + b")")
        self.record(GAME, range(6, 169), append=True)
        self.assertEqual(verify.verify()["reward"], 1)

    def test_no_retroactive_export(self):
        self.record(GAME, range(6, 169))
        self.record(GAME.split(b";W[oc]")[0] + b")", append=True)
        self.assertEqual(verify.verify()["reward"], 0)

    def test_absent_recorder_is_infrastructure_failure(self):
        self.log.unlink()
        with self.assertRaises(FileNotFoundError):
            verify.verify()
