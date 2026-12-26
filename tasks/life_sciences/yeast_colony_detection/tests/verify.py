"""Score output/answer.json and output/measurements/RedColonies.csv against the 3-class annotation.

The scoring (score_colonies.py) matches each row to an annotated colony; see its docstring for
the classes, the 8 px radius and the tolerance of 2 missed red colonies and 2 erroneous rows.
Missing, inaccessible or malformed deliverables score 0. Unexpected failures in the
verifier, including reading the annotation and writing the result, propagate to Orbit.
"""

from pathlib import Path

from orbit_verify import write
from score_colonies import Invalid, load_annotation, score

OUTPUT = Path("/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output")


def score_outputs(output: Path, annotation: list[dict]) -> dict:
    answer = output / "answer.json"
    table = output / "measurements" / "RedColonies.csv"
    try:
        missing = [str(path) for path in (answer, table) if not path.is_file()]
        if missing:
            return {"reward": 0.0, "error": "missing output: " + ", ".join(missing)}
        count_data, table_data = answer.read_bytes(), table.read_bytes()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError, PermissionError) as exc:
        return {"reward": 0.0, "error": f"cannot read output: {exc}"}
    try:
        return score(count_data, table_data, annotation)
    except Invalid as exc:
        return {"reward": 0.0, "error": str(exc)}


if __name__ == "__main__":
    annotation = load_annotation(Path("assets/annotation.csv").read_text(encoding="utf-8"))
    write(score_outputs(OUTPUT, annotation))
