"""Original v1.1 view mapping and prompt for the architecture judge."""
from pathlib import Path
from typing import Any
import json
DEFAULT_PASS_THRESHOLD = 0.5

DEFAULT_VIEW_NAMES: tuple[str, ...] = (
    "plan_hall_ground",
    "plan_hall_first",
    "plan_hall_second",
    "plan_tower_typical",
    "elevation_north",
    "elevation_south",
    "elevation_east",
    "elevation_west",
    "section_NS",
    "section_EW",
    "axon_NE",
    "axon_NW",
    "axon_SE",
    "axon_SW",
)

CRITERION_VIEWS: dict[str, tuple[str, ...]] = {
    "Does the candidate's overall building massing — relative proportions of the workshop Hall and the residential Tower — match the reference?": (
        "axon_NE",
        "axon_SW",
    ),
    "Does the candidate have approximately the same number of distinct horizontal floor levels (slabs) as the reference, especially within the Tower zone?": (
        "section_NS",
        "section_EW",
        "elevation_east",
        "elevation_west",
    ),
    "Is the Tower in the candidate located at the correct position (one end of the building) with a similar narrow footprint and tall extrusion?": (
        "plan_hall_ground",
        "plan_tower_typical",
        "axon_NE",
    ),
    "Does the candidate's north Hall facade show a continuous solid wall (with vertical metal-panel cladding), rather than an open structural framework?": (
        "elevation_north",
        "axon_NW",
    ),
    "Does the candidate's south Hall facade show an open structural framework (steel members with the interior visible through), rather than a solid wall?": (
        "elevation_south",
        "axon_SE",
    ),
    "Does the Tower facade in the candidate show a glass curtain wall with a visible mullion grid (vertical posts plus per-floor horizontal divisions), rather than a featureless solid block?": (
        "elevation_east",
        "elevation_west",
        "axon_NE",
    ),
    "Are the workshop module structures inside the Hall ground floor at approximately the same positions and orientations as in the reference?": (
        "plan_hall_ground",
    ),
    "Do the overall elevation silhouettes of the candidate building match the reference reasonably well across the four cardinal directions?": (
        "elevation_north",
        "elevation_south",
        "elevation_east",
        "elevation_west",
    ),
}

def _build_prompt_context(task_description: str, view_names: list[str]) -> str:
    return (
        "You are evaluating a 3D architectural reconstruction benchmark.\n"
        f"{task_description.strip()}\n\n"
        f"You will see {len(view_names)} paired renders relevant to this criterion: "
        f"{', '.join(view_names)}. For each view, the Reference image "
        "(ground truth) is shown first, then the Candidate image (agent submission).\n"
        "Judge each question independently using ONLY the visual evidence in the renders; do not "
        "infer hidden geometry from outside knowledge.\n"
        "Materials, textures, mesh organization and a common horizontal translation are not scored.\n"
        "Respond with ONLY YES or NO for each question."
    )

def _load_config(config_path: Path) -> dict[str, Any]:
    raw = json.loads(config_path.read_text())
    if not raw.get("judge_questions"):
        raise ValueError(f"{config_path}: missing or empty 'judge_questions'")
    if not raw.get("task_description"):
        raise ValueError(f"{config_path}: missing 'task_description'")
    raw.setdefault("view_names", list(DEFAULT_VIEW_NAMES))
    raw.setdefault("pass_threshold", DEFAULT_PASS_THRESHOLD)
    questions = raw["judge_questions"]
    if (
        not isinstance(questions, list)
        or len(questions) != len(CRITERION_VIEWS)
        or any(not isinstance(question, str) for question in questions)
        or set(questions) != set(CRITERION_VIEWS)
    ):
        raise ValueError(f"{config_path}: expected the eight original architectural criteria")
    views = raw["view_names"]
    if (
        not isinstance(views, list)
        or any(view not in DEFAULT_VIEW_NAMES for view in views)
        or len(set(views)) != len(views)
        or any(view not in views for selected in CRITERION_VIEWS.values() for view in selected)
    ):
        raise ValueError(f"{config_path}: view_names must include every criterion's required views")
    if not isinstance(raw["pass_threshold"], (int, float)) or not 0 <= raw["pass_threshold"] <= 1:
        raise ValueError(f"{config_path}: pass_threshold must be between zero and one")
    return raw
