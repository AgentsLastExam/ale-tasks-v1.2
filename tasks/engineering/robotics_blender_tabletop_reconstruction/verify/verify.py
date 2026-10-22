"""Run the v1.1 Blender metrics extractor and structured visual scoring."""

import json
import subprocess
import tempfile
from pathlib import Path
from ale_verify import judge as ale_judge, write
import v11_eval

ROOT = Path("C:\\Users\\User\\robotics_blender_tabletop_reconstruction\\base")
OUTPUT = ROOT / "output"
REFERENCE = Path("assets/scene_spec.json")
FILES = {
    "verification_render": OUTPUT / "verification_render.png",
    "mustard_bottle": OUTPUT / "mustard_bottle.obj",
    "mug": OUTPUT / "mug.obj",
    "potted_meat_can": OUTPUT / "potted_meat_can.obj",
    "full_scene": OUTPUT / "full_scene.obj",
}
verification = {}
judged = False


def visual_score(payload):
    values = [float(value) for value in payload.values()]
    return sum(values) / len(values) if values else 0.0


def score_scene():
    global judged
    scene = OUTPUT / "scene.blend"
    if not REFERENCE.exists() or not scene.exists():
        return 0.0
    with tempfile.TemporaryDirectory(prefix="ale-robotics-") as directory:
        metrics_path = Path(directory) / "candidate_metrics.json"
        command = [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "software" / "run_blender_portable.ps1"),
            "-b",
            str(scene),
            "--python",
            str(Path("extract_scene_metrics.py").resolve()),
            "--",
            "--output-json",
            str(metrics_path),
            "--render-path",
            str(FILES["verification_render"]),
            "--mustard-path",
            str(FILES["mustard_bottle"]),
            "--mug-path",
            str(FILES["mug"]),
            "--potted-meat-path",
            str(FILES["potted_meat_can"]),
            "--full-scene-path",
            str(FILES["full_scene"]),
        ]
        result = subprocess.run(command, capture_output=True, timeout=2400)
        if result.returncode != 0 or not metrics_path.exists():
            return 0.0
        reference_spec = json.loads(REFERENCE.read_text(encoding="utf-8"))
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    sizes = {}
    for name, path in FILES.items():
        try:
            sizes[name] = len(path.read_bytes())
        except OSError:
            sizes[name] = 0
    visual = 0.0
    if FILES["verification_render"].exists():
        judged = True
        payload = ale_judge(
            "llm",
            "visual_similarity",
            prompt=v11_eval._VLM_PROMPT,
            output_schema={"type": "object", "additionalProperties": {"type": "number"}},
            files=[str(ROOT / "input" / "reference_render.png"), str(FILES["verification_render"])],
        )
        verification["visual_similarity"] = {"score": visual_score(payload), "assessment": payload}
        visual = visual_score(payload)
    return float(v11_eval._final_score(reference_spec, metrics, visual, sizes)["final_score"])


value = score_scene()
if not judged:
    verification["visual_similarity"] = {"score": 0}
verification["v1_1_score"] = {"score": value}
verification["overall"] = verification["v1_1_score"]["score"]
write(verification)
