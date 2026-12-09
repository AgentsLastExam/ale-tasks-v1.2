"""Score the seven deliverables in output/ with score_outputs.py (binary; its docstring lists the gates).

A separate verifier: it sees only the collected deliverables, and reads the gold tables, the
benchmark panel and its own copies of the two input matrices from assets/, never the agent's
input/. A missing, linked, special or unparseable deliverable scores 0 with the reason. The run's
LLM Judge looks at the two plots (plot_judge.py) once every other gate has passed. An unusable
reference or a failed Judge call raises, which is a verifier error rather than a score.
"""

import sys
from pathlib import Path

import numpy
import pandas
from orbit_verify import judge, write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score_outputs import load_reference, score_submission  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base/output")


def plot_judge(prompt, schema, files):
    return judge("llm", "plots", prompt=prompt, output_schema=schema, files=files)


reference = load_reference(Path("assets"))
report = score_submission(OUTPUT, reference, plot_judge)
write({
    "reward": report.score,
    "passed": report.passed,
    "failures": report.failures,
    "metrics": report.metrics,
    "verifier": {"python": sys.version.split()[0], "numpy": numpy.__version__, "pandas": pandas.__version__},
})
