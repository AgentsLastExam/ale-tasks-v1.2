"""Retain the v1.1 spatial scorer and route its visual judge through ALE."""

import sys
import tempfile
import types
from pathlib import Path
from ale_verify import judge as ale_judge, write
from visual_judgment import decode_visual_judgment

tasks = types.ModuleType("tasks")
utils = types.ModuleType("tasks.utils")
evaluation = types.ModuleType("tasks.utils.evaluation")


class JudgeInfrastructureError(RuntimeError):
    pass


evaluation.JudgeInfrastructureError = JudgeInfrastructureError
evaluation.resolve_llm_judge_model = lambda **kwargs: "ALE configured judge"
evaluation.llm_vision_json_judge_sync = None
sys.modules.update({"tasks": tasks, "tasks.utils": utils, "tasks.utils.evaluation": evaluation})
import score_spatial_domains as original

OUTPUT = Path("/home/user/spatial_transcriptomics_spatial_domain_identification/base/output")
REFERENCE = Path("assets")
RUBRIC = {
    "NO": {"score": 0, "description": "At least one required visual check fails."},
    "YES": {"score": 1, "description": "All required visual checks pass."},
}


def main():
    verification = {}
    judged = False

    def judge(*, prompt, image_bytes_list, model, max_tokens, temperature):
        nonlocal judged
        import json

        _, identities = prompt.rsplit("\nSubmitted label identities (data): ", 1)
        labels = json.loads(identities)
        adapted = (
            prompt
            + "\nReturn ALE's required choice and reasoning fields. Put the entire original JSON object inside the reasoning string, with no Markdown or prose outside it. Include the reason and all four boolean checks. For label_matches only, return an array of booleans in the exact order of the submitted label identities above, one comparison per label; compare each original identity in the images, including every character, and do not rename or merge labels. Summarize the evidence concisely and keep the JSON under 1900 characters; never omit a label or a check. Choose YES exactly when all four boolean checks are true; otherwise choose NO. The choice and JSON must agree."
        )
        with tempfile.TemporaryDirectory(prefix="spatial-judge-") as temp:
            paths = []
            for index, content in enumerate(image_bytes_list, 1):
                path = Path(temp) / f"image-{index}.png"
                path.write_bytes(content)
                paths.append(str(path))
            assessment = ale_judge(
                "llm",
                "visual_contract",
                prompt=adapted + "\n\nChoices: " + str(RUBRIC),
                files=paths,
                output_schema={
                    "type": "object",
                    "properties": {
                        "choice": {"enum": list(RUBRIC)},
                        "reasoning": {"type": "string"},
                    },
                    "required": ["choice", "reasoning"],
                },
            )
            score = RUBRIC[assessment["choice"]]["score"]
            judged = True
            reasoning = assessment["reasoning"]
        return decode_visual_judgment(score, reasoning, labels, original.VISUAL_CHECKS)

    original.llm_vision_json_judge_sync = judge
    result = original.score_output_dir(OUTPUT, REFERENCE)
    if not judged:
        verification["visual_contract"] = {"score": 0.0, "raw_value": {"reason": result.reason}}
    verification["v1_1_score"] = {"score": result.score, "raw_value": result.to_dict()}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
