"""Apply the original SGF selection and checkpoint scoring rules."""

from pathlib import Path
from verify_sgf import score
from ale_verify import write

OUTPUT = Path("/home/user/go_game_reconstruction_1/base/output")
REFERENCE = Path("assets/ground-truth.sgf")


def candidate_path() -> Path | None:
    preferred = OUTPUT / "reconstructed_game.sgf"
    if preferred.exists():
        return preferred
    matches = sorted(path for path in OUTPUT.glob("*.sgf") if path.is_file())
    if len(matches) == 1:
        return matches[0]
    for name in ("ground-truth.sgf", "blank_19x19.sgf"):
        fallback = OUTPUT / name
        if fallback in matches:
            return fallback
    return None


def main() -> None:
    try:
        candidate = candidate_path()
        result = float(score(candidate, REFERENCE)["score"]) if candidate else 0.0
    except Exception:
        result = 0.0
    verification = {}
    verification["v1_1_score"] = {"score": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
