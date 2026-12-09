"""Score the reconstructed character in a separate verifier with Blender 5.0.1.

The deliverables are read from the collected submission; the reference OBJ, the staged views,
the scale guide and the camera guide are this verifier's own copies in assets/.

Gates (reward 0): any of the four files missing or empty (v1.1); the OBJ yields no mesh face
after Blender's default OBJ import (v1.1: no vertex); the GLB does not import with Blender's glTF
importer, or holds a different model than the OBJ (its bounding box more than GLB_BBOX_TOLERANCE
from the OBJ's on any side, or less than COVERAGE_MIN of the OBJ's surface within
COVERAGE_DISTANCE of it); final.blend does not open (v1.1), or its geometry does not cover the
OBJ by the same measure. Both bounding boxes are taken over the vertices of faces: the glTF
exporter leaves loose edges and vertices out by default, so one stray loose edge in the OBJ
(which Blender's OBJ importer reads back; a lone vertex it drops) must not decide the gate.
Helper objects in final.blend (reference planes, cameras, a default cube) do not matter; the
report is checked for presence only.

Score: G x (0.55 + 0.35 x silhouette + 0.10 x bounding box), where
  G = geometry, the surface F-score at 0.1 units at the best size within the guide's 5% scale
      tolerance, 0 if the model turned round fits better at an F-score of 0.65 or more (it
      faces +Y);
  silhouette = mean IoU over the five validation views;
  bounding box = v1.1's measure, centre in X and Y only.
The weights are v1.1's (0.55, 0.35, 0.10); silhouette and bounding-box credit are scaled by G so
that an output whose surface is far from the reference (a box at the guide's size, a flat
cut-out of the front view) cannot collect them. scoring.py defines each measure. v1.1 compared
raw OBJ vertices (vertex Chamfer), full-frame SSIM and a mask thresholded on the world colour,
and checked only that the GLB and report were non-empty and the blend opened.

Each Blender run reads one file. A run on a deliverable runs as the unprivileged user nobody in
a scratch directory (the verifier itself runs as root), so nothing in a file can reach the
reference or the result. A deliverable Blender cannot process fails: an error loading it, or
Blender dying (a crash, or the sandbox's memory running out) or overrunning DELIVERABLE_BUDGET
at any step on it (load, extract, query, render); the result's failure names the file, the step
and Blender's exit. Only a failure on the verifier's own reference is a verifier error. The
cheap gates run before the OBJ's five renders.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from orbit_verify import write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scoring  # noqa: E402

SUBMISSION = Path("/media/user/data/agenthle/visual_media/"
                  "blender_character_reconstruction_from_multiview_01/base/output/submission")
FILES = {"blend": "final.blend", "glb": "reconstructed_character.glb",
         "obj": "reconstructed_character.obj", "report": "modeling_report.md"}
ASSETS = HERE / "assets"
BLENDER = "/opt/blender-5.0.1/blender"
WEIGHTS = {"geometry": 0.55, "silhouette": 0.35, "bbox": 0.10}
NOBODY = 65534
# All Blender runs on the deliverables share this many seconds; the reference's run and the
# measures need under two minutes of the verifier's 3600. Normal deliverables take 5-10 minutes,
# most of it the five renders.
DELIVERABLE_BUDGET = 3000
REFERENCE_TIMEOUT = 600


def cpu_count() -> int:
    """CPUs this sandbox may use: its cgroup quota, else the visible CPUs."""
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            return max(1, int(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return len(os.sched_getaffinity(0))


class Probe:
    """Runs blender_probe.py on one file in its own directory."""

    def __init__(self, root: Path):
        self.root = root
        self.untrusted = os.geteuid() == 0
        shutil.copy(HERE / "blender_probe.py", root / "blender_probe.py")
        shutil.copy(ASSETS / "validation_views.json", root / "validation_views.json")
        self.threads = str(cpu_count())
        self.deadline = time.monotonic() + DELIVERABLE_BUDGET

    def own(self, path: Path) -> None:
        if self.untrusted:
            for item in [path, *path.rglob("*")]:
                os.chown(item, NOBODY, NOBODY, follow_symlinks=False)

    def run(self, kind: str, source: Path, *, name: str = "", trusted: bool = False,
            render: bool = False, query: np.ndarray | None = None) -> tuple[dict, Path]:
        name = name or kind
        work = self.root / name
        work.mkdir()
        home = work / "home"
        home.mkdir()
        out = work / "out"
        args = ["--kind", kind, "--input", str(source), "--out-dir", str(out)]
        if render:
            args += ["--views", str(self.root / "validation_views.json")]
        if query is not None:
            np.save(work / "query.npy", query)
            args += ["--query", str(work / "query.npy"),
                     "--query-distance", str(scoring.COVERAGE_DISTANCE)]
        command = [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "-noaudio",
                   "-t", self.threads, "--python-exit-code", "1",
                   "--python", str(self.root / "blender_probe.py"), "--", *args]
        if self.untrusted and not trusted:
            self.own(work)
            command = ["setpriv", f"--reuid={NOBODY}", f"--regid={NOBODY}", "--clear-groups",
                       "--", *command]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "TMPDIR": str(home),
               "LP_NUM_THREADS": self.threads, "LANG": "C.UTF-8"}
        log = work / "blender.log"
        timeout = REFERENCE_TIMEOUT if trusted else max(1.0, self.deadline - time.monotonic())
        with open(log, "wb") as handle:
            try:
                completed = subprocess.run(command, cwd=work, env=env, stdout=handle,
                                           stderr=subprocess.STDOUT, timeout=timeout)
                code = completed.returncode
                exit_text = (f"exited {code}" if code >= 0 else
                             "was killed (SIGKILL: the sandbox's 16 GB of memory ran out)"
                             if code == -9 else f"was killed by signal {-code}")
            except subprocess.TimeoutExpired:
                if trusted:
                    raise
                completed = None
                exit_text = (f"was stopped after the deliverables' {DELIVERABLE_BUDGET} s of "
                             "Blender time ran out")
        status_file = out / "status.json"
        if completed is not None and status_file.is_file():
            return json.loads(status_file.read_text()), out
        stage_file = out / "stage.txt"
        stage = stage_file.read_text().strip() if stage_file.is_file() else "start"
        tail = log.read_text(errors="replace")[-1500:]
        if trusted:
            raise RuntimeError(f"Blender probe of the {name} failed at stage {stage!r} "
                               f"({exit_text}): {tail}")
        # Blender could not get through the agent's file (a crash, the sandbox's memory running
        # out, or the time budget): the deliverable fails, and the result says where and how.
        return {"loaded": False, "failed_step": stage,
                "error": f"Blender {exit_text} at the {stage} step", "log_tail": tail}, out


def load_geometry(out: Path) -> tuple[np.ndarray, np.ndarray]:
    with np.load(out / "geometry.npz") as data:
        return data["vertices"].astype(np.float64), data["triangles"].astype(np.int64)


def coverage(distances: np.ndarray) -> float:
    return float(np.mean(np.isfinite(distances) & (distances <= scoring.COVERAGE_DISTANCE)))


def face_vertices(vertices: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """The finite vertices used by some triangle (loose vertices and edges left out)."""
    used = vertices[np.unique(triangles)] if len(triangles) else vertices[:0]
    return used[np.isfinite(used).all(axis=1)]


def blender_failed(result: dict, status: dict, what: str) -> bool:
    """Record a Blender run that did not get through a deliverable as the deliverable's failure."""
    if "failed_step" not in status:
        return False
    result["failure"] = f"{status['error']} on {what}"
    return True


def verify() -> dict:
    result: dict = {"reward": 0.0}
    sizes = {}
    for key, name in FILES.items():
        path = SUBMISSION / name
        sizes[key] = path.stat().st_size if path.is_file() and not path.is_symlink() else 0
    result["sizes"] = sizes
    missing = [FILES[key] for key, size in sizes.items() if size <= 0]
    if missing:
        result["failure"] = f"missing or empty deliverables: {', '.join(missing)}"
        return result

    with tempfile.TemporaryDirectory(prefix="blender-verify-") as directory:
        root = Path(directory)
        incoming = root / "in"
        incoming.mkdir()
        for key in ("obj", "glb", "blend"):
            shutil.copyfile(SUBMISSION / FILES[key], incoming / FILES[key])
        probe = Probe(root)
        probe.own(incoming)
        os.chmod(root, 0o755)

        # The OBJ: its geometry after the default import (rendered last, after the cheap gates).
        status, obj_out = probe.run("obj", incoming / FILES["obj"])
        result["obj"] = status
        if blender_failed(result, status, FILES["obj"]):
            return result
        if not status.get("loaded") or not status.get("objects") or not status.get("triangles"):
            result["failure"] = "the OBJ does not import as a mesh with Blender's default OBJ importer"
            return result
        obj_vertices, obj_triangles = load_geometry(obj_out)
        obj_points = scoring.sample_surface(obj_vertices, obj_triangles, scoring.SAMPLES, seed=1)
        query = obj_points[:scoring.COVERAGE_SAMPLES] if len(obj_points) else obj_vertices[:scoring.COVERAGE_SAMPLES]

        # The GLB: it loads, and it holds the OBJ's model.
        status, glb_out = probe.run("glb", incoming / FILES["glb"], query=query)
        result["glb"] = status
        if blender_failed(result, status, FILES["glb"]):
            return result
        if not status.get("loaded") or not status.get("triangles"):
            result["failure"] = "the GLB does not import as a mesh with Blender's glTF importer"
            return result
        obj_faces = face_vertices(obj_vertices, obj_triangles)
        glb_faces = face_vertices(*load_geometry(glb_out))
        if len(obj_faces) == 0 or len(glb_faces) == 0:
            result["failure"] = "the OBJ or the GLB has no face with finite coordinates"
            return result
        offset = float(max(np.abs(glb_faces.min(axis=0) - obj_faces.min(axis=0)).max(),
                           np.abs(glb_faces.max(axis=0) - obj_faces.max(axis=0)).max()))
        result["glb_bbox_offset"] = offset
        result["glb_coverage"] = coverage(np.load(glb_out / "query_distance.npy"))
        if offset > scoring.GLB_BBOX_TOLERANCE or result["glb_coverage"] < scoring.COVERAGE_MIN:
            result["failure"] = ("the GLB and the OBJ, each through Blender's default importer, "
                                 "do not hold the same model")
            return result

        # final.blend: it opens, and its geometry covers the OBJ.
        status, blend_out = probe.run("blend", incoming / FILES["blend"], query=query)
        result["blend"] = status
        if blender_failed(result, status, FILES["blend"]):
            return result
        if not status.get("loaded"):
            result["failure"] = "final.blend does not open in Blender 5.0.1"
            return result
        result["blend_coverage"] = coverage(np.load(blend_out / "query_distance.npy"))
        if result["blend_coverage"] < scoring.COVERAGE_MIN:
            result["failure"] = "final.blend does not contain the OBJ's model"
            return result

        # The OBJ's five validation renders.
        status, render_out = probe.run("obj", incoming / FILES["obj"], name="render", render=True)
        if blender_failed(result, status, FILES["obj"]):
            result["render"] = status
            return result
        if not status.get("rendered"):
            raise RuntimeError(f"the OBJ imported once but not for rendering: {status}")

        # The reference, imported the same way.
        status, reference_out = probe.run("obj", ASSETS / "reconstructed_character.obj",
                                          name="reference", trusted=True)
        if not status.get("loaded") or not status.get("triangles"):
            raise RuntimeError(f"the reference OBJ did not load: {status}")
        reference_vertices, reference_triangles = load_geometry(reference_out)
        reference_points = scoring.sample_surface(reference_vertices, reference_triangles,
                                                  scoring.SAMPLES, seed=0)

        guide = json.loads((ASSETS / "scale_orientation_guide.json").read_text())
        ranges = guide["allowed_bounding_box_ranges"]
        geometry = scoring.geometry_score(
            obj_points, obj_vertices, reference_points,
            (float(ranges["min_scale_factor"]), float(ranges["max_scale_factor"])))
        views = json.loads((ASSETS / "validation_views.json").read_text())
        silhouettes = {}
        for view in views["per_view_cameras"]:
            name = Path(view["output_image_path"]).name
            silhouettes[view["view_name"]] = scoring.iou(
                scoring.silhouette(ASSETS / "views" / name),
                scoring.silhouette(render_out / "renders" / name))
        bbox = scoring.bbox_score(obj_vertices, guide)

    silhouette = float(np.mean(list(silhouettes.values())))
    g = geometry["score"]
    total = g * (WEIGHTS["geometry"] + WEIGHTS["silhouette"] * silhouette
                 + WEIGHTS["bbox"] * bbox["score"])
    result.update(
        reward=float(np.clip(total, 0.0, 1.0)), total=float(total),
        geometry=geometry["score"], fscore=geometry["fscore"], scale=geometry["size"],
        fscore_unscaled=geometry["fscore_unscaled"],
        fscore_rotated=geometry["fscore_rotated"], precision=geometry["precision"],
        recall=geometry["recall"], faces_back=int(geometry["faces_back"]),
        silhouette=silhouette, silhouettes=silhouettes, bbox=bbox["score"], bbox_detail=bbox)
    return result


write(verify())
