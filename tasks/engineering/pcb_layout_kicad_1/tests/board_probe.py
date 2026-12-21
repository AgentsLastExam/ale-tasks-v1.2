"""Measure a KiCad board with pcbnew and write what was measured as JSON.

usage: /usr/bin/python3 -I board_probe.py <board.kicad_pcb> <out.json>

Runs in its own process under KiCad's Python (pcbnew is built for Ubuntu's /usr/bin/python3), so a
board that crashes or hangs pcbnew cannot take the verifier with it. The board's zones are refilled
with the rules of the project file beside it (the verifier's own) before connectivity is read.
Coordinates are millimetres in KiCad's board frame (y grows downwards). A board pcbnew cannot load
or fill (or that crashes pcbnew there) gives {"ok": false, "stage": "load", ...}; a failure after
that, which is this script's own, gives "stage": "measure".
"""

import json
import sys
import traceback
from itertools import chain


def main() -> None:
    source, target = sys.argv[1], sys.argv[2]
    stage = ["load"]

    def mark(name: str) -> None:  # so a crash leaves the stage it happened in behind
        stage[0] = name
        with open(target, "w", encoding="utf-8") as handle:
            json.dump({"ok": False, "stage": name, "error": "pcbnew stopped"}, handle)

    mark("load")
    try:
        result = measure(source, mark)
    except Exception as error:  # noqa: BLE001 - reported with the stage it failed in, not raised
        result = {"ok": False, "stage": stage[0], "error": f"{type(error).__name__}: {error}",
                  "trace": traceback.format_exc()[-2000:]}
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(result, handle)


def layer_contacts(pcb, board, layer, stitches, fills, name):
    """Reach a refilled GND zone directly or through a connected piece of planar copper."""
    pending = []
    for via, contacts in stitches:
        if not via.FlashLayer(layer):
            continue
        point, radius = via.GetPosition(), via.GetWidth(layer) // 2
        if any(fill.Contains(point, -1, radius) for fill in fills):
            contacts[name] = "direct"
        else:
            pending.append((point, radius, contacts))
    if not pending or not fills:
        return

    copper = pcb.SHAPE_POLY_SET()
    for item in chain(board.GetTracks(), board.GetPads(), board.GetDrawings()):
        kind = item.GetClass()
        if kind not in ("PCB_TRACK", "PCB_ARC", "PAD", "PCB_SHAPE"):
            continue
        if not item.IsOnLayer(layer) or item.GetNetname() != "GND":
            continue
        if kind == "PAD" and not item.FlashLayer(layer):
            continue
        shape = pcb.SHAPE_POLY_SET()
        item.TransformShapeToPolygon(shape, layer, 0, pcb.FromMM(0.0001), pcb.ERROR_INSIDE)
        copper.BooleanAdd(shape)

    for index in range(copper.OutlineCount()):
        island = copper.UnitSet(index)
        touching = [contacts for point, radius, contacts in pending if island.Contains(point, -1, radius)]
        if not touching:
            continue
        for fill in fills:
            overlap = pcb.SHAPE_POLY_SET()
            overlap.BooleanIntersection(island, fill)
            if overlap.Area() > 0:
                for contacts in touching:
                    contacts[name] = "routed"
                break


def measure_copper(pcb, board):
    vias = []
    stitches = []
    for track in board.GetTracks():
        if track.GetClass() != "PCB_VIA":
            continue
        pos = track.GetPosition()
        via = {"net": str(track.GetNetname()), "x": pcb.ToMM(pos.x), "y": pcb.ToMM(pos.y),
               "top": int(track.TopLayer()), "bottom": int(track.BottomLayer()),
               "through": bool(track.TopLayer() == pcb.F_Cu and track.BottomLayer() == pcb.B_Cu),
               "drill": pcb.ToMM(track.GetDrillValue()), "gnd_contacts": {}}
        vias.append(via)
        if via["net"] == "GND" and via["through"]:
            stitches.append((track, via["gnd_contacts"]))

    zones = []
    names = {pcb.F_Cu: "F.Cu", pcb.B_Cu: "B.Cu"}
    fills = {layer: [] for layer in names}
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        layers = {}
        for layer in zone.GetLayerSet().Seq():
            if layer not in names:
                continue
            fill = zone.GetFilledPolysList(layer)
            layers[names[layer]] = fill.Area() / 1e12 if fill is not None else 0.0
            if zone.GetNetname() == "GND" and layers[names[layer]] > 0:
                fills[layer].append(fill)
        zones.append({"net": str(zone.GetNetname()), "filled_area_mm2": layers})
    for layer, name in names.items():
        layer_contacts(pcb, board, layer, stitches, fills[layer], name)
    return vias, zones


def measure(source: str, mark) -> dict:
    import pcbnew as p

    mm = p.ToMM
    board = p.LoadBoard(source)
    if board is None:
        raise RuntimeError("pcbnew could not load the board")
    saved = saved_zones(p, board)
    p.ZONE_FILLER(board).Fill(board.Zones())
    mark("measure")
    board.BuildConnectivity()
    conn = board.GetConnectivity()
    copper = {"PCB_TRACK", "PCB_ARC", "PCB_VIA", "ZONE"}

    footprints = []
    holes = []
    for fp in board.GetFootprints():
        pads = []
        for pad in fp.Pads():
            pos = pad.GetPosition()
            drill = pad.GetDrillSize()
            links = 0
            if pad.GetNetCode() > 0:
                links = sum(1 for item in conn.GetConnectedItems(pad) if item.GetClass() in copper)
            entry = {
                "number": str(pad.GetNumber()), "net": str(pad.GetNetname()),
                "x": mm(pos.x), "y": mm(pos.y),
                "front": bool(pad.IsOnLayer(p.F_Cu)), "back": bool(pad.IsOnLayer(p.B_Cu)),
                "drill_x": mm(drill.x), "drill_y": mm(drill.y),
                "round_drill": bool(drill.x > 0 and drill.x == drill.y
                                    and pad.GetDrillShape() == p.PAD_DRILL_SHAPE_CIRCLE),
                "plated": pad.GetAttribute() == p.PAD_ATTRIB_PTH,
                "copper_links": links,
            }
            pads.append(entry)
            if drill.x > 0:
                holes.append({"ref": str(fp.GetReference()), "pad": entry["number"], "x": entry["x"],
                              "y": entry["y"], "drill": entry["drill_x"], "round": entry["round_drill"],
                              "plated": entry["plated"]})
        pos = fp.GetPosition()
        footprints.append({
            "ref": str(fp.GetReference()), "fpid": str(fp.GetFPIDAsString()), "value": str(fp.GetValue()),
            "layer": str(fp.GetLayerName()), "flipped": bool(fp.IsFlipped()),
            "x": mm(pos.x), "y": mm(pos.y), "rot": float(fp.GetOrientationDegrees()), "pads": pads,
        })

    vias, zones = measure_copper(p, board)

    edges = []
    for item in board.GetDrawings():
        if item.GetLayer() != p.Edge_Cuts:
            continue
        if item.GetClass() != "PCB_SHAPE":  # text, a table or a dimension drawn on Edge.Cuts
            pos = item.GetPosition()
            edges.append({"type": str(item.GetClass()), "start": [mm(pos.x), mm(pos.y)], "end": [mm(pos.x), mm(pos.y)]})
            continue
        shape = {"type": int(item.GetShape()), "start": [mm(item.GetStart().x), mm(item.GetStart().y)],
                 "end": [mm(item.GetEnd().x), mm(item.GetEnd().y)]}
        if item.GetShape() == p.SHAPE_T_ARC:
            mid = item.GetArcMid()
            shape["mid"] = [mm(mid.x), mm(mid.y)]
        if item.GetShape() == p.SHAPE_T_POLY:
            poly = item.GetPolyShape()
            shape["points"] = [[mm(poly.CVertex(i).x), mm(poly.CVertex(i).y)]
                               for i in range(poly.TotalVertices())]
        edges.append(shape)

    outlines = []
    outline_set = p.SHAPE_POLY_SET()
    outline_closed = bool(board.GetBoardPolygonOutlines(outline_set, False))
    if outline_closed:
        for index in range(outline_set.OutlineCount()):
            chain = outline_set.Outline(index)
            outlines.append([[mm(chain.CPoint(i).x), mm(chain.CPoint(i).y)]
                             for i in range(chain.PointCount())])

    overrides = []
    for zone in board.Zones():
        if not zone.GetIsRuleArea():
            overrides.append(["zone " + str(zone.GetNetname()), _mm_or_none(p, zone.GetLocalClearance())])
    for fp in board.GetFootprints():
        overrides.append(["footprint " + str(fp.GetReference()), _mm_or_none(p, fp.GetLocalClearance())])
        for pad in fp.Pads():
            overrides.append([f"pad {fp.GetReference()}.{pad.GetNumber()}", _mm_or_none(p, pad.GetLocalClearance())])

    settings = board.GetDesignSettings()
    aux = settings.GetAuxOrigin()
    grid = settings.GetGridOrigin()
    return {
        "ok": True,
        "footprints": footprints,
        "holes": holes,
        "vias": vias,
        "zones": zones,
        "edges": edges,
        "outline_closed": outline_closed,
        "outlines": outlines,
        "nets": sorted(str(name) for name in board.GetNetsByName().keys() if str(name)),
        "saved_zones": saved,
        "clearance_overrides": [o for o in overrides if o[1] is not None],
        "aux_origin": [mm(aux.x), mm(aux.y)],
        "grid_origin": [mm(grid.x), mm(grid.y)],
    }


def _mm_or_none(p, value):
    """A local clearance setting in mm, None when it is not set (KiCad keeps it optional)."""
    if value is None:
        return None
    try:
        return p.ToMM(int(value))
    except (TypeError, ValueError):
        return None


def saved_zones(p, board) -> dict:
    """The zones as saved, before any refill: per copper layer, the GND fill area the file holds and
    the share of the board area that the GND zone outlines cover."""
    outline = p.SHAPE_POLY_SET()
    closed = bool(board.GetBoardPolygonOutlines(outline, False))
    board_area = outline.Area() if closed else 0.0
    result = {"board_area_mm2": board_area / 1e12, "layers": {}}
    for layer, name in ((p.F_Cu, "F.Cu"), (p.B_Cu, "B.Cu")):
        cover = p.SHAPE_POLY_SET()
        filled = 0.0
        unfilled = 0
        for zone in board.Zones():
            if zone.GetIsRuleArea() or str(zone.GetNetname()) != "GND" or not zone.GetLayerSet().Contains(layer):
                continue
            fill = zone.GetFilledPolysList(layer)
            filled += fill.Area() if fill is not None and zone.IsFilled() else 0.0
            unfilled += 0 if zone.IsFilled() else 1
            cover.BooleanAdd(zone.Outline())
        if closed and cover.OutlineCount():
            cover.BooleanIntersection(outline)
        share = cover.Area() / board_area if closed and board_area > 0 and cover.OutlineCount() else 0.0
        result["layers"][name] = {"saved_fill_mm2": filled / 1e12, "unfilled_zones": unfilled,
                                  "outline_cover": share}
    return result


if __name__ == "__main__":
    main()
