"""Measure plugin and distinct sound-library coverage independently of project integrity."""

from pathlib import Path
import re

import native

# The plugins the verifier's own Ardour lists (type, unique id, name), written when its image is
# built; the agent's image has the same installed plugins.
INSTALLED_PLUGINS = Path("/opt/ale-ardour/installed_plugins.tsv")
LISTED_TYPES = {"1", "2", "3", "4", "5", "7"}  # LADSPA, LV2, the VST kinds; not Lua scripts
LIBRARY_SUFFIXES = {".sf2", ".sf3", ".sfz", ".gig", ".dls"}  # sample libraries, not system sounds


def installed_plugins() -> list:
    plugins = []
    for line in INSTALLED_PLUGINS.read_text().splitlines():
        kind, unique_id, name = line.split("\t")[:3]
        if kind in LISTED_TYPES:
            plugins.append({"id": unique_id, "name": name, "bundle": None})
    if not plugins:
        raise RuntimeError("The verifier's list of installed plugins is empty")
    for directory in map(Path, native.LV2_PATH.split(":")):
        for manifest in sorted(directory.glob("*.lv2/manifest.ttl")):
            text = manifest.read_text(errors="replace")
            for plugin in plugins:
                if plugin["bundle"] is None and f"<{plugin['id']}>" in text:
                    plugin["bundle"] = manifest.parent.name
    return plugins


def check(path: Path) -> dict:
    text = path.read_text(errors="replace").casefold()
    plugins = installed_plugins()
    unnamed = [
        plugin["name"] for plugin in plugins
        if not any(token and token.casefold() in text
                   for token in (plugin["name"], plugin["id"], plugin["bundle"]))
    ]
    installed = {name: target for name, target in native.installed_libraries().items()
                 if Path(name).suffix.casefold() in LIBRARY_SUFFIXES}
    libraries = []
    for name in sorted(installed):
        stem = Path(name).stem.casefold()
        targets = {target for alias, target in installed.items() if Path(alias).stem.casefold() == stem}
        if name.casefold() in text or (len(targets) == 1 and re.search(
                r"(?<![\w.-])" + re.escape(stem) + r"(?![\w.-])", text)):
            libraries.append(name)
    distinct = set(installed.values())
    if not distinct:
        raise RuntimeError("The verifier's sound libraries are unavailable")
    unlisted = distinct - {installed[name] for name in libraries}
    plugin_fraction = 1 - len(unnamed) / len(plugins)
    library_fraction = 1 - len(unlisted) / len(distinct)
    return {"passed": not unnamed and not unlisted, "unnamed_plugins": unnamed,
            "plugin_fraction": plugin_fraction, "library_fraction": library_fraction,
            "score": (plugin_fraction + library_fraction) / 2,
            "named_libraries": libraries, "unlisted_libraries": sorted(path.name for path in unlisted)}
