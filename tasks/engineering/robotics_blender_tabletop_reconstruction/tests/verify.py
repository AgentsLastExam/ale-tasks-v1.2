"""Score the tabletop reconstruction in a separate verifier with its own Blender 5.0.1.

The verifier receives the agent's whole output/ folder at its absolute path and restores its own
copy of input/ beside it, so textures the blend references by absolute or relative path under
either folder resolve as they did for the agent. reference.npz (from the reference scene, see
make_reference.py) and the supplied inputs in assets/ are the only reference data; the Blender
runs on the agent's blend cannot read them.

Blender on the deliverable runs as the unprivileged user nobody with --factory-startup,
--disable-autoexec, --python-exit-code 1 and empty BLENDER_USER_* directories, writing only to a
scratch directory (blender_probe.py); it measures and renders, and this process computes every
score from the raw outputs. A blend Blender cannot load scores 0; Blender crashing or running out
of the deliverable's time budget at a step fails what that step measures (the result names it).
The probe removes every driver and all animation data from the blend right after loading it,
in both runs on it, so no property can differ between the verifier's passes (blender_probe.py).
Each Blender run (measure, gate, albedo-ref) gets a fresh scratch tree, made after every process of
nobody is killed, inside a root-only parent; its log is root's, opened O_CREAT|O_EXCL|O_NOFOLLOW
beside that tree. When Blender exits, every process of nobody is killed again and the run's
outputs are read into memory at once, each a regular file opened without following links.

Score = geometry (0.30) + appearance (0.70), v1.1's split between scene facts and the image:

Geometry, from each named prop's world-space mesh (evaluated: modifiers applied, any way of
storing the transform), fitted rigidly to the supplied mesh (fit_pose in scoring.py; the fit
must show the object is the supplied mesh, unscaled):
- position (0.15): eleven checks of equal weight. For each prop, x and y of the scan origin
  within POSITION_TOL of the floor plan, and the mesh bottom between BOTTOM_RANGE (resting on the
  0.42 m tabletop and the floor plan's literal scan origin at z 0.44 both pass); the table: 95% of
  points sampled on the supplied table.obj lie within 3 mm of the surfaces of the rendered
  objects that stay inside the table's footprint (table.obj is modelled in place, so it is
  imported without moving it); and the active camera (camera_check): orthographic at
  CAMERA_LOCATION looking straight down with image x along world +x, CAMERA_WIDTHS across a
  16:9 frame, no shift, within CAMERA_TOL.
- rotation (0.10): per prop, upright (its up axis within ANGLE_TOL of world +Z) with its yaw
  within ANGLE_TOL of the reference (45, 120, 0 degrees, read from reference_render.png).
- exports (0.05): each of the three prop OBJs holds that prop's scene geometry (95% of its
  vertices within 2 mm of the scene object's and the reverse) and nothing else (its bounding box
  within EXPORT_BOX_TOL of the prop's on every side), and full_scene.obj holds all
  four objects (95% of each one's scene vertices within 2 mm of its vertices); coordinates are
  read as written, z-up metres (Blender's OBJ exporter with Up Z, Forward Y). MTL files,
  textures, triangles or quads make no difference. Each part's triangle surface must also
  agree in both directions at the same tolerance and coverage.

Appearance, from the verifier's own render: Cycles on the CPU, 64 samples, denoised, default
light paths, an orthographic top-down camera at the reference framing (2.2 m across 1920 x 1080
from (0, 0, 2)); only the three props and the table are visible, lit by the scene's lights and
world in its colour management. It counts only if verification_render.png is the scene's own
render: the verifier renders the scene from its active camera with its own render settings
(GATE in blender_probe.py) and the two images, reduced to 240 pixels wide, must differ by at most
GATE_MAX_DE (mean CIE76 colour difference) at the same aspect ratio. Local regions under the
saved camera must agree as well (scoring.local_agreement); otherwise appearance is 0.
Each measure gives full credit up to its first threshold and none beyond its second, linearly
between; a prop counts only when its geometry passed the shape check, it shows in the render
(30% of its reference area) and it is lit rather than self-lit: rendered again with every light
hidden and a black world, its mean luminance must stay under SELF_LIT_MAX of its lit value (an
emissive surface showing the reference image keeps it all); the table likewise. A prop also counts
only when its surface colour is its supplied scan texture (texture_checks): its Diffuse, Glossy and
Transmission Color passes added, with every Principled BSDF's metallic, specular and other
non-diffuse weights set to 0 for that render (so its base colour is measured whole, metallic or
not), rendered from the same scene and camera as the main render at 0.29 mm a pixel, against the
same passes of the verifier's own copy of the scan with the supplied texture at the fitted pose
(scoring.texture_match): over 6.9 mm squares of the prop, the median share of the prop's fine
detail (0.2-0.9 mm, below the reference render's 1.15 mm pixel) that an affine colour transform of
the scan's explains must be at least TEXTURE_MIN. Global grades, hue and saturation, curves,
baked ambient occlusion, a fully metallic material, a decimated mesh or a texture resized to
1024 px keep it at 0.84-1 (the reference solution, the gpt-6-astra and gpt-5.6-sol runs' scenes
and the calibration variants); the reference render projected onto the prop (its 1.15 mm pixels
interpolated), also only on its upward faces or on a metallic prop, stays at or below 0.48, and a
flat colour or a missing texture at 0. Fine detail alone can survive a mix with a projection.
Check the decoded layout of each contributing image separately; the rendered detail test
assesses the effective mapping rather than requiring particular UV nodes or image paths.
- colour (0.175): per prop, CIEDE2000 between the mean Lab colour inside its mask in the
  verifier's render and inside the same prop's mask in reference_render.png: PROP_DE.
- table (0.175): mean colour (a*b* distance) and brightness (|L*| difference) of the open
  tabletop (the table's pixels away from the props and the edges, which the table must cover)
  against reference_render.png: TABLE_AB and TABLE_L, equal halves.
- shadows (0.175): per prop, the direction of its main shadow on the table against the reference
  scene's (scoring.shadow_lobes: the darkening the prop causes, render with props against render
  without, and the lobe of its strongest part): SHADOW_ANGLE, times its darkness (the lobe's peak
  darkening over the reference's): SHADOW_DARK; a shadow weaker than SHADOW_MIN of the
  reference's, or whose lobe lies closer to the prop than SHADOW_MIN of the reference's distance
  (shading all around it, no direction), earns nothing.
- similarity (0.175): per prop, SSIM of L* inside its reference mask between the verifier's
  render (aligned on the prop's centroid) and reference_render.png: PROP_SSIM.
Thresholds were set on the reference scene (the reference solution; every measure full) and on
valid variants of it (see calibration/).
"""

from __future__ import annotations

import io
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from orbit_verify import write

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scoring  # noqa: E402

BASE = Path("/media/user/data/agenthle/engineering/robotics_blender_tabletop_reconstruction/base")
OUTPUT = BASE / "output"
INPUT = BASE / "input"
ASSETS = HERE / "assets"
BLENDER = "/opt/blender-5.0.1/blender"
NOBODY = 65534
BUDGET = 2400  # seconds of Blender time for both runs on the deliverable
REFERENCE_TIMEOUT = 600  # the run on the verifier's own scans alone
# What blender_probe.py writes to its out/ directory; read into memory when its run ends.
OUT_FILES = ("stage.txt", "status.json", "geometry.npz", "sources.npz", "table_distance.npy", "gate.png",
             "main.png", "noprops.png", "unlit.png", "mask.png",
             *(f"{kind}_{n}.{ext}" for n in (1, 2, 3)
               for kind, ext in (("albedo", "npy"), ("mask", "png"), ("ref_albedo", "npy"))))
OUT_LIMIT = 4 * 1024 ** 3
LOG_TAIL = 1200

PROPS = ("mustard_bottle", "mug", "potted_meat_can")
MESH_DIRS = {"mustard_bottle": "006_mustard_bottle", "mug": "025_mug",
             "potted_meat_can": "010_potted_meat_can"}
PLAN = {"mustard_bottle": (0.15, 0.20), "mug": (-0.20, -0.10), "potted_meat_can": (0.10, -0.30)}
YAW = {"mustard_bottle": 45.0, "mug": 120.0, "potted_meat_can": 0.0}
POSITION_TOL = 0.02
BOTTOM_RANGE = (0.415, 0.445)
ANGLE_TOL = 8.0
TABLE_SURFACE_TOL = 0.003
EXPORT_TOL = 0.002
SHARE = 0.95

WEIGHTS = {"position": 0.15, "rotation": 0.10, "exports": 0.05,
           "colour": 0.175, "table": 0.175, "shadows": 0.175, "similarity": 0.175}
GATE_MAX_DE = 2.0
PROP_DE = (3.0, 12.0)
TABLE_AB = (1.5, 6.0)
TABLE_L = (1.5, 6.0)
SHADOW_ANGLE = (20.0, 50.0)
SHADOW_MIN = 0.4
SHADOW_DARK = (1.6, 3.0)
PROP_SSIM = (0.85, 0.45)
SELF_LIT_MAX = 0.25
TEXTURE_MIN = 0.65
EXPORT_BOX_TOL = 0.02
CAMERA_LOCATION = (0.0, 0.0, 2.0)
CAMERA_WIDTHS = (1.6, 2.2)
CAMERA_TOL = {"location": 0.01, "angle": 1.0, "width": 0.01, "aspect": 0.01, "shift": 0.001}

REF_W, REF_H = 1920, 1080
FRAME_OFFSET = (104, 28)
PIXEL = 2.2 / REF_W
SHADOW_RADIUS = 0.15  # metres around each prop's centroid
TABLE_CLEARANCE = 0.2  # metres around each prop left out of the open tabletop


def round_floats(value):
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        return round(value, 5) if np.isfinite(value) else str(value)
    if isinstance(value, dict):
        return {k: round_floats(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [round_floats(v) for v in value]
    return value


def cpu_count() -> int:
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            return max(1, int(int(quota) / int(period)))
    except (OSError, ValueError):
        pass
    return len(os.sched_getaffinity(0))


def restore_layout() -> None:
    """The verifier's copy of input/ beside the collected output/, readable by the probe user."""
    BASE.mkdir(parents=True, exist_ok=True)
    if INPUT.is_symlink() or INPUT.is_file():
        INPUT.unlink()
    elif INPUT.exists():
        shutil.rmtree(INPUT)
    shutil.copytree(ASSETS / "input", INPUT, symlinks=False)
    path = BASE
    while path != path.parent:
        if path.is_dir() and not path.is_symlink():
            os.chmod(path, os.stat(path).st_mode | 0o755)
        path = path.parent
    for root in (INPUT, OUTPUT):
        if not root.is_dir() or root.is_symlink():
            continue
        os.chmod(root, 0o755)
        for directory, dirs, files in os.walk(root):
            for name in dirs:
                item = Path(directory) / name
                if not item.is_symlink():
                    os.chmod(item, 0o755)
            for name in files:
                item = Path(directory) / name
                if item.is_file() and not item.is_symlink():
                    os.chmod(item, 0o644)


def _unlisted_group(entry: str) -> dict[str, str] | None:
    """The status of a thread group whose task directory cannot be listed, if it may still have a
    live thread. gVisor cannot list the task directory of a group whose leader has exited while
    another thread runs on; there the group's own status, a zombie that still counts more than one
    thread, stands for it."""
    try:
        with open(f"/proc/{entry}/status") as handle:
            fields = dict(line.split(":", 1) for line in handle if ":" in line)
    except OSError:
        return None
    state = fields.get("State", "").split()
    if state and state[0] in ("Z", "X") and int((fields.get("Threads") or "1").strip() or 1) < 2:
        return None
    return fields


def nobody_pids() -> list[int]:
    """Thread groups (by tgid) with a live thread whose real, effective or saved uid is nobody's.
    Every thread is looked at (/proc/<pid>/task/*): a leader that ended with SYS_exit is a zombie
    while its sibling threads keep running, and SIGKILL to its tgid kills them."""
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            tids = os.listdir(f"/proc/{entry}/task")
        except OSError:
            fields = _unlisted_group(entry)
            if fields is not None and str(NOBODY) in fields.get("Uid", "").split()[:3]:
                found.append(int(entry))
            continue
        for tid in tids:
            try:
                with open(f"/proc/{entry}/task/{tid}/status") as handle:
                    fields = dict(line.split(":", 1) for line in handle if ":" in line)
            except OSError:
                continue
            state = fields.get("State", "").split()
            if state and state[0] in ("Z", "X"):
                continue
            if str(NOBODY) in fields.get("Uid", "").split()[:3]:
                found.append(int(entry))
                break
    return found


def kill_nobody() -> int:
    """SIGKILL every thread group of nobody until no live thread of it is left; returns how many
    were alive the first time."""
    first = None
    for _ in range(600):
        pids = nobody_pids()
        if first is None:
            first = len(pids)
        if not pids:
            return first
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.05)
    raise RuntimeError(f"threads of nobody survive SIGKILL: {nobody_pids()}")


def open_log(path: Path) -> int:
    """A new root-owned log file, never an existing file or a link put there."""
    return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)


def open_directory(name: str | Path, parent: int | None = None) -> int:
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)


def read_regular(parent: int, name: str, limit: int, tail: bool = False) -> tuple[bytes | None, str | None]:
    """``name`` in the directory open at ``parent`` when it is a regular file of at most ``limit``
    bytes (its last ``limit`` bytes with ``tail``), opened without following a link or blocking
    on a FIFO; otherwise (None, why)."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent)
    except FileNotFoundError:
        return None, "missing"
    except OSError as error:  # ELOOP: a link
        return None, f"not a regular file ({error.strerror})"
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            return None, "not a regular file"
        if info.st_size > limit:
            if not tail:
                return None, f"larger than {limit} bytes"
            handle.seek(info.st_size - limit)
        data = handle.read(limit + 1)
    if len(data) > limit:
        return None, f"larger than {limit} bytes"
    return data, None


class Blender:
    """Runs blender_probe.py on the agent's blend, each run in a fresh scratch tree."""

    def __init__(self, root: Path):
        self.root = root  # root's, 0755: nobody can create or replace anything in it
        self.untrusted = os.geteuid() == 0
        shutil.copy(HERE / "blender_probe.py", root / "blender_probe.py")
        self.threads = str(cpu_count())
        self.deadline = time.monotonic() + BUDGET
        self.killed = 0  # nobody's thread groups found alive before or after a run

    def run(self, mode: str, extra: list[str],
            timeout: float | None = None) -> tuple[dict, dict[str, bytes], str | None]:
        """(status, the probe's outputs by name, failure or None). Without `timeout`, the run
        shares the deliverable's BUDGET."""
        if self.untrusted:  # nothing of an earlier run is alive when this run's tree is made
            self.killed += kill_nobody()
        run_dir = Path(tempfile.mkdtemp(prefix=f"{mode}-", dir=self.root))
        os.chmod(run_dir, 0o755)
        work = run_dir / "work"
        home = work / "home"
        user_dirs = {name: home / name.lower() for name in (
            "BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES",
            "BLENDER_USER_EXTENSIONS", "BLENDER_USER_RESOURCES")}
        for directory in user_dirs.values():
            directory.mkdir(parents=True)
        out = work / "out"
        out.mkdir()
        command = [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "-noaudio",
                   "-t", self.threads, "--python-exit-code", "1",
                   "--python", str(self.root / "blender_probe.py"), "--",
                   "--blend", str(OUTPUT / "scene.blend"), "--out", str(out), "--mode", mode,
                   "--threads", self.threads, *extra]
        if self.untrusted:
            for directory in [work, home, *user_dirs.values(), out]:
                fd = open_directory(directory)
                try:
                    os.fchown(fd, NOBODY, NOBODY)
                finally:
                    os.close(fd)
            command = ["setpriv", f"--reuid={NOBODY}", f"--regid={NOBODY}", "--clear-groups",
                       "--", *command]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "TMPDIR": str(home), "LANG": "C.UTF-8",
               "LP_NUM_THREADS": self.threads, "OMP_NUM_THREADS": self.threads,
               **{k: str(v) for k, v in user_dirs.items()}}
        failure = None
        with os.fdopen(open_log(run_dir / "blender.log"), "wb") as handle:
            try:
                limit = timeout if timeout is not None else max(1.0, self.deadline - time.monotonic())
                completed = subprocess.run(command, cwd=work, env=env, stdout=handle,
                                           stderr=subprocess.STDOUT, timeout=limit)
                code = completed.returncode
                if code != 0:
                    failure = (f"exited {code}" if code >= 0 else
                               "was killed (out of memory)" if code == -9 else
                               f"was killed by signal {-code}")
            except subprocess.TimeoutExpired:
                failure = (f"ran out of its {timeout} s" if timeout is not None else
                           f"ran out of the deliverable's {BUDGET} s of Blender time")
            finally:
                if self.untrusted:
                    self.killed += kill_nobody()
        files: dict[str, bytes] = {}
        top = open_directory(run_dir)
        try:
            log, _ = read_regular(top, "blender.log", LOG_TAIL, tail=True)
            try:
                work_fd = open_directory("work", top)
                try:
                    out_fd = open_directory("out", work_fd)
                finally:
                    os.close(work_fd)
            except OSError:
                out_fd = None
            if out_fd is not None:
                try:
                    for name in OUT_FILES:
                        data, _ = read_regular(out_fd, name, OUT_LIMIT)
                        if data is not None:
                            files[name] = data
                finally:
                    os.close(out_fd)
        finally:
            os.close(top)
        stage = files.get("stage.txt", b"start").decode("utf-8", "replace").strip()[:40]
        status = {}
        try:
            status = json.loads(files["status.json"])
        except (KeyError, ValueError):
            pass  # no status: Blender stopped before writing one (the stage says where)
        if failure is None and stage != "done" and status.get("loaded", True):
            failure = "stopped early"
        if failure is not None:
            tail = (log or b"").decode("utf-8", "replace")[-LOG_TAIL:]
            failure = f"Blender {failure} at the {stage} step: {tail}"
        return status, files, failure


def crop(image: np.ndarray, half: bool = False) -> np.ndarray:
    x0, y0 = FRAME_OFFSET
    if half:
        return image[y0 // 2:y0 // 2 + REF_H // 2, x0 // 2:x0 // 2 + REF_W // 2]
    return image[y0:y0 + REF_H, x0:x0 + REF_W]


def load_array(files: dict[str, bytes], name: str):
    """np.load of one of the probe's outputs, from the bytes read when its run ended."""
    if name not in files:
        raise RuntimeError(f"the verifier's {name} is missing")
    return np.load(io.BytesIO(files[name]), allow_pickle=False)


def angle_between(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    cosine = float(a @ b / max(np.linalg.norm(a) * np.linalg.norm(b), 1e-12))
    return float(np.degrees(np.arccos(min(1.0, max(-1.0, cosine)))))


def camera_check(info: dict | None) -> dict:
    """The active camera is the instructed one: orthographic at (0, 0, 2) looking straight down,
    the image's x along world +x, 2.2 m (the reference) or 1.6 m (the floor plan) across a 16:9
    frame, no lens shift."""
    if not info:
        return {"ok": False, "error": "no active camera"}
    if info.get("type") != "ORTHO":
        kind = info.get("type") or info.get("object_type")
        return {"ok": False, "error": f"the active camera is {kind}, not orthographic"}
    matrix = np.array(info["matrix"], dtype=np.float64)
    x_axis, z_axis = matrix[:3, 0], matrix[:3, 2]
    resolution = info["resolution"]
    aspect = resolution[0] * info["pixel_aspect"][0] / max(resolution[1] * info["pixel_aspect"][1], 1e-9)
    fit = info.get("sensor_fit", "AUTO")
    horizontal = fit == "HORIZONTAL" or (fit == "AUTO" and aspect >= 1)
    width = info["ortho_scale"] if horizontal else info["ortho_scale"] * aspect
    check = {
        "location_error": float(np.linalg.norm(matrix[:3, 3] - np.array(CAMERA_LOCATION))),
        "view_angle_error": angle_between(-z_axis, (0, 0, -1)),
        "roll_error": angle_between(x_axis, (1, 0, 0)),
        "width": float(width), "aspect": float(aspect), "shift": info.get("shift", [0, 0]),
    }
    check["ok"] = bool(
        check["location_error"] <= CAMERA_TOL["location"]
        and check["view_angle_error"] <= CAMERA_TOL["angle"]
        and check["roll_error"] <= CAMERA_TOL["angle"]
        and min(abs(width - w) for w in CAMERA_WIDTHS) <= CAMERA_TOL["width"]
        and abs(aspect / (16 / 9) - 1) <= CAMERA_TOL["aspect"]
        and max(abs(v) for v in check["shift"]) <= CAMERA_TOL["shift"])
    return check


def score_geometry(result: dict, status: dict, files: dict[str, bytes]) -> dict:
    """Position, rotation and exports; returns the scene vertices per object for the exports."""
    with load_array(files, "geometry.npz") as data:
        arrays = {key: data[key] for key in data.files}
    poses, position_checks, rotation_checks = {}, [], []
    for name in PROPS:
        vertices = arrays.get(f"{name}_vertices")
        info = dict(status["props"][name])
        if vertices is None or len(vertices) == 0:
            info["pose"] = {"shape_ok": False, "error": "no mesh object with this name in the scene"}
        else:
            source = scoring.SourceMesh(INPUT / "meshes" / MESH_DIRS[name] / "textured.obj")
            info["pose"] = scoring.fit_pose(source, vertices)
        pose = info["pose"]
        ok = pose["shape_ok"]
        checks = {
            "x": ok and abs(pose["origin"][0] - PLAN[name][0]) <= POSITION_TOL + 1e-9,
            "y": ok and abs(pose["origin"][1] - PLAN[name][1]) <= POSITION_TOL + 1e-9,
            "z": ok and BOTTOM_RANGE[0] - 1e-9 <= pose["bottom"] <= BOTTOM_RANGE[1] + 1e-9,
        }
        upright = ok and pose["tilt_deg"] <= ANGLE_TOL
        yaw_error = scoring.angle_difference(pose["yaw_deg"], YAW[name]) if ok else None
        checks["rotation"] = bool(upright and yaw_error <= ANGLE_TOL)
        info["yaw_error_deg"] = yaw_error
        info["checks"] = checks
        position_checks += [checks["x"], checks["y"], checks["z"]]
        rotation_checks.append(checks["rotation"])
        poses[name] = info
    distance = load_array(files, "table_distance.npy")
    table_share = float(np.mean(np.isfinite(distance) & (distance <= TABLE_SURFACE_TOL)))
    table_ok = table_share >= SHARE
    position_checks.append(table_ok)
    camera = status.get("active_camera")
    result["camera"] = camera_check(camera)
    if camera and "projection" in camera:
        workspace = {name: arrays[f"{name}_vertices"] for name in PROPS
                     if f"{name}_vertices" in arrays}
        workspace["table"] = np.array([[-0.4, -0.6, 0.42], [-0.4, 0.6, 0.42],
                                       [0.4, -0.6, 0.42], [0.4, 0.6, 0.42]])
        view = scoring.workspace_view(camera, workspace)
        result["camera"]["workspace"] = view
        result["camera"]["ok"] &= view["ok"]
    position_checks.append(result["camera"]["ok"])
    result["props"] = poses
    result["table_geometry"] = {"parts": status.get("table_parts", []), "surface_share": table_share,
                                "ok": table_ok}

    exports = {}
    scene_vertices = {name: arrays.get(f"{name}_vertices", np.zeros((0, 3))) for name in PROPS}
    scene_vertices["table"] = arrays["table_vertices"] if table_ok else np.zeros((0, 3))
    parts = {name: (scene, arrays[f"{name}_triangles"]) for name, scene in scene_vertices.items()
             if len(scene)}
    for name in PROPS:
        vertices, triangles, error = scoring.read_obj(OUTPUT / f"{name}.obj")
        scene = scene_vertices[name] if poses[name]["pose"]["shape_ok"] else np.zeros((0, 3))
        entry = {"error": error, "vertices": int(len(vertices)), "faces": int(len(triangles))}
        if error is None and len(triangles) and len(scene):
            entry["in_scene"] = scoring.fraction_within(vertices, scene, EXPORT_TOL)
            entry["covers_scene"] = scoring.fraction_within(scene, vertices, EXPORT_TOL)
            entry["box_error"] = float(max(np.abs(vertices.min(axis=0) - scene.min(axis=0)).max(),
                                           np.abs(vertices.max(axis=0) - scene.max(axis=0)).max()))
            entry["ok"] = (entry["in_scene"] >= SHARE and entry["covers_scene"] >= SHARE
                           and entry["box_error"] <= EXPORT_BOX_TOL)
            if entry["ok"]:
                surface = scoring.export_surfaces({name: parts[name]}, vertices, triangles, EXPORT_TOL)
                entry["surface"] = surface[name]
                entry["ok"] = min(surface[name].values()) >= SHARE
        else:
            entry["ok"] = False
        exports[f"{name}.obj"] = entry
    vertices, triangles, error = scoring.read_obj(OUTPUT / "full_scene.obj")
    entry = {"error": error, "vertices": int(len(vertices)), "faces": int(len(triangles))}
    if error is None and len(triangles):
        covered = {}
        for name, scene in scene_vertices.items():
            usable = len(scene) and (name == "table" or poses[name]["pose"]["shape_ok"])
            covered[name] = scoring.fraction_within(scene, vertices, EXPORT_TOL) if usable else 0.0
        entry["covers"] = covered
        entry["ok"] = all(value >= SHARE for value in covered.values())
        if entry["ok"]:
            entry["surface"] = scoring.export_surfaces(parts, vertices, triangles, EXPORT_TOL)
            entry["ok"] = all(min(part.values()) >= SHARE for part in entry["surface"].values())
    else:
        entry["ok"] = False
    exports["full_scene.obj"] = entry
    result["exports"] = exports

    result["position"] = float(np.mean(position_checks))
    result["rotation"] = float(np.mean(rotation_checks))
    result["export"] = float(np.mean([entry["ok"] for entry in exports.values()]))
    return poses


def gate_check(result: dict, gate_status: dict, gate_files: dict[str, bytes],
               gate_failure: str | None) -> bool:
    gate: dict = {"failure": gate_failure}
    result["gate"] = gate
    agent, error = scoring.load_rgb(OUTPUT / "verification_render.png")
    if agent is None:
        gate["error"] = f"verification_render.png: {error}"
        return False
    gate["agent_size"] = [int(agent.shape[1]), int(agent.shape[0])]
    detail = gate_status.get("gate", {})
    gate["render"] = detail
    if detail.get("no_camera"):
        gate["error"] = "the scene has no active camera"
        return False
    view = result["camera"].get("workspace")
    if not view or not view["ok"]:
        gate["error"] = "the active camera clips or misses the workspace"
        return False
    if "gate.png" not in gate_files:
        gate["error"] = "the verifier could not render the scene from its camera"
        return False
    rendered, error = scoring.load_rgb(gate_files["gate.png"])
    if rendered is None:
        raise RuntimeError(f"the verifier's own gate render is unreadable: {error}")
    ratio_agent = agent.shape[1] / agent.shape[0]
    ratio_render = rendered.shape[1] / rendered.shape[0]
    gate["aspect"] = [ratio_agent, ratio_render]
    if abs(ratio_agent / ratio_render - 1) > 0.01:
        gate["error"] = "verification_render.png does not have the aspect ratio of the scene's camera"
        return False
    width = 240
    height = max(1, round(width / ratio_render))

    def small(rgb):
        image = Image.fromarray(np.clip(rgb + 0.5, 0, 255).astype(np.uint8))
        return scoring.srgb_to_lab(np.asarray(image.resize((width, height), Image.BOX), dtype=np.float64))

    difference = np.linalg.norm(small(agent) - small(rendered), axis=2)
    gate["mean_de"] = float(difference.mean())
    gate["p90_de"] = float(np.percentile(difference, 90))
    gate["local"] = scoring.local_agreement(agent, rendered, view["regions"])
    gate["ok"] = gate["mean_de"] <= GATE_MAX_DE and gate["local"]["ok"]
    if not gate["ok"]:
        gate["error"] = "verification_render.png is not a render of scene.blend from its active camera"
    return gate["ok"]


def texture_checks(result: dict, poses: dict, status: dict, files: dict[str, bytes],
                   blender: "Blender", root: Path) -> dict:
    """Each prop's surface colour against the verifier's render of its supplied scan texture at the
    fitted pose (scoring.texture_match); returns {name: passed}."""
    crops = status.get("albedo_crops") or {}
    spec = {"props": {}}
    for index, name in enumerate(PROPS, start=1):
        pose = poses[name]["pose"]
        rendered = f"albedo_{index}.npy" in files and f"mask_{index}.png" in files
        if name in crops and pose.get("shape_ok") and rendered:
            spec["props"][name] = {"index": index, "crop": crops[name], "rotation": pose["rotation"],
                                   "origin": pose["origin"],
                                   "mesh": str(INPUT / "meshes" / MESH_DIRS[name] / "textured.obj")}
    checks = {name: {"passed": False, "tested": False,
                     "reason": "shape failed" if not poses[name]["pose"]["shape_ok"] else "no albedo crop"}
              for name in PROPS}
    result["texture"] = checks
    if not spec["props"]:
        return {name: False for name in PROPS}
    spec_path = root / "albedo_spec.json"
    spec_path.write_text(json.dumps(spec))
    os.chmod(spec_path, 0o644)
    status_ref, reference, failure = blender.run("albedo-ref", ["--albedo-spec", str(spec_path)],
                                                 timeout=REFERENCE_TIMEOUT)
    if failure is not None or not status_ref.get("albedo_ref_done"):
        raise RuntimeError(f"the verifier's albedo render of the supplied scans failed: {failure}")
    with load_array(files, "sources.npz") as images, load_array(reference, "sources.npz") as scans:
        sources = {name: [{**item, **scoring.scan_source(images[item["key"]], scans[name])}
                          for item in status["colour_sources"][name]] for name in spec["props"]}
    for name, entry in spec["props"].items():
        index = entry["index"]
        agent = load_array(files, f"albedo_{index}.npy")
        mask = scoring.decode_mask(files[f"mask_{index}.png"]) == index
        if f"ref_albedo_{index}.npy" not in reference:
            raise RuntimeError(f"the verifier's albedo render of the {name} scan is missing")
        match = scoring.texture_match(agent, mask, load_array(reference, f"ref_albedo_{index}.npy"))
        match["tested"] = True
        match["sources"] = sources[name]
        match["sources_ok"] = all(item["ok"] for item in sources[name])
        match["passed"] = match["sources_ok"] and match["fine"] >= TEXTURE_MIN
        checks[name] = match
    return {name: checks[name]["passed"] for name in PROPS}


def score_appearance(result: dict, poses: dict, files: dict[str, bytes], textured: dict) -> dict:
    reference_image, error = scoring.load_rgb(ASSETS / "input" / "reference_render.png")
    if reference_image is None:
        raise RuntimeError(f"reference render unreadable: {error}")
    with np.load(ASSETS / "reference.npz") as data:
        ref_labels = data["labels"]
        ref_shadow = {name: (data[f"{name}_shadow"], float(data[f"{name}_peak"])) for name in PROPS}
    main, error = scoring.load_rgb(files.get("main.png", b""))
    noprops, error2 = scoring.load_rgb(files.get("noprops.png", b""))
    if main is None or noprops is None or "mask.png" not in files:
        raise RuntimeError(f"the verifier's renders are missing: {error} {error2}")
    unlit, error3 = scoring.load_rgb(files.get("unlit.png", b""))
    if unlit is None:
        raise RuntimeError(f"the verifier's unlit render is missing: {error3}")
    main = crop(main)
    noprops = crop(noprops, half=True)
    unlit = unlit[FRAME_OFFSET[1] // 4:FRAME_OFFSET[1] // 4 + REF_H // 4,
                  FRAME_OFFSET[0] // 4:FRAME_OFFSET[0] // 4 + REF_W // 4]
    labels = crop(scoring.decode_mask(files["mask.png"]))
    main_lab = scoring.srgb_to_lab(main)
    ref_lab = scoring.srgb_to_lab(reference_image)
    shadows = scoring.shadow_lobes(main, noprops, labels)
    self_lit = scoring.self_lit_share(main, unlit, labels)

    detail = {}
    colour, similarity, shadow_scores = [], [], []
    for index, name in enumerate(PROPS, start=1):
        entry: dict = {}
        agent_mask = ndimage.binary_erosion(labels == index, iterations=2)
        ref_mask = ndimage.binary_erosion(ref_labels == index, iterations=2)
        entry["pixels"] = int(agent_mask.sum())
        entry["reference_pixels"] = int(ref_mask.sum())
        entry["self_lit"] = self_lit.get(index)
        usable = (poses[name]["pose"]["shape_ok"] and agent_mask.sum() >= 0.3 * ref_mask.sum()
                  and self_lit.get(index, 0.0) <= SELF_LIT_MAX and textured.get(name, False))
        entry["usable"] = bool(usable)
        if usable:
            ref_mean = ref_lab[ref_mask].mean(axis=0)
            agent_mean = main_lab[agent_mask].mean(axis=0)
            entry["delta_e"] = scoring.delta_e2000(ref_mean, agent_mean)
            entry["colour"] = scoring.linear(entry["delta_e"], *PROP_DE)
            shift = np.round(scoring.centroid(ref_mask) - scoring.centroid(agent_mask)).astype(int)
            moved = scoring.shift_image(main_lab[..., 0], int(shift[0]), int(shift[1]))
            ys, xs = np.nonzero(ref_mask)
            y0, y1 = max(0, ys.min() - 12), ys.max() + 13
            x0, x1 = max(0, xs.min() - 12), xs.max() + 13
            ssim = scoring.ssim_map(ref_lab[y0:y1, x0:x1, 0], moved[y0:y1, x0:x1])
            entry["ssim"] = float(ssim[ref_mask[y0:y1, x0:x1]].mean())
            entry["similarity"] = scoring.linear(entry["ssim"], *PROP_SSIM)
            offset, peak = shadows.get(name, (None, 0.0))
            ref_offset, ref_peak = ref_shadow[name]
            if offset is None or peak <= 0:
                entry["shadow"] = 0.0
            else:
                entry["shadow_strength"] = peak / ref_peak
                entry["shadow_reach"] = float(np.linalg.norm(offset) / np.linalg.norm(ref_offset))
                entry["shadow_angle_error"] = scoring.angle_difference(
                    float(np.degrees(np.arctan2(offset[1], offset[0]))),
                    float(np.degrees(np.arctan2(ref_offset[1], ref_offset[0]))))
                visible = entry["shadow_strength"] >= SHADOW_MIN and entry["shadow_reach"] >= SHADOW_MIN
                direction = scoring.linear(entry["shadow_angle_error"], *SHADOW_ANGLE)
                darkness = scoring.linear(entry["shadow_strength"], *SHADOW_DARK)
                entry["shadow"] = direction * darkness if visible else 0.0
        else:
            entry.update(colour=0.0, similarity=0.0, shadow=0.0)
        colour.append(entry["colour"])
        similarity.append(entry["similarity"])
        shadow_scores.append(entry["shadow"])
        detail[name] = entry

    # The open tabletop: the reference table's pixels away from the props and the edges.
    open_table = ndimage.binary_erosion(ref_labels == 4, iterations=12)
    yy, xx = np.mgrid[0:REF_H, 0:REF_W]
    for index in (1, 2, 3):
        cx, cy = scoring.centroid(ref_labels == index)
        open_table &= (xx - cx) ** 2 + (yy - cy) ** 2 > (TABLE_CLEARANCE / PIXEL) ** 2
    table: dict = {"coverage": float(np.mean(labels[open_table] == 4)), "self_lit": self_lit.get(4)}
    if (result["table_geometry"]["ok"] and table["coverage"] >= SHARE
            and self_lit.get(4, 0.0) <= SELF_LIT_MAX):
        agent_mean = main_lab[open_table & (labels == 4)].mean(axis=0)
        ref_mean = ref_lab[open_table].mean(axis=0)
        table["lab"] = agent_mean.tolist()
        table["reference_lab"] = ref_mean.tolist()
        table["ab_difference"] = float(np.hypot(*(agent_mean[1:] - ref_mean[1:])))
        table["l_difference"] = float(abs(agent_mean[0] - ref_mean[0]))
        table["score"] = 0.5 * (scoring.linear(table["ab_difference"], *TABLE_AB)
                                + scoring.linear(table["l_difference"], *TABLE_L))
    else:
        table["score"] = 0.0
    result["appearance_detail"] = {"props": detail, "table": table}
    return {"colour": float(np.mean(colour)), "table": table["score"],
            "shadows": float(np.mean(shadow_scores)), "similarity": float(np.mean(similarity))}


def verify() -> dict:
    result: dict = {"reward": 0.0}
    scene = OUTPUT / "scene.blend"
    if scene.is_symlink() or not scene.is_file() or scene.stat().st_size == 0:
        result["failure"] = "output/scene.blend is missing or empty"
        return result
    restore_layout()
    with tempfile.TemporaryDirectory(prefix="tabletop-verify-") as directory:
        root = Path(directory)
        os.chmod(root, 0o755)
        blender = Blender(root)
        table_vertices, table_triangles, _ = scoring.read_obj(INPUT / "meshes" / "table.obj")
        points = root / "table_points.npy"
        np.save(points, scoring.sample_surface(table_vertices, table_triangles, 20000, seed=11))
        os.chmod(points, 0o644)

        status, measured, failure = blender.run("measure", ["--table-points", str(points)])
        result["blend"] = {k: status.get(k) for k in ("loaded", "scene", "engine", "camera", "texts",
                                                      "missing_images", "lights", "other_geometry",
                                                      "animation_removed", "animation_left")}
        if not status.get("loaded"):
            result["failure"] = failure or f"scene.blend does not open in Blender 5.0.1: {status.get('error')}"
            return result
        if not status.get("geometry_done"):
            result["failure"] = failure or "the scene's geometry could not be read"
            return result
        poses = score_geometry(result, status, measured)
        geometry = (WEIGHTS["position"] * result["position"] + WEIGHTS["rotation"] * result["rotation"]
                    + WEIGHTS["exports"] * result["export"])

        appearance = {"colour": 0.0, "table": 0.0, "shadows": 0.0, "similarity": 0.0}
        if failure is not None or not status.get("appearance_done"):
            result["appearance_failure"] = failure or "the verifier's renders did not finish"
        elif status.get("animation_left"):
            result["appearance_failure"] = (f"drivers or animation on {status['animation_left']} "
                                            "datablocks could not be removed")
        else:
            gate_status, gate_files, gate_failure = blender.run("gate", [])
            if gate_check(result, gate_status, gate_files, gate_failure):
                textured = texture_checks(result, poses, status, measured, blender, root)
                appearance = score_appearance(result, poses, measured, textured)
    result.update(appearance)
    total = geometry + sum(WEIGHTS[key] * value for key, value in appearance.items())
    result["geometry"] = geometry
    result["appearance"] = total - geometry
    result["reward"] = float(min(1.0, max(0.0, total)))
    return result


if __name__ == "__main__":
    write(round_floats(verify()))
