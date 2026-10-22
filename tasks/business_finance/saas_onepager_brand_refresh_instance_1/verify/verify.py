"""Route the original one-pager scorer's paired visual questions to ALE."""

import importlib
import sys
import tempfile
import types
from pathlib import Path
from ale_verify import judge as ale_judge, write


class JudgeInfrastructureError(RuntimeError):
    pass


evaluation = types.ModuleType("tasks.utils.evaluation")
evaluation.JudgeInfrastructureError = JudgeInfrastructureError
for name in (
    "tasks",
    "tasks.utils",
    "tasks.business_finance",
    "tasks.business_finance.saas_onepager_brand_refresh_instance_1",
    "tasks.business_finance.saas_onepager_brand_refresh_instance_1.scripts",
):
    module = types.ModuleType(name)
    module.__path__ = []
    sys.modules[name] = module
sys.modules["tasks.utils.evaluation"] = evaluation
module_name = (
    "tasks.business_finance.saas_onepager_brand_refresh_instance_1.scripts.score_onepager_output"
)
sys.modules[module_name] = importlib.import_module("score_onepager_output")
original = importlib.import_module("score_onepager_v2")
ROOT = Path("C:\\Users\\User\\saas_onepager_brand_refresh_instance_1\\base")
REFERENCE = Path("assets/reference").resolve()
RUBRIC = {
    "NO": {"score": 0.0, "description": "The requested criterion is not satisfied."},
    "YES": {"score": 1.0, "description": "The requested criterion is satisfied."},
}


class AleRegionJudge:
    def __init__(self, verification):
        self.verification = verification
        self.index = 0

    def judge(self, submission_crop, reference_crop, question):
        self.index += 1
        with tempfile.TemporaryDirectory(prefix="onepager-judge-") as directory:
            submission = Path(directory) / "01-submission.png"
            submission_crop.convert("RGB").save(submission, format="PNG")
            files = [str(submission)]
            if reference_crop is not None:
                reference = Path(directory) / "02-reference.png"
                reference_crop.convert("RGB").save(reference, format="PNG")
                files.append(str(reference))
            prompt = (
                original.VLM_PROMPT_CONTEXT
                + "\n\nQuestion: "
                + question
                + "\nImage 1 is the submission crop. Image 2, when present, is the reference crop. Choose YES or NO."
            )
            return (
                RUBRIC[
                    ale_judge(
                        "llm",
                        f"visual_{self.index:02d}",
                        prompt=prompt + "\n\nChoices: " + str(RUBRIC),
                        files=files,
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
                == 1.0
            )


def main():
    verification = {}
    result = original.score_output_v2(
        ROOT / "output", REFERENCE, AleRegionJudge(verification), ROOT / "input"
    )
    verification["v1_1_score"] = {"score": float(result["final_score"]), "raw_value": result}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
