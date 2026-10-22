"""Run the release structural, video and semantic evidence scoring gates."""

import os
import sys
import types
from pathlib import Path
from ale_verify import judge as ale_judge, write

tasks = types.ModuleType("tasks")
utils = types.ModuleType("tasks.utils")
evaluation = types.ModuleType("tasks.utils.evaluation")
evaluation.llm_multimodal_binary_questions_sync = None
sys.modules.update({"tasks": tasks, "tasks.utils": utils, "tasks.utils.evaluation": evaluation})
import score_outputs as original

OUTPUT = Path("/home/user/humanoid_wbc_policy_evaluation/base/output")
REFERENCE = Path("assets/expected_verdicts.json")
RUBRIC = {
    "NO": {"score": 0, "description": "The decisive behaviors do not match."},
    "YES": {"score": 1, "description": "The decisive behaviors match."},
}


def main():
    verification = {}
    judge_index = 0

    def judge(*, prompt_context, questions, content, model, max_tokens, temperature):
        nonlocal judge_index
        if len(questions) != 1 or content:
            raise RuntimeError("Unexpected original evidence judge request")
        judge_index += 1
        context = prompt_context.replace("Respond with ONLY YES or NO.", "Choose YES or NO.")
        score = RUBRIC[
            ale_judge(
                "llm",
                f"evidence_vote_{judge_index}",
                prompt=context + "\n\n" + questions[0] + "\n\nChoices: " + str(RUBRIC),
                output_schema={
                    "type": "object",
                    "properties": {
                        "choice": {"enum": list(RUBRIC)},
                        "reasoning": {"type": "string"},
                    },
                    "required": ["choice", "reasoning"],
                },
            )["choice"]
        ]["score"]
        return {"results": [{"result": "YES" if score == 1 else "NO"}]}

    os.environ["WBC_EVIDENCE_JUDGE_REPEATS"] = "3"
    original.llm_multimodal_binary_questions_sync = judge
    result = original.score_report(OUTPUT / "policy_evaluation_report.json", REFERENCE, OUTPUT)
    for index in range(judge_index + 1, 25):
        verification[f"evidence_vote_{index}"] = {"score": 0.0}
    verification["v1_1_score"] = {
        "score": result.score,
        "raw_value": {"diagnostics": result.diagnostics},
    }
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
