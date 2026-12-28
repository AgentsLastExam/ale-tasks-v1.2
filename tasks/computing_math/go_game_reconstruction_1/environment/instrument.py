"""Install a small event recorder in the pinned, MIT-licensed Sabaki 0.52.2."""

import json
import struct
from pathlib import Path

resources = Path("/opt/sabaki/resources")
archive = resources / "app.asar"
raw = archive.read_bytes()
_, offset, _, size = struct.unpack_from("<4I", raw)
tree = json.loads(raw[16 : 16 + size])


def unpack(node, path):
    if "files" in node:
        path.mkdir()
        for name, child in node["files"].items():
            unpack(child, path / name)
    else:
        start = 8 + offset + int(node["offset"])
        path.write_bytes(raw[start : start + node["size"]])


unpack(tree, resources / "app")
bundle = resources / "app/bundle.js"
source = bundle.read_text()
# Capture only a successful play-mode vertex choice, including Select Point.
# Navigation, opening an SGF, and automatic engine moves never enter this branch.
for old, new in [
    (
        "this.makeMove(e,{generateEngineMove:null==this.state.engineGameOngoing})",
        "this.makeMove(e,{guiEntry:true,generateEngineMove:null==this.state.engineGameOngoing})",
    ),
    (
        "this.setCurrentTreePosition(_,f),c?N()",
        "this.setCurrentTreePosition(_,f),arguments[1]?.guiEntry&&!c&&aleEntry(_,f),c?N()",
    ),
    (
        "i().writeFileSync(e,this.getSGF()),this.setBusy",
        "i().writeFileSync(e,this.getSGF()),aleSaved(this.state.gameTrees),this.setBusy",
    ),
]:
    if source.count(old) != 1:
        raise RuntimeError(f"Sabaki integration changed at {old}")
    source = source.replace(old, new)
bundle.write_text(source + "\n" + Path("/opt/entry.js").read_text())
archive.unlink()
