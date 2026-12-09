"""Pick the candidate SGF as v1.1's evaluate() did and score it with verify_sgf.py.

v1.1 scored eight checkpoints (the board after moves 10, 25, 50, 75, 100, 125, 150 and 168)
against one historical game but showed the agent only the last of them. The instruction now
shows all eight as images, and verify_sgf.py scores what it states: a legal 168-move game under
Chinese rules, without passes or setup stones, that opens with the five given moves, earns 1/8
for each of the eight positions it reaches (assets/checkpoints.json), and 0 if it breaks a rule.
The candidate is the preferred file when it exists; otherwise the only *.sgf in the output
directory; with several, one of v1.1's two fallback names; else nothing, which scores 0. The
candidate is scored from a private copy, and a failure to read or parse scores 0.
"""

import shutil
import sys
import tempfile
from pathlib import Path

from orbit_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_sgf import score  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output")
REFERENCE = Path("assets/checkpoints.json").resolve()


def candidate() -> Path | None:
    preferred = OUTPUT / "reconstructed_game.sgf"
    if preferred.exists():
        return preferred
    files = sorted(str(path) for path in OUTPUT.glob("*.sgf") if path.is_file())
    if len(files) == 1:
        return Path(files[0])
    for name in ("ground-truth.sgf", "blank_19x19.sgf"):
        if str(OUTPUT / name) in files:
            return OUTPUT / name
    return None


def verify() -> dict:
    path = candidate()
    if path is None:
        return {"reward": 0.0, "reason": "no candidate SGF"}
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "candidate.sgf"
        reference = Path(tmp) / "checkpoints.json"
        try:
            shutil.copyfile(path, local)
            shutil.copyfile(REFERENCE, reference)
            report = score(local, reference)
        except Exception as exc:
            return {"reward": 0.0, "candidate": str(path), "error": repr(exc)}
    return {"reward": float(report.get("score", 0.0)), "candidate": str(path), "report": report}


write(verify())
