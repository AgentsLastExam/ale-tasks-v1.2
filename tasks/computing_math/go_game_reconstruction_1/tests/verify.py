"""Pick the candidate SGF and score it as v1.1's evaluate() did.

verify_sgf.py is v1.1's scripts/ file, byte for byte. The candidate is the preferred
file when it exists; otherwise the only *.sgf in the output directory; with several, one
of v1.1's two fallback names; else nothing, which scores 0. Like v1.1, the candidate and
the reference are scored from private copies, and a failure to read or parse scores 0.
"""

import shutil
import sys
import tempfile
from pathlib import Path

from ale_verify import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_sgf import score  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output")
REFERENCE = Path("assets/ground-truth.sgf").resolve()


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
        reference = Path(tmp) / "reference.sgf"
        try:
            shutil.copyfile(path, local)
            shutil.copyfile(REFERENCE, reference)
            report = score(local, reference)
        except Exception as exc:
            return {"reward": 0.0, "candidate": str(path), "error": repr(exc)}
    return {"reward": float(report.get("score", 0.0)), "candidate": str(path), "report": report}


write(verify())
