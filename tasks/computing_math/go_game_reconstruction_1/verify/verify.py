"""Apply the original SGF selection and checkpoint scoring rules."""

import json
import os
from pathlib import Path, PurePosixPath

from verify_sgf import score

from ale_verify import CheckResult, Verification

OUTPUT = Path("/home/user/go_game_reconstruction_1/base/output")
REFERENCE = Path("assets/ground-truth.sgf")


def unresolved_sgf_links() -> bool:
    path = os.environ.get("ALE_ARTIFACT_SNAPSHOT_PATH")
    if not path:
        raise RuntimeError("Go verification requires the framework artifact snapshot")
    snapshot = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != 1:
        raise ValueError("Invalid artifact snapshot")
    entries = snapshot.get("entries")
    if not isinstance(entries, list):
        raise ValueError("Invalid artifact snapshot entries")
    matches = [
        entry
        for entry in entries
        if isinstance(entry, dict) and entry.get("source") == str(OUTPUT.parent)
    ]
    if len(matches) != 1 or matches[0].get("kind") not in ("directory", "missing"):
        raise ValueError("Missing or ambiguous Go artifact snapshot")
    entry = matches[0]
    if (
        entry.get("include_files") != ["output/reconstructed_game.sgf"]
        or entry.get("preserve_file_directories") is not True
        or entry.get("omit_unreadable_files") is not True
    ):
        raise ValueError("Unexpected Go preferred-file selection")
    if entry.get("regular_files") != [
        {
            "path": "output",
            "recursive": False,
            "pattern": "*.sgf",
            "follow_symlinks": True,
            "unreadable": "empty",
        }
    ]:
        raise ValueError("Unexpected Go artifact selection")
    links = entry.get("unresolved_symlink_targets", [])
    if not isinstance(links, list) or any(
        not isinstance(name, str)
        or str(PurePosixPath(name)) != name
        or PurePosixPath(name).parent != PurePosixPath("output")
        or not name.endswith(".sgf")
        for name in links
    ):
        raise ValueError("Invalid unresolved SGF link metadata")
    if len(links) != len(set(links)):
        raise ValueError("Duplicate unresolved SGF links")
    return bool(links)


def candidate_path(has_unresolved_links: bool) -> Path | None:
    preferred = OUTPUT / "reconstructed_game.sgf"
    if preferred.exists():
        return preferred
    if has_unresolved_links:
        return None
    matches = sorted(path for path in OUTPUT.glob("*.sgf") if path.is_file())
    if len(matches) == 1:
        return matches[0]
    for name in ("ground-truth.sgf", "blank_19x19.sgf"):
        fallback = OUTPUT / name
        if fallback in matches:
            return fallback
    return None


def main() -> None:
    has_unresolved_links = unresolved_sgf_links()
    try:
        candidate = candidate_path(has_unresolved_links)
        result = float(score(candidate, REFERENCE)["score"]) if candidate else 0.0
    except Exception:
        # v1.1 returns zero for an unreadable reference, candidate, or SGF.
        result = 0.0
    verification = Verification()
    verification.check("v1_1_score", CheckResult(result))
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
