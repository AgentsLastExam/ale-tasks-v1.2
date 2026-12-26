"""Score the rigged animation: file gates, a one-character check, a scene check of final.blend,
then the frame score.

Gates (v1.1's, each failure scores 0): final.blend is a non-empty file; mesh_seq holds exactly 60
files ending in .obj; frame_0001.obj .. frame_0060.obj exist and each has a surface. v1.1's
fallback layout output/final.blend + output/mesh_seq is used when output/submission/ holds
neither.

One character (new; failure scores 0): the instruction asks to preserve the character's
topology, and no frame's surface area (its triangles as read) may exceed MAX_AREA_RATIO times the
pristine character.obj's (1.909 m^2). Without it the frame score credits extra copies: it
measures the reference to the nearest submitted surface and averages every submitted surface,
so copies in other plausible poses lower the distance. The rebuilt Task's sol and astra
characters in one scene, both rigged and exported, scored 0.725 against 0.640 and 0.616 alone
(case two_rigged_characters_union, 2.03x the area), and sol's rig copied twice with its action
shifted by -3 and +3 frames 0.687 (case time_shifted_rig_copies, 3.03x). One character's frames
stay near 1: the reference 0.991-1.0015, Properties: Render 0.989-0.999, the body alone
0.93-0.94, the Rigify rig up to 1.003, sol's run up to 1.010 and astra's up to 1.021 (skin
stretched by their rigs). A second pair of lower legs and feet, in place, is 1.195 (case
partial_duplicate_lower_legs). The rebuilt Task's luna run tears its mesh to 2.76x at frame 30
(its frame score is 0 anyway).

Scene check (new; failure scores 0). Blender 5.0.1 opens final.blend with auto-execution off, as
an unprivileged user (scene_probe.py), and steps through frames 1..60. It passes when
- the scene runs at 30 fps (render fps / fps_base);
- the file has no external linked libraries and the rig or its controls have keys in shot time;
- an armature's pose or placement changes within frames 1..60, and a mesh is deformed by it
  through an Armature modifier, enabled for the viewport or for render (case
  armature_modifier_render_off);
- every OBJ frame 1..60 is the scene as evaluated at that frame: at most MAX_OFF_SCENE of the
  OBJ's surface (area-weighted samples) lies farther than TOL_M from the scene's geometry, and
  at most MAX_OFF_RIG farther than TOL_M from the geometry that follows an animated armature
  (by Armature modifier, parenting, constraint or modifier target). Objects hidden in the saved
  file count. The scene is evaluated twice, with the modifiers' viewport settings and with their
  render settings, the exporter's two Properties choices; either may match. Polygons count with
  every triangulation an OBJ may carry (scene_probe.py). All 60 frames are compared, not a
  sample the agent could leave alone: editing the frames outside Blender anywhere fails (cases
  obj_fingers_edited_outside, obj_edited_outside_unchecked_frames).
  The OBJ frames may be written in any axes Blender's OBJ exporter can produce (any forward and
  up setting: the 24 axis-aligned rotations), because the instruction asks for character.obj's
  axes and units, not for an exporter setting, and a scene may be built in either frame. The
  rotation that best fits frames 1, 30 and 60 (FIT_FRAMES) together is chosen once and used for
  every frame.
  Units are never rescaled: the instruction says the scene uses character.obj's units, so a
  scene built in centimetres and exported at scale 0.01 is not that scene (case
  scene_in_other_units_exported_with_scale). Frames in the wrong axes for character.obj score 0
  in the frame score, not here (case reference_motion_zup_axes).
TOL_M absorbs only numeric noise: exports of the scene itself lie within 1e-5 m. The OBJ must
contain no surface the scene lacks; the scene may hold more (a camera, references, helpers).
MAX_OFF_SCENE stops OBJ frames edited outside the scene: extra finger curl in the frames alone
leaves 1.15% of the surface off at frame 30 (case obj_fingers_edited_outside). MAX_OFF_RIG lets
head accessories follow the head any way, or not at all, while the body must follow the rig:
the body is 94% of the character's area, the hair 6% (case alt_hair_left_unrigged: 5.7%).
Rigs Rigify generates (deform bones driven by constraints and expression drivers) evaluate the
same with auto-execution off (case rigify_generated_rig).

Frame score (replaces v1.1's exp(-40 * mean sampled Chamfer / live input diagonal)):
- per frame, the symmetric point-to-surface distance: 100,000 area-weighted samples of the
  hidden reference frame measured to the submitted surface and 100,000 of the submitted frame
  to the reference surface (v1.1's sampler and seeds), averaged and divided by the input's
  diagonal (2.13343965 m, a constant; v1.1 read the agent-writable input);
- mean_ncd is the mean over the 60 frames; static_mean_ncd is the same quantity for the
  untouched character.obj copied to every frame (assets/character.obj, the pristine input);
- motion_score = max(0, 1 - mean_ncd / static_mean_ncd): 1 for the reference motion, 0 for no
  motion. v1.1 gave the static copy 0.26.
The hidden frames are the reference scene's 60 frames, all five parts, exported with the
reference author's OBJ settings (assets/reference_frames.npz, fan-triangulated as read).

The character check additionally matches bind connectivity, complete evaluated exports and
the animated modifier's measured effect on the matched body. All gates must pass.
"""

from __future__ import annotations

import itertools
import json
import os
import pwd
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

import character
import meshscore as ms

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
BASE = Path("/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base")
OUTPUT = BASE / "output"
BLENDER = "/opt/blender-5.0.1/blender"
PROBE_USER = "user"  # unprivileged account that runs Blender on the submitted file
PROBE_TIMEOUT_S = 1200
FIT_FRAMES = (1, 30, 60)  # frames whose samples choose the axis rotation
TOL_M = 0.002
MAX_OFF_SCENE = 0.002
MAX_OFF_RIG = 0.25
CHECK_SEED = 7_000_000
FIT_SAMPLES = 10_000  # samples per fit frame used to choose the axis rotation
MAX_AREA_RATIO = 1.10  # largest frame surface area, in units of the pristine character's


def axis_rotations() -> list[np.ndarray]:
    """The 24 rotations that permute and flip axes (determinant +1), Blender's default first:
    forward -Z, up Y writes a scene point (x, y, z) as (x, z, -y)."""
    default = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=np.float64)
    found = [default]
    for order in itertools.permutations(range(3)):
        for signs in itertools.product((1, -1), repeat=3):
            R = np.zeros((3, 3))
            for row, (column, sign) in enumerate(zip(order, signs)):
                R[row, column] = sign
            if np.linalg.det(R) > 0 and not any(np.array_equal(R, f) for f in found):
                found.append(R)
    return found


def describe(R: np.ndarray) -> str:
    """'(x, z, -y)': the scene coordinate each OBJ coordinate is."""
    parts = []
    for row in R:
        column = int(np.flatnonzero(row)[0])
        parts.append(("-" if row[column] < 0 else "") + "xyz"[column])
    return "(" + ", ".join(parts) + ")"


def frame_name(frame: int) -> str:
    return f"frame_{frame:04d}.obj"


def choose_layout() -> tuple[Path, Path, str]:
    submission = OUTPUT / "submission"
    layouts = [(submission / "final.blend", submission / "mesh_seq", "submission"),
               (OUTPUT / "final.blend", OUTPUT / "mesh_seq", "output_root_fallback")]
    for blend, seq, name in layouts:
        if blend.exists() or seq.exists():
            return blend, seq, name
    return layouts[0]


def load_reference() -> list[tuple[np.ndarray, np.ndarray]]:
    data = np.load(ASSETS / "reference_frames.npz")
    V, F = data["V"], data["F"].astype(np.int64)
    if V.shape[0] != 60:
        raise RuntimeError(f"reference holds {V.shape[0]} frames")
    return [(V[i].astype(np.float64), F) for i in range(60)]


def mean_ncd(reference, frames) -> tuple[float, list[float]]:
    values = [ms.frame_distance(reference[i], frames[i], i + 1) for i in range(60)]
    return float(np.mean(values)), values


def run_probe(blend: Path, work: Path) -> tuple[dict | None, str]:
    """Run scene_probe.py on a private copy of the file in work/; return (scene, log tail).
    The evaluated frames are left in work/out (ProbeFrames reads them)."""
    account = pwd.getpwnam(PROBE_USER)
    shutil.copyfile(blend, work / "final.blend")
    shutil.copyfile(HERE / "scene_probe.py", work / "scene_probe.py")
    out = work / "out"
    out.mkdir()
    for path in (work, work / "final.blend", work / "scene_probe.py", out):
        os.chown(path, account.pw_uid, account.pw_gid)
    env = {"HOME": str(work), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}
    command = [BLENDER, "--background", "--factory-startup", "--disable-autoexec",
               str(work / "final.blend"), "--python-exit-code", "3",
               "--python", str(work / "scene_probe.py"), "--", str(out)]
    try:
        proc = subprocess.run(
            ["setpriv", f"--reuid={account.pw_uid}", f"--regid={account.pw_gid}",
             "--clear-groups", "--"] + command,
            cwd=work, env=env, capture_output=True, text=True, timeout=PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return None, f"Blender did not finish within {PROBE_TIMEOUT_S} s"
    log = (proc.stdout + proc.stderr)[-3000:]
    if proc.returncode != 0 or "SCENE_PROBE_OK" not in proc.stdout \
            or not (out / "scene.json").is_file():
        return None, log
    return json.loads((out / "scene.json").read_text()), log


class ProbeFrames:
    """The scene's evaluated geometry per (frame, mode), read from scene_probe.py's files: V for
    every frame, F and owner from the file of the frame that last changed them (F_frame)."""

    def __init__(self, out: Path):
        self.out = out
        self.topology = {}

    def __call__(self, frame: int, mode: str):
        data = np.load(self.out / f"frame_{frame:04d}_{mode}.npz")
        source = int(data["F_frame"]) if "F_frame" in data.files else frame
        key = (source, mode)
        if mode not in self.topology or self.topology[mode][0] != key:
            held = data if source == frame else np.load(self.out / f"frame_{source:04d}_{mode}.npz")
            self.topology[mode] = (key, held['F'].astype(np.int64), held['owner'], held['rings'], held['objects'])
        _, F, owner, _, _ = self.topology[mode]
        return data["V"], F, owner

    def mesh(self, frame, mode):
        positions, _, _ = self(frame, mode)
        return positions, *self.topology[mode][3:]


def blender_works() -> None:
    """A verifier whose own Blender fails is an infrastructure error, not the agent's 0."""
    with tempfile.TemporaryDirectory(prefix="blender-check-") as home:
        proc = subprocess.run([BLENDER, "--background", "--factory-startup", "--python-expr",
                               "import bpy; print('BLENDER_OK', bpy.app.version_string)"],
                              env={"HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
                              capture_output=True, text=True, timeout=300)
    if "BLENDER_OK 5.0.1" not in proc.stdout:
        raise RuntimeError(f"verifier Blender does not run: {(proc.stdout + proc.stderr)[-2000:]}")


def off_fractions(points: np.ndarray, V: np.ndarray, F: np.ndarray,
                  rig_face: np.ndarray) -> tuple[float, float | None]:
    """Fractions of the points farther than TOL_M from the scene's surface and from its
    armature-driven part (rig_face marks those triangles). The second is None when the first
    already fails the frame."""
    if len(F) == 0:
        return 1.0, None
    distance, face = ms.closest_face(points, V, F)
    near = distance <= TOL_M
    if 1.0 - near.mean() > MAX_OFF_SCENE:
        return float(1.0 - near.mean()), None
    # A point within TOL_M of a driven triangle is near the driven part; only the others need
    # a second query against the driven triangles alone.
    near_rig = near & rig_face[face]
    rest = ~near_rig
    if rest.any() and rig_face.any():
        near_rig[rest] = ms.surface_distance(points[rest], V, F[rig_face]) <= TOL_M
    return float(1.0 - near.mean()), float(1.0 - near_rig.mean())


def frame_ranges(frames: list[int]) -> str:
    """[2, 3, 4, 7] -> '2-4, 7'."""
    parts, start = [], None
    for i, frame in enumerate(frames):
        if start is None:
            start = frame
        if i + 1 == len(frames) or frames[i + 1] != frame + 1:
            parts.append(str(start) if start == frame else f"{start}-{frame}")
            start = None
    return ", ".join(parts)


def character_check(scene, evaluated, frames, rotation, pristine, reference):
    vertices, quads, limits = pristine
    labels = character.components(len(vertices), quads)
    body = labels == np.argmax(np.bincount(labels))
    geometry = scene['geometry']
    results = {}
    for mode, info in scene['modes'].items():
        result = results[mode] = {'complete': False, 'effective_rig': False}
        anchor = 30
        points, faces = frames[anchor - 1]
        selected = character.select_objects(geometry, evaluated.mesh(anchor, mode),
                                            points[np.unique(faces)] @ rotation, TOL_M)
        base = character.extract(evaluated.mesh(1, mode + '_base'), selected)
        mapping = character.bind_map(pristine, base[0], base[1], [rotation, *axis_rotations()])
        if mapping is None:
            result['reason'] = 'exported meshes do not retain the complete input bind topology'
            continue
        levels = {idx: info['subdivisions'].get(geometry[idx]['name'], 0) for idx in selected}
        bound = [idx for idx in selected if geometry[idx]['name'] in info['bound']]
        poses, samples = [], []
        previous = None
        for frame, (points, faces) in enumerate(frames, start=1):
            posed = character.extract(evaluated.mesh(frame, mode), selected)
            positions, rings, owners = posed
            if previous is None or not all(np.array_equal(old, new) for old, new in zip(previous, posed[1:])):
                lookup = character.evaluated_ids(base, mapping, posed, levels, body)
                if lookup is None:
                    result['reason'] = f'frame {frame}: evaluated character lost bind topology'
                    break
                ids, on_body = lookup
                previous = posed[1:]
            if not character.export_matches(posed, ids, limits, points @ rotation, faces, TOL_M):
                result['reason'] = f'frame {frame}: OBJ connectivity or vertex coverage differs from the character'
                break
            if np.all(ids[on_body] >= 0):
                _, indices = np.unique(ids[on_body], return_index=True)
                poses.append(positions[on_body][indices] @ rotation.T)
            if frame in info['samples'] and on_body.any():
                disabled = character.extract(evaluated.mesh(frame, mode + '_off'), selected)
                off, off_rings, off_owners = disabled
                if not np.array_equal(owners, off_owners):
                    continue
                if not np.array_equal(rings, off_rings):
                    other = character.evaluated_ids(base, mapping, disabled, levels, body)
                    if other is None or not np.array_equal(other[1], on_body):
                        continue
                unbound = np.where(np.isin(owners, bound)[:, None], off, positions)
                if not samples or len(samples[0][0]) == on_body.sum():
                    samples.append((positions[on_body], unbound[on_body]))
        else:
            effect = character.deformation(samples)
            result.update(complete=True, effective_rig=bool(effect['ok']), deformation=effect)
            if len(poses) == len(frames) and reference is not None:
                target = np.array([pose[body] for pose, _ in reference])
                result['motion_diagnostics'] = character.motion_diagnostics(np.array(poses), target)
            if effect['ok']:
                return dict(complete=True, effective_rig=True, mode=mode, modes=results)
            result['reason'] = 'insufficient non-rigid body motion or animated Armature modifier effect'
    return dict(complete=any(info['complete'] for info in results.values()), effective_rig=False, modes=results)


def scene_check(blend: Path, frames, pristine, reference) -> dict:
    blender_works()
    work = Path(tempfile.mkdtemp(prefix="scene-probe-"))
    try:
        scene, log = run_probe(blend, work)
        if scene is None:
            return {"ok": False, "failures": ["Blender 5.0.1 could not read final.blend"],
                    "log": log}
        evaluated = ProbeFrames(work / 'out')
        check = compare_scene(scene, evaluated, frames)
        rotation = np.asarray(check['axes']['matrix'])
        check['character'] = character_check(scene, evaluated, frames, rotation, pristine, reference)
        return check
    finally:
        shutil.rmtree(work, ignore_errors=True)


def compare_scene(scene: dict, evaluated: ProbeFrames, frames) -> dict:
    failures = []
    fps = scene["fps"] / scene["fps_base"]
    if abs(fps - 30.0) > 1e-6:
        failures.append(f"scene frame rate is {fps:g} fps, not 30")
    if scene['linked_libraries']:
        failures.append('final.blend links external Blender libraries')
    if not scene["keyframes_in_1_60"]:
        failures.append("no rig or control keys in scene frames 1-60")
    moving = [a["name"] for a in scene["armatures"] if a["pose_change"] > 1e-4]
    if not moving:
        failures.append("no armature moves within frames 1-60")
    geometry = scene["geometry"]
    if not scene['armature_bound']:
        failures.append('no enabled Armature modifier targets a keyed moving armature')
    driven = {mode: np.array([bool(set([obj['name'], *obj['instanced_by']]).intersection(info['driven']))
                              for obj in geometry], bool) for mode, info in scene['modes'].items()}

    def samples(frame: int) -> np.ndarray:
        V_obj, F_obj = frames[frame - 1]
        rng = np.random.default_rng(CHECK_SEED + frame)
        return ms.sample_surface(V_obj, F_obj, ms.SAMPLES, rng)

    # The scene's axes as the OBJ frames were written: an OBJ point p is the scene point p @ R
    # for the rotation R (obj = R scene). Fit on a subsample of FIT_FRAMES together; each
    # (frame, mode) measures all 24 rotations in one query.
    rotations = axis_rotations()
    totals = np.zeros(len(rotations))
    for frame in FIT_FRAMES:
        points = samples(frame)[:FIT_SAMPLES]
        stacked = np.concatenate([points @ R for R in rotations])
        best = np.full(len(rotations), np.inf)
        for mode in ("viewport", "render"):
            V, F, _ = evaluated(frame, mode)
            if len(F):
                distance = ms.surface_distance(stacked, V, F).reshape(len(rotations), -1)
                best = np.minimum(best, distance.mean(axis=1))
        totals += best
    choice = int(np.argmin(totals))
    R, fit = rotations[choice], float(totals[choice] / len(FIT_FRAMES))
    axes = {"obj_from_scene": describe(R), "matrix": R.astype(int).tolist(),
            "fit_mean_distance_m": fit if np.isfinite(fit) else None,
            "blender_default": choice == 0}

    # Every frame: the viewport evaluation first, the render one when the viewport's fails.
    per_frame, failed, matched = {}, [], {"viewport": 0, "render": 0}
    for frame in ms.FRAMES:
        points = samples(frame) @ R
        tried, passed = {}, False
        for mode in ("viewport", "render"):
            V, F, owner = evaluated(frame, mode)
            rig_face = driven[mode][owner]
            off_scene, off_rig = tried[mode] = off_fractions(points, V, F, rig_face)
            passed = off_rig is not None and off_scene <= MAX_OFF_SCENE and off_rig <= MAX_OFF_RIG
            if passed:
                break
        if not passed:
            mode, (off_scene, off_rig) = min(
                tried.items(), key=lambda item: (item[1][0], 1.0 if item[1][1] is None
                                                 else item[1][1]))
        if passed:
            matched[mode] += 1
        else:
            failed.append(frame)
        per_frame[str(frame)] = [mode if passed else None, round(off_scene, 6),
                                 None if off_rig is None else round(off_rig, 6)]
    consistency = {"frames": len(per_frame), "matched": matched, "failed_frames": failed,
                   "per_frame": per_frame}
    if failed:
        worst = max(failed, key=lambda f: (per_frame[str(f)][1], per_frame[str(f)][2] or 0.0))
        _, off_scene, off_rig = per_frame[str(worst)]
        rig_text = "" if off_rig is None else f", {off_rig:.2%} off the armature-driven geometry"
        failures.append(
            f"{len(failed)} of 60 OBJ frames are not the scene as evaluated at that frame "
            f"(frames {frame_ranges(failed)}; worst frame {worst}: {off_scene:.2%} of its "
            f"surface off the scene's geometry{rig_text}; limits {MAX_OFF_SCENE:.1%} off the "
            f"scene and {MAX_OFF_RIG:.0%} off the armature-driven geometry at "
            f"{TOL_M * 1000:g} mm)")
    summary = {k: scene[k] for k in ("blender", "fps", "fps_base", "frame_start", "frame_end",
                                     'linked_libraries', 'keyframe_count', 'armatures', 'armature_bound')}
    summary["keyframes_in_1_60"] = scene["keyframes_in_1_60"][:20]
    summary["geometry"] = [{k: g[k] for k in ("name", "type", "driven")} for g in geometry][:50]
    return {"ok": not failures, "failures": failures, "axes": axes, "consistency": consistency,
            "scene": summary}


def verify() -> dict:
    blend, seq, layout = choose_layout()
    result = {"reward": 0.0, "layout": layout}
    if not blend.is_file() or blend.stat().st_size == 0:
        return {**result, "error": f"missing or empty {blend}"}
    count = sum(1 for p in seq.iterdir() if p.is_file() and p.name.lower().endswith(".obj")) \
        if seq.is_dir() else None
    if count != 60:
        return {**result, "error": f"mesh_seq must hold exactly 60 OBJ files, found {count}"}
    frames = []
    for frame in ms.FRAMES:
        path = seq / frame_name(frame)
        if not path.is_file():
            return {**result, "error": f"missing {frame_name(frame)}"}
        try:
            V, F = ms.read_obj(path)
            ms.sample_surface(V, F, 1, np.random.default_rng(0))  # raises when it has no surface
        except (OSError, ms.MeshError) as exc:
            return {**result, "error": f"{frame_name(frame)}: {exc}"}
        frames.append((V, F))

    reference = load_reference()
    rings, seams = [], {}
    static = ms.read_obj(ASSETS / 'character.obj', rings=rings, seams=seams)
    pristine = static[0], np.asarray(rings), np.array([len(seams[idx]) for idx in range(len(static[0]))])
    static_mean, _ = mean_ncd(reference, [static] * 60)
    try:
        submitted_mean, per_frame = mean_ncd(reference, frames)
    except ms.MeshError as exc:
        return {**result, "error": f"frame score: {exc}"}
    motion = max(0.0, min(1.0, 1.0 - submitted_mean / static_mean))
    result.update({
        "motion_score": motion,
        "mean_ncd": submitted_mean,
        "static_mean_ncd": static_mean,
        "per_frame_ncd": [round(v, 8) for v in per_frame],
    })

    input_area = ms.surface_area(*static)
    ratios = [ms.surface_area(V, F) / input_area for V, F in frames]
    largest = int(np.argmax(ratios))
    area_ok = ratios[largest] <= MAX_AREA_RATIO
    result["area_ok"] = 1.0 if area_ok else 0.0
    result["area_check"] = {
        "input_area_m2": input_area, "max_ratio": ratios[largest], "max_frame": largest + 1,
        "limit": MAX_AREA_RATIO, "per_frame_ratio": [round(r, 5) for r in ratios]}
    if not area_ok:
        over = [i + 1 for i, r in enumerate(ratios) if r > MAX_AREA_RATIO]
        result["area_check"]["failure"] = (
            f"frames {frame_ranges(over)} hold more surface than one character: frame "
            f"{largest + 1} is {ratios[largest]:.3f} times the input character's area "
            f"(at most {MAX_AREA_RATIO:g})")

    indexed_reference = reference if np.array_equal(reference[0][1], static[1]) else None
    check = scene_check(blend, frames, pristine, indexed_reference)
    result["scene_ok"] = 1.0 if check["ok"] else 0.0
    result["scene_check"] = check
    integrity = check.get('character', {})
    result['character_ok'] = float(integrity.get('complete', False))
    result['rig_ok'] = float(integrity.get('effective_rig', False))
    if check['ok'] and area_ok and result['character_ok'] and result['rig_ok']:
        result['reward'] = motion
    return result


if __name__ == '__main__':
    from orbit_verify import write

    write(verify())
