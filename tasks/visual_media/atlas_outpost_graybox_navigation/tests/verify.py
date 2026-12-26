"""Verify the Atlas Outpost graybox project (separate verifier with Blender 5.0.1 and Godot 4.6.2).

Reward 1 when every check passes and 0 otherwise, v1.1's pass rule (its 85-point threshold was
reachable only with every gate passed). Every check is a rule the instruction states:

- the required files exist and the Godot descriptor is valid;
- the glTF (atlas_scorer.measure_gltf): anchors, object names and meshes, strips as tile chains,
  the routes and roof profile, clearance, tile budgets, usable cover and both sightlines;
- the .blend opens in Blender 5.0.1 and holds the glTF's TILE_/COVER_/BLOCKER_/ANCHOR_ objects
  at the same origins with matching evaluated geometry (0.01 m);
- the Godot scene instances the glTF once, every TILE_/COVER_/BLOCKER_ object of the glTF
  imports as a MeshInstance3D and every ANCHOR_ object as a node, and the ten markers sit below
  NavigationRoot within 1.0 m of their anchors;
- the handoff states each route's measured length and any filled count fields match the export.

Godot never runs code from the delivery. It gets a sanitized project (sanitized_project): this
verifier's own project.godot, the glTF with its buffer and image files, and the delivered .tscn
scenes with every script reference removed; nothing else (no override.cfg, addons, .gd, .tres,
.res, import caches or native extensions; no delivered file at or below the verifier's own
project.godot and ale_atlas_check.gd). godot_check.gd then reads the scenes' SceneState
without instantiating them; only the glTF's imported scene is instantiated.

Blender and Godot run as an unprivileged account on copies of the files. A problem in the
agent's files is a failed check; a missing program or an error here is a verifier error.
"""

from __future__ import annotations

import json
import math
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
import urllib.parse
from collections import Counter
from pathlib import Path

import atlas_scorer as sc
from project_descriptor import validate_project
from orbit_verify import write

OUTPUT = Path("/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base/output")
HERE = Path(__file__).resolve().parent
BLENDER = "/opt/blender-5.0.1/blender"
GODOT = "/opt/godot-4.6.2/Godot_v4.6.2-stable_linux.x86_64"
REQUIRED = {
    "project": "project.godot",
    "blend": "blender/atlas_outpost_blockout.blend",
    "gltf": "exports/atlas_outpost_blockout.gltf",
    "scene": "godot/scenes/atlas_outpost_validation.tscn",
    "handoff": "docs/layout_handoff.md",
}
VERIFIER_PROJECT = """config_version=5

[application]

config/name="Atlas Outpost verification"

[filesystem]

import/blender/enabled=false
"""
BLEND_TOL = 0.01
MARKER_TOL = 1.0
NOBODY = 65534


def _jsonable(value):
    """The report as plain JSON types (orbit_verify.write accepts nothing else)."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float) or hasattr(value, "__float__"):
        number = float(value)
        return number if math.isfinite(number) else str(number)
    return str(value)


def _unprivileged() -> None:
    if os.getuid() == 0:
        os.setgroups([])
        os.setgid(NOBODY)
        os.setuid(NOBODY)


def _give_to_nobody(path: Path) -> None:
    if os.getuid() != 0:
        return
    for p in [path, *path.rglob("*")]:
        os.lchown(p, NOBODY, NOBODY)


def _run(cmd: list[str], work: Path, timeout: int, extra: dict | None = None):
    home = work / "home"
    home.mkdir(exist_ok=True)
    _give_to_nobody(home)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "LANG": "C.UTF-8",
           "XDG_CONFIG_HOME": str(home / ".config"), "XDG_DATA_HOME": str(home / ".local/share"),
           "XDG_CACHE_HOME": str(home / ".cache"), **(extra or {})}
    try:
        return subprocess.run(cmd, cwd=work, env=env, timeout=timeout, capture_output=True,
                              text=True, errors="replace", preexec_fn=_unprivileged)
    except subprocess.TimeoutExpired:
        return None


def _tail(proc) -> str:
    if proc is None:
        return "timed out"
    return (proc.stdout[-1500:] + proc.stderr[-1500:]).strip()


def check_blend(blend: Path, gltf_objects: list[dict], work: Path) -> tuple[dict, dict]:
    d = work / "blend"
    d.mkdir()
    shutil.copyfile(blend, d / "delivered.blend")
    shutil.copyfile(HERE / "blend_dump.py", d / "blend_dump.py")
    _give_to_nobody(d)
    proc = _run([BLENDER, "-b", "--factory-startup", "--disable-autoexec",
                 str(d / "delivered.blend"), "--python", str(d / "blend_dump.py"), "--",
                 str(d / "dump.json")], d, 300)
    dump = d / "dump.json"
    data = json.loads(dump.read_text()) if dump.is_file() else None
    opened = bool(data) and Path(data["filepath"]).resolve() == (d / "delivered.blend").resolve()
    checks = {"blend_opens": opened}
    report: dict = {"blender": data["blender"] if data else None}
    if not opened:
        report["log"] = _tail(proc)
        checks.update(blend_same_objects=False, blend_same_origins=False, blend_meshes=False,
                      blend_same_geometry=False, blend_sightlines=False)
        return checks, report
    blend_rows = {row["name"]: row for row in data["objects"]}
    names = [row["name"] for row in gltf_objects]
    gltf_rows = {row["name"]: row for row in gltf_objects}
    duplicates = sorted({n for n in names if names.count(n) > 1})
    only_gltf = sorted(set(gltf_rows) - set(blend_rows))
    only_blend = sorted(set(blend_rows) - set(gltf_rows))
    moved, changed = [], []
    for name in sorted(set(gltf_rows) & set(blend_rows)):
        gap = math.dist(gltf_rows[name]["origin"], blend_rows[name]["origin"])
        if not math.isfinite(gap) or gap > BLEND_TOL + sc.ROUNDING:
            moved.append({"name": name, "gap_m": round(gap, 4)})
        if not sc.same_surface(gltf_rows[name]['triangles'], blend_rows[name]['triangles'], BLEND_TOL + sc.ROUNDING):
            changed.append(name)
    not_mesh = sorted(
        n for n, row in blend_rows.items()
        if not n.startswith("ANCHOR_") and (row["type"] != "MESH" or not row['triangles']))
    checks["blend_same_objects"] = not (duplicates or only_gltf or only_blend)
    checks["blend_same_origins"] = not moved
    checks["blend_meshes"] = not not_mesh
    checks['blend_same_geometry'] = not changed
    report['changed_surfaces'] = changed[:20]
    report['sightlines'] = sc.source_sightlines(blend_rows)
    checks['blend_sightlines'] = all(report['sightlines'].values())
    report.update(objects=len(blend_rows), only_in_gltf=only_gltf[:20], only_in_blend=only_blend[:20],
                  duplicate_gltf_names=duplicates[:20], moved=moved[:20], not_mesh=not_mesh[:20])
    return checks, report


# ---------------------------------------------------------------- sanitized Godot project

SCRIPT_TYPES = re.compile(r"(?i)script")  # GDScript, CSharpScript, ScriptExtension, ...
SCENE_TAGS = {"gd_scene", "ext_resource", "sub_resource", "node", "connection", "editable"}
# glTF sidecars Godot may see: images by an image extension; buffers (read as plain bytes) by any
# extension Godot does not treat as code, configuration, a resource or a resource pack.
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".ktx", ".ktx2", ".dds", ".bmp", ".tga", ".hdr",
             ".exr", ".svg", ".basis"}
BUFFER_DENY = {".gd", ".gdc", ".cs", ".gdextension", ".gdshader", ".gdshaderinc", ".shader", ".cfg",
               ".godot", ".binary", ".tscn", ".scn", ".escn", ".tres", ".res", ".import", ".uid",
               ".pck", ".zip", ".so", ".dll", ".dylib", ".wasm", ".gltf", ".glb"}
_ATTR = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|[^\s\]]+)')
_REF = re.compile(r'(Ext|Sub)Resource\(\s*"?([^")\s]+)"?\s*\)')


def _entries(text: str) -> list[str]:
    """A text scene split into headers, property assignments (multi-line values kept whole) and
    other lines, by tracking strings and brackets."""
    out, buf, depth, in_str, esc = [], [], 0, False, False
    for line in text.splitlines(keepends=True):
        if not buf and line.lstrip().startswith(";"):
            out.append(line)
            continue
        buf.append(line)
        for ch in line:
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
        if not in_str and depth <= 0:
            out.append("".join(buf))
            buf, depth = [], 0
    if buf:
        out.append("".join(buf))
    return out


def _res_path(path: str, scene_rel: str) -> str | None:
    """A resource path of a scene as a path relative to the project root, or None."""
    if path.startswith("res://"):
        rel = path[len("res://"):]
    elif "://" in path or path.startswith("/"):
        return None
    else:
        rel = posixpath.join(posixpath.dirname(scene_rel), path)
    rel = posixpath.normpath(rel)
    return None if rel.startswith("..") else rel


def _tag(entry: str) -> str | None:
    m = re.match(r"\s*\[(\w+)", entry)
    return m.group(1) if m else None


def is_scene(text: str) -> bool:
    """A text scene: its first section is [gd_scene ...] (not a [gd_resource], e.g. a script)."""
    return next((_tag(e) for e in _entries(text) if _tag(e)), None) == "gd_scene"


def sanitize_scene(text: str, scene_rel: str, kept: set[str]) -> tuple[str, dict]:
    """The scene without scripts or references to files outside `kept` (the glTF and the kept
    scenes): [ext_resource] entries of a script type or for any other file, [sub_resource]s of a
    script type, sections a scene does not have, `script = ...` and every property that references
    a removed resource are dropped; a node instancing a removed file becomes a plain Node3D.
    Nothing else changes."""
    dropped_ext, dropped_sub, removed = set(), set(), Counter()
    entries = _entries(text)
    for entry in entries:  # first pass: what goes
        head = entry.lstrip()
        if not head.startswith("["):
            continue
        tag = re.match(r"\[(\w+)", head)
        attrs = {k: v.strip('"') for k, v in _ATTR.findall(head)}
        if tag and tag.group(1) == "ext_resource":
            rel = _res_path(attrs.get("path", ""), scene_rel)
            if SCRIPT_TYPES.search(attrs.get("type", "")) or rel not in kept:
                dropped_ext.add(attrs.get("id"))
        elif tag and tag.group(1) == "sub_resource" and SCRIPT_TYPES.search(attrs.get("type", "")):
            dropped_sub.add(attrs.get("id"))

    def refers_to_dropped(entry: str) -> bool:
        return any((kind == "Ext" and rid in dropped_ext) or (kind == "Sub" and rid in dropped_sub)
                   for kind, rid in _REF.findall(entry))

    kept_lines, skipping = [], False
    for entry in entries:
        head = entry.lstrip()
        if head.startswith("["):
            tag = re.match(r"\[(\w+)", head)
            attrs = {k: v.strip('"') for k, v in _ATTR.findall(head)}
            name = tag.group(1) if tag else ""
            skipping = ((name == "ext_resource" and attrs.get("id") in dropped_ext)
                        or (name == "sub_resource" and attrs.get("id") in dropped_sub)
                        or name not in SCENE_TAGS)
            if skipping:
                removed[name] += 1
                continue
            if name == "node" and refers_to_dropped(entry):
                entry = _REF.sub(lambda m: m.group(0) if not (m.group(1) == "Ext" and m.group(2) in dropped_ext)
                                 else "", entry)
                entry = re.sub(r"\binstance=(?=[\s\]])", 'type="Node3D"', entry)
                removed["node_instance"] += 1
            kept_lines.append(entry)
            continue
        if skipping:
            continue
        prop = re.match(r"\s*([^\s=]+)\s*=", entry)
        if prop and (prop.group(1) == "script" or refers_to_dropped(entry)):
            removed["script_property" if prop.group(1) == "script" else "property"] += 1
            continue
        kept_lines.append(entry)
    return "".join(kept_lines), dict(removed)


def _regular_file(path: Path, root: Path) -> bool:
    """A regular file inside root reached without following any symbolic link."""
    try:
        rel = path.relative_to(root)
    except ValueError:
        return False
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return False
    return path.is_file()


def _visible(rel: str) -> bool:
    """Outside hidden folders and addons/, and a regular file reached without symbolic links."""
    parts = rel.split("/")
    return (not any(p.startswith(".") or p == "addons" for p in parts[:-1])
            and _regular_file(OUTPUT / rel, OUTPUT))


# The verifier's own files in the sanitized project; a delivered file at or below one of these
# paths is left out, so none can take their place.
VERIFIER_FILES = ("project.godot", "ale_atlas_check.gd")


def _reserved(rel: str) -> bool:
    return any(rel == name or rel.startswith(name + "/") for name in VERIFIER_FILES)


def sanitized_project(proj: Path) -> dict:
    """Fill `proj` with what Godot may see of the delivery (see the module docstring)."""
    gltf_rel = REQUIRED["gltf"]
    sidecars = set()
    try:
        doc = json.loads((OUTPUT / gltf_rel).read_text(encoding="utf-8"))
        uris = [(kind, item.get("uri")) for kind in ("buffers", "images")
                for item in doc.get(kind, []) if isinstance(item, dict)]
    except (OSError, ValueError, AttributeError, TypeError):
        uris = []
    for kind, uri in uris:
        if isinstance(uri, str) and not uri.startswith("data:"):
            rel = _res_path(urllib.parse.unquote(uri), gltf_rel)
            ext = posixpath.splitext(rel or "")[1].lower()
            if rel and (ext in IMAGE_EXT if kind == "images" else ext not in BUFFER_DENY):
                sidecars.add(rel)
    texts = {}
    for path in OUTPUT.rglob("*.tscn"):
        rel = path.relative_to(OUTPUT).as_posix()
        if _visible(rel) and not _reserved(rel):
            text = path.read_text(encoding="utf-8", errors="replace")
            if is_scene(text):
                texts[rel] = text
    sidecars = {rel for rel in sidecars
                if _visible(rel) and rel not in texts and not _reserved(rel)}
    kept = {gltf_rel, *texts} if _visible(gltf_rel) else set(texts)
    copied, removed = [], {}
    for rel in sorted(kept | sidecars):
        dst = proj / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel in texts:
            text, gone = sanitize_scene(texts[rel], rel, kept)
            dst.write_text(text, encoding="utf-8")
            if gone:
                removed[rel] = gone
        else:
            shutil.copyfile(OUTPUT / rel, dst)
        copied.append(rel)
    (proj / "project.godot").write_text(VERIFIER_PROJECT)
    shutil.copyfile(HERE / "godot_check.gd", proj / "ale_atlas_check.gd")
    return {"files": copied[:40], "removed": removed}


def _godot_name(name: str) -> str:
    """Godot's node name for a glTF node name (String.validate_node_name)."""
    return re.sub(r'[.:@/"%]', "_", name)


def _imported(objects: list[dict], meshes: list[str], nodes: list[str]) -> list[str]:
    """glTF objects that did not arrive in the imported level: each TILE_/COVER_/BLOCKER_ mesh
    object as a MeshInstance3D, each ANCHOR_ as a node, matched by Godot's name for it (or that
    name with the number Godot appends to a repeated name)."""
    pools = {"mesh": Counter(meshes), "node": Counter(nodes)}
    wanted = [(row["name"], "node" if row["name"].startswith("ANCHOR_") else "mesh")
              for row in objects if row["name"].startswith("ANCHOR_") or row["mesh"]]
    left = []
    for name, kind in wanted:  # exact names first
        if pools[kind][_godot_name(name)] > 0:
            pools[kind][_godot_name(name)] -= 1
        else:
            left.append((name, kind))
    missing = []
    for name, kind in left:
        base = _godot_name(name)
        hit = next((n for n, c in pools[kind].items()
                    if c > 0 and n.startswith(base) and n[len(base):].isdigit()), None)
        if hit:
            pools[kind][hit] -= 1
        else:
            missing.append(name)
    return missing


def check_godot(objects: list[dict], work: Path) -> tuple[dict, dict]:
    proj = work / "godot"
    proj.mkdir()
    staged = sanitized_project(proj)
    result = work / "godot.json"
    _give_to_nobody(proj)
    imported = _run([GODOT, "--headless", "--path", str(proj), "--import"], work, 600)
    proc = _run([GODOT, "--headless", "--path", str(proj), "--script", "res://ale_atlas_check.gd"],
                work, 300, {"ATLAS_GODOT_RESULT": str(result)})
    data = json.loads(result.read_text()) if result.is_file() else {}
    report: dict = {"godot": data.get("godot"), "staged": staged, "instances": data.get("instances"),
                    "level_mesh_instances": len(data.get("level_meshes") or []),
                    "navigation_roots": data.get("navigation_roots")}
    checks = {
        "godot_scene_loads": bool(data.get("scene_loads")) and bool(data.get("level_loads")),
        "godot_level_instanced_once": len(data.get("level_instances") or []) == 1,
    }
    anchors = data.get("anchors") or {}
    not_imported = _imported(objects, data.get("level_meshes") or [], data.get("level_nodes") or [])
    checks["godot_level_imported"] = (
        bool(data.get("level_instances")) and not not_imported and all(a in anchors for a in sc.ANCHORS))
    report["not_imported"] = not_imported[:20]
    markers = data.get("markers") or {}
    placed, under = {}, True
    for a in sc.ANCHORS:
        m = markers.get(a) or {}
        under &= bool(m.get("found") and m.get("is_3d") and m.get("under_navigation_root"))
        if "global" in m and a in anchors:
            placed[a] = round(math.dist(m["global"], anchors[a]), 3)
    checks["godot_markers_under_navigation_root"] = under
    checks["godot_markers_at_anchors"] = (
        len(placed) == len(sc.ANCHORS) and max(placed.values()) <= MARKER_TOL)
    report["marker_distance_m"] = placed
    report["markers"] = {a: {k: v for k, v in (markers.get(a) or {}).items() if k != "global"}
                         for a in sc.ANCHORS}
    if not (checks["godot_scene_loads"] and checks["godot_level_imported"]):
        report["import_log"] = _tail(imported)
        report["log"] = _tail(proc)
    return checks, report


def main() -> None:
    missing = [rel for rel in REQUIRED.values() if not (OUTPUT / rel).is_file()]
    if missing:
        write({"reward": 0.0, "checks": {"required_files": False}, "missing": missing})
        return
    checks: dict[str, bool] = {"required_files": True}
    report: dict = {}
    checks['godot_project_valid'], report['project_descriptor'] = validate_project(OUTPUT / REQUIRED['project'])
    try:
        geometry = sc.measure_gltf(OUTPUT / REQUIRED["gltf"], OUTPUT)
    except sc.Fail as exc:
        write({"reward": 0.0, "checks": {**checks, "gltf_readable": False}, "error": str(exc)})
        return
    checks["gltf_readable"] = True
    checks.update(geometry.pop("checks"))
    objects = geometry.pop("objects")
    report["gltf"] = geometry

    with tempfile.TemporaryDirectory(prefix="atlas-verify-") as tmp:
        work = Path(tmp)
        _give_to_nobody(work)
        blend_checks, report["blend"] = check_blend(OUTPUT / REQUIRED["blend"], objects, work)
        godot_checks, report["godot"] = check_godot(objects, work)
    checks.update(blend_checks)
    checks.update(godot_checks)

    text = (OUTPUT / REQUIRED["handoff"]).read_text(encoding="utf-8", errors="replace")
    handoff_checks, handoff_report = sc.check_handoff(text, geometry)
    checks.update(handoff_checks)
    report.update(handoff_report)

    passed = all(checks.values())
    write({"reward": 1.0 if passed else 0.0, "checks": checks,
           "failed": [k for k, v in checks.items() if not v], "report": _jsonable(report)})


if __name__ == "__main__":
    main()
