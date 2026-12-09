"""Score the Ardour project migration in a separate verifier (migration/evaluate.py describes the
gates and the score). The input project and the 20 reference stems are in assets/; Ardour 6.9,
its plugins and the soundfonts are in this verifier's image."""

import sys
from pathlib import Path

from orbit_verify import judge, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "migration"))
from evaluate import evaluate  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output")


def overview_judge(prompt, schema, files):
    return judge("llm", "ardour_overview", prompt=prompt, output_schema=schema, files=files)


write(evaluate(OUTPUT, HERE / "assets", overview_judge))
