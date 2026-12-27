"""Score the four numerical files and report implementation evidence separately.

As in v1.1's evaluate(), a missing output file scores 0, and the score is binary. The reference
(Tier 1/2 values, the Tier 2 trajectory and the 344.44 kg Tier 3 fuel incumbent) is this
verifier's own copy in assets/; v1.1 decrypted it inside the agent's task directory. Malformed
outputs end in the scorer's ValueError or ArithmeticError and score 0; anything else is a
verifier error, never a silent 0.
"""

import time
from pathlib import Path

from score_outputs import REQUIRED_FILES, score_submission

OUTPUT = Path("/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base/output")
REFERENCE = Path("assets")


def implementation_evidence(directory):
    count = 0
    if not directory.is_symlink() and directory.is_dir():
        count = sum(
            1 for path in directory.rglob("*")
            if not path.is_symlink() and path.is_file() and path.stat().st_size > 0
        )
    return {
        "status": "needs_inspection" if count else "missing",
        "nonempty_files": count,
    }


def verify(output, reference_dir):
    reference = {name: (reference_dir / name).read_bytes() for name in REQUIRED_FILES}
    evidence = implementation_evidence(output / "implementation")
    missing = [name for name in REQUIRED_FILES if not (output / name).is_file()]
    if missing:
        return {
            "reward": 0.0,
            "failures": [f"missing output file: {name}" for name in missing],
            "implementation_evidence": evidence,
        }
    candidate = {name: (output / name).read_bytes() for name in REQUIRED_FILES}
    started = time.monotonic()
    report = score_submission(candidate, reference)
    return {
        "reward": report.score,
        "failures": list(report.failures),
        "tier3_diagnostics": report.tier3_diagnostics,
        "implementation_evidence": evidence,
        "scoring_seconds": round(time.monotonic() - started, 1),
    }


if __name__ == "__main__":
    from orbit_verify import write

    write(verify(OUTPUT, REFERENCE))
