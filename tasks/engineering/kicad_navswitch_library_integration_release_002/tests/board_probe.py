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
            layer = p.B_Cu if fp.IsFlipped() else p.F_Cu
            size = pad.GetSize(layer)
            links = 0
            if pad.GetNetCode() > 0:
                links = sum(1 for item in conn.GetConnectedItems(pad) if item.GetClass() in copper)
            entry = {
                "number": str(pad.GetNumber()), "net": str(pad.GetNetname()),
                "x": mm(pos.x), "y": mm(pos.y),
                "size_x": mm(size.x), "size_y": mm(size.y), "shape": int(pad.GetShape(layer)),
                "rot": float(pad.GetOrientationDegrees()),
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
                              "y": entry["y"], "drill": entry["drill_x"], "drill_y": entry["drill_y"],
                              "rot": entry["rot"], "round": entry["round_drill"],
                              "plated": entry["plated"]})
        pos = fp.GetPosition()
        footprints.append({
            "ref": str(fp.GetReference()), "fpid": str(fp.GetFPIDAsString()), "value": str(fp.GetValue()),
            "layer": str(fp.GetLayerName()), "flipped": bool(fp.IsFlipped()),
            "x": mm(pos.x), "y": mm(pos.y), "rot": float(fp.GetOrientationDegrees()), "pads": pads,
        })

    vias = []
    for track in board.GetTracks():
        if track.GetClass() != "PCB_VIA":
            continue
        pos = track.GetPosition()
        vias.append({"net": str(track.GetNetname()), "x": mm(pos.x), "y": mm(pos.y),
                     "top": int(track.TopLayer()), "bottom": int(track.BottomLayer()),
                     "through": bool(track.TopLayer() == p.F_Cu and track.BottomLayer() == p.B_Cu),
                     "drill": mm(track.GetDrillValue()), "radius_nm": int(track.GetWidth(p.F_Cu) // 2),
                     "fill_front": [], "fill_back": []})

    zones = []
    for zone in board.Zones():
        if zone.GetIsRuleArea():
            continue
        layers = {}
        for layer in zone.GetLayerSet().Seq():
            if layer not in (p.F_Cu, p.B_Cu):
                continue
            fill = zone.GetFilledPolysList(layer)
            name = "F.Cu" if layer == p.F_Cu else "B.Cu"
            layers[name] = fill.Area() / 1e12 if fill is not None else 0.0
            if fill is None or fill.OutlineCount() == 0:
                continue
            for via in vias:
                if via["net"] != str(zone.GetNetname()):
                    continue
                point = p.VECTOR2I(p.FromMM(via["x"]), p.FromMM(via["y"]))
                if fill.Contains(point, -1, via["radius_nm"]):
                    via["fill_front" if name == "F.Cu" else "fill_back"].append(len(zones))
        zones.append({"net": str(zone.GetNetname()), "filled_area_mm2": layers})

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
            filled += fill.Area() if fill is not None else 0.0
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
