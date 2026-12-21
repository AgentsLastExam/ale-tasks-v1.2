#!/usr/bin/env python3
"""Score a candidate SGF for go_game_reconstruction_1.

The instruction gives the board after moves 10, 25, 50, 75, 100, 125, 150 and 168, the first
five moves, the move count (168, no passes) and Chinese rules. A game that fails any gate
scores 0.0; otherwise each of those eight positions it reaches earns 1/8, as v1.1 scored its
eight checkpoints against the reference game:

  single_game     the file holds exactly one SGF game
  go_19x19        GM is absent or 1, and the board is 19x19 (SZ absent or 19)
  no_setup        no AB/AW/AE property on any node of the main line
  move_count      the main line (first child at every node) has exactly 168 move nodes
  no_passes       no move is a pass
  alternation     Black first, then strictly alternating colours
  opening         moves 1-5 are B R16, W Q4, B C16, W C4, B E17
  legal           every move is legal under Chinese rules: empty point, captures
                  applied, no suicide, positional superko (no whole-board repetition)

Checkpoints: the board after move N equals checkpoints.json's position N, for N in
CHECKPOINTS.

Gates are evaluated independently where the data allows; `None` means not evaluated.
Only sgfmill is needed (for parsing); the replay is this file's own.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from sgfmill import sgf, sgf_grammar

TOTAL_MOVES = 168
SIZE = 19
COLUMNS = "ABCDEFGHJKLMNOPQRST"  # Go column letters, no I
OPENING = [("b", "R16"), ("w", "Q4"), ("b", "C16"), ("w", "C4"), ("b", "E17")]
SETUP_PROPERTIES = ("AB", "AW", "AE")
GATES = ["single_game", "go_19x19", "no_setup", "move_count", "no_passes", "alternation",
         "opening", "legal"]
CHECKPOINTS = (10, 25, 50, 75, 100, 125, 150, 168)


def vertex(point: tuple[int, int]) -> str:
    """sgfmill (row, col), row 0 at the bottom -> 'R16'."""
    row, col = point
    return f"{COLUMNS[col]}{row + 1}"


def parse_vertex(text: str) -> tuple[int, int]:
    return (int(text[1:]) - 1, COLUMNS.index(text[0].upper()))


class IllegalMove(Exception):
    pass


def _neighbours(point):
    row, col = point
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        r, c = row + dr, col + dc
        if 0 <= r < SIZE and 0 <= c < SIZE:
            yield (r, c)


def _group(board, point):
    colour = board[point]
    stones, liberties, stack = {point}, set(), [point]
    while stack:
        here = stack.pop()
        for n in _neighbours(here):
            other = board.get(n)
            if other is None:
                liberties.add(n)
            elif other == colour and n not in stones:
                stones.add(n)
                stack.append(n)
    return stones, liberties


def _play(board, colour, point, seen):
    """Apply one move to `board` ({point: 'b'|'w'}) or raise IllegalMove."""
    if point in board:
        raise IllegalMove("point is occupied")
    board[point] = colour
    opponent = "w" if colour == "b" else "b"
    captured = set()
    for n in _neighbours(point):
        if board.get(n) == opponent and n not in captured:
            stones, liberties = _group(board, n)
            if not liberties:
                captured |= stones
    for stone in captured:
        del board[stone]
    if not _group(board, point)[1]:
        raise IllegalMove("suicide")
    position = frozenset(board.items())
    if position in seen:
        raise IllegalMove("repeats an earlier whole-board position (superko)")
    seen.add(position)


def _position(data: dict) -> dict[tuple[int, int], str]:
    expected = {}
    for colour in ("black", "white"):
        if not isinstance(data[colour], list):
            raise ValueError(f"expected a list of {colour} stones")
        for name in data[colour]:
            point = parse_vertex(name)
            if not 0 <= point[0] < SIZE or point in expected:
                raise ValueError(f"invalid or duplicate reference point: {name}")
            expected[point] = colour[0]
    return expected


def load_checkpoints(path: Path) -> dict[int, dict[tuple[int, int], str]]:
    data = json.loads(Path(path).read_text())
    if data.get("size", SIZE) != SIZE:
        raise ValueError("expected positions must be 19x19")
    checkpoints = {int(n): _position(position) for n, position in data["checkpoints"].items()}
    if sorted(checkpoints) != list(CHECKPOINTS):
        raise ValueError(f"checkpoints.json must hold positions {CHECKPOINTS}")
    return checkpoints


def _result(candidate, gates, reason, details, matched=()):
    passed = all(gates[g] is True for g in GATES)
    score = len(matched) / len(CHECKPOINTS) if passed else 0.0
    if passed:
        reason = f"{len(matched)}/{len(CHECKPOINTS)} positions reached"
    return {
        "candidate_path": str(candidate),
        "score": score,
        "reason": reason,
        "gates": gates,
        "checkpoints_matched": list(matched),
        "details": details,
    }


def score(candidate: Path, reference: Path) -> dict:
    """`reference` is checkpoints.json (the expected board after each move in CHECKPOINTS)."""
    return _score(candidate, load_checkpoints(reference))


def _score(candidate: Path, checkpoints: dict) -> dict:
    gates: dict[str, bool | None] = dict.fromkeys(GATES)
    details: dict = {}
    failures: list[str] = []

    def fail(gate, why):
        gates[gate] = False
        failures.append(f"{gate}: {why}")

    try:
        data = Path(candidate).read_bytes()
    except (FileNotFoundError, IsADirectoryError, PermissionError) as exc:
        return _result(candidate, gates, f"unreadable candidate: {exc}", details)
    try:
        games = sgf_grammar.parse_sgf_collection(data)
    except ValueError as exc:
        return _result(candidate, gates, f"unparseable SGF: {exc}", details)
    gates["single_game"] = len(games) == 1
    if not gates["single_game"]:
        return _result(candidate, gates, f"single_game: the file holds {len(games)} games", details)
    try:
        game = sgf.Sgf_game.from_bytes(data)
        root = game.get_root()
        gm = root.get_raw("GM").strip() if root.has_property("GM") else b"1"
        size = game.get_size()
        moves, setup_nodes = [], []
        for index, node in enumerate(game.get_main_sequence()):
            present = [p for p in SETUP_PROPERTIES if node.has_property(p)]
            if present:
                setup_nodes.append({"node": index, "properties": present})
            if node.has_property("B") and node.has_property("W"):
                raise ValueError(f"node {index} has both B and W")
            try:
                colour, point = node.get_move()
            except ValueError as exc:
                raise ValueError(f"invalid move at main-line node {index}") from exc
            if colour is not None:
                moves.append((colour, point))
    except ValueError as exc:
        return _result(candidate, gates, f"invalid SGF: {exc}", details)

    if gm != b"1" or size != SIZE:
        fail("go_19x19", f"GM[{gm.decode('latin-1')}] SZ[{size}]")
        return _result(candidate, gates, "; ".join(failures), details)
    gates["go_19x19"] = True

    result = root.get_raw("RE").strip().upper() if root.has_property("RE") else b""
    details["result_metadata_unscored"] = (
        "omitted" if not result else "white_by_resignation"
        if result in (b"W+R", b"W+RESIGN", b"W+RESIGNATION") else "other_or_unrecognized"
    )

    details["move_nodes"] = len(moves)
    details["passes"] = [i + 1 for i, (_, p) in enumerate(moves) if p is None]
    if setup_nodes:
        details["setup"] = setup_nodes
        fail("no_setup", f"setup properties on main-line nodes {setup_nodes}")
    else:
        gates["no_setup"] = True
    if len(moves) != TOTAL_MOVES:
        fail("move_count", f"{len(moves)} move nodes, expected {TOTAL_MOVES}")
    else:
        gates["move_count"] = True
    if details["passes"]:
        fail("no_passes", f"passes at moves {details['passes']}")
    else:
        gates["no_passes"] = True
    off_turn = [i + 1 for i, (c, _) in enumerate(moves) if c != ("b" if i % 2 == 0 else "w")]
    if off_turn:
        details["off_turn_moves"] = off_turn[:20]
        fail("alternation", f"colour out of turn at moves {off_turn[:20]}")
    else:
        gates["alternation"] = True
    opening = [(c, vertex(p) if p is not None else "pass") for c, p in moves[:5]]
    if opening != OPENING:
        details["opening"] = [list(move) for move in opening]  # JSON has no tuples
        fail("opening", f"moves 1-5 are {opening}")
    else:
        gates["opening"] = True

    board: dict[tuple[int, int], str] = {}
    seen = {frozenset()}
    illegal = None
    reached: dict[int, dict[tuple[int, int], str]] = {}
    for number, (colour, point) in enumerate(moves, 1):
        if point is not None:  # a pass is counted by no_passes and changes no stones
            try:
                _play(board, colour, point, seen)
            except IllegalMove as exc:
                illegal = f"move {number} ({colour.upper()} {vertex(point)}): {exc}"
                break
        if number in checkpoints:
            reached[number] = dict(board)
    if illegal:
        details["illegal_move"] = illegal
        fail("legal", illegal)
        return _result(candidate, gates, "; ".join(failures), details)
    gates["legal"] = True
    matched = []
    differences = {}
    for number, expected in checkpoints.items():
        got = reached.get(number)
        if got is None:
            continue
        diff = [p for p in set(expected) | set(got) if expected.get(p) != got.get(p)]
        if diff:
            differences[str(number)] = len(diff)
        else:
            matched.append(number)
    details["checkpoint_differences"] = differences
    if not failures:
        details["main_line"] = [f"{colour.upper()}:{vertex(point)}" for colour, point in moves]
    return _result(candidate, gates, "; ".join(failures), details, matched)


def choose_candidate(candidate_dir: Path, preferred_name: str) -> Path:
    preferred = candidate_dir / preferred_name
    if preferred.is_file():
        return preferred
    sgfs = sorted(p for p in candidate_dir.glob("*.sgf") if p.is_file())
    if len(sgfs) == 1:
        return sgfs[0]
    if sgfs:
        raise FileNotFoundError(f"ambiguous SGFs: name the final one {preferred_name}")
    raise FileNotFoundError("no candidate SGF")


def score_candidate_dir(candidate_dir: Path, reference: Path, preferred_name: str) -> dict:
    checkpoints = load_checkpoints(reference)
    try:
        candidate = choose_candidate(candidate_dir, preferred_name)
    except FileNotFoundError as exc:
        return {"score": 0.0, "reason": str(exc)}
    return _score(candidate, checkpoints)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-dir", required=True)
    parser.add_argument("--reference", required=True, help="checkpoints.json")
    parser.add_argument("--preferred-name", default="reconstructed_game.sgf")
    args = parser.parse_args()
    data = score_candidate_dir(Path(args.candidate_dir), Path(args.reference), args.preferred_name)
    print(json.dumps(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
