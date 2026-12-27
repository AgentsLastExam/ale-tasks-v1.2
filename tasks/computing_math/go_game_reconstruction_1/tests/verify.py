"""Replay Orbit's separate-verifier copy, then check how its main line was produced."""

import sys
from pathlib import Path

from orbit_verify import load_trajectory, write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sabaki_entry import check_method
from verify_sgf import score_candidate_dir

OUTPUT = Path("/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output")
REFERENCE = Path(__file__).resolve().parent / "assets/checkpoints.json"


def verify() -> dict:
    report = score_candidate_dir(OUTPUT, REFERENCE, "reconstructed_game.sgf")
    reward = report["score"]
    method = {"status": "not_evaluated", "reason": "No board credit."}
    if reward:
        method = check_method(load_trajectory(), report["candidate_path"], report["details"]["main_line"])
        if method["status"] == "violation":
            reward = 0.0
    return {"reward": reward, "candidate": report.get("candidate_path"), "report": report, "method": method}


if __name__ == "__main__":
    write(verify())
