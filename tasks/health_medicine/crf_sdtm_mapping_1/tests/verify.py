"""Score cm_mapping.csv in a separate verifier: v1.1's structured comparison (crf_score.py), then
the prose review by an LLM Judge (prose_judge.py). The reference CSV, sdtm_define.xml and the
annotated CRF are this verifier's own copies in assets/. The reward is 1 when the structured
cells pass and every form passes the prose review, else 0.
"""

import sys
from pathlib import Path

from orbit_verify import judge, write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crf_score  # noqa: E402
import prose_judge  # noqa: E402

OUTPUT = Path("/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base/output/cm_mapping.csv")
ASSETS = HERE / "assets"


def llm_judge(name: str, prompt: str, schema: dict) -> dict:
    return judge("llm", name, prompt=prompt, output_schema=schema)


def verify() -> dict:
    reference = (ASSETS / "cm_mapping.csv").read_text(encoding="utf-8-sig")
    text, problem = crf_score.read_deliverable(OUTPUT)
    if problem:
        return {"reward": 0, "reason": problem}
    structure = crf_score.score_structure(text, reference)
    forms = structure.pop("forms", None)
    if not structure["pass"]:
        return {"reward": 0, "reason": "structured cells do not match the reference", "structure": structure}
    prose = prose_judge.review(forms, ASSETS, llm_judge)
    return {
        "reward": 1 if prose["pass"] else 0,
        "reason": "all rows match and every form passes the prose review" if prose["pass"]
        else "a form fails the prose review (a contradicting Ongoing-branch rule, or more than a quarter "
        "of its rows flagged)",
        "structure": structure,
        "prose": prose,
    }


write(verify())
