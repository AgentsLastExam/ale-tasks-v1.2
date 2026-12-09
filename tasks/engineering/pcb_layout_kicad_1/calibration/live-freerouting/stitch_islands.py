"""pcbnew: give every island of GND fill that no GND via reaches a stitching via (0.6/0.3 mm)
where the fill on the other layer has room too, then refill. usage: stitch_islands.py <board>"""
import math, sys
import pcbnew as p
path = sys.argv[1]
b = p.LoadBoard(path)
gnd = b.GetNetsByName()["GND"]
margin, step = p.FromMM(1.0), p.FromMM(0.25)


def fills():
    p.ZONE_FILLER(b).Fill(b.Zones())
    out = {p.F_Cu: [], p.B_Cu: []}
    for z in b.Zones():
        if not z.GetIsRuleArea() and z.GetNetname() == "GND":
            for layer in z.GetLayerSet().Seq():
                if layer in out:
                    out[layer].append(z.GetFilledPolysList(layer))
    return out


def room(polys, x, y):
    ring = [p.VECTOR2I(int(x + margin * math.cos(k * math.pi / 8)), int(y + margin * math.sin(k * math.pi / 8)))
            for k in range(16)] + [p.VECTOR2I(int(x), int(y))]
    return any(all(poly.Contains(pt) for pt in ring) for poly in polys)


added = 0
for _ in range(10):
    f = fills()
    vias = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    todo = None
    for layer, other in ((p.F_Cu, p.B_Cu), (p.B_Cu, p.F_Cu)):
        for poly in f[layer]:
            for i in range(poly.OutlineCount()):
                island = p.SHAPE_POLY_SET()
                island.AddOutline(poly.Outline(i))
                if any(island.Contains(v) for v in vias):
                    continue
                box = poly.Outline(i).BBox()
                y = box.GetTop()
                while y <= box.GetBottom() and todo is None:
                    x = box.GetLeft()
                    while x <= box.GetRight():
                        if room([island], x, y) and room(f[other], x, y):
                            todo = (x, y)
                            break
                        x += step
                    y += step
                if todo:
                    break
            if todo:
                break
        if todo:
            break
    if todo is None:
        break
    via = p.PCB_VIA(b)
    via.SetPosition(p.VECTOR2I(int(todo[0]), int(todo[1])))
    via.SetLayerPair(p.F_Cu, p.B_Cu)
    via.SetWidth(p.F_Cu, p.FromMM(0.6))
    via.SetDrill(p.FromMM(0.3))
    via.SetNet(gnd)
    b.Add(via)
    added += 1
fills()
p.SaveBoard(path, b)
print("stitching vias added", added)
