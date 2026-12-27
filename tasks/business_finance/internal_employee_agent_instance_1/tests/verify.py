"""Score results.json with score.py: the reworked v1.1 test suite, its must-pass sections 10
and 11, and a per-section LLM Judge over the 54 turns. A Judge that fails or answers outside
its schema, or a suite that does not run its 122 checks, stops verification with an error; it
never scores 0.
"""

from pathlib import Path

from orbit_verify import judge, write
from score import score

OUTPUT = Path("/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base/output/results.json")


def llm_judge(name, prompt, schema, reference):
    return judge("llm", name, prompt=prompt, output_schema=schema, reference=reference)


write(score(OUTPUT, llm_judge))
