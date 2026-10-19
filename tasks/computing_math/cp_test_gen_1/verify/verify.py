"""Run the unmodified v1.1 judge wrapper in an isolated verifier."""

import subprocess
import tempfile
from pathlib import Path

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/cp_test_gen_1/default/output")
REFERENCE = Path("assets").resolve()
WRAPPER = Path("run_judge_wrapper.sh").resolve()


def score_verdicts(text: str) -> float:
    verdicts = {}
    for line in text.strip().split("\n"):
        if ":" in line:
            name, verdict = line.split(":", 1)
            verdicts[name.strip()] = {v.strip().upper() for v in verdict.strip().split("/")}
    if verdicts.get("j") != {"AC"}:
        return 0.0
    points = int(verdicts.get("i") == {"AC"})
    points += sum(bool(verdicts.get(name, set()) & {"WA", "TLE"}) for name in "acefhbd")
    if "WA" in verdicts.get("g", set()):
        points += 1 + int("AC" in verdicts["g"])
    return points / 10.0


def evaluate() -> float:
    if not (OUTPUT / "gen.cpp").exists():
        return 0.0
    with tempfile.TemporaryDirectory(prefix="cp-test-gen-1-") as directory:
        scratch = Path(directory)
        try:
            result = subprocess.run(
                ["bash", str(WRAPPER), str(OUTPUT), str(REFERENCE), str(scratch)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=1250,
            )
            if result.returncode:
                return 0.0
            return score_verdicts((scratch / "verdicts.txt").read_text())
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            return 0.0


def main() -> None:
    verification = Verification()
    verification.check("v1_1_score", CheckResult(evaluate()))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
