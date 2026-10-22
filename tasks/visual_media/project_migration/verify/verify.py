"""Run the release's native Ardour and deterministic audio evaluation in ALE."""

import json
import subprocess
import tempfile
from pathlib import Path
from ale_verify import judge as ale_judge, write

OUTPUT = Path("/home/user/project_migration/celeste_symphonic_suite/output")
BASELINE = Path("assets/baseline/project/project.ardour").resolve()
REFERENCES = Path("assets/reference/stems").resolve()


def main():
    verification = {}
    with tempfile.TemporaryDirectory(prefix="ardour-migration-eval-") as temp:
        evidence = Path(temp)
        command = [
            "ale-migration-env",
            "python3",
            "scripts/evaluate_remote.py",
            "--output",
            str(OUTPUT),
            "--baseline",
            str(BASELINE),
            "--references",
            str(REFERENCES),
            "--evidence",
            str(evidence),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=7200)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                "Native migration evaluator exceeded its 7200 second budget"
            ) from exc
        if result.returncode:
            raise RuntimeError(f"Native migration evaluator failed: {result.stderr[-2000:]}")
        assessment = json.loads((evidence / "assessment.json").read_text())
        if assessment.get("infrastructure_error"):
            raise RuntimeError(assessment["infrastructure_error"])
        if not assessment["gate_passed"]:
            verification["ardour_overview"] = {"score": 0.0}
            check = {"score": 0.0, "raw_value": assessment}
            verification["v1_1_score"] = check
        else:
            verdict = {
                "YES": {"score": 1.0, "description": "Tracks and plugin assignments are visible."},
                "NO": {
                    "score": 0.0,
                    "description": "Tracks or plugin assignments are not visible.",
                },
            }[
                ale_judge(
                    "llm",
                    "ardour_overview",
                    prompt="Does this screenshot show Ardour with music tracks and plugin assignments visible? Do not require a particular theme, layout or instrument."
                    + "\n\nChoices: "
                    + str(
                        {
                            "YES": {
                                "score": 1.0,
                                "description": "Tracks and plugin assignments are visible.",
                            },
                            "NO": {
                                "score": 0.0,
                                "description": "Tracks or plugin assignments are not visible.",
                            },
                        }
                    ),
                    files=[str(OUTPUT / "overview.png")],
                    output_schema={
                        "type": "object",
                        "properties": {
                            "choice": {
                                "enum": list(
                                    {
                                        "YES": {
                                            "score": 1.0,
                                            "description": "Tracks and plugin assignments are visible.",
                                        },
                                        "NO": {
                                            "score": 0.0,
                                            "description": "Tracks or plugin assignments are not visible.",
                                        },
                                    }
                                )
                            },
                            "reasoning": {"type": "string"},
                        },
                        "required": ["choice", "reasoning"],
                    },
                )["choice"]
            ]["score"]
            score = (
                json.loads((evidence / "scored.json").read_text())["weighted_score"]
                if verdict
                else 0.0
            )
            verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
