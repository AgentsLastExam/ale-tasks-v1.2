"""Compare each submitted floor with the corresponding v1.1 reference frame."""

from pathlib import Path
from ale_verify import judge as ale_judge, write

OUTPUT = Path("C:\\Users\\User\\mota_exploration\\mota_24_ez\\output")
REFERENCES = Path("assets/reference").resolve()
RUBRIC = {
    "NO": {"score": 0.0, "description": "The player has not reached the reference state."},
    "YES": {"score": 1.0, "description": "The player has reached the reference state."},
}


def main():
    verification = {}
    try:
        references = {path.name: path for path in REFERENCES.iterdir()}
        submissions = {path.name: path for path in OUTPUT.iterdir()} if OUTPUT.is_dir() else {}
    except OSError:
        references = {}
        submissions = {}
    score = 0.0
    for name, reference in sorted(references.items()):
        submission = submissions.get(name)
        floor = reference.stem
        criterion = f"floor_{floor}"
        if submission is None or not submission.is_file() or (not reference.is_file()):
            verification[criterion] = {"score": 0.0}
            continue
        prompt = f"You are evaluating a game screenshot.\n\nCompare these two images:\n1. First image: A screenshot from the agent's playthrough\n2. Second image: A reference screenshot showing the correct state (floor {floor})\n\nQuestion: Does the first image show that the player has successfully reached the same state as the reference image for floor {floor}?\n\nPlease analyze:\n- Is the player on the same floor number?\n\nChoose YES or NO."
        score += RUBRIC[
            ale_judge(
                "llm",
                criterion,
                prompt=prompt + "\n\nChoices: " + str(RUBRIC),
                files=[str(submission), str(reference)],
                output_schema={
                    "type": "object",
                    "properties": {
                        "choice": {"enum": list(RUBRIC)},
                        "reasoning": {"type": "string"},
                    },
                    "required": ["choice", "reasoning"],
                },
            )["choice"]
        ]["score"] / len(references)
    verification["v1_1_score"] = {"score": score}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
