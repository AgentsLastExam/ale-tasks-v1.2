"""Score a delivered bundle: UV fidelity, render colour fidelity and v1.1's visual Judge.

reward = 0.5 x UV fidelity + 0.5 x appearance
appearance = 0.3 x render score + 0.7 x Judge score when colour fidelity >= 0.75, else 0

- singing.obj must be the input mesh with texture coordinates (bundle.py); otherwise the reward
  is 0, as in v1.1.
- Appearance also needs the material library singing.obj names (material.mtl when it names
  none) and at least one material its faces use with a readable map_Kd texture; without them
  appearance is 0 and the UV layout is still scored. v1.1 scored such a bundle 0.
- UV fidelity (bundle.py): the share of input face corners within 2 layout pixels of the target.
  v1.1 checked only that one `vt` line existed.
- Render score (appearance.py): colour fidelity of the six views, 0 at 0.75 and 1 from 0.95.
- Judge score: the share of YES among v1.1's three questions (review.py), asked only when the
  colour gate passes. v1.1 weighted the render and Judge parts 0.3 and 0.7 and zeroed the result
  when its colour gate failed; here a failed colour gate zeroes the appearance half only, so UV
  work keeps its credit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import appearance, review
from .bundle import BundleError, load_texture, match_faces, read_bundle, read_obj, corner_uvs, uv_fidelity
from .render import VIEWS, render, write_scene

UV_WEIGHT = 0.5
RENDER_SHARE, JUDGE_SHARE = 0.3, 0.7
JUDGE_ATTEMPTS = 3


def _material_problem(bundle) -> str | None:
    """Why the bundle's materials cannot be rendered, or None."""
    if bundle.mtl is None:
        if bundle.obj.mtllibs:
            named = ", ".join(bundle.obj.mtllibs)
            return f"the material library singing.obj names ({named[:200]}) is not in the submission folder"
        return "singing.obj names no material library (mtllib) and there is no material.mtl"
    used = {face.material for face in bundle.obj.faces if face.uvs is not None}
    for name in used:
        path = bundle.textures.get(name)
        if path is not None and load_texture(path) is not None:
            return None
    return ("no material that the faces use has a readable map_Kd texture (a common image format, at most "
            "16384 x 16384 pixels) in the submission folder")


def evaluate(submission: Path, agent_root: str, assets: Path, work: Path,
             judge: Callable[..., dict]) -> dict:
    result: dict = {"reward": 0.0, "uv_fidelity": 0.0, "colour_fidelity": 0.0,
                    "render_score": 0.0, "judge_score": 0.0}
    reference_root = assets / "reference"
    reference = read_obj(reference_root / "singing.obj")
    try:
        bundle = read_bundle(submission, agent_root)
        match = match_faces(bundle.obj, reference)
    except BundleError as error:
        result["invalid"] = str(error)
        return result
    if not any(face.uvs is not None for face in bundle.obj.faces):
        result["invalid"] = "singing.obj has no texture coordinates"
        return result
    result["notes"] = bundle.notes
    uv = uv_fidelity(reference, corner_uvs(bundle.obj, reference, match))
    result.update(uv)
    problem = _material_problem(bundle)
    if problem:  # the UV layout keeps its credit; appearance cannot be rendered
        result["appearance_invalid"] = problem
        result["appearance"] = 0.0
        result["reward"] = round(min(1.0, max(0.0, UV_WEIGHT * uv["uv_fidelity"])), 4)
        return result

    reference_bundle = read_bundle(reference_root, agent_root)
    reference_match = match_faces(reference, reference)
    reference_views = render(write_scene(work / "reference", reference, reference, reference_match,
                                         reference_bundle), work / "reference_views")
    candidate_views = render(write_scene(work / "candidate", reference, bundle.obj, match, bundle),
                             work / "candidate_views")
    colour = appearance.colour_fidelity(reference_views, candidate_views)
    result.update(colour)

    appearance_score = 0.0
    if colour["colour_gate"]:
        pairs = []
        for view in VIEWS:
            area = appearance.mask(reference_views[view]) | appearance.mask(candidate_views[view])
            pairs.append(str(review.pair_image(view, reference_views[view], candidate_views[view],
                                               area, work / f"pair_{view}.png")))
        replies = []
        for attempt in range(JUDGE_ATTEMPTS):
            reply = judge(review.prompt(list(VIEWS)), review.SCHEMA, pairs)
            try:
                answers = review.answers(reply)
                break
            except ValueError as error:
                replies.append(str(error))
        else:
            raise RuntimeError(f"the Judge gave no usable reply: {replies}")
        result["judge_answers"] = answers
        result["judge_reason"] = str(reply.get("reason", ""))[:2000]
        result["judge_score"] = round(sum(answers.values()) / len(answers), 4)
        appearance_score = RENDER_SHARE * colour["render_score"] + JUDGE_SHARE * result["judge_score"]
    result["appearance"] = round(appearance_score, 4)
    reward = UV_WEIGHT * uv["uv_fidelity"] + (1 - UV_WEIGHT) * appearance_score
    result["reward"] = round(min(1.0, max(0.0, reward)), 4)
    return result
