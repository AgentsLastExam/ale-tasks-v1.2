"""Score output/root_cause_analysis.json in a separate verifier (rca_score.py has the rules).

Only the collected deliverable is read; the four inputs the report is checked against are this
verifier's own captures in assets/input and updated task_prompt.md beside this script.
A delivery that fails a gate scores 0 with the reason and never reaches
the Judge; a Judge failure or a missing input copy raises, so verification errors.
"""

import sys
from pathlib import Path

from orbit_verify import judge, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from rca_score import INPUTS, parse_report, read_deliverable, score  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base/output/root_cause_analysis.json")


def rca_judge(prompt: str, schema: dict, name: str) -> dict:
    return judge("llm", name, prompt=prompt, output_schema=schema)


def verify() -> dict:
    inputs = {name: ((HERE if name == "task_prompt.md" else HERE / "assets" / "input") / name)
              .read_text(encoding="utf-8") for name in INPUTS}
    data, problem = read_deliverable(OUTPUT)
    report = None
    if data is not None:
        report, problem = parse_report(data)
    if report is None:
        return {"reward": 0.0, "error": problem}
    return score(report, inputs, rca_judge)


write(verify())
