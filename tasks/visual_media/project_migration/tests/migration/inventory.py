"""rebuild: does available_plugins.txt inventory the installed plugins and sound libraries?

v1.1 accepted any non-empty file. An inventory passes when it names every installed LV2, LADSPA
and VST plugin, each by its name, its URI or id, or (LV2) its bundle directory, and at least one
installed sound library by its file name, with or without the extension; case is ignored. Every
way of listing plugins (lv2ls, Ardour's plugin list, the LV2 directories) names all of them; the
sound libraries lie in several directories, one of them inside MuseScore's installation, so one
named library shows that they were looked for. Example: the three model runs' inventories pass
(one names FluidR3_GM.sf2 only); "x", or a list of the plugins a migration used, does not.
"""

from pathlib import Path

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
    unnamed = [
        plugin["name"] for plugin in installed_plugins()
        if not any(token and token.casefold() in text
                   for token in (plugin["name"], plugin["id"], plugin["bundle"]))
    ]
    libraries = sorted(
        name for name in native.installed_libraries()
        if Path(name).suffix.casefold() in LIBRARY_SUFFIXES
        and (name.casefold() in text or Path(name).stem.casefold() in text)
    )
    return {"passed": not unnamed and bool(libraries), "unnamed_plugins": unnamed,
            "named_libraries": libraries}
