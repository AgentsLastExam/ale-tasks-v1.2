"""Put U4 back on the board where the surviving copper says it goes (KiCad 10.0.8's pcbnew).

usage: /usr/bin/python3 place_u4.py <project dir>

Loads PCA9554_PW_local from the project's own nav_local_footprints.pretty, tries it on both sides
at every right-angle rotation with pad 1 on each end of the ADR0 copper, and keeps the pose where
the most pads land on track ends of the nets the schematic gives them (read from the netlist
kicad-cli exports from the repaired schematic) and none on another net's. Then it links the
footprint to U4's symbol, gives the pads those nets, refills the zones and saves the board.
"""

import re
import subprocess
import sys
from pathlib import Path

import pcbnew as p

project = Path(sys.argv[1])
name = "SparkFun_Qwiic_Navigation"
board_path = project / f"{name}.kicad_pcb"
sch_text = (project / f"{name}.kicad_sch").read_text()


def sexpr(source):
    stack = [[]]
    for m in re.finditer(r'\(|\)|"((?:[^"\\]|\\.)*)"|[^\s()"]+', source):
        token = m.group(0)
        if token == "(":
            stack.append([])
        elif token == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(m.group(1) if m.group(1) is not None else token)
    return stack[0][0]


def field(node, head):
    return next(c[1] for c in node if isinstance(c, list) and c and c[0] == head)


def prop(node, name):
    return next((c[2] for c in node if isinstance(c, list) and len(c) > 2 and c[0] == "property"
                 and c[1] == name), None)


# U4's symbol: its UUID (the footprint's path), value and Footprint field.
for symbol in (c for c in sexpr(sch_text) if isinstance(c, list) and c and c[0] == "symbol"):
    if prop(symbol, "Reference") == "U4":
        uuid, value, footprint = field(symbol, "uuid"), prop(symbol, "Value"), prop(symbol, "Footprint")
        break
else:
    sys.exit("U4 is not in the schematic")
assert footprint == "nav_local_footprints:PCA9554_PW_local", footprint

# U4's pin-to-net map from the schematic's netlist (s-expression names, escaped as on the board).
netlist = project / "u4-check.net"
subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", str(netlist), f"{name}.kicad_sch"],
               cwd=project, check=True, stdout=subprocess.DEVNULL)
text = netlist.read_text()
netlist.unlink()


board = p.LoadBoard(str(board_path))
assert board.FindFootprintByReference("U4") is None
nets = board.GetNetsByName()
pin_net = {}
for block in (c for c in sexpr(text) if isinstance(c, list) and c and c[0] == "nets"):
    for net in (c for c in block if isinstance(c, list) and c and c[0] == "net"):
        name = field(net, "name")
        name = name if name in nets else name.lstrip("/")
        for node in (c for c in net if isinstance(c, list) and c and c[0] == "node"):
            if field(node, "ref") == "U4":
                pin_net[field(node, "pin")] = name
assert len(pin_net) == 16 and all(n in nets for n in pin_net.values()), pin_net

# Track ends by net: where U4's pads were, the copper stops.
ends = {}
for track in board.GetTracks():
    points = [track.GetPosition()] if track.GetClass() == "PCB_VIA" else [track.GetStart(), track.GetEnd()]
    for point in points:
        ends.setdefault(track.GetNetname(), set()).add((point.x, point.y))
owner = {pt: net for net, pts in ends.items() for pt in pts}

fp = p.FootprintLoad(str(project / "nav_local_footprints.pretty"), "PCA9554_PW_local")
fp.SetFPID(p.LIB_ID("nav_local_footprints", "PCA9554_PW_local"))
fp.SetParent(board)
scored = []
for back in (False, True):
    for angle in (0, 90, 180, 270):
        fp.SetPosition(p.VECTOR2I(0, 0))
        if fp.IsFlipped() != back:
            fp.Flip(p.VECTOR2I(0, 0), p.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientationDegrees(angle)
        offsets = {pad.GetNumber(): (pad.GetPosition().x, pad.GetPosition().y) for pad in fp.Pads()}
        for x, y in ends.get(pin_net["1"], ()):
            dx, dy = x - offsets["1"][0], y - offsets["1"][1]
            hits = [owner.get((ox + dx, oy + dy)) for ox, oy in offsets.values()]
            right = sum(1 for n, net in zip(offsets, hits) if net == pin_net[n])
            wrong = sum(1 for n, net in zip(offsets, hits) if net is not None and net != pin_net[n])
            if not wrong:
                scored.append((right, back, angle, dx, dy))
scored.sort(reverse=True)
assert scored and scored[0][0] >= 11 and (len(scored) == 1 or scored[1][0] < scored[0][0]), scored[:3]
poses = [scored[0][1:]]
print(f"{scored[0][0]} of 16 pads meet a track end of their net")
back, angle, dx, dy = poses[0]
fp.SetPosition(p.VECTOR2I(0, 0))
if fp.IsFlipped() != back:
    fp.Flip(p.VECTOR2I(0, 0), p.FLIP_DIRECTION_LEFT_RIGHT)
fp.SetOrientationDegrees(angle)
fp.SetPosition(p.VECTOR2I(dx, dy))
fp.SetReference("U4")
fp.SetValue(value)
fp.SetPath(p.KIID_PATH(f"/{uuid}"))
for pad in fp.Pads():
    pad.SetNet(nets[pin_net[pad.GetNumber()]])
board.Add(fp)
p.ZONE_FILLER(board).Fill(board.Zones())
p.SaveBoard(str(board_path), board)
print(f"U4 on {'B.Cu' if back else 'F.Cu'} at ({p.ToMM(dx)}, {p.ToMM(dy)}) mm, rotated {angle}")
