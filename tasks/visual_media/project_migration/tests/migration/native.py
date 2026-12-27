"""Reopen and render a delivered Ardour project natively, as an unprivileged user.

The delivered project runs agent-chosen plugins and Lua, so every Ardour process here runs as
the account RENDER_USER, in a directory of its own, without read access to the references, the
evidence or this code; its HOME and XDG directories are fresh, and LV2_PATH holds only the
installed plugin directories, so nothing bundled in the project or left in a home directory
loads. The caller reads the files those processes write and computes every score itself.
"""

import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from rebind import rebind

RENDER_USER = "ardour-render"
LUASESSION = "/usr/local/bin/luasession"
EXPORT = "/usr/local/bin/ardour6-export"
BATCH_HELPER = "/opt/ale-ardour/lib/batch_export.so"
LV2_PATH = "/opt/ale-ardour/lv2:/usr/local/lib/lv2:/usr/lib/lv2"
# Installed sound libraries: a link to one of them that the artifact copy dropped is restored.
LIBRARY_DIRS = (
    Path("/usr/share/sounds"),
    Path("/opt/musescore4/squashfs-root/share/mscore4portable-4.7/sound"),
)
# Time limits (s): a reopen takes about 140 s (60 s of it waiting for plugins to load), a full
# render of the reference solution 700-900 s on 8 CPUs, the control export of the input project's
# first 30 s about 2 min. evaluate.py also fits the exports of a delivered project into its budget.
READBACK_TIMEOUT = 600
EXPORT_TIMEOUT = 3600
CONTROL_EXPORT_TIMEOUT = 900
LINK_REFERENCE = re.compile(r"<([^<>:]+)>")


def render_account():
    record = pwd.getpwnam(RENDER_USER)
    return record.pw_uid, record.pw_gid


def give(path: Path):
    uid, gid = render_account()
    for root, directories, files in os.walk(path):
        os.chown(root, uid, gid)
        for name in directories + files:
            os.lchown(Path(root) / name, uid, gid)


def private_directory(path: Path) -> Path:
    path.mkdir(parents=True)
    path.chmod(0o700)
    give(path)
    return path


def copy_project(source: Path, destination: Path):
    """Copy the delivered project (v1.1's copy, which also dereferences links that still exist)."""
    source = source.resolve()
    destination = destination.resolve()
    libraries = {}

    def copy_file(original, target):
        original = Path(original)
        if original.suffix.casefold() in {".sf2", ".sf3"}:
            stat = original.stat()
            identity = (stat.st_dev, stat.st_ino)
            if identity in libraries:
                os.link(libraries[identity], target)
                return str(target)
            shutil.copy2(original, target)
            libraries[identity] = target
            return str(target)
        return shutil.copy2(original, target)

    shutil.copytree(source, destination, symlinks=True, copy_function=copy_file)
    for copied in list(destination.rglob("*")):
        if copied.is_symlink():
            copied.unlink()  # links do not reach a separate verifier; none should remain


def installed_libraries() -> dict:
    found = {}
    for directory in LIBRARY_DIRS:
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                found.setdefault(path.name, path.resolve())
    return found


def restore_dropped_links(project: Path) -> list:
    """Ardour saves a plugin's external file (a soundfont) as a link in the plugin's state
    directory; the artifact copy keeps regular files only. A file that a saved plugin state
    names and that is missing is linked again, by file name, to the one regular file of that
    name in the project, else to the installed sound library of that name. A reference that
    cannot be linked there (a regular file where it needs a directory, a NUL byte) is skipped
    like one with no such file: the plugin then loads without it."""
    libraries = installed_libraries()
    in_project = {}
    for path in project.rglob("*"):
        if path.is_file() and not path.is_symlink():
            in_project.setdefault(path.name, []).append(path)
    restored = []
    for state in sorted(project.glob("plugins/*/*/*.ttl")):
        if not state.is_file():  # a directory named *.ttl
            continue
        text = state.read_text(errors="replace")
        for reference in sorted(set(LINK_REFERENCE.findall(text))):
            reference = unquote(reference)  # a relative IRI: "MS%20Basic.sf3"
            if not reference or reference.endswith(".ttl"):
                continue
            target = (state.parent / reference)
            try:
                if target.exists() or not target.resolve().is_relative_to(project.resolve()):
                    continue
                name = Path(reference).name
                matches = in_project.get(name, [])
                source = matches[0] if len(matches) == 1 else libraries.get(name)
                if source is None:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(source)
            except (OSError, ValueError):
                continue
            restored.append({"state": str(state.relative_to(project)), "file": reference,
                             "target": str(source)})
    return restored


def environment(home: Path) -> dict:
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "LV2_PATH": LV2_PATH,
        # the batch helper, preloaded into every process, links Ardour's libraries
        "LD_LIBRARY_PATH": "/usr/lib/ardour6",
        "ARDOUR_CONFIG_PATH": "/etc/ardour6:/usr/share/ardour6",
        "ARDOUR_DLL_PATH": "/usr/lib/ardour6",
        "ARDOUR_DATA_PATH": "/usr/share/ardour6",
        "LANG": "C.UTF-8",
    }


def run_as_render(command, home: Path, log: Path, timeout: int, extra=None):
    """Run command as RENDER_USER with a clean environment; return its exit code."""
    env = environment(home)
    env.update(extra or {})
    uid, gid = render_account()

    def demote():
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
        os.umask(0o077)

    with log.open("wb") as stream:
        try:
            completed = subprocess.run(
                command, env=env, cwd=str(home), stdout=stream, stderr=stream,
                preexec_fn=demote, timeout=timeout, stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            return None
    return completed.returncode


def render_can_read(path: Path, home: Path, evidence: Path) -> bool:
    """Whether the render account can read `path` (it must not reach the references)."""
    return run_as_render(["/usr/bin/test", "-r", str(path)], home,
                         evidence / "access-check.log", 60) == 0


def parse_readback(path: Path) -> dict:
    plugins, processors, notes, regions = set(), [], [], []
    for line in path.read_text(errors="replace").splitlines():
        kind, *fields = line.split("\t")
        if kind == "plugin" and len(fields) >= 2:
            plugins.add((int(fields[0]), fields[1]))
        elif kind == "processor" and len(fields) >= 11:
            route, index, pkind, active, ptype, uid, ia, im, oa, om = fields[:10]
            processors.append({
                "route": route, "index": int(index), "kind": pkind, "active": active == "true",
                "type": ptype, "unique_id": uid, "in_audio": int(ia), "in_midi": int(im),
                "out_audio": int(oa), "out_midi": int(om), "name": "\t".join(fields[10:]),
            })
        elif kind == "note":
            route, region, *values = fields
            notes.append((route, region, *map(int, values)))
        elif kind == "region":
            regions.append(fields)
    return {"plugins": plugins, "processors": processors, "notes": notes, "regions": regions}


def readback(project: Path, snapshot: str, home: Path, evidence: Path, label: str, save_as: str):
    script = home / "native_readback.lua"
    if not script.exists():
        shutil.copy2(Path(__file__).with_name("native_readback.lua"), script)
        give(script)
    target = home / f"readback-{label}.tsv"
    code = run_as_render(
        [LUASESSION, str(script), str(project), snapshot, str(target), save_as],
        home, evidence / f"readback-{label}.log", READBACK_TIMEOUT,
    )
    log = (evidence / f"readback-{label}.log").read_text(errors="replace")
    if code != 0 or "MIGRATION_NATIVE_REOPEN_OK" not in log or not target.is_file():
        return None, code
    return parse_readback(target), code


def prepare_export(snapshot: Path, jobs: list, name: str, outputs: Path, seconds: float) -> Path:
    """Write <name>.ardour with the session range from time zero to `seconds`, whatever range the
    project kept (the scorer reads nothing later, and a range hours past the music would only
    run out the time limit), and a batch manifest that taps each job's route output ports (job =
    (label, route name)); the session's mix is the job whose route is the master bus."""
    tree = ET.parse(snapshot)
    root = tree.getroot()
    routes = {route.get("name"): route for route in root.findall("Routes/Route")}
    manifest = []
    for label, route_name in jobs:
        route = routes[route_name]
        # a route's first two audio outputs (the input's routes are stereo; the comparison of
        # routing with the input rejects removed outputs)
        ports = route.findall("IO[@direction='Output']/Port[@type='audio']")[:2]
        if not ports:
            raise ValueError(f"{route_name}: no audio output")
        config = ET.Element("ExportChannelConfiguration", split="0", channels=str(len(ports)))
        for channel, port in enumerate(ports, 1):
            node = ET.SubElement(config, "Channel", number=str(channel))
            ET.SubElement(node, "Port", name=port.get("name"))
        folder = outputs / label
        folder.mkdir(parents=True)
        path = outputs / f"{label}.xml"
        ET.ElementTree(config).write(path, encoding="utf-8", xml_declaration=True)
        manifest.append(f"{path}\t{folder}\n")
    location = next(
        node for node in root.findall("Locations/Location")
        if "IsSessionRange" in node.get("flags", "")
    )
    location.set("start", "0")
    location.set("end", str(int(seconds * int(root.get("sample-rate", "48000"))) + 1))
    prepared = snapshot.parent / f"{name}.ardour"
    if prepared.is_dir() and not prepared.is_symlink():
        # the verifier's own snapshot name in its private copy: a delivered directory there
        # is not part of the project and gives way
        shutil.rmtree(prepared)
    tree.write(prepared, encoding="utf-8", xml_declaration=True)
    (outputs / "outputs.tsv").write_text("".join(manifest))
    return prepared


def export(project: Path, snapshot: Path, jobs: list, name: str, home: Path, evidence: Path,
           seconds: float, timeout: int = EXPORT_TIMEOUT):
    """One ardour6-export pass writing every job's float WAV from time zero to `seconds`.
    Returns ({label: path}, None) on success, else (None, failure): "timeout" when the export
    ran out of `timeout`, otherwise the exit code or the missing output."""
    outputs = home / f"{name}-outputs"
    if outputs.exists():
        shutil.rmtree(outputs)
    outputs.mkdir()
    prepared = prepare_export(snapshot, jobs, name, outputs, seconds)
    give(outputs)
    give(prepared)
    code = run_as_render(
        [EXPORT, "-b", "float", "-o", str(outputs / "Batch.wav"), str(project), prepared.stem],
        home, evidence / f"{name}.log", timeout,
        {"LD_PRELOAD": BATCH_HELPER, "ARDOUR_BATCH_MANIFEST": str(outputs / "outputs.tsv")},
    )
    if code is None:
        return None, "timeout"
    if code != 0:
        return None, f"exit {code}"
    rendered = {}
    for label, _ in jobs:
        paths = sorted((outputs / label).glob("*.wav"))
        if len(paths) != 1:
            return None, f"no output for {label}"
        rendered[label] = paths[0]
    return rendered, None
