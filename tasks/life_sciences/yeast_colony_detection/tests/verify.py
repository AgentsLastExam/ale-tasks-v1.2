"""Score output/answer.json and output/measurements/RedColonies.csv against the 3-class annotation.

The scoring (score_colonies.py) matches each row to an annotated colony; see its docstring for
the classes, the 8 px radius and the tolerance of 2 missed red colonies and 2 erroneous rows.
A missing or malformed deliverable, and any failure while reading or scoring the agent's files,
scores 0 with the reason; only a missing or broken annotation (the verifier's own asset) is an
error of the verifier.
"""

from pathlib import Path

from orbit_verify import write
from score_colonies import Invalid, load_annotation, score

OUTPUT = Path("/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output")
ANSWER = OUTPUT / "answer.json"
TABLE = OUTPUT / "measurements" / "RedColonies.csv"

annotation = load_annotation(Path("assets/annotation.csv").read_text())
missing = [str(path) for path in (ANSWER, TABLE) if not path.is_file()]
if missing:
    write({"reward": 0.0, "error": "missing output: " + ", ".join(missing)})
else:
    try:
        write(score(ANSWER.read_bytes(), TABLE.read_bytes(), annotation))
    except Invalid as exc:
        write({"reward": 0.0, "error": str(exc)})
    except Exception as exc:  # a scorer failure on the agent's files is the agent's 0, with the cause
        write({"reward": 0.0, "error": f"could not score the outputs: {exc!r}"})
