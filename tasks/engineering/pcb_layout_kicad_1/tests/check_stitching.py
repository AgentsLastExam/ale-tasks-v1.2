"""Native regression: /usr/bin/python3 check_stitching.py <reference.kicad_pcb>."""

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import verify


def prepare(pcb, board, side, bridge):
    ground = [via for via in board.GetTracks() if via.GetClass() == "PCB_VIA" and via.GetNetname() == "GND"]
    assert len(ground) == 4
    for via in ground:
        if via.GetPosition().x not in (pcb.FromMM(157.52), pcb.FromMM(122.02)):
            board.Remove(via)
    if not side:
        return

    layer = {"F.Cu": pcb.F_Cu, "B.Cu": pcb.B_Cu}[side]
    zone, = [zone for zone in board.Zones() if zone.GetNetname() == "GND" and zone.IsOnLayer(layer)]
    notch = pcb.SHAPE_POLY_SET()
    notch.NewOutline()
    for horizontal, vertical in ((121.02, 136.37), (123.02, 136.37), (123.02, 139), (121.02, 139)):
        notch.Append(pcb.FromMM(horizontal), pcb.FromMM(vertical))
    zone.Outline().BooleanSubtract(notch)
    if bridge:
        for start, end in ((137.17, 136.67), (136.67, 135.97)):
            track = pcb.PCB_TRACK(board)
            track.SetLayer(layer)
            track.SetNet(zone.GetNet())
            track.SetWidth(pcb.FromMM(0.2))
            track.SetStart(pcb.VECTOR2I(pcb.FromMM(122.02), pcb.FromMM(start)))
            track.SetEnd(pcb.VECTOR2I(pcb.FromMM(122.02), pcb.FromMM(end)))
            board.Add(track)


CASES = ((None, False), ("F.Cu", True), ("F.Cu", False), ("B.Cu", True), ("B.Cu", False))


def check(result, side, bridge):
    one_sided = bool(side) and not bridge
    assert result["drc"]["passes"], result
    structure = result["structure"]
    assert all(ok for key, ok in structure["checks"].items() if key != "gnd_stitching_vias"), structure
    facts = structure["facts"]
    assert facts["gnd_stitching_vias"] == (1 if one_sided else 2), facts
    assert facts["gnd_stitches_using_routed_copper"] == int(bridge), facts
    assert facts["gnd_through_vias_missing_fill_path"] == {
        layer: int(one_sided and layer == side) for layer in ("F.Cu", "B.Cu")
    }, facts
    assert result["reward"] == (0.5 if one_sided else 1.0), result


def main(reference):
    import pcbnew

    for side, bridge in CASES:
        with tempfile.TemporaryDirectory() as directory:
            output = verify.private_project(Path(directory), "case", reference.read_bytes())
            path = str(output / verify.EXPECTED)
            board = pcbnew.LoadBoard(path)
            prepare(pcbnew, board, side, bridge)
            board.BuildConnectivity()
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())
            pcbnew.SaveBoard(path, board)
            with patch.object(verify, "OUTPUT", output):
                result = verify.verify()
            check(result, side, bridge)
            print(side or "direct", "bridge" if bridge else "no bridge", result["reward"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
